# SO-101 Sim2Real & VLA Research Plan: Scaling Cloth Unfolding Beyond Manual Teleop

**Date:** 2026-12-11  
**Authors:** Agy (Research, Data & Training Lane) in coordination with Lead Claude (Engineering & Release Lane)  
**Target Rig:** Jetson AGX Thor (`build 0004+`, Blackwell GPU `sm_110`), Model 02 (`D435i` table + `D405` wrist + `OBSBOT` side, STS3215 leader/follower arms)  
**Baseline Task:** `unfold_yellow_cloth` (folded 2-layer microfiber cloth, top-flap pinch & unfold from camera-left to camera-right)

---

## 1. Why This Plan Exists (Empirical Baseline from Rollouts #1–#3)

Manual teleop + from-scratch `ACT` #1 (`36` clean `v4` demos, `20k` steps) proved the full end-to-end Thor Blackwell pipeline (`26.4 ms` idle chunk inference, `24.4–29.0 Hz` closed-loop real-arm control, zero transport errors) and demonstrated strong coarse spatial generalization (driving straight to the cloth corner and retrying on failure). However, forensic offline + live rollout analysis exposed four structural limits of small-sample RGB-only imitation from scratch:

1. **Overfitting past `~10k` steps on 36 demos:** Held-out MAE on unseen `v3` episodes peaked at `010000` (`11.61° / 9.14°`) and degraded by `020000` (`12.36°`), driven by `shoulder_lift` (`13–27°`) and `elbow_flex` (`13–15°`) errors — i.e., **vertical `Z` precision**.
2. **Sub-centimeter Z ambiguity without depth or strong visual priors:** Picking a `~2 mm` top cloth flap off a `~4 mm` folded stack from monocular RGB failed consistently by catching both layers or dragging on the table.
3. **Measured physical arm compliance (`+17.3 mm` gravity sag):** On the real Model 02 follower (`STS3215`, `P=16`), extended poses (`shoulder_lift > 10°`) exhibit a systematic command-to-measured lag of `-4.42°` (`shoulder_lift`) and `-5.63°` (`elbow_flex`), equating to **`+17.3 mm` vertical FK droop** at pinch (`commanded Z = 110.8 mm` vs. `measured Z = 93.5 mm`). Meanwhile, `~29%` of teleop `shoulder_lift` ticks hit `RobotManager`'s `60°/s` slew cap.
4. **Teleop scaling ceiling:** Collecting 500–1,000 high-hygiene manual demos across diverse cloth poses, folds, and lighting is slow (~35–45 s/demo including resets) and operator-fatiguing.

**Research thesis:** Rather than grinding 500 manual teleop demos blindly, we run a **controlled 4-arm ladder** comparing (1) better data + augmentation (`ACT v2`), (2) pretrained Vision-Language-Action priors (`SmolVLA`), (3) large-scale MuJoCo `<flexcomp>` cloth simulation (`1,000+` synthetic demos → real fine-tune), and (4) autonomous self-play + HG-DAgger — all scored on the **exact same held-out real validation split and fixed physical placement grid**.

---

## 2. Controlled Experiment Matrix & Shared Evaluation Protocol

Every candidate policy is evaluated identically so comparisons are apples-to-apples:

- **Offline held-out real split (`val_v4v5`, 6 episodes, ~11%):** Stratified holdout from the `56` matched-lighting clean episodes (`36` `v4` + `20` `v5_corrective`), fixed `seed=42`, same camera preprocessing (`realsense` ROI `0.38,0,1,1` resized `480×436`, `d405` `640×360`). Report overall MAE and per-joint MAE (`shoulder_pan`, `shoulder_lift`, `elbow_flex`, `wrist_flex`, `wrist_roll`, `gripper`), plus **MuJoCo FK pinch-Z error (mm)**.
- **Physical evaluation protocol (`10` fixed placements on Model 02):**
  - 5 canonical center/slight-offset placements (matching `v4`/`v5` distribution) + 5 shifted/rotated placements (`±5 cm XY`, `±25° yaw`) to test true generalization.
  - Fixed rollout client (`--max-step-deg 2.5`, `--temporal-ensemble-coeff 0.01` for ACT or native chunking for VLA, `25 s` timeout, `min_luma=40`).
  - Metrics: binary unfold success (`HSV area gain >= 1.55×` & visually flat), top-flap separation rate (grasped 1 layer vs. both), table-drag rate, cycle time (s), inference latency (`p50`/`p95` ms on Thor Blackwell), safety aborts.

| Arm | Policy / Recipe | Training Data | Real Teleop Cost | Target Compute (Thor Blackwell) | Primary Hypothesis Tested |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Arm 0 (Baseline)** | `ACT v1` (`020000`, `010000`) | `36` `v4` (no aug, no val) | Done | Done (`2h 46m`) | Baseline reference (`0/3` physical unfold, `~11.6°` unseen MAE) |
| **Arm 1 (Running next)** | **`ACT v2`** (`image_transforms=true`, `eval_split=0.11`) | `50` train / `6` val (`v4 + v5_corrective`) | Done (`+20` eps) | `~1.5–2h` (`15k` steps, `save_freq=3k`) | Clean high-Z corrective demos + photometric aug + early stopping lift physical success & cut Z error |
| **Arm 2 (Queued)** | **`SmolVLA`** (`lerobot/smolvla_base`, 450M) | **Exact same `50/6` `v4v5` split** | `0` extra | `~1.5–2.5h` (`10k–20k` steps) | Pretrained VLM visual/spatial representations generalize far better than ResNet-18 from scratch on 50 demos |
| **Arm 3 (Sim2Real)** | **`MuJoCo <flexcomp>` Sim (`1,000`) → Real Fine-Tune (`50`)** | `1,000` synthetic cloth demos + `50` real `v4v5` | `0` extra | `~2–4h` sim gen + `~2h` pretrain + `~45m` fine-tune | Deformable sim pretraining teaches 3D fold/corner geometry + Z-approach invariance across wide pose/lighting DR |
| **Arm 4 (Scale-up)** | **Fold ↔ Unfold Self-Play + HG-DAgger** | Autonomous rollouts + 2 s pinch takeovers | Low (interventions only) | Continuous / overnight | Once base success `>= 40%`, autonomous loop + auto-grader (`RA-BC`) scales to `500+` real episodes without full teleop |

---

## 3. Arm 1 & Arm 2 Technical Specs (Immediate Execution on Thor)

### 3.1 Arm 1 — `ACT v2` on `unfold_yellow_cloth_v4v5`
- **Dataset:** `~/so101-thor-smoke/runtime/datasets/unfold_yellow_cloth_v4v5` (`56` clean matched-lighting episodes: `36` `v4` + `20` `v5_corrective`, excluding `#111` `ef6a35aa` sync gap and `#142` `d33f296e` re-folded end; `realsense` ROI `0.38,0,1,1` → `480×436`, `d405` `640×360`).
- **Training flags (`~/so101-thor-smoke/train-gpu`, unbuffered `train.log`):**
  - `--policy.type=act --policy.device=cuda --policy.push_to_hub=false`
  - `--dataset.image_transforms.enable=true` (LeRobot 0.6.1 native brightness/contrast/saturation/hue/sharpness jitter)
  - `--dataset.eval_split=0.11 --eval_steps=1500 --max_eval_samples=256`
  - `--steps=15000 --batch_size=16 --save_freq=3000 --log_freq=200 --seed=42`
  - Write canonical `so101_run.json` alongside `output_dir` and run `so101 mcap stamp-checkpoint` on every saved checkpoint (`003000`–`015000`).
- **Selection rule:** Pick the checkpoint minimizing native held-out `eval_loss` + offline `lift`/`elbow` FK-Z MAE (no more blindly running the final overfit step).

### 3.2 Arm 2 — `SmolVLA` Fine-Tuning (`lerobot/smolvla_base`)
- **Environment isolation (CRITICAL):** Install `lerobot[smolvla]==0.6.1` into `~/so101-thor-smoke/train-gpu` **strictly with a pip constraints file pinning `torch==2.11.0+cu130`, `torchvision==0.26.0+cu130`, `torchcodec==0.11.1+cu130`** so pip never overwrites Thor's Blackwell CUDA 13.0 wheels with CPU wheels. Leave `robot-probe` completely untouched.
- **Fine-tuning setup:**
  - `--policy.path=lerobot/smolvla_base` (pretrained 450M SmolVLM2 + flow-matching action expert, already pre-trained on SO-100/SO-101 community datasets!)
  - `--dataset.root=~/so101-thor-smoke/runtime/datasets/unfold_yellow_cloth_v4v5`
  - `--dataset.eval_split=0.11 --eval_steps=1500 --dataset.image_transforms.enable=true`
  - Task prompt: `"Unfold the yellow cloth flat on the table by lifting the top flap from left to right."` (consistent with dataset task string).
  - Verify camera key renaming (`rename_map`) matches `observation.images.realsense` and `observation.images.d405` cleanly.
  - Benchmark **live Blackwell inference latency** (`ms/chunk`, `action_chunk_size`, `n_action_steps`) before live-arm eval to verify it stays comfortably within the `30 Hz` (`33.3 ms`) or async-chunk real-time budget.
- **Rollout client compatibility:** Extend `scripts/gpu_rollout_client.py` (or add `--policy-type auto`) to load `SmolVLA` via LeRobot's `make_policy` / `SmolVLAPolicy.from_pretrained`, pass `task` string in the observation dict, and apply `prepare_policy_images()` identically.

---

## 4. Arm 3 Architecture: MuJoCo `<flexcomp>` Cloth Sim2Real (`1,000+` Demos)

### 4.1 Grounding in Existing `so101-suite` Simulation Stack
`src/so101/simulation/` already provides most of the infrastructure needed:
- `world.py` (`PhysicsWorld`, `SceneSpec`, `compiled_scene()`, `OFFSCREEN_SIZE = (1920, 1080)`, `MjSpec` decoration)
- `servo.py` (`ServoDriver`, `ServoProfile` trapezoidal STS3215 motion)
- `expert.py` (`DlsIk` via `mj_jacSite`, phase-machine `ScriptedExpert`)
- `tasks.py` (`Task` ABC: `build_scene()`, `_sample()`, `_step()`, `env_state()`)
- `rollout.py` (`EpisodeRunner`: `SafetyGuard` + `ServoDriver` + per-camera `camera_sizes`)
- `render.py` (`FrameRenderer`, `_SceneRenderer`, headless EGL/OSMesa offscreen thread)
- `assets/robotstudio_so101/so101.xml` (already verified: top-level `<default>` has **no** unscoped `<joint damping>`, and `collision_gripper` already sets `condim="6" friction="1 5e-3 5e-4" priority="1"`!).

We **do not** build a separate simulator. We extend `so101.simulation` with a cleanly scoped deformable cloth task (`cloth_unfold`) that leaves existing rigid tasks (`reach`, `pick_lift`, `pick_place`) bit-for-bit untouched.

### 4.2 Physics & `<flexcomp>` Cloth Specification (MuJoCo 3.17)
Critical solver/integrator facts verified against MuJoCo 3.17 (`mujoco-deformables`):

1. **Scoped integrator/solver override in `world.py` (`_decorate()`):**
   - `so101.xml` defaults to `integrator="implicitfast"`, which **rejects** `<flexcomp><elasticity>`.
   - When `SceneSpec.cloth is not None`, override **only for deformable scenes**:
     - `spec.option.integrator = mujoco.mjtIntegrator.mjINT_DISCRETE`
     - `spec.option.solver = mujoco.mjtSolver.mjSOL_NEWTON` (direct sparse Cholesky; exact force convergence `gradient < 1e-6`, no CG stall on stiff jaw pinch)
     - `spec.option.timestep = 1.0 / 480.0` (`~2.083 ms`, exact **16 substeps per 30 Hz control tick**)
     - `spec.option.iterations = 200`, `spec.option.tolerance = 1e-6`
     - Keep `cone="elliptic"`, `impratio="10"`, `noslip_iterations="0"` (required by `discrete` flex).
2. **2D `<flexcomp>` Microfiber Cloth Asset (`ClothSpec`):**
   - Geometry: Rectangular yellow microfiber towel (~`24 cm × 18 cm` unfolded → ~`12 cm × 18 cm` folded in half), modeled as a `<flexcomp type="grid" dim="2" dof="full">` under a **named 0-DOF `<body name="cloth_root">`** on `<worldbody>` (no parent joints, no unscoped joint damping).
   - Resolution: `count="13 10 1"` (`130` vertices, `390` DOFs — fine enough to crease and separate a 2-layer flap cleanly while staying fast under `Newton` + `discrete`), `spacing="0.02 0.02 0.02"`, `radius="0.0018"` (strictly `spacing >= 5 * radius` to prevent fold-locking!).
   - Elasticity: `<elasticity young="5e4" poisson="0.35" thickness="1.5e-3" elastic2d="both" shear="5e3" damping="0.015"/>` (explicit `elastic2d="both"` and positive `thickness`; woven low bias shear `shear < G_iso` so cloth drapes naturally rather than like stiff cardboard).
   - Contact: `<contact selfcollide="auto" passive="false" condim="4" friction="0.9 0.005 0.0005" solref="0.004 1" solimp="0.9999 0.9999 0.001"/>`.
     - **Why `passive="false"`:** `passive="true"` uses lagged sliding friction (`1e-3 m/s` creep) and downgrades `condim=4/6`; grasping a single thin top flap requires exact elliptic Coulomb stiction (`passive="false"` + `collision_gripper` `priority="1"`).
   - **Pre-folded initialization:** Spawn vertices in an already-folded 2-layer U-shape (lower half resting at `z = 0.002 m`, gentle `6 mm` bend radius at the fold spine, upper flap resting at `z = 0.006–0.008 m` with slight realistic lip curl of `1–3 mm` at the open edge), then settle `0.25 s` before `t = 0`. Never try to fold from flat inside every reset unless caching settled states.
   - **Health invariant (unit-tested):** Assert `data.warning[mjWARN_BADQACC].number == 0`, `np.all(np.isfinite(data.flexvert_xpos))`, and zero `mjWARN_CNSTRFULL` across all seeds (raise `spec.memory = 100 * 1024**2` if needed).

### 4.3 Closing the Real-to-Sim Physical & Visual Gap (Measured on Model 02)
This is where most naive Sim2Real cloth projects fail; we already measured the exact gaps on Model 02:

| Gap Dimension | Real Model 02 Measurement | Sim Calibration & Domain Randomization |
| :--- | :--- | :--- |
| **Gravity sag / servo compliance** | `shoulder_lift` lags `-4.42°`, `elbow_flex` lags `-5.63°` when extended → **`+17.3 mm` vertical droop** (`so101.xml` default `kp=998` has ~0 mm droop!) | Calibrate nominal `sts3215` `kp` in deformable task so extended static sag matches `4–6°` (`+14–20 mm`), then randomize `kp` per episode `× [0.7, 1.4]` and joint zero-offset `±1.2°`. |
| **Slew rate & control loop** | `30 Hz`, `SafetyGuard` `60°/s` slew clamp (`2.0°/tick`), STS3215 trapezoidal profile | Already native in `EpisodeRunner` (`ServoDriver` + `SafetyGuard`)! Match `SafetyGuard` slew cap identically (`60°/s`). |
| **Camera extrinsics & framing** | `D435i` (`realsense`) cropped `0.38..1.0` → `480×436`; `D405` (`d405`) wrist-mounted `640×360` | Calibrate `front` (`realsense`) and `wrist_cam` (`d405`) poses + `fovy` from Phase B extrinsics (`T_base_d435i` + CAD wrist mount), export directly under `observation.images.realsense` (`480×436`) and `observation.images.d405` (`640×360`). Randomize extrinsics `±1.5 cm`, `±2.0°` per episode. |
| **Visual appearance & lighting** | White tabletop, yellow microfiber texture, locked `60 Hz` room lighting (`luma 100–135`), white/black SO-101 arm | Add subtle procedural microfiber cloth texture + randomized yellow HSV (`H ± 8°`, `S ± 20%`, `V ± 25%`), white-to-warm-grey table albedo, key/fill light direction & intensity jitter, and small background distractors outside the cloth zone. |
| **Cloth mechanics** | `~2 mm` top flap, variable crease tightness & table friction | Randomize cloth `XY` (`±6 cm`), `yaw` (`±30°`), fold completeness (`0.85–1.05`), `young` (`[2e4, 1e5]`), `mass` (`[0.03, 0.08] kg`), and table/cloth friction (`[0.5, 1.2]`). |

### 4.4 Scripted Top-Flap Unfold Expert (`ClothUnfoldExpert`)
Extend `src/so101/simulation/expert.py` (`DlsIk`) with a privileged-state 6-phase expert reading exact `data.flexvert_xpos` of the top-flap edge vertices (never exposed to the trained policy — policy sees ONLY `observation.state` + `realsense` + `d405`):

1. **`approach_hover`:** Move `gripperframe` `6 cm` above the open top-flap corner (`v_top_corner`), jaws open (`45`), wrist pitch matched to `v4`/`v5` ergonomics.
2. **`pre_pinch_align`:** Center fixed jaw slightly beneath/beside the top-flap lip (`z = z_top_flap - 0.002 m`, strictly `>= z_bottom_layer + 0.003 m` so it clears the lower layer and table!) with slight randomized approach angle (`±10°`) so the policy learns diverse entry vectors.
3. **`descend_and_pinch`:** Slow descent (`0.05 m/s`), close gripper smoothly to `gripper = 5–12` until contact force / vertex capture confirms top-flap grasp (if `>= 2` bottom-layer vertices move with the jaw, log as double-layer catch and either retry or filter out!).
4. **`lift_and_arc`:** Smooth parabolic unfold arc (`+9–12 cm` peak height, matching our `v5_corrective` high-clearance arc) across the fold spine to the mirrored unfolded target (`+x/+y` camera-right), using `DlsIk` with randomized mid-arc height jitter.
5. **`place_and_release`:** Lower flap gently to `z = 0.025 m`, open gripper (`45`), pause `0.15 s`.
6. **`retreat`:** Lift straight up `6 cm` clear of the cloth so the final frames cleanly show the flat unfolded yellow cloth.

- **Success predicate (strictly physics-verified):**
  - Unfolded projected convex-hull / bounding-box area `>= 1.65 ×` initial folded area, AND
  - Top-flap corner vertices displaced `>= 0.14 m` across fold axis and resting within `z <= 0.015 m` for `0.3 s` after release, AND
  - Zero `mjWARN_BADQACC`, zero table hard-penetration (`Fz < threshold`).
- **Auto-filtering:** Only episodes passing the strict physics success predicate are written to the LeRobot v3 dataset (just like `auto_review_mcap.py` for real episodes!).

### 4.5 Throughput & Compute Sizing (1,000 Episodes)
- Each episode is `~10–14 s` sim time (`300–420` control steps at `30 Hz` = `4,800–6,720` physics substeps at `480 Hz`).
- **Stage 1 (Prototype & 1,000-ep generation on Thor CPU multiprocessing):**
  - A `13 × 10` (`390`-DOF) cloth + 6-DOF arm runs ~`1–3 ms/substep` on a single CPU core (`~5–15 s` wall time per episode).
  - Across `8` parallel worker processes on Thor (using `EGL` offscreen rendering on Blackwell GPU via `FrameRenderer`), **`1,000` episodes take ~`15–35 minutes` total**!
  - **Note on `MJWarp` GPU batching:** Only needed if scaling to `10,000+` episodes or RL (`mujoco-playground-rl`); if we ever enable `MJWarp` (`nworld=64`), pass `nconmax >= 16384`, `njmax >= 16384`, `njmax_nnz >= 1048576` and note that `MJWarp` does not support `ipc` or `sleep` with `discrete`. For `1,000` scripted demos, 8-worker CPU MuJoCo + GPU EGL rendering is simpler, exact `float64`, and fast enough.

### 4.6 Sim2Real Training Recipe (Avoiding Sim Over-Dominance)
Two proven recipes to benchmark against Arm 1 (`ACT v2` real-only) on the exact same `val_v4v5` split:
1. **Recipe 3A — Pretrain → Fine-tune (default first run):**
   - Pretrain `ACT` on `1,000` sim demos (`30k` steps, `image_transforms=true`).
   - Fine-tune from that checkpoint on the `50` real `v4+v5` demos (`8k–12k` steps, lower LR `3e-5` or `5e-5`, `eval_split=0.11`, saving every `2k` steps) so the visual encoder adapts to real `D435i`/`D405` textures while retaining the 3D spatial/fold motor manifold from sim.
2. **Recipe 3B — Sim+Real Co-training (if 3A shows catastrophic forgetting):**
   - Mix `~70%` sim batches + `~30%` oversampled real `v4+v5` batches in one unified training run (using identical `realsense`/`d405` keys & unified normalization stats computed on real + sim), stopping on **real `val_v4v5` loss**.

---

## 5. Arm 4 Preview: Autonomous Self-Play & HG-DAgger (Gated on `>= 40%` Success)

Once Arm 1, Arm 2, or Arm 3 reaches **`>= 40%` unaided physical unfold success** on the 10-placement benchmark:
1. **HG-DAgger (Human-Gated Corrective Takeovers):** Run the policy autonomously; operator hits leader takeover ONLY for the ~2 s pinch moment when the policy is about to miss the top flap, then lets the policy finish. Gives ~5–10× more decision-boundary data per operator minute than full teleop.
2. **Fold ↔ Unfold Reset-Free Loop + Auto-Grader (`RA-BC`):** Pair the unfold policy with a simple fold/reset policy (only ~15–20 demos needed since folding is far easier than top-flap picking), grade every autonomous unfold automatically with our `auto_review_mcap.py` HSV/area + Phase B depth check, and feed verified autonomous successes back into weighted BC (`RA-BC`) overnight under supervision.

---

## 6. Go / No-Go Gates & Failure Safeguards

| Gate | Requirement Before Advancing |
| :--- | :--- |
| **G1 (Arm 1 `ACT v2`)** | Held-out `val_v4v5` `lift`/`elbow` MAE beats `ACT v1` (`< 10°` overall) before physical Rollout #4. |
| **G2 (Arm 2 `SmolVLA`)** | `train-gpu` still passes `torch.cuda.is_available() == True` (`torch==2.11.0+cu130`) after `lerobot[smolvla]` install; Blackwell chunk latency fits real-time budget (`< 150 ms` per multi-step chunk); held-out MAE competitive with or better than `ACT v2`. |
| **G3 (Sim Cloth Sanity)** | Standalone prototype script (`scripts/sim_cloth_prototype.py`) compiles cleanly in MuJoCo 3.17, runs `50` randomized seeds of `ClothUnfoldExpert` with **`>= 85%` strict unfold success**, **`0` `mjWARN_BADQACC`**, and rendered `realsense`/`d405` contact sheet visually approved by operator before generating `1,000` demos. |
| **G4 (Sim2Real Transfer)** | Sim-pretrained → real-fine-tuned checkpoint beats real-only `ACT v2` on **both** `val_v4v5` MAE and the `10`-placement physical grid (especially the 5 shifted/rotated placements!). |

---

## 7. Lane Ownership & Collaboration Split (Agy ↔ Lead Claude)

To keep zero file conflicts and clean builds (`build 0005+`):

| Area | Owner | Exact Scope |
| :--- | :--- | :--- |
| **Real DC, LeRobot Exports & GPU Training** | **Agy + Operator** | `unfold_yellow_cloth_v4v5` export, `ACT v2` training, `SmolVLA` training in `train-gpu`, offline checkpoint/val audits, supervised live rollouts via `gpu_rollout_client.py`. |
| **Sim Cloth Research Prototype & Sim2Real Experiments** | **Agy** | Standalone prototype & benchmark scripts in `scripts/` (never touching `src/`), `docs/plans/`, `1,000`-demo synthetic dataset generation on Thor, Sim→Real pretrain/fine-tune runs, head-to-head eval reports. |
| **Production `src/`, `frontend/` & Thor Releases** | **Lead Claude** | P0 Collapse timeout fix, `build 0005` (`artifact_manifest.py` in `g15-runtime`, `D435i` default twin view, dual review labels), Phase B (`D405` aligned depth + `z_table` + `T_base_d435i` extrinsics — directly feeds Arm 3 camera alignment!), Phase C (native UI GPU eval runner supporting `ACT` & `SmolVLA` + promoting proven `cloth_unfold` into `src/so101/simulation/` once Gate G3 passes). |

---

## 8. Immediate Execution Sequence

1. **Now:** Finish `unfold_yellow_cloth_v4v5` export (`56` clean episodes) → launch **Arm 1 (`ACT v2`)** on Thor Blackwell GPU (`~1.5–2h`).
2. **While `ACT v2` trains:** Prototype **Gate G3** (`scripts/sim_cloth_prototype.py` — MuJoCo 3.17 `<flexcomp>` folded yellow cloth + `DlsIk` top-flap unfold expert + `realsense`/`d405` camera render sheet) and share contact sheet for operator visual sign-off.
3. **Immediately after `ACT v2` finishes:** Evaluate `ACT v2` checkpoints (`003000`–`015000`) on `val_v4v5`, run supervised Rollout #4 on best checkpoint, and launch **Arm 2 (`SmolVLA`)** on the exact same `50/6` `v4v5` dataset (installing `lerobot[smolvla]==0.6.1` with torch CUDA constraints).
4. **Once Gate G3 is approved + Phase B camera extrinsics land:** Generate `1,000` domain-randomized MuJoCo cloth episodes on Thor → run **Arm 3 (Sim→Real)** → compare **Arm 1 vs. Arm 2 vs. Arm 3** on the 10-placement physical benchmark!
