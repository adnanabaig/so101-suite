# D405 S1 snap cradle

The front cradle attaches to the stock SO-101 follower wrist. The D405 drops
into it with the lenses pointing toward the jaws. A separate cap wraps over
the top rear edge and snaps onto the cradle. Both halves print in PETG.
The only fasteners are the two original arm screws.

## Assembly

1. With the camera disconnected, check that it drops into the cradle and
   seats without force. Press the cap down until both tabs catch. Support
   the camera and gently pull on it to verify retention. Pull the tabs
   outward to release the cap.
2. Check that the two locating pins enter freely and the wrist plate sits
   flush. Install the cradle with the original screws, then install the camera
   and cap.
3. With the arm supported and torque off, check the wrist, jaw, and object
   clearance with the USB cable installed. At pickup height, verify that both
   jaw tips and a representative object stay in view during opening and
   closing.

## Design and files

- `D405_S1_X2D_PETG.3mf` holds both parts on one X2D Textured PEI plate.
  The verified slice uses a 0.4 mm nozzle, 0.16 mm layers, and tree supports.
- `D405_S1_Assembly.FCStd` shows the assembled and exploded parts in FreeCAD.
  The camera and lens models are references only.
- `build_mount.py` generates the solids using Manifold3D and exports the
  two printable meshes. The source envelope is the RealSense mechanical
  drawing, 42 × 42 × 23 mm nominal. The cradle uses 0.64 mm total width
  clearance at the tightest guides and 0.9 mm total front-to-back clearance.
- The tripod datum retains I2's 8.2 mm setback relative to I1. The fixed
  aim is 41° down and 20° toward the opening jaw, the candidate estimated
  from the pilot MCAP. Physical fit, cable clearance, and framing remain
  to be verified at the pickup pose.

CAD checks cover the nominal insertion path, seating area, rear cap latch
engagement, optics and USB keepouts, wrist screw axes, driver access, and
the locating face. They do not measure production tolerances or latch life.

[RealSense D405 mechanical drawing](https://realsenseai.com/wp-content/uploads/2025/09/Intel-RealSense-D400-Series-Datasheet-October-2025.pdf#page=93)
