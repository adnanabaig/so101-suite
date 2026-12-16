# Phase B Architecture: D405 Aligned Depth, Tabletop Calibration, Cloth/Corner CV & Hybrid Planning

**Status:** Architecture blueprint for Claude engineering lane (doc-only in `docs/plans/`; no `src/` edits in this commit)
**Date:** 2026-12-11
**Motivation (from live `020000` ACT Rollouts #1–#3 on Thor):**
Across three supervised real-arm rollouts (`n_action_steps=100`, `20`, and live `24.4 Hz` Temporal Ensembling `0.01`), `ACT` reliably navigated to the folded cloth corner, attempted the pinch + sweep, and attempted recovery—but failed `3/3` due to:
1. **~3–5 mm vertical (`Z`) ambiguity from monocular RGB** (`2.2°` joint MAE ≈ `±8–10 mm` at ~30 cm reach) causing slight **table drag on approach** and **grabbing both layers / bottom flap instead of the ~2 mm top flap**.
2. **Zero metric workspace geometry (`z_table`, `T_base_cam`)** and **no object/corner CV detector** to guide clearance or grade rollouts automatically.

---

## 1. Non-Negotiable Safety & Architecture Contracts

- **Single Bus Owner:** `RobotManager` (`src/so101/services/robot_manager.py`) remains the sole runtime owner of motor buses. All CV, depth, and planning modules are strictly read-only perception / target-generation layers with zero direct serial/bus access.
- **Stop Semantics Unchanged:** Preserve E-stop, Halt, Collapse/Home, lock order (`_io_lock` → `_lock`), and never auto-de-energize on completion. Update `docs/control-plane-safety.md` if any soft Z-floor or hybrid rollout path is added.
- **RGB Backward Compatibility:** Existing 3-channel RGB policies (`ACT`, `Diffusion`, `SmolVLA`) and `policy_inputs_without_depth()` (`src/so101/training/trainer.py:89`) must continue working unchanged when depth is disabled or excluded.
- **Sim & Unit Verification First:** Every relay, MCAP schema, calibration solver, and CV detector ships with deterministic offline unit tests and `SO101_BACKEND=sim` validation before live hardware runs.

---

## 2. Workstream B1 — D405 Aligned Millimeter Depth & `CameraInfo`

### Current Gap Found in Codebase
- `src/so101/hardware/realsense.py` already implements aligned millimeter depth (`rs.align(rs.stream.color)`, device `depth_scale * 1000` → `uint16` mm).
- However, Thor's live HTTP camera relay (`scripts/arm_camera.py:112-172`, `RealSenseColorCapture`) enables **only `rs.stream.color`**, exposes no depth endpoint, and exposes no camera intrinsics (`CameraInfo`).
- `scripts/record_mcap.py:345-366` logs only `/camera/{name}/image` and `/camera/{name}/status`.

### Target Design
1. **Relay (`scripts/arm_camera.py` + `scripts/roboselect.py`):**
   - Add opt-in `--enable-depth` (plus `--depth-width 640 --depth-height 480`, matching `PREFERRED_DEPTH_SIZES` in `realsense.py:60`; note `D405` stereo depth excels at `7–50 cm` with sub-mm resolution at pinch distance `8–20 cm`).
   - In `RealSenseColorCapture`: enable `rs.stream.depth` at `fps=30` alongside `rs.stream.color`, read `depth_scale = profile.get_device().first_depth_sensor().get_depth_scale()` (never hardcode!), align depth to color via `rs.align(rs.stream.color)` inside the single `wait_for_frames()` call so color + depth share the exact frameset timestamp, and convert to `uint16` millimetres (`0` = invalid/no return).
   - Extract color stream intrinsics (`width, height, fx, fy, ppx, ppy, model, coeffs`) once on pipeline start.
   - Expose read-only endpoints on the relay:
     - `GET /camera_info` → JSON `{width, height, fx, fy, cx, cy, distortion_model, coeffs, depth_scale_m, depth_enabled, frame_id}`.
     - `GET /depth.png` → latest aligned 16-bit lossless PNG (`uint16` mm, `Cache-Control: no-store`).
     - `GET /depth_recording` → multipart 16-bit PNG stream (`image/png`) synchronized to color frame sequence for native recording.
   - Verify USB 3 link & sustained `>= 29.5 fps` on Thor Model 02 (`D405` `1280×720@30` RGB + `640×480@30` z16 depth; drop `D405` color to `848×480@30` only if USB 3 bandwidth or CPU PNG-encode load pushes fps below `29.5`).

2. **MCAP Recorder (`scripts/record_mcap.py`):**
   - Log `/camera/{name}/camera_info` (JSON) once per segment start and on camera reconnect.
   - When a relay advertises `depth_enabled: true` (initially `d405`, optional `realsense`), spawn a depth publisher logging `/camera/{name}/depth` (`foxglove.CompressedImage`, `format="png"`, 16-bit uint16 mm, sharing host `log_time` / sequence provenance). Estimated disk rate: ~4–6 MB/s (Thor NVMe has >800 GB free).

3. **Exporter & Rollout Parity (`src/so101/data/mcap_export.py`, `src/so101/policy/image_inputs.py`, `src/so101/training/trainer.py`):**
   - Add `--include-depth` flag to `so101 mcap export-lerobot` (default `False` so RGB datasets stay unchanged).
   - Enforce same `<= 50 ms` alignment gate on depth frames, and transform depth ROI/resize strictly with **`cv2.INTER_NEAREST`** (never `INTER_AREA` / bilinear, which smears foreground/background mm values across cloth edges!).
   - Record depth preprocessing spec (`clip_mm: [50, 450]`, `encoding: "uint16_mm" | "norm_rgb3"`) inside `so101_export.json` and `so101_image_preprocessing.json` (`stamp-checkpoint`) so rollout matches training byte-for-byte.
   - **Pragmatic RGB-D `ACT` encoding for LeRobot 0.6.1:** Standard `ACT` / `Diffusion` ResNet18 backbones take 3-channel `(3, H, W)` visual inputs (`trainer.py:92-94`). Provide a deterministic depth-to-3ch encoder (`norm_rgb3`: channel 0 = clipped normalized depth `[50..450 mm]`, channel 1 = fine near-range `[50..200 mm]` for pinch precision, channel 2 = valid-mask / local Sobel depth edge) exported as `observation.images.wrist_depth` so LeRobot `ACT` trains RGB-D out of the box with zero backbone surgery—while raw `uint16_mm` stays available in MCAP and for classical CV.

---

## 3. Workstream B2 — Tabletop Plane `z_table` & Camera-to-Robot Extrinsics

### 3.1 Tabletop Plane Calibration (`z_table`, ±1 mm)
- **Why:** Eliminates fingertip table drag and gives any planner/guard an exact reference plane in the robot base frame.
- **Calibration script (`scripts/calibrate_workspace_plane.py`, standalone torque-off via `bringup/standalone.py` or read-only `/api/control/observe`):**
  1. Operator touches the follower closed fingertips lightly to **4 non-collinear points** on the white table (front-left, front-right, back-left, back-right) with torque OFF.
  2. Uses the already-verified MuJoCo/server FK (`src/so101/simulation/` / `encoder_model.py`) to compute the 4 fingertip 3D coordinates `{p_i}` in robot base frame.
  3. Fits plane `n · p + d = 0` via SVD, reports max residual (refuse if residual > `3.0 mm`), and writes `data/calibration/workspace_plane.json` bound to the follower calibration SHA-256 digest.
- **Zero-drag clearance integration:**
  - Expose `tip_height_above_table_mm(joints)` helper.
  - Optional soft clearance clamp in external rollout/planning clients (and opt-in `SafetyGuard` workspace floor after `SO101_BACKEND=sim` verification + `docs/control-plane-safety.md` update): prevents commanded fingertip `z < z_table + margin_mm`.

### 3.2 `D435i` → Robot Base Extrinsics (`T_base_d435i`)
- **Reuse existing infra:** `src/so101/services/motor_vision.py` already uses OpenCV `DICT_4X4_50` ArUco markers, and `scripts/camera_alignment.py` already exists.
- **Procedure (`scripts/calibrate_camera_extrinsics.py`):**
  1. Place a known-size ArUco board / single marker at the follower wrist or on 3 measured table points, record 8–12 static poses with `D435i` RGB + `/camera_info` intrinsics + follower FK.
  2. Solve `T_base_d435i` via `cv2.solvePnP` / Kabsch alignment, verify reprojection error `< 3.0 px` and 3D residual `< 4.0 mm`.
  3. Persist to `data/calibration/camera_extrinsics.json` (bound to camera serial + calibration digest) and log as static transform `/tf_static` in MCAP recordings.

---

## 4. Workstream B3 — Tabletop Cloth & Top-Flap CV Detector + Hybrid Baseline

### 4.1 Local Perception Module (`src/so101/vision/cloth_detector.py`, zero robot authority)
1. **Tabletop Cloth Tracker (`D435i` RGB, inside policy ROI `x >= 0.36`):**
   - **Stage 1 (Fast deterministic, `< 5 ms` on Thor):** HSV/Lab yellow-cloth segmentation (upgradable via pluggable `MaskBackend` protocol to local **YOLO-seg** or **SAM** when generalizing beyond yellow cloth).
   - Outputs structured `ClothObservation`: `mask_area_px`, `aspect_ratio`, `oriented_bbox (cx, cy, w, h, yaw_deg)`, `corners_px[4]`, `state ("folded" | "partial" | "unfolded")`, and—when `T_base_d435i` + `z_table` are calibrated—3D base-frame corners `corners_base_m[4]` via ray-plane intersection.
2. **Wrist Top-Flap Edge Localizer (`D405` RGB + aligned mm depth):**
   - Inside `D405` close-range view (`80–250 mm`), combines cloth color boundary with the **depth discontinuity gradient** (`Δz ≈ 2–5 mm` step between table surface, bottom cloth layer, and top flap edge).
   - Outputs exact 3D pinch point `(x, y, z_top_flap)` and approach surface normal in wrist frame, distinguishing top-flap lip from table surface.

### 4.2 Consumers (Two Immediate Payoffs)
1. **Automated Rollout & Data-Hygiene Grader:**
   - Feeds directly into `docs/plans/2026-12-11-data-hygiene-service.md` to classify every teleop demo and autonomous rollout automatically: `success` (unfolded), `slid_folded` (centroid shifted > 5 cm without area expansion—exact R1–R3 failure mode!), `missed_pinch`, or `table_drag` (`z_tip < z_table`).
2. **Hybrid CV + MuJoCo DLS-IK Baseline (`scripts/hybrid_unfold_planner.py`, strictly via `RobotManager` lease):**
   - Uses `D435i` `ClothObservation` + `z_table` to plan a guaranteed **zero-drag transit** at `z_table + 35 mm` directly above the target corner using existing MuJoCo DLS-IK.
   - Hands off at hover to either (a) `D405` depth-guided pinch + lift (`+25 mm`) + sweep, or (b) learned RGB-D `ACT` for the contact-rich pinch—giving a clean apples-to-apples research benchmark: **Explicit CV+IK** vs. **RGB `ACT`** vs. **Corrective RGB `ACT`** vs. **RGB-D `ACT`**.

---

## 5. Recommended Implementation Sequence & Acceptance Criteria

| Step | Scope | Acceptance Gate |
|---|---|---|
| **B1.1** | `arm_camera.py` `--enable-depth` + `/camera_info` + `/depth.png` + `/depth_recording` | Unit tests + live Thor Model 02 check: `D405` RGB + aligned `uint16` mm depth both `>= 29.5 fps`, valid mm reading on cloth at ~15 cm. |
| **B1.2** | `record_mcap.py` + `mcap_export.py` (`--include-depth`, `INTER_NEAREST`, `norm_rgb3`) + `image_inputs.py` | Unit tests pass; 1-episode MCAP round-trip exports RGB + `wrist_depth` and trains 10-step `ACT` smoke in `train-gpu`; RGB-only export unchanged. |
| **B2.1** | `calibrate_workspace_plane.py` (`z_table`) + `calibrate_camera_extrinsics.py` (`T_base_d435i`) | Offline synthetic unit tests `< 1 mm` plane residual & `< 2 px` PnP residual; real torque-off calibration saved under `data/calibration/`. |
| **B3.1** | `src/so101/vision/cloth_detector.py` (HSV + pluggable YOLO-seg interface + `D405` depth edge) | Replay test over `v4` (`#98–#147`) + `R1–R3` correctly classifies clean unfolds vs. `slid_folded` / `missed_pinch`. |
| **B3.2** | Hybrid CV+IK zero-drag baseline validated in `SO101_BACKEND=sim` first | 10/10 sim trials pass with zero floor penetration before supervised real-arm trial. |
