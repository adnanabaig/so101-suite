# D405 swappable wrist wedge prototype W1

W1 has a separate flat wrist base and removable 35° camera wedge. Both parts
stay in the same positions when assembled as drawn by `build_mount.py`.

## Fit the wrist first

Print the pin fit gauge. Its two wrist screw bores keep the original 8.1 mm
pitch. Both pin centers shift 5 mm toward the fixed jaw compared with R4.
This is an estimate from photos IMG_7740 and IMG_7743. Hold the gauge with
the pins facing into the powered-off wrist, line up the two screw bores,
and check that the gauge seats flat without forcing or rocking.

## Assemble the mount

1. After the gauge fits, install the thicker base with the two original
   wrist screws. The base gives access to both screws before the wedge goes on.
2. Seat two standard M3 hex nuts in the wedge's inside side pockets.
3. Use the existing short D405 thumb screw from underneath the wedge while
   the wedge is off the base. Its nominal projection through the 4 mm
   slanted pad is about 4.1 mm. The screw passes through the pad and threads
   into the camera.
4. Seat the wedge between the rails and secure it with two M3×8 screws from
   the sides. Hold the captive nuts in their pockets until the screws start.
5. Check camera cable and jaw clearance and preview the feed across the full
   open/close range. Use that view to decide whether to make another angle.

The meshes passed watertight STL readback. CAD checks cover the two wrist
screw axes, the base-to-wedge fit and the existing printed tripod screw
envelope. On the X2D PLA 0.16 mm profile, the gauge sliced to about 7 minutes
and 2.6 g. The base and wedge sliced together to 56 minutes and 15.0 g, with
no plate warnings. Physical fit, fastener access and camera framing are
pending the operator's checks.
