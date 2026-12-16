# D405 stock-wrist mount R3 (WO-012) — PAUSED, frozen reference

**Status: paused on 2026-12-09 by the co-lead (msg_9e2fb6c28d8f).** The operator removed the stock gripper, so the two stock wrist holes are no longer the mounting interface. Use this folder as a reference only: do not run DFM or slicing on it, and do not develop the base further. The parts that carry over are the D405 camera plate on the rear M3 threads (profile, rails, ribs, teardropped slots, upright print), the tilt/setback/yaw framing method, and the verification harness. They resume once the lead confirms the replacement interface from the real hardware.

## What is here
- **`scene_frame.py`** defines the R3 frame on the native TheRobotStudio wrist (`Wrist_Roll_Follower_SO101.stl`, sha256 `3f47a4b8…a302`, operator vendor copy in `~/Documents/3d-prints/so101_tilt_cam_mount/vendor/`).
  - The origin is the midpoint of the two holes on the mounting face.
  - X runs across the holes, Y toward the fingertips, Z out of the face.
  - The sim meshes are registered to the native CAD by ICP (mean residual 0.009 mm).
- **`export_scene.py` / `export_arm_sweep.py`** export the jaws (-10…100°), the servo, the stock camera mount and the wrist-flex/lower-arm sweep: flex ±95° × roll ±150°, 420 poses. They use the suite venv (mujoco).
- **`build_r3.py`** builds parametric candidates A (base + camera plate) and B (monolith) with build123d. Each export must pass three gates: one valid solid, a STEP re-import with equal volume, and a closed STL.
- **`verify_r3.py`** checks:
  - interference;
  - the sweep, compared against the stock camera mount;
  - USB plug envelopes on both sides;
  - seat contact;
  - driver rays for all three screw sets;
  - screw stacks;
  - joint engagement;
  - overhangs in print orientation;
  - framing gates (both ±9 mm imagers, a 12 mm grasp block, range).

  Results are in `verify_A.txt` and `verify_B.txt`.
- **`cad/`** holds the frozen exports (sha256 in `.artifacts/agent-comms/claude-to-lead-014.md`).

## Measured stock interface (native CAD)
- **Holes:** Ø3.2 at native x = -5.00 / 3.12, z = 24.33, so the pitch is **8.12 mm**. This matches r4 `WRIST_SCREW_MIDPOINT`. The sim mesh reads 8.3 because it is decimated.
- **Screw direction:** from above, into captive M3 hex nuts.
- **Wrist web:** 3.48 mm.
- **Nut pocket:** 3.48–6.78 mm below the face, 5.6 mm across flats.
- **Stock camera mount:** 2.8 mm under the head.
- **Motor-6 screw counterbores:** Ø4.0 at R3 (-8.06, ±10.23).
- **Flat face contact patch:** 436 mm².
- **Moving-jaw hub:** reaches Z=0 at X ≥ 10.
- **Wrist-flex link:** sits behind Y = -18.6.

## Candidate A (verify: 39 PASS, 0 FAIL)
- **Pose:** tilt 34°, yaw 20° toward the opening side, plate origin (-2.0, -6.26). The lens front-face centre is at (8.5, 22.7, 28.8).
- **Framing:** closed tips sit 0.65–0.71 down the frame, closed-tip range 70 mm, and the minimum margin through +40° opening on both imagers is 0.19. The +60° opening leaves the frame.
- **Base:** 4.3 cm³. Both wrist-screw heads share one open-top well with 3.0 mm floor under the heads, so there is no ligament. Driver access is straight down.
- **Camera plate:** 16.8 cm³, printed upright with the foot on the bed. It has no sloped overhangs; only 43 mm² of horizontal bridging, at the counterbore rings and slot peaks.
- **Joint:** two Ø6 bosses on the base enter counterbores in the plate flange. M3x8 self-tapping screws engage 5.5 mm.
- **Screws:**
  - Camera: M3x8 into the D405 rear threads, 3.0 mm insertion.
  - Wrist: M3x10 recommended for full nut engagement; M3x8 gives 1.5 mm, the same as stock.

## Candidate B (verify FAILS; not recommended)
- To keep both wrist-screw columns open to the sky, the camera must sit forward of the screws, with the lens at Y 49.
- **Framing fails:** closed tips at 0.93–1.04, range 50 mm.
- **Bridging fails:** 106 mm² of horizontal bridging under the jaw-hub chamfer region.
