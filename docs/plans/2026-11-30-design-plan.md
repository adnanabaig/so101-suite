# SO-101 rig design plan

Revision 0.1, 2026-11-30. Draft. Owner: Claude project lead. Reviewer: Codex
(review pending). Mechanical owner: the Claude printing session (`adnan-6b`).
The operator decides direction, measures the rig and performs every physical
action.

This plan ties together the [rig rework plan](2026-11-25-rig-rework.md), the
[gripper and D405 engineering plan](2026-11-25-follower-vision-gripper.md) and
the [teleop input comparison](2026-11-25-teleop-input-comparison.md). It replaces
the "Next deliverable" section of the rig rework plan. The detailed gates in
the gripper and D405 plan still apply. This plan fixes their order and adds the
requirements step they depend on.

## Why this plan

The parts got ahead of the requirements. The Norma gripper is sliced and the
D405 adapter is drafted, but several things are still open:

- No target task or object has been chosen, so the 54 mm opening is untested
  against anything (blocker B3).
- Several interface values are assumptions: the horn face offset (0.95 mm, taken
  from the stock jaw), the horn indexing, the depth of the M3 thread in the
  wrist-roll horn (manual M3x8 versus STEP M3x6), and the USB-C plug envelope.
- All fit and clearance evidence is CAD against CAD.

The plan runs in this order: **requirements, then the interface sheet, then
staged builds, then evaluation.** Software that printing cannot fix runs in
parallel.

## Authority

This plan authorizes coordination only. Printing, purchases, publication,
calibration and powered motion each need the operator's specific
authorization under `CLAUDE.md` and the control-plane contracts. "Sliced",
"printed", "fits", "calibrated" and "qualified" are separate states. A file
existing, or an agent reporting that something is ready, never advances a
state.

## Stage 0: requirements (open questions for the operator)

The answers set the gripper opening, finger length, D405 position, fixture
layout and acceptance tasks. Until they are answered, the gripper print can go
ahead as a fit prototype, but **no design freeze** can happen.

### Tasks: partly answered

The operator decided on 2026-11-30 that the first tasks are **basic
general-purpose small-object pick-and-place, with objects varied in size, shape
and colour.** The details below are still open.

| # | Question | Drives |
| --- | --- | --- |
| T1 | Answered in general (small-object pick-and-place). Open: the exact object set and the start and goal layout | Acceptance trials, fixtures R09, data-collection protocol |
| T2 | What success criterion and tolerance does each task use (placement accuracy, time, success rate)? | Evaluation metrics, camera resolution needs |
| T3 | How many demonstrations per task, and for what training goal (policy family, dataset size)? | Recording duration, storage, operator time budget |
| T4 | Which teleop methods are compared on which task (leader, Quest controller, Quest hands, camera hands)? | Teleop comparison scope, input streams |

### Objects: open

| # | Question | Drives |
| --- | --- | --- |
| O1 | List each object with its largest grasp width, height and weight | 54 mm opening versus the long-finger variant (B3), payload review |
| O2 | Material and surface (rigid, soft, slippery, fragile) | Pad material (PLA versus TPU), grip-force concerns |
| O3 | Where objects start and end (table, tray, raised, bin) | Approach clearance, wrist pitch range, D405 framing |

### Rig: partly known

| # | Question | Known so far |
| --- | --- | --- |
| G1 | Table dimensions, thickness, clamp points | Unknown |
| G2 | Leader and follower spacing and orientation, operator position | Unknown |
| G3 | Hardware on hand: screws, idler horn, servo horn, TPU, inserts | Unknown (B2) |
| G4 | Printer, nozzle, plate, material | Bambu X2D and Overture PLA Professional (reported). The nozzle and plate are assumed to be 0.4 mm and Cool Plate (not confirmed) |
| G5 | USB topology and hub capability for D405, D435i, OBSBOT and the motor adapters | The D405 streamed over USB 3 at about 28.8 fps on its own. Concurrent operation is untested |

**Exit:** the operator answers T1–T4 and O1–O3. The lead records the answers in
this plan and checks whether the Norma 54 mm opening still holds. If it does
not, the lead reopens the gripper choice (long-finger Norma, or the alternatives
in the rig rework plan) before printing.

## Stage 1: interface sheet

There is one dimension sheet with a revision number. The mechanical session
maintains it. The lead reviews it, and Codex reviews it before freeze.
Every value carries its source: measured, datasheet, or assumed.

| Interface | Current value | Source | Needed |
| --- | --- | --- | --- |
| Wrist-roll horn: thread depth, screw length | M3x8 (manual) vs M3x6 (STEP) | Conflict | Operator measurement (B1) |
| Horn face offset | 0.95 mm | Assumed (stock jaw) | Measurement |
| Horn indexing | Unset; avoid about 270–285° | CAD sweep | Operator choice at assembly |
| Gripper tool frame, opening | 0–54 mm, 27 mm per jaw | Upstream CAD | C3 check |
| D405 flange | 2x Ø3.5 mm on the upstream CameraMount | Upstream STEP | Flange screw bite on a print |
| D405 camera screws | 2x M3, 20 mm pitch, max insertion 4.0 mm | Datasheet | Coupon or first print |
| USB-C plug and cable | Generic envelope | Assumed | Plug length, cable OD, bend radius |
| Tool mass and CoM | About 223 g, CoM 28.5 mm below the horn face | CAD estimate | C6 weighing |
| D435i support | Existing support | Not reviewed | Support photos and dimensions (R03) |
| Table and base fastening | Unknown | Not reviewed | G1, G2 (R05) |

**Exit:** every value that a frozen part depends on is either measured or
explicitly accepted as an assumption with a fit check attached. A change after
freeze re-releases every dependent part under a new revision.

## Stage 2: gripper (first build)

Follows gates 4–6 of the gripper and D405 plan.

1. **Print:** the operator chooses the three-plate set N1–N3 or the single
   plate N0, both slices staged by the mechanical session. Codex reviewed N0
   as an optional prototype plate in report 011. Codex prepared the editable
   `N4_single_replacement_jaw.3mf` from N2 and verified a single-jaw slice
   for the retry. The operator still needs to confirm the printed part and fit.
2. **Unpowered fit:** the operator, with the arm supported and the bus not
   driving, runs C1–C6 in the
   [Norma installation worksheet](../hardware/norma-gripper-install.md). The
   operator records measurements and photographs the open, closed and rest poses.
3. **Lead-prepared, operator-run:** calibrate motor 6 and build the
   open/closed opening map. Update the tool frame and collision model. Review
   the rest and return path with the new geometry, keeping the old calibration
   evidence. Limits are never widened to accommodate the new tool.

**Exit:** C1–C6 recorded. Opening map accepted. Rest and return path reviewed.
Tool mass measured.

## Stage 3: D405 mount (second build)

The draft adapter (report 008) stays at DRAFT with no new CAD until Stage 2
returns B1–B3, the horn indexing, the flange bite, the plug and cable
dimensions, and C1–C6.

1. The mechanical session revises the adapter against the measured values and
   the Codex 011 findings.
2. Print a camera-hole and flange coupon first if the interface sheet still has
   assumed values.
3. The operator checks the fit: plug and cable clearance through the accepted
   wrist-roll range and the rest fold.
4. Check the optics on the real stream: both fingertips in view open and
   closed, and depth coverage at grasp distance with the Stage 0 objects. A
   single brief stream, like the earlier test with about 2% nonzero depth, does
   not count.

**Exit:** the mount is frozen at a revision, and the camera transform is
measured.

## Stage 4: next rework

Choose from R03–R11 in the rig rework plan, based on what Stages 2–3 and the
Stage 0 tasks reveal. Likely candidates: the D435i support (R03), cable
clips and strain relief (R04), and task fixtures (R09). Reuse adequate
purchased parts. Don't print anything without a measured reason.

## Parallel software track

None of this needs the arm. Each item ships with a test that fails without
the fix, passes `make ci`, and goes to Codex.

| ID | Work | Evidence today |
| --- | --- | --- |
| S1 | Control timing: reproduce and fix the 167 ms gap, about 120 ms of which is waiting on the motor I/O lock | `.artifacts/setup-20261125/episode-7e0b85e0-analysis.json` |
| S2 | Investigate the gripper raw-status warnings and shoulder tracking separately from S1 (shoulder_lift: 1492 of 3756 ticks had modified commands, 993 desired values were outside bounds, max tracking error 42°) | Same analysis |
| S3 | Add D405 and D435i as explicit training streams, with metric depth, intrinsics and extrinsics, timestamps and quality checks. OBSBOT stays outside the gate | D405 standalone stream only |
| S4 | Teleop input streams `/teleop/operator_input` and `/teleop/operator_events`, joined to `/robot/control_tick`. Rehearse tracking loss in sim | Quest diagnostics built, 26 focused tests |
| S5 | Concurrent load test: all cameras, UI, telemetry and SigmaDrive recording together | Not done |
| S6 | Leader wrist-roll reference interpretation and command clipping (open G15 qualification items) | `docs/validation/g15.md` |

The order is S1, then S3, S2 and S4 in parallel, then S5 once Stage 2 hardware
is available. S6 runs alongside the others.

### S6: matching the leader and follower references

In saved episode `a5f20d66`, the first recorded wrist-roll request was
+22.9° and the follower measured −84.8°. Both values were within the
follower's −160° to +160° command envelope. The 107.7° difference is a
startup pose mismatch. The MCAP alone cannot distinguish different physical
starting angles from a reference error. In the same episode, the leader
requested shoulder lift below the follower limit on 267 ticks. The command
guard constrained those requests.

- Capture both arms with torque off at an identifiable, matched physical
  neutral and at least two other matched poses within common travel. Record
  direction, encoder ticks, installed offset and limits, and calibrated
  angle. Use the existing calibration-pose reads. Compare the observations
  with the model and keep the original calibration evidence.
- Use the measurements to set a joint-specific startup tolerance. Refuse
  leader teleop before the first mirrored goal when a fresh pose is missing
  or alignment exceeds tolerance. Report the affected joint and both values.
  Treat an encoder outside its calibrated interval or a register read-back
  mismatch as a separate calibration check failure. Keep desired targets
  outside the follower envelope visible in telemetry alongside the accepted
  command.
- Repeat the stock-arm pilot with the recorded cap at 60°/s before using the
  baseline to compare tools. A persistent reference error calls for a measured
  correction and verification against shared poses.

### Policy and inference boundary

- Keep the pinned LeRobot hardware adapter, MuJoCo model and Suite
  RobotManager. The G15 owns serial I/O and the stop paths. The Suite uses
  degrees and gripper percent. Convert to the checkpoint's declared
  representation at the inference boundary.
- Keep MCAP evidence on SigmaDrive. Export accepted episodes with explicit
  D405 wrist and D435i external camera roles, timestamps, and the action the
  control layer accepted. OBSBOT stays an observation feed. Validate the
  export before training ACT on one repeatable pick-and-place task. Use
  SmolVLA as a comparison when the task needs language conditioning.
  [LeRobotDataset v3](https://huggingface.co/docs/lerobot/lerobot-dataset-v3) ·
  [ACT](https://huggingface.co/docs/lerobot/act)
- Move policy inference off the control tick. The current rollout calls
  inference outside the bus lock but waits for it in that tick. Rehearse a
  separate worker using latest observations and a bounded, expiring action
  buffer. Exercise slow, stale and disconnected inference and confirm the
  existing local stop behavior. Measure tick gaps, action age and task
  success under concurrent recording. Evaluate chunk sizes and GPU memory
  on the actual task and checkpoint.
  [LeRobot async inference design](https://huggingface.co/blog/smolvla)
- Add MoveIt 2 when the task needs a planning scene or collision-aware IK.
  Keep ROS integration behind the existing command boundary and start with
  simulation. Evaluate Isaac Lab separately if parallel rollout or synthetic
  demonstrations justify it. Foxglove and MCAP cover the current playback
  workflow.
  [MoveIt Servo](https://moveit.picknik.ai/main/doc/examples/realtime_servo/realtime_servo_tutorial.html) ·
  [Community SO-101 Isaac Lab package](https://github.com/art-e-fact/isaaclab-so101)

## Stage 5: evaluation

When Stages 2–3 and S1, S3 and S4 are done, run the Stage 0 tasks with the
teleop comparison protocol. Use the same tool, start pose, objects and
recording setup for every method, counterbalance the order, and report
completion, time, regrips, tracking losses, interventions and control timing.
Physical motion follows simulation rehearsal and runs through the existing
lease and stop paths under operator supervision.

## Robot pipeline

The end-to-end map of how the services fit together goes in
`docs/wiki/robot-pipeline.md`, which agent W1 is drafting. It runs from hardware
through bring-up, the robot manager, the API and auth, teleop, recording, storage,
review, training and policy evaluation, then back to the arm. Each stage lists
its module, inputs and outputs, MCAP topics, settings and verification status.
The roadmap below uses the same stages.

## Roadmap by workstream

The agent or owner named for each workstream does the work. Phases advance
only at the exits listed. Physical steps are always operator-run.

| Workstream | Owner | Now (this week) | Next | Later | Exit evidence |
| --- | --- | --- | --- | --- | --- |
| M: mechanical (gripper, D405 mount, master CAD) | Mechanical session `adnan-6b` | Work order 012: master CAD assembly, file register, interface sheet. Codex review 011 | Revise the adapter from the B1–B3 and C1–C6 results. Coupon if needed | R03 D435i support, R04 cable clips, R09 task fixtures | Frozen revisions, the register, operator fit records |
| H: hardware bring-up | Operator, with lead-prepared procedures | Print the gripper, then measure B1–B3 and run C1–C6 | Motor-6 calibration and opening map. Rest and return recheck | Concurrent camera and USB load test (S5) | Recorded measurements and calibration evidence |
| C: control | Agent S1, then lead integration | I/O lock timing gap: fix and test in mock | Hardware rerun of a teleop episode to confirm | Leader wrist-roll fix from S6 | A test that fails without the fix, `make ci`, a real MCAP with no gap |
| D: data and cameras | Agent S3 | Training-stream selection, metric depth, timestamps | Measured camera transforms (after Stage 3) | Dataset export for training | MCAP schema plus a real concurrent recording |
| T: teleop comparison | Agent S4 | Operator-input MCAP topics, tracking-loss rehearsal in sim | Physical Quest check (operator) | The comparison trials (Stage 5) | Joined input and control-tick records |
| Q: qualification analysis | Agents S2 and S6 | Shoulder tracking, gripper warnings, leader wrist-roll root cause | Operator-run verification procedures | Close the G15 items in `docs/validation/g15.md` | Evidence-linked reports, closed items |
| W: docs and wiki | Agent W1 | Support wiki, pipeline map, codebase outline, guides | Keep the wiki true as the S-track merges | Public docs refresh with G1 | Links that resolve, claims tied to validation |
| P: public presentation | Agent G1 | Review the GitHub page and draft a README and metadata (no push) | Operator approves what gets published | Root script reorganization | Operator-approved publication |
| U: operator UI design | Claude, under the Codex lead | `frontend/DESIGN.md` written (2026-12-07). Operator approved 2026-12-08. Decided: PR 0 separate; input borders to slate-500 (3.98:1). PR 0 and PR 1 committed locally. "Overview" is now the Operate cockpit (TeleopRecord readiness panel); `Dashboard.tsx` is no longer mounted | Styling-only PRs, one area each with before/after screenshots: PR 0 shared primitives (Card, rose danger, PageHeader, font stack, chart tokens), then Overview, Preflight, Calibration, Teleop/Quest, Datasets | Clear the remaining "Known deviations" in DESIGN.md (8/9 px text, radii, decorative hues, twin colours) | Vitest, Playwright and lint green per PR; no behaviour diff; operator sign-off |
| R: review | Codex | Report 011, then each S/W/G deliverable | Interface sheet before freeze | Release recommendation | Findings resolved in writing |

When hardware is done (Stages 2–3 exit), the software tracks move to training and
policy evaluation on the Stage 0 tasks, under Stage 5.

## Multi-agent workflow

This is described in [the multi-agent workflow](../workflows/multi-agent.md).
Each coding agent works in its own git worktree under `/home/adnan/so101-agents/`.
The worktrees branch from a snapshot of the shared dirty checkout
(`refs/agent-snapshots/20261130`). Agents write reports to
`.artifacts/agent-comms/agent-<id>-report.md`. The lead reviews and integrates
each change into the main checkout and sends substantive changes to Codex.

## Review and status

- Codex reviews this plan, the interface sheet before freeze, report 011, and
  each S-track change.
- The lead records how each finding is resolved in the relevant report or
  plan revision. Unresolved scope or release questions go to the operator.
- Status lives in this file's stage exits. Agent reports stay under
  `.artifacts/agent-comms/`.

## Current position (2026-11-30)

| Stage | State |
| --- | --- |
| 0 Requirements | Task type decided (small-object pick-and-place). Object set and sizes open |
| 1 Interface sheet | Assigned to the mechanical session (work order 012) together with the master CAD and file register |
| 2 Gripper | Print attempted and single-jaw retry sliced. Retry outcome, B1–B3 and C1–C6 pending |
| 3 D405 mount | DRAFT. Codex review 011 complete. Measured fit, cable clearance and rest path checks pending |
| S1 timing | Isolated tests passed. Resolve bus waiter priority and health timeout before integration |
| S2 tracking | Episode analysis complete. Supply/wiring and pose matching remain bench checks |
| S3–S4 recording | Isolated camera, MCAP and operator-input tests passed. Combined recorder rehearsal pending |
| S6 wrist roll | Default-baseline guard applied locally and verified in mock |
| S5 | Waiting on Stage 2 hardware |
| 5 Evaluation | Not started |
| U UI design | PR 0 (shared primitives) and PR 1 (Operate shell) committed 2026-12-08 on `ui/restyle-pr0-primitives`, not pushed; next Preflight |
