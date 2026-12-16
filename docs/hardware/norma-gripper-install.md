# Install the Norma gripper on the SO-101 follower

[Hardware guide](README.md) · [Norma assembly drawings, pinned revision](https://github.com/norma-core/norma-core/blob/6b494f77fac366a878ae71222458b196f8400dee/hardware/pgripper/Gripper_ElRobot.pdf)

## R1b prototype for the HX-30HM and D405

The R1b carrier goes around the existing motor 6 with both horns attached.
The [combined prototype plate](../../hardware/follower-vision-gripper-v1/derived/norma-base-r1b-d405/print-combined/R1b_ABC_combined.gcode.3mf)
contains the carrier, removable face, and D405 bracket in one 3 h 54 min job
using about 90 g of PETG. It is already sliced for the X2D with a 0.4 mm
nozzle and textured PEI. Check the printer, plate, and filament in Bambu Studio.

For individual jobs, use the [carrier](../../hardware/follower-vision-gripper-v1/derived/norma-base-r1b-d405/print/R1b_A_carrier.gcode.3mf),
[removable face](../../hardware/follower-vision-gripper-v1/derived/norma-base-r1b-d405/print/R1b_B_face.gcode.3mf),
and [D405 bracket](../../hardware/follower-vision-gripper-v1/derived/norma-base-r1b-d405/print/R1b_C_bracket.gcode.3mf).
Reuse the Norma gear, racks and jaws if their teeth, sliding surfaces and
mounts are intact. The individual plates use about 92 g of PETG over
5 h 6 min. See the
[assembly views](../../hardware/follower-vision-gripper-v1/derived/norma-base-r1b-d405/renders/r1b_assembly.png).

| R1b hardware | Quantity and use |
| --- | --- |
| M2 × 5 pan-head self-tappers, Ø4 mm head | Four for the motor housing. The heads sit directly on the carrier pads. |
| M2 × 10 self-tappers | Four to attach the removable face. |
| Ø2 × 8 mm steel dowels | Two. Press 5 mm into the carrier and leave 3 mm for the face. |
| M3 × 10 screws | Two for the bracket flange to the pad. |
| M3 × 8 screws | Two for the camera into the rear threads. The 5 mm plate leaves 3 mm of engagement. |
| Wrist horn screws | Four M3 screws. Measure engagement and check that their heads extend at most 3 mm below the recess seats. |

1. Power down the arm and support it as described below. Clean and dry-fit the
   split faces, pins, and camera key. Remove support residue from the face's
   motor clearance wall before the motor fit check.
2. Keep the removable face, gear, racks and jaws off. Fit the four wrist horn
   screws first, while their heads are accessible.
3. Slide motor 6 straight up into the carrier from below, with its connectors
   unplugged and facing the deck opening. Seat the lips on the pads, tighten
   the four M2 × 5 screws by hand, then route and connect the motor cable.
4. Fit the face on the dowels and install the four M2 × 10 screws. Reinstall
   the gear, racks and jaws. Check full jaw travel by hand with power off.
5. Attach the D405 to its bracket, slide the bracket over the carrier key, and
   secure the flange. Check that the cable clears the wrist and jaws before
   recalibrating motor 6.

## Upstream Norma worksheet

Use this worksheet for the gripper-only prototype. **Motor 5** rolls the wrist
and carries the gripper base. **Motor 6** drives the jaws and can be reused
from the stock follower gripper. The D405 mount is a later fit check.

For the revised base that fits over the attached motor 6 drive horn, use the
[fit measurement diagram](assembly-media/norma-fit-measurements.png). Record
the horn diameter, disk and screw projections from the same flat servo face,
and the narrowest inside opening of the printed base.

## 1. Lay out parts and measure the wrist screws

| Parts | Quantity and use |
| --- | --- |
| Printed parts | One base, one gear, two matching jaws, two shields, one wiring bracket |
| Drive hardware | Motor 6 and its cable, one drive horn, its center screw, and one idler horn |
| Wrist hardware | Existing motor 5 wrist horn and four M3 screws sized for the measured stack |
| Gear screws | Four M3 × 8 per the Norma manual, checked against the drive horn |
| Screws into printed plastic | Six M2 × 6 self-tappers, two each for the servo, wiring bracket, and shields |
| Tools | PH1/PH2 screwdrivers, the correct driver for your installed hardware, calipers or a depth gauge, and a scale |

- [ ] Remove print supports and inspect the jaw racks, gear teeth, mounting
  holes, and layer bonds. Dry-slide both jaws in the base by hand. Replace a
  part that binds, cracks, or has a damaged tooth.
- [ ] Confirm you have **both** the motor 6 drive horn and the separate idler
  horn. The existing motor 5 horn stays on the wrist.
- [ ] Measure the printed base thickness under each screw head and the usable
  thread depth in the wrist horn. Compare screw protrusion through the base
  against that depth and verify usable engagement. The Norma drawing calls
  for M3 × 8 at the wrist, while the staged STEP uses M3 × 6. Choose the
  length from the measured fit. Stop if a screw bottoms before the base
  seats or if engagement is uncertain.

See the [local parts and interface notes](../../hardware/follower-vision-gripper-v1/derived/norma-d405/README.md) for the screw-stack discrepancy and CAD assumptions.

## 2. Remove the stock gripper

1. If the Suite is running, finish the episode, confirm torque off, and stop
   the Suite. Clamp the base, support the follower over its padded catch,
   and switch off or unplug the follower motor supply before handling screws
   or connectors.
2. Photograph the stock gripper's plane, motor 5 horn orientation, screw
   locations, and motor 6 cable routing. Label which cable goes to motor 6.
3. Support the stock assembly, disconnect motor 6's lead, and remove the
   assembly from the wrist horn. Keep the stock parts and screws together.
   Weigh the stock assembly before transferring motor 6. Leave the motor 5
   horn secured on its shaft.

## 3. Assemble the Norma gripper

Use the illustrations in the Norma manual for the horn, wiring, and jaw
orientations. It shows the mounting and idler on page 5, servo seating and
cable retention on page 6, and the gear and jaw mesh on page 7.

1. **Base and idler, Norma steps 1–2.** Fit the base to the wrist horn with
   the measured screws. Use the stock jaw plane as the starting orientation
   for the fit check. The flange should sit flat with no rocking. Seat the
   idler horn as shown in the drawing.
2. **Motor 6 and wiring, steps 3–6.** Route the cable as shown, seat the
   servo squarely by hand, and use two self-tappers to retain the servo and
   two for the wiring bracket. Check that the bracket retains the lead
   without crushing it. Stop if the servo pocket needs force or starts to crack.
3. **Drive horn, gear, and jaws, steps 7–9.** Fit the drive horn with its
   center screw. Use the drawing to mesh both jaw racks with the gear at
   equal insertion. Check that the jaws travel together and meet centrally,
   then secure the gear to the horn with its four screws. If the servo
   resists turning, check the rack mesh with the gear disengaged and stop
   before forcing the gearbox. Record the assembled orientation for calibration.
4. **Shields, step 12.** Fit both shields with the final two self-tappers.
   Confirm the racks and the cable still clear. Steps 10–11 are for Norma's
   camera installation and are outside this gripper-only build.

## 4. Record the unpowered fit

Complete these checks before applying power. Keep hands out of the jaw path.

| Check | Record |
| --- | --- |
| C1 · Servo and idler | Fully seated, with no cracked plastic or looseness |
| C2 · Wrist mount | Screw length, measured engagement, horn orientation, and flush base seating |
| C3 · Jaw travel | Smooth, symmetric travel and measured minimum and maximum opening in mm. The design has up to 54 mm total stroke |
| C4 · Wrist and cable | Manual wrist-roll clearance within the accepted travel, including cable slack and the base edge |
| C5 · Folded rest | Supported manual check of the approach and folded pose. Stop at first contact. Photograph open, closed, and rest |
| C6 · Tool mass | Stock and Norma assembled masses, with motor 6 included in both |

## 5. Calibrate before powered commissioning

If the fit checks pass, review the photos and measurements and preserve the
installed calibration and register readbacks. With the Suite stopped and the
arm supported, the repo can collect a fresh **motor 6** manual recipe:

```bash
./calibrate-arm-manual --arm follower --joint gripper
```

This uses the actuator bus with the motors torque off. Follow the script's
setup prompts and sweep only through the verified safe jaw travel. It
temporarily tests an offset, restores the original registers, and saves
validation evidence. **A passing recipe is not installed calibration.**
The current installer accepts a complete six-joint bundle. Preserve the
other joints' accepted references and review the installation method before
any powered commands with the new gripper.

After verified installation, compare the measured jaw opening against its
encoder reading. If motor 5 indexing changed, recheck its physical zero.
Review the new tool against the rest path before using Collapse. During the
first powered check, start with small jaw movements and verify direction,
opening, and clear travel before a light-object grasp and release.
