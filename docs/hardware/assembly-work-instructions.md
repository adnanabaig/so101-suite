# SO-101 follower · Norma gripper bench instructions

[Strip-down demo · 18 sec](assembly-media/norma-strip-down.webm) · [Assembly demo · 42 sec](assembly-media/norma-assembly.webm) · [Interactive Hardware 3D](http://127.0.0.1:8797/hardware)

In **Hardware 3D**, select **Start walkthrough** under **Norma assembly walkthrough**. The videos use the rig’s CAD views and the Norma assembly drawings. Use the checks below to verify fit on your printed parts and hardware.

**Motor 5** stays on the arm and carries the wrist horn. **Motor 6** comes out of the stock gripper and drives the Norma gear. The drive horn is the round output plate on motor 6.

## 1. Set up the bench

- [ ] Finish any episode and confirm the follower is torque off. Stop the Suite, support the arm over its padded catch, and switch off or unplug follower motor power before touching screws or plugs.
- [ ] Set out the Norma base, gear, two jaws, two rack shields, and wiring bracket. Remove any print supports. Dry-slide each jaw through the loose base with the gear out. Each rack should move freely.
- [ ] Read the label on motor 6. Norma specifies the ST3215, and the photographed follower has a Hiwonder HX-30HM. The two datasheets give the same overall envelope. Check the actual servo body, horn, and screw alignment before proceeding.
- [ ] Set out a separate idler horn and the motor 6 drive horn with its center screw. Stage four measured M3 wrist screws, four M3 × 8 gear screws checked against the drive horn, and six M2 × 6 self-tapping screws. Use the bit that fits each screw head without play.

## 2. Remove the stock gripper

![Stock gripper CAD with the moving jaw, fixed jaw housing, and motor 6 highlighted](assembly-media/norma-stock-tool.png)

1. Photograph the stock jaw plane, wrist horn orientation, and motor 6 cable routing. If a camera is attached to the stock tool, disconnect its USB and remove or support it before lifting off the tool.
2. Hold the gripper so its weight stays off the wrist fasteners. Unplug the motor 6 lead by the connector housing, then remove the screws joining the stock tool to the motor 5 horn. **Leave the motor 5 horn and its center screw on the wrist.**
3. Set the tool on the bench and weigh it with motor 6 still installed. Remove the stock jaw drive fastener and servo retaining screws as needed to free motor 6. Keep the stock tool, hardware, and reusable center screw together. Avoid levering against the servo spline or pulling on the lead.

**Check** Motor 6 and its connector are intact, and the motor 5 horn still matches the reference photo.

### Reinstall the stock gripper

1. Confirm **Torque off** in SoTeleop. On Thor, run `systemctl --user stop so101-thor.service`. Support the follower on its padded catch and switch off or unplug its motor supply before touching the screws or motor lead.
2. If motor 6 is already in the old gripper, bring the complete assembly to the wrist. If you removed it, seat the original motor 6 in the stock housing on the bench. Match the original cable direction and moving jaw orientation using your strip-down photos and the CAD view above. Use the stock motor and jaw screws. If the front horn is still attached and aligned, leave it seated.
3. Hold the housing flush against the motor 5 wrist horn in the original jaw plane. Start the original wrist screws by hand and snug them evenly. Leave the wrist horn's center screw in place. Plug in the motor 6 lead and leave enough slack through wrist travel to keep the cable away from the jaw.
4. Gently check jaw clearance with power off. If the jaw or horn went back on at a different spline position, or you cannot confirm its original position, verify motor 6's physical endpoints against the saved calibration before arming. Apply the same check to motor 5 if its horn shifted.
5. Reconnect motor power. On Thor, run `systemctl --user start so101-thor.service so101-thor-recording.service`. Rerun preflight from SoTeleop and check one small, unloaded open and close movement under supervision before starting an episode.

[Motor 6 and moving jaw in the interactive stock gripper guide](https://www.twinworks.com/community/so-101.html)

## 3. Install the Norma base and idler

| Wrist screw fit | Base and idler orientation |
| --- | --- |
| ![Cutaway showing usable thread depth in the wrist horn and screw protrusion through the base](../../frontend/public/assets/hardware-library/guides/screw-fit.png) | ![Norma drawing showing the four wrist screws and the separate idler horn seated in the base](../../frontend/public/assets/hardware-library/guides/base-idler.png) |

1. Measure the usable thread depth in the motor 5 horn. Measure how far each M3 screw protrudes through the printed base when its head is seated. Norma’s drawing specifies M3 × 8 and the staged CAD uses M3 × 6. Use a length that gives secure engagement and lets the base fully seat before the screw bottoms out.
2. Hold the base against the motor 5 horn in the recorded jaw plane. Start all four wrist screws by hand, then tighten them evenly. Seat the separate idler horn in the pocket shown above.

**Check** The base sits flush without rocking and the idler sits fully in its pocket. If either fit is uncertain, stop and fix it at the bench.

## 4. Install motor 6 and secure its lead

| Seat the servo | Secure the lead |
| --- | --- |
| ![Norma drawing showing motor 6 entering the base pocket](../../frontend/public/assets/hardware-library/guides/motor-seat.png) | ![Norma drawing showing the motor lead and the two wiring-bracket screws](../../frontend/public/assets/hardware-library/guides/wire-bracket.png) |

1. With motor power disconnected, take the center screw out of the motor 6 drive horn on the front face that points toward the Norma gear. The cable side faces back toward the arm. Lift the front plate straight off the spline and keep it with its screw for step 5. If it stays stuck, stop before prying against the case. Reconnect the lead and guide the bare servo straight into its pocket. It should fully seat with gentle hand pressure. If the case binds, stop and check for leftover support or contact at the pocket walls.
2. Fit two M2 × 6 self-tappers in the servo mounting points. Route the lead and fit the wiring bracket with two more M2 × 6 self-tappers. Leave enough slack for verified wrist-roll travel.

**Check** The servo sits squarely, and the bracket holds the lead without crushing it or letting it touch the racks.

## 5. Install the drive horn, gear, jaws, and shields

| Motor 6 drive horn | Gear and opposed racks | Rack shields |
| --- | --- | --- |
| ![Norma drawing showing the drive horn and center screw on motor 6](../../frontend/public/assets/hardware-library/guides/drive-horn.png) | ![Norma drawing showing both jaw racks meshing with the gear from opposite sides](../../frontend/public/assets/hardware-library/guides/mesh.png) | ![Norma drawing showing the two shields and their fasteners below the optional camera bracket](../../frontend/public/assets/hardware-library/guides/shields.png) |

1. Seat the drive horn on the motor 6 spline and install its center screw. Insert both jaws from opposite sides and engage both racks against the gear at equal insertion.
2. Check that the jaw tips approach the middle together. If one side leads, disengage the gear and re-index the racks. Keep fingers clear of the closing path and avoid forcing the servo gearbox. Fit the four checked M3 × 8 screws through the gear into the drive horn once the mesh is centered.
3. Fit the two rack shields with the final two M2 × 6 self-tappers. Follow the lower details in the right-hand drawing. This build uses the gripper by itself, so leave the optional camera bracket off.

**Check** Both jaws travel freely in the bench check, meet centrally, and clear the shields and lead.

## 6. Check travel and record the new reference

| Check before power | Record |
| --- | --- |
| Wrist and servo interfaces | Screw length and engagement, flush base, horn index, fully seated servo and idler |
| Jaw action | Symmetric travel without binding, and the measured minimum and maximum opening between the inside jaw faces |
| Clearance | With the arm supported and unpowered, check verified wrist travel, cable slack, and the folded rest path. Stop at first contact. |
| Evidence | Open, closed, and folded photos, plus stock and Norma assembly masses with motor 6 included |

After those checks pass, follow the [motor 6 calibration worksheet](norma-gripper-install.md#5-calibrate-before-powered-commissioning). Capture and review the new gripper reference, have the updated calibration installed and verified, and recheck the rest path before powered use. If motor 5 indexing moved, verify its physical zero too. Start commissioning with small supervised jaw movements before attempting a grasp.

## Service strip-down after installation

With the follower supported, torque confirmed off, and motor power disconnected, photograph the existing mesh and cable route. Remove the shields, then the gear screws, gear, and jaws. Remove the drive horn and its center screw before withdrawing motor 6. Free the wiring bracket and servo retaining screws, support the servo while sliding it out, and unplug the lead by its housing. If removing the whole base, support it while removing the four wrist screws and keep the separate idler horn with the Norma kit.

On reassembly, repeat the fit checks. Verify the gripper reference again whenever horn indexing or rack engagement changes.

The [pinned Norma manual](https://github.com/norma-core/norma-core/blob/6b494f77fac366a878ae71222458b196f8400dee/hardware/pgripper/Gripper_ElRobot.pdf) shows the gripper-only assembly in steps 1–9 and 12. The illustrated details are from that [Apache-2.0 source](../../hardware/follower-vision-gripper-v1/derived/norma-d405/upstream-norma/LICENSE) and the Suite’s hardware viewer.
