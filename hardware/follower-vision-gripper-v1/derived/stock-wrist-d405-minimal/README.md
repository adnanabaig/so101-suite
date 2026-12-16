# D405 minimal stock-wrist bracket (WO-015): sliced, pending independent review, not dispatched

This is a one-piece stepped strip modelled on the original white camera mount (operator photos `IMG_7841`–`IMG_7844`, `.artifacts/pov-photo-review/stock-mount-20261209/`). It has a flat two-hole wrist tab, a short riser, a camera plate, and a small ledge under the D405. The whole part is **one YZ profile extruded along X**, and it prints on its side with no supports. It is a parallel option to Norma R1b. Nothing here touches R1b or the earlier stock-wrist folders. Sliced on the lead's decision (msg_17f6502922ed); nothing has been dispatched. The operator alone dispatches.

## Files
- `build_minimal.py`: parametric build123d source with a single PARAMS block. Operator values are marked [M#]. Each export must pass three gates: one valid solid, a STEP re-import with equal volume, and a closed STL.
- `verify_minimal.py` writes `verify.txt`: **43 PASS / 0 FAIL**. Exit 1 on any FAIL.
- `render_views.py` writes `views/`:
  - assembled views, jaw closed and +40°;
  - driver access and cable exit;
  - the predicted D405 view, closed and +40°;
  - the profile with the install order;
  - the print orientation.
- `cad/D405_StockWrist_Minimal.step|.stl` is the bracket. `cad/D405_body_envelope.stl` is the camera, for checks only.
- `REVIEW.md`: fit and print review and the fastener BOM. `SHA256SUMS` pins the files.
- `slice_minimal.py` writes `slice_minimal.txt` and `print/D405_StockWrist_Minimal_X2D_PETG.gcode.3mf` (read-only, pinned). It refuses to overwrite the archive and releases it only when every G-code check passes.

Run with the CAD venv: `/home/adnan/Documents/3d-prints/.venv/bin/python build_minimal.py && …/python verify_minimal.py && …/python render_views.py`; then `…/python slice_minimal.py` (Bambu Studio flatpak).

## Frame and sources
- **R3 frame** from `../stock-wrist-d405-r3-two-part/scene_frame.py`, on the native TheRobotStudio wrist (`Wrist_Roll_Follower_SO101.stl`, sha256 `3f47a4b8…a302`):
  - the origin is the midpoint of the two wrist holes on the mounting face;
  - X runs across the holes, Y toward the fingertips, Z out of the face.
- **Wrist interface (native CAD, report 014):**
  - Ø3.2 holes at 8.12 mm pitch;
  - M3 screws from above into captive hex nuts;
  - wrist web 3.48 mm, nut pocket 3.48–6.78 mm deep;
  - face patch 436 mm².
- **The jaw sweep (-10…100°) and arm sweep (flex ±95° × roll ±150°, 420 poses) are the WO-012 exports,** reused unchanged.
- **D405:**
  - Size and mass from RealSense datasheet 337029-017, table 3-54: 42 × 42 × 23 mm, 58 g ±10 %.
  - Rear drawing (`.artifacts/cad-reference/d405/d405-rear-mount-detail.png`): **2× M3×0.5 on 20.00 mm centres, maximum insert 4 mm**.
  - Torque note: 0.4 N·m.
  - The thread-row height is **not dimensioned**. 21 mm is read from the drawing [M5].
  - `D405_Solid.SLDPRT` is a binary SolidWorks part and could not be read here. The `official-d400-cad-download/` folder is empty.

## Photos vs CAD
The photos show the shape only. No dimension was scaled from them.

The scene mesh `stock_cam_mount.stl` is the sim-model camera mount. It has a tab, a vertical riser, side arms and a separate angled cradle at Z 45–56. It does **not** match the photographed strip, which goes tab → rise → long diagonal → camera face.

So the wrist tab here follows the native wrist CAD, not either mount. Before fit is claimed, the operator must measure:
- **M1**, the wrist screw centre distance on the reinstalled gripper (CAD 8.12; the sim mesh reads 8.3);
- **M2**, the length and head of the screws that held the white mount.

## Pose (pose search, yaw 0)
- **Lens front-face centre:** (6, 4, 28). The 6 mm X offset is toward the jaw-opening side.
- **Optical axis:** tilted 26° below the wrist face, toward the tips.
- **Camera position:** the camera sits rearward, over the wrist face, above the wrist screws and clear of the jaws (jaws are at Z ≤ 0).
- **Closed tips:** 0.63 down the image, at 92 mm range.
- **Opening:** +40° stays in frame on both imagers with margin 0.13. +60° leaves the frame.
- **Yaw 10°** would give margin about 0.3, but it breaks the single-extrusion, support-free side print. It was not taken.
