# Follower D405 and gripper upgrade: engineering work plan

Revision 0.1, 2026-11-25. Status: design candidate selected; source CAD staged;
physical interfaces, loads, printer and first-task requirements remain open.
This is a prototype development plan, not an installation or motion release.

Update: the operator has requested a coordinated full-rig rework and supplied
Norma pgripper and Grip4SO101 alternatives. The existing Claude printing agent
also has ggao50 prototype work. The [consolidated rig plan](2026-11-25-rig-rework.md)
now owns the selection: Norma pgripper is the prototype design candidate
following Claude comparison 002 and the lead's delegated choice. The Robonine
material below is the initial candidate study, not a manufacturing decision.

## Intended result

Use the D435i as the main ego/workspace camera on a rigid external support and
one D405 on the follower looking toward the grasp. OBSBOT is an operator and
debugging camera, outside the training input contract. A second D405 is an
optional later experiment only if the first view has measured occlusions.

Upgrade the follower to a serviceable parallel-jaw tool with replaceable
high-friction contact pads and a camera mount attached to its rigid structure.
Start with the source finger length. Evaluate longer fingers as a separate
variant after measuring the baseline's force, deflection and arm loading.

The selected CAD candidate is Robonine's SO-ARM100/101 parallel gripper with
its D405-specific holder. This selection is an engineering judgment for this
requested upgrade, not evidence that it is universally best or that its
published performance is achievable on this rig. If the combined mass or
envelope fails qualification, retain the stock mechanism with compliant
contact surfaces rather than increasing motor limits to make the upgrade fit.

```mermaid
flowchart LR
    D435[D435i: fixed main ego / workspace view] --> Capture[Timestamped training observations]
    D405[D405: follower grasp view] --> Capture
    Motors[Leader targets + accepted commands + follower encoders] --> Capture
    Capture --> MCAP[Episode MCAP on SigmaDrive]
    MCAP --> Review[Timing / image / tracking / outcome review]
    Review --> Export[Explicit training-stream selection]
    OBS[OBSBOT: operator observation] --> Debug[Monitoring and debugging only]
```

## Evidence and source control

The [local design package](../../hardware/follower-vision-gripper-v1/README.md)
contains original STEP/STL sources, licences, a source manifest with pinned
commits and per-file hashes, a repeatable mesh checker, and a review image.
No downloaded geometry has been repaired, scaled or combined silently.

| Item | Verified now | Remaining qualification |
| --- | --- | --- |
| D405, SDK serial 419122270120 | USB 3.2; requested color+depth 640x480 at 30 fps; 300 framesets over about 10 s; 28.84 delivered framesets/s; 300 distinct color frame numbers, 298 distinct depth frame numbers; largest host arrival gap 68.13 ms | Long-duration concurrent capture, hardware timestamps, mount and task-region visibility |
| D405 depth | Metric scale read from device: approximately 0.0001 m/unit | Only about 2% nonzero depth in the obstructed trial; no grasp-depth quality claim |
| D435i, SDK serial 347622075852 | USB 3.2 and prior color capture | Simultaneous metric-depth capture and recording, fixed extrinsics |
| Source geometry | All 17 binary STL files have finite vertices and no degenerate triangles in the implemented check | Full CAD import, interference, self-intersection, tolerances, slicer and physical checks |
| Mesh issues | Camera spacer RB9.01.060.090 has 192 edges with incidence other than two; nail RB9.01.062.100 has 12 | Reconcile required parts and source revisions; the newer nail cannot be assumed present in the older STEP; document any repair or redraw and recheck |
| Current follower | Existing calibration and recorded teleoperation available | Resolve gripper status warnings and shoulder tracking/load concerns before qualifying added load |

The mesh edge test uses exact shared coordinates and is deliberately limited:
an incidence failure needs investigation; a pass does not prove a valid solid,
strength or printability. Host arrivals are not exposure synchronization.

Source references:

- [Robonine source at pinned commit](https://github.com/roboninecom/SO-ARM100-101-Parallel-Gripper/tree/42b4e72ffc3777820dc9d307787ade6a4e7b5bab).
- [TheRobotStudio D405 stock-wrist alternative](https://github.com/TheRobotStudio/SO-ARM100/tree/141aea7bcac2744d92998e30268c413202a56f96/Optional/Wrist_Cam_Mount_RealSense_D405).
- [RealSense March 2026 D400 datasheet](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf), Figure 10-14, printed/PDF page 144, drawing MD0603901 revision 02.
- [D405 product specifications](https://www.realsenseai.com/products/stereo-depth-camera-d405/).
- [XLeRobot compliant-finger alternative](https://github.com/Vector-Wangel/XLeRobot/tree/main/hardware).

Revision reconciliation finding: the staged STEP uses legacy clamp .062.020
and rack .062.030 labels, while the newer assembly instructions require
.062.021/.062.031 and locking nail .062.100. The STEP does not establish a
complete newer assembly or contain the needed nail/D405 holder as identified
parts. Do not assume it can regenerate the new nail. The nail is required by
the newer guide; the flagged .060.090 spacer is for the UVC camera attachment
and may be omitted only after the D405 assembly review. Reconcile source BOM,
CAD revisions and required components before any print release.

Vendor values are reference claims, not our measured acceptance results. The
pinned parallel-gripper documentation lists 170 g assembled mass, 84 mm stroke
and 120 N maximum force. Mass inclusion details and measurement conditions are
not sufficiently specified to infer net added arm mass, continuous gripping
force or allowable SO-101 payload. We will measure the actual build.

## Design decisions and alternatives

| Approach | Benefit | Cost / reason for decision |
| --- | --- | --- |
| Stock gripper with high-friction pads | Lowest disruption; retains original mechanism | Useful baseline and fallback, but does not provide parallel jaw motion |
| Rigid base with compliant TPU fingers | Conforms to irregular shapes; replaceable fingers | Good alternative for delicate objects; compliance changes contact pose and stiffness; D405 mount integration still needs checking |
| Parallel jaws with replaceable pads and D405 holder | Rigid guided mechanism, interchangeable camera holder, editable assembly CAD and rod-fit coupons | Selected candidate; added size/mass, backlash and new actuator-to-opening mapping need qualification |
| Arbitrarily extended original fingers | More reach | Not selected as a shortcut to strength; same actuator torque gives lower tip force and greater bending |

For a simple rotary finger at a comparable contact angle, tip force scales
approximately as F = torque / lever arm. Increasing reach by 25% reduces
ideal tip force to about 80% at the same torque. A simple cantilever's tip
deflection scales with length cubed for fixed section and load, so that same
extension nearly doubles deflection. These estimates explain the tradeoff;
they are not a force rating for a rack-and-pinion mechanism. Parallel jaws
still experience greater finger bending moment with longer contact reach.

## Gate 1: freeze the physical interfaces and task

Owner: operator measures; engineering records and checks CAD. Status: open.

Record the exact follower wrist/gripper revision, servo model/voltage, screw
locations, available attachment faces and current cable routing. Compare
actual interfaces with the source CAD; never scale an entire STL to fix a hole
fit. Establish the tool reference frame before changing the mechanism.

Needed inputs:

- Printer/model, nozzle, build volume, available materials and intended print service.
- Representative objects: minimum/maximum width, height, mass, material,
  fragility and placement tolerance. Default research direction is tabletop
  pick-and-place, but no payload or opening requirement is approved yet.
- Current complete tool mass, candidate complete tool mass and camera/plug/
  strain-relief/cable masses. Identify which original parts are removed.
- Caliper measurements of mounting-hole centers, screw lengths, shoulder
  features, camera connector body and cable diameter; photographs with a ruler
  for interface orientation and sight lines.

Exit evidence: dimensioned interface sheet, task envelope and a list separating
measured values from drawing values and assumptions. No gripper width, finger
length or printer-specific clearance is frozen before this gate.

## Gate 2: build and review the complete CAD assembly

Owner: engineering. Status: original sources downloaded; assembly validation open.

Import the pinned STEP assembly in a solid CAD tool. Match the live SO-101
wrist model, D405 body, USB plug and selected gripper variant. The stock-wrist
D405 replacement and the parallel-gripper holder are mutually exclusive
architectures, not parts to stack together.

Keep a replaceable camera plate attached to the rigid tool structure, away
from moving finger surfaces. Use keyed or hard-stop locating features and
positive fastening so the camera-to-tool transform is repeatable. Any setup
angle adjustment must lock without relying on sliding friction alone.

Camera interface verified against the manufacturer drawing:

- D405 body nominal envelope: 42 x 42 x 23 mm; vendor mass 60 g.
- Rear attachment: two M3 x 0.5 threads at 20 mm center spacing; maximum
  insertion 4.0 mm. Confirm the actual unit before assembly.
- An alternative side interface uses M2 threads; do not substitute it for the
  rear M3 pattern. Keep both optical apertures, the USB port and the casing clear.
- Screw insertion equals under-head length minus the bracket, washers and
  spacers. Select fasteners from the measured stack; do not blindly choose
  M3x6 or M3x8 just because the stock-wrist README mentions them.

Review jaw opening/closure, motor 4 pitch, motor 5 roll, arm joint combinations,
folded rest, approach and tool changes. Check nominal clearance plus measured
tolerance, part deflection and cable movement. A grid of independent joints
is not proof that all pose combinations are collision free.

Exit evidence: editable assembly with units and frames, an interference report,
dimensioned drawings, resolved mesh issues, exact part variants and an explicit
list of still-unchecked real clearances. CAD screenshots must show assembled
open/closed/rest cases, not just isolated attractive parts.

## Gate 3: load, optics and cable routing

Owner: engineering analysis, operator physical checks. Status: open.

Compute the change in static joint moment from each added and removed mass
using its perpendicular distance to each joint axis: delta torque = sum(m g r).
Include the object and the unsupported cable portion. Measure the actual
center of mass; do not equate vendor stall torque to continuous capability.
Set a test payload and thermal/tracking envelope before powered tests. Existing
shoulder current/load estimates are not calibrated force measurements.

Choose camera position from measured lens-to-contact distance, not housing
distance. The D405's vendor ideal range is 7-50 cm; minimum depth depends on
the selected profile. Typical grasp objects, fingers and the release surface
must stay visible and within the verified useful depth range during approach,
contact and withdrawal. Leave enough view of both fingertips to interpret a
failed grasp. Avoid placing the camera so close that the fingers consume the
entire image or the task falls inside its blind region.

Route a flexible USB 3 cable along the rigid links with strain relief before
the camera plug and a controlled service loop across moving joints. Follow
the cable maker's bend radius and measure the plug envelope. Evaluate a
right-angle plug only after confirming its direction and clearance. Manual
roll must not wind the cable or reduce the previously accepted travel range
without updating the operating configuration explicitly.

Exit evidence: mass/moment worksheet, cable envelope, named allowed pose set,
camera coverage measurements and reviewed acceptance limits. A second wrist
camera requires its own load/occlusion justification and repeats this gate.

## Gate 4: coupons, BOM and first print

Owner: engineering prepares files; operator or print service manufactures.
Status: source files available; release pending Gates 1-3.

Print the supplied rod-fit plate first, then choose exactly one clamp diameter
variant from the actual rods. Confirm bearing, screw, nut and camera-interface
fits with small coupons. Do not print all four clamp variants or send the
multi-part tray STL directly to a service as an approved final assembly.

Candidate material approach: a tough rigid frame, dimensionally stable gears
and replaceable high-friction pads. PETG and PLA/PLA+ are candidates for rigid
parts; TPU 95A is a candidate for pads or compliant fingers. Choose using the
printer, heat exposure and coupons. Source guidance conflicts on some gear
infill settings; resolve one explicit per-part print profile before release.
Do not inherit a generic 20-30% gear infill without review; the pinned source
also specifies 100% for gears/racks in its stronger-print guidance.

Provisional non-printed BOM, to reconcile with the actual selected assembly:

- One correctly rated STS3215 gripper servo; reuse is a design decision after
  health inspection, not an assumption that a new servo is necessary.
- Two MF106ZZ bearings and two nominal 6 mm guide rods/tubes, source length
  125 mm; rod material and exact fits are unresolved.
- Source-listed M2/M4 fasteners, M2 nuts and M3 set screws, with quantity and
  engagement verified against the chosen revision.
- Two D405 rear M3 fasteners selected from the measured bracket stack.
- USB 3 data cable, replaceable pads, and strain-relief hardware after fit review.

Deliver separate labelled STL/3MF parts, editable STEP/source CAD, print
orientation/supports, layer/wall/infill settings, BOM, assembly sequence,
part/revision marks and inspection notes. Keep source and derived files apart.

Exit evidence: coupon results, frozen BOM and slicer preview with no unresolved
mesh warnings or unintended cavities. This gate releases a prototype print,
not powered operation.

## Gate 5: supported physical fit and mechanical inspection

Owner: operator; engineering reviews the evidence. Status: not performed.

With the arm unpowered and mechanically supported, check fastener engagement,
rod motion, jaw symmetry, backlash, camera rigidity and manual clearances in
the named pose set, including folded rest. Keep fingers and cables clear of
pinch points; do not force travel to make a bracket fit. Verify pad retention
and inspect layer bonds and loaded roots. Confirm no camera load passes through
a flexible fingertip or cosmetic cover.

Record actual opening, repeatable contact locations and tool mass/center of
mass. A local CAD pass cannot replace this check.

Exit evidence: measured fit sheet, photos of open/closed/rest positions and
resolved defects. Any revised print returns to the affected earlier gate.

## Gate 6: calibration, model and recording integration

Owner: engineering prepares software; operator performs physical calibration.
Status: planned; no motor registers or production camera settings changed.

Preserve the present reference files and source hashes before modification.
The upgraded mechanism changes the actuator-to-jaw relationship. Re-establish
motor 6's accepted safe travel, open/closed mapping and jaw opening in mm;
leader-to-follower 0-100 normalization alone does not establish equal physical
opening or gripping force. A compliant pad's first contact is not an encoder
hard stop. Do not automatically drive into hard stops or close on an object
to calibrate a new mechanism.

Recheck motor 5's reference if its horn/mount indexing changed. Update tool
geometry, mass/inertia, collisions, tool center and camera-to-tool transform
as required; review rest/home and return paths again. Finger changes may
invalidate collision and rest qualification even if encoder calibration survives.

Expose the D405 as a named, serial-selected grasp camera alongside the D435i.
Verify SDK multi-device selection; avoid opening a second competing reader.
The current preview relay is color-only: the successful standalone D405 depth
test does not establish D405 depth in the UI, Foxglove, MCAP or training export.

The training observation contract must explicitly select the D435i and D405
streams and exclude OBSBOT. A broad debug MCAP may retain OBSBOT, but its feed
or fps must not decide training-camera acceptance. Preserve raw metric depth,
invalid-value semantics, scale, intrinsics, distortion, stream extrinsics,
rig extrinsics, serials, profiles and timestamps. JPEG previews are not depth.
Camera-to-tool extrinsics are rig measurements, distinct from factory
color-to-depth calibration. Validate them on points excluded from fitting.

Exit evidence: versioned calibration/model changes, reproducible stream
contract, decoded sample MCAP and matching camera/tool frames. No fault reset,
limit widening or torque change is authorized by this document alone.

## Gate 7: operator-supervised acceptance

Owner: operator operates, engineering analyses. Status: not performed.

First resolve the existing gripper status warnings and shoulder tracking/load
concerns. Set task-specific pass/fail criteria before a loaded run. Preserve
the workstation's existing E-stop, Halt and Collapse contracts and single bus
owner. No change to current, torque, speed or position protections is part of
this design package.

1. Qualify controls/stops and a short slow unloaded movement in the reviewed
   envelope, with physical setup confirmed by the operator.
2. Repeat the reviewed rest/home transition and inspect cable loads. A
   successful transition from one pose does not qualify every starting pose.
3. Test bounded grip force and pad slip using a measured fixture/load cell;
   do not use a deliberate motor stall as the test method.
4. Run both selected cameras, normal UI/teleop, recorder and SigmaDrive writer
   together for ten minutes. Target at least 27 delivered frames/s for a 30 fps
   profile, count distinct color and depth frames, and inspect gaps, blur and
   depth validity in the task region. Define task-region validity and accuracy
   limits from the chosen objects before calling it a pass.
5. Record ten labelled pick-and-place trials across fixed test placements.
   Record success, drops, regrips, interventions, position errors, stop events,
   temperatures, raw health status and measured camera rates.
6. Compare to the unchanged gripper baseline using the same objects and poses.
   Investigate regressions rather than averaging them away. Ten trials provide
   an initial comparison, not a broad reliability claim.

The existing MCAP control-gap check is 100 ms. Its last episode contained one
167 ms gap dominated by motor I/O-lock wait; resolve/retest that concurrency
issue separately from the mechanical upgrade. A camera replacement cannot be
credited with fixing it without measurements.

Exit evidence: raw MCAPs, task labels, derived review, physical inspection and
an explicit approved operating envelope. Only then freeze a research baseline
and collect demonstrations intended for training.

## Deliverables and current stopping point

Prepared now: this work plan, pinned upstream editable STEP/STL files,
provenance/licences, source mesh inspection and an isolated-parts CAD review
image. Downloaded alternatives are for comparison, not simultaneous assembly.

Still required before a custom print release: printer/material and target
object requirements; measured rig interfaces; actual assembled CAD review;
resolved mesh defects; load/cable/optical analyses; coupon results. No bespoke
long-finger CAD or physically verified mount is claimed. Physical fit and
powered tests remain with the operator.
