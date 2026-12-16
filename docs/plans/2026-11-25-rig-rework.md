# SO-101 coordinated rig rework and fabrication plan

Revision 0.1, 2026-11-25. Current owner: Claude project lead, as assigned on
2026-11-30. Codex is senior reviewer. Mechanical owner: the existing
Claude printing conversation, "bambu print file". Status: Norma selected as
prototype design candidate; interface review open and no coordinated kit released.
The operator wants to iterate in this order: gripper, D405 mount, then the
next rework. Batch related parts within each stage.

## Outcome and working method

1. **Gripper.** Prepare the Norma body, gear, jaws and related parts as one
   prototype set. Confirm fasteners and horns, then check fit, free jaw travel,
   and useful opening on the actual follower. Retain the source finger length
   for this first comparison.
2. **D405 mount.** Draft the adapter against the gripper CAD while the first
   stage proceeds. Use the physical gripper fit to finalize the attachment,
   cable routing and camera angle. Check fingertip visibility and clearances
   before freezing the mount.
3. **Next rework.** Choose the next assembly from the rig inventory below
   based on what the gripper and camera checks uncover.

Keep the D435i external as the main ego/workspace view, the D405 on the follower
for grasp observations, and OBSBOT for monitoring outside the training input
contract. Start with one D405; a second is not part of this baseline.

Reuse adequate purchased mounts, clamps and brackets. A category requiring
inspection does not automatically require a printed replacement. Do not print
a whole new arm, base, electronics enclosure or motion mechanism without a
measured reason.

## Agent workflow and current evidence

Use the [lead/Claude workflow](../workflows/lead-claude-mechanical.md).
Direct local messaging to the existing Claude session has been exercised.
Claude acknowledged mechanical ownership in local report
`.artifacts/agent-comms/claude-to-lead-001.md` and returned comparison 002.
Under the operator's delegated choice of the best suitable design, the lead
selected Norma as the prototype candidate and sent work order 003 for the
D405 adapter. This reverses the initial Robonine candidate direction; it does
not release manufacturing or establish physical compatibility.

Claude reports existing ggao50-derived CAD and D405 plate work. Earlier D435i
wrist slices are obsolete for the new camera roles. Preserve them as old work,
but do not send them as the new selected kit. Reported collision/coverage
results depend on assumed interfaces and need independent checks/measurements.
In particular, Claude reported connector/wrist contact in a sampled roll range.
That finding is an open fit issue, not a qualified motion envelope.

The separate [gripper/D405 engineering plan](2026-11-25-follower-vision-gripper.md)
contains the detailed load, optics, calibration and acceptance gates. Its
Robonine source review is a candidate study; it does not settle the newer
operator-supplied alternatives below.

## Gripper decision before freezing dependent parts

Selected prototype: Norma pgripper with a separately reviewed D405 adapter.
Rationale: a documented kit-hardware assembly route, less claimed filament
than the currently prepared ggao50 print set, STEP/Bambu sources and an explicit
licence. These are practical prototype advantages, not proof of greater force
or reliability. The 54 mm source opening must fit the chosen objects; if not,
review the retained larger-opening alternative before a manufacturing freeze.

These are source observations, not comparative tests on this robot:

| Candidate | Useful source evidence | Main open issue |
| --- | --- | --- |
| [Norma pgripper](https://github.com/norma-core/norma-core/blob/main/hardware/pgripper/README.md) | SO-101 compatibility claimed; 44 mm fingers, 54 mm total jaw stroke, approximately 91 g PLA consumption; Bambu projects, modular camera mounts and STEP | D405-specific mount not listed; inspect attachment/retention, assembled mass, force and actual hardware requirements |
| [Grip4SO101](https://github.com/XiujinLiu/Grip4SO101) | STEP/STL and replaceable jaws; BOM lists nine bearings, GT2 belt, two 150 mm MGN7C rails/carriages and fasteners | Purchased hardware, overall mass/envelope and D405 adapter; no measured strength advantage established here |
| [ggao50 prototype](https://github.com/ggao50/SO101-Parallel-Gripper) | Claude has existing prototype CAD, slices and a D405 plate | Reconcile exact source/licence, physical wrist interface, connector-contact finding, material fit and final assembly evidence |
| [Robonine](https://github.com/roboninecom/SO-ARM100-101-Parallel-Gripper) | Dedicated D405 holder; staged source files and mechanical BOM | Rods/bearings/fasteners needed; legacy STEP versus newer part revisions; some mesh issues |
| Existing mechanism with replaceable pads | Keeps the known baseline and minimizes conversion work | Useful fallback; does not gain parallel jaw travel |

Norma's "closing force >=4 kg" is a vendor statement with ambiguous force
units, not an approved grip force or arm payload. Its 91 g is filament, not
the whole tool mass. Robonine's assembly/force values likewise must not become
this rig's ratings. Longer fingers are not automatically stronger.

Claude's comparison must recommend one candidate based on task objects,
available parts, fabrication effort, geometry/mass, serviceability, camera
integration, documentation and actual defects. Preserve a reasoned fallback.
New links are candidates for review, not authorization to print every option.

## Complete rig review and proposed kit

| ID | Assembly / parts | Priority and disposition | Inputs before a print decision |
| --- | --- | --- | --- |
| R01 | Gripper body, guides/gearing, jaws, replaceable contact pads | Core; one selected mechanism | Selected source revision, object envelope, servo/horn interface, hardware on hand, complete CAD and mass |
| R02 | D405 adapter/plate, locating features, connector protection | Core, designed with R01 | Measured interface, camera screw stack, lens-to-contact range, plug envelope, whole tool clearance |
| R03 | D435i support, base/table clamp, locking tilt and repeatable plate | Core review; reuse a rigid support if sufficient | Existing support, table/clamp dimensions, task area/object heights, camera field and transform stability |
| R04 | Camera/servo cable clips, strain relief and joint service loops | Core review; print only required clip variants | Cable diameters, connector types, cable bend requirements, wrist pitch/roll and rest paths |
| R05 | Leader/follower base fastening or locating adapters | Core rigidity inspection; reuse sound fastenings | Actual bases, table thickness/hole pattern, leader/follower spacing, operator clearance |
| R06 | USB 3 hub and motor-controller mounts | Conditional; existing hardware may suffice | Exact device dimensions, port access, hub power/USB capability, ventilation and cable pull direction |
| R07 | Padded mechanical catch or rest cradle | Conditional; separate fit review | Updated tool geometry, contact points on structural links, existing saved rest and whole transition envelope |
| R08 | Calibration-target holder and repeatable reference-board location | Useful baseline fixture | Physical target size/flatness, camera visibility, measured reference frame and repeatable attachment |
| R09 | Indexed task tray, object-start fixtures and placement targets | Useful baseline fixture | First objects, approach/release clearances, task tolerance, table layout and both camera views |
| R10 | Cable labels and accessible holders for existing switches/connectors | Optional | Existing devices and access requirements; retain cutoff reachability |
| R11 | Motor-tag/visual-reference holders | Optional, only for a defined measurement | Actual tags, visibility, tag-to-pivot offsets; avoid adding wrist mass for monitoring alone |

R07 is a passive catch/support, not a hard-stop auto-homing fixture. A printed
holder does not upgrade a USB 2 hub to USB 3, make a software stop a physical
cutoff, or establish a safe payload.

## Freeze common interfaces before laying out full plates

Maintain one dimension sheet and revision for:

- Arm/wrist mounting faces, actual screws and horn reference.
- Selected gripper tool frame, opening, jaw/pad mounting and allowed extension.
- D405 plate locating/fastening pattern and camera/plug clearances.
- D435i support interface and locked camera-to-base orientation.
- Cable clamp sizes, routes, service loops and strain-relief anchors.
- Table/base fastening and task/calibration fixture locations.
- Printer, nozzle, available materials and fit allowances validated by coupons.

Use measured datums and identified reference frames. Do not derive screw pitch
or tight clearances from a photograph alone. Do not scale all geometry to fix
one interface. Match camera models: a D435i plate is not a D405 plate.

Review the complete assembly in open/closed grasp, approach, withdrawal,
intended wrist-roll positions and folded rest. The current saved rest replaces
the old clamped -105 degree shoulder example; it is not a reason to widen
limits. Changed tool/cable geometry requires fresh rest-path review.

The D405 is now on USB 3 with color/depth streaming demonstrated briefly, but
the test's roughly 2% nonzero depth does not qualify task perception. Set mount
position from real grasp-distance/depth coverage, including fingers and raised
objects. D435i color streaming alone does not qualify its metric-depth path.

## Fabrication checks within each stage

### A. Shared coupons and gauges

Print only the small checks needed by the selected mechanism/interfaces:
rod/bearing fits if applicable, screw/nut/insert fits, camera-hole gauge,
snap/locating interface if used, cable-clamp sizes and a critical wrist
interface fragment. Do not require rod coupons for a design with no rods.

Group coupons on one project and label each variant. Use separate plates if
materials differ. Record actual measured results, not simply "it fits".
Apply successful allowances consistently across all dependent parts.

### B. Coordinated prototype kit

Prepare the gripper as the first prototype project. Group its dependent
parts and any justified fit gauges. Prepare the D405 assembly as the next
project after confirming its interface on the physical gripper. Use material
profiles appropriate to the rigid parts, gears and compliant pads.

Each released part needs ID/revision, quantity, material, orientation, walls,
infill, supports, fastener stack, critical dimensions, fit inspection and
expected mass. Reconcile source BOM versus CAD rather than copying a README
with stale part numbers. Re-slice on the actual Bambu printer/nozzle profile;
an upstream 3MF is editable source, not machine-ready G-code for this printer.
Retain editable CAD, standalone meshes, project 3MF and a final plate list.

When an interface changes after freeze, identify every dependent part and
re-release the affected group together. Never silently change a hole pattern
while retaining the same part revision.

## Manufacturing release gates

| Gate | Exit evidence | Owner |
| --- | --- | --- |
| Scope/requirements | One candidate, object requirements, parts on hand, printer/material and measured interface sheet | Lead + Claude + operator measurements |
| Assembly review | Matched CAD revisions, open/closed/rest/plug review, resolved defects, mass/lever-arm budget | Claude; lead integration review |
| Coupon release | Named small checks and explicit intended settings | Claude + lead |
| Prototype release | Coupon measurements, revised assembly, reconciled BOM, mesh/slicer inspection, selected material plates | Claude + lead; operator controls manufacturing |
| Physical fit | Supported/unpowered fit and cable checks, actual tool mass and measurements | Operator |
| Operation qualification | Gripper calibration/opening map, model/tool/camera transforms, stop/rest review, concurrent capture and supervised trials | Lead preparation; operator physical operation |

"Sliced", "printed", "fits", "calibrated" and "qualified" are distinct states.
Do not submit a printer job, purchase parts, move the arm or publish the design
merely because a file exists or another agent reported readiness.

## Software and electrical work that printing cannot solve

Track these alongside fabrication, not as reasons to invent more printed parts:

- Existing gripper raw-status warning, shoulder tracking/load concerns and
  leader wrist reference interpretation need their own investigation.
- One recorded control gap was 167 ms, with about 120 ms motor I/O-lock wait.
  Correct/retest that scheduling issue independently of camera mounting.
- New gripper geometry needs an opening map, model/collision/tool-frame review
  and requalification of rest/return motion. Retain old calibration evidence.
- Integrate both selected cameras into explicit training-stream selection,
  metric-depth recording, metadata, transforms and timestamp-quality checks.
  OBSBOT health is outside the training-camera acceptance gate.
- Verify simultaneous cameras, UI, telemetry and SigmaDrive recording under
  representative operation. Camera cables, storage and USB topology are part
  of the tested rig configuration.

## Next deliverable and remaining inputs

Work order 004 makes the Norma gripper the first deliverable. Claude will
return its plate, exact hardware list and fit checks. D405 adapter CAD can
progress in parallel and takes its final dimensions from the first build.

Still needed: printer/nozzle/material confirmation, target objects/weights,
hardware on hand, table/support measurements and actual wrist/cable interfaces.
The existing printing agent reports a Bambu X2D and white Overture PLA
Professional from operator inputs. Actual nozzle, plate type, available screws
and optional TPU remain unconfirmed. Existing photos, CAD and adequate supports
should be reused to avoid asking the operator for the same input twice.
