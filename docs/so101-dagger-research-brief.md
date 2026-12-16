# SO-101 pick-and-place research briefing

## Objective

Run a supervised learning loop on the SO-101 bench arm. Teach an initial pick-and-place policy with leader teleoperation, let it attempt the task, and use human takeovers to teach recovery from states the policy actually reaches. Use short retraining batches first. Treat live weight updates and broader task coverage as later experiments, once capture, alignment, and evaluation are repeatable.

## Current suite and bench status

- The active checkout is `/home/adnan/so101-suite`. Use its [suite launcher and session guide](operations/suite-session.md). Keep hardware motion under the existing RobotManager, operator ownership, preflight, and arming flow.
- Quick Teleop captures MCAP for audit and review. The native LeRobot recorder writes training datasets by dataset ID, and Training already has a dataset selector. Confirm the camera ownership and capture path before attempting simultaneous acquisition. MCAP-to-training export needs its own synchronization and validation. [Teleop workflow](teleop-workflow.md) · [Training](learning.md)
- RobotManager currently treats teleop, recording, and rollout as mutually exclusive control modes. MCAP episode start currently requires leader teleop. The first experiment can link separate attempt and recovery records by trial ID, with the recovery marked as a manual recreation if the failure state had to be recreated. Continuous takeover and autonomous-attempt capture need dedicated integration. [RobotManager](../src/so101/services/robot_manager.py) · [MCAP router](../src/so101/services/routers/mcap.py)
- The D435i is the fixed workspace camera and the D405 is the wrist camera. Both feeds recovered and a stationary two-camera capture finalized and decoded on SigmaDrive. A historical teleop recording passed the five-point playback screen. The follower serial adapter is still missing from the latest real preflight, so the new motion capture and alignment checks remain pending. [Pilot checklist](operations/supervised-trial.md) · [Capture storage](operations/mcap-storage.md)

## Session and dataset switching

Add one selector in Operate and Review for task and collection mode. Start with **Pick & Place / Teleop** (`so101/pick_place_teleop`) and **Pick & Place / DAgger** (`so101/pick_place_dagger`). Let the operator switch destinations between episodes and browse other recordings during an active capture. Show the active destination beside Record and pin it when an episode opens.

Keep the configured MCAP storage root and index captures by task, mode, trial ID, episode ID, outcome, and checkpoint. Let Review jump between those groups like folders. One trial can reference several MCAP segments and a linked training episode. Record baseline demonstrations and human recoveries under their respective dataset IDs, then create a versioned training export combining the original demos with approved recovery windows. Preserve the raw capture and record included windows, source episode IDs, calibration, and checkpoint lineage in the export manifest.

## MCAP playback in the suite UI

Extend the existing recorded inspection player and robot twin. The target is a native episode browser and player that can open a selected MCAP episode and inspect **every stream actually recorded**, including video, control ticks, joint states, hardware health, timing, and component traces. Use a topic inventory with type, time range, and gaps. Give supported topics dedicated panels and offer raw message inspection for other decoded topics. Show unavailable or undecodable streams explicitly. [Inspection workspace](../frontend/src/components/InspectionWorkspace.tsx) · [Existing telemetry and Foxglove layout](operations/foxglove-operations.md)

- Put the 3D arm at the center. Use one timestamp-based scrubber for play, pause, seek, frame or control-tick stepping, camera panes, plots, and overlays. Make the workspace and wrist videos visible together, with other recorded cameras selectable. Show capture timestamps and sample age. Expose recorded depth when present.
- Carry the timeline across rotated MCAP segments. Display missing samples and unreadable intervals. Preserve offscreen streams for inspection without loading every full-resolution video at once. Support both older captures with partial telemetry and new captures with component traces.
- Mark policy start, intervention request, actual control-owner change, resume, stop, and outcome where evidence exists. Jump directly to takeover and inspect the lead-in and recovery. Add quick failure tags such as `missed grasp`, `slip`, `missed tray`, and `camera issue`, plus a recovery approval control. A sound human correction can be useful even if the full trial failed.

### 3D overlays on the shared timeline

Render the encoder-driven arm and tool pose as the reference. Make the other stages independently selectable so their differences are readable. Show each stage’s source timestamp, coordinate frame, and status. Mark stages as unused in that run or absent from the recording as appropriate.

| Stage | Overlay and detail |
| --- | --- |
| Retargeter | Leader input and mapped follower target, with active mapping and any clamp or rate limit. |
| Planner | Candidate and selected paths, active waypoint, and recorded rejection or replanning reasons. |
| IK | Requested tool pose and solved pose, with position and orientation residuals, convergence, and joint limit margin. |
| Motor predictor | Predicted joint or tool path with horizon and error against encoder samples at the predicted times. |
| Controller | Requested target, accepted command, measured response, and active control owner. |
| Cameras | Calibrated camera poses and gripper or marker reprojection in the corresponding recorded frames. |

## Alignment and training export gates

1. **Spatial alignment.** Record the frame tree, units, camera intrinsics, rigid D435i-to-base transform, D405-to-wrist transform, and calibration and robot-model versions. Compare model reprojections with known features in actual video across several poses and through motion. The encoder-driven model alone cannot validate those camera transforms.
2. **Temporal alignment.** Check which timestamps refer to acquisition and which refer to arrival, and record the mapping to the trial clock. Measure frame and encoder sample age, skew, jitter, and gaps at the selected control ticks. Match predictions to future measurements at their stated horizons. Derive tolerances from the pilot and record them with the export. Exclude uncertain regions and expose the reason.
3. **Control and training alignment.** Store the authoritative owner, policy checkpoint, original intent, accepted action, and measured state on the appropriate ticks. Define the observation-to-action pairing and the supervised target explicitly. Keep autonomous motion and uncertain handoff intervals out of human-label export. Keep temporal windows from crossing takeovers, gaps, or episode boundaries. Record operator approval and automated checks independently.
4. **Qualification capture.** Before baseline collection, record several known poses, pauses, and clear gripper transitions visible to both cameras. Review spatial registration and temporal alignment in the UI and verify that an intentionally missing sample is visible and excluded from export. Preserve suspect data for diagnosis.

## Implementation and research order

1. **Qualify capture and review.** Restore both feeds and writable MCAP storage. Produce one alignment capture and one clean pick-and-place episode. Deliver the episode picker, synchronized video and 3D playback, full stream inventory, trial IDs, and failure tags. Verify seeking across a segment boundary and opening an older episode with missing streams.
2. **Collect and establish ACT.** Start with a small recording pilot, then freeze the block, tray, camera roles, workspace, trial timeout, and success definition. Train an RGB-plus-proprioception ACT baseline on clean teleop demos and retain its checkpoint. Keep entire placements or sessions in development and held-out splits. [Existing experiment protocol](plans/2026-10-27-manipulation-roadmap.md#research-thesis-better-learning-per-minute-of-teaching)
3. **Pilot stop-and-record intervention.** Record baseline attempts and annotate failures. Use the existing Halt and explicit recording flow for a linked human recovery. Mark whether the recovery starts from the original state or a safe recreation. Use these trials to validate UI, manifests, and export rather than claiming continuous DAgger.
4. **Qualify continuous human takeover.** Test with mock or simulation first. Keep a single command owner, discard queued policy commands at handoff, verify leader/follower pose continuity and fresh feedback, and require explicit resume. Capture the whole attempt and recovery in one timeline. Add retargeter, planner, IK, and predictor traces where the corresponding components execute.
5. **Compare learning efficiency.** With the same initial training data, architecture, and training budget, compare fresh teleop demos against targeted corrections collected under equal operator time. Count selection, reset, teaching, and annotation time. Score unaided success on identical held-out placements, report assisted success separately, and measure interventions, operator seconds, and cycle time. Keep each checkpoint and exact export reproducible. Move toward live imitation only after the batch loop shows gains and candidate checkpoints can be evaluated before deployment.

## Upstream code to reuse this month

The suite pins LeRobot 0.6.1, and that exact version is installed in the local virtual environment. Its DAgger strategy already implements controller phases, leader feedback for handoff, correction-only and continuous capture, and an `intervention` field. The suite uses LeRobot for hardware, datasets, and training. The missing integration is an Operate-controlled handoff inside RobotManager with the suite’s supervision and tick provenance. Evaluate reuse of the strategy through an adapter first. The upstream CLI opens and commands devices directly, so any powered trial needs one explicitly qualified bus owner. [Pinned dependency](../pyproject.toml) · [LeRobot 0.6.1 rollout strategies](https://huggingface.co/docs/lerobot/v0.6.1/inference)

| Repository | Reuse decision |
| --- | --- |
| [LeRobot](https://github.com/huggingface/lerobot) | First port. Reuse ACT, dataset tooling, and the upstream handoff and intervention semantics. Keep the entire supervised trial in MCAP and export approved human intervals to LeRobot. Verify continuous-mode intervention labels and observation/action alignment before training. |
| [The Robot Studio SO-ARM100](https://github.com/TheRobotStudio/SO-ARM100) | Hardware and geometry reference. The suite already vendors the Menagerie Robot Studio SO-101 model. Use upstream STEP, STL, URDF, and D405 mount drawings to check any asset change against the installed rig. |
| [Hebbian Robotics SO-101](https://github.com/Hebbian-Robotics/so101) | Review coordinate conventions, URDF and Three.js helpers, and serial-keyed calibration for gaps in the existing twin or calibration review. The suite already has a twin and a LeRobot/Feetech driver. Defer another motor backend. |
| [robosuite](https://github.com/ARISE-Initiative/robosuite) | Reference for seeded resets and repeatable benchmark tasks. The existing MuJoCo SO-101 simulator can exercise the takeover and data loop. Defer a second simulator integration. |
| [Advantech Robotic Suite](https://github.com/ADVANTECH-Corp/Robotic-Suite) | Reference for aligned RGB-D block localization and frame transforms. A small offline localization or reprojection check could help validate the D435i stream and score placements. Defer a ROS 2 or Isaac ROS migration. |

**December milestone.** Demonstrate one supervised pick-and-place loop from policy attempt to human correction to reviewed export to a new checkpoint, with an MCAP replay showing both cameras, the arm, and the ownership transition. Start with short batches and measure turnaround time. If capture and evaluation are repeatable, try asynchronous training and an explicitly approved checkpoint swap between trials, with the baseline available for rollback. The LeRobot DAgger strategy supplies data collection. Continuous training and checkpoint promotion remain separate research work.

### December acceptance tests

1. **Handoff.** In simulation, request takeover while the policy has queued actions. Verify that pending policy commands are discarded and that the first accepted human command uses the synchronized leader pose. Resume explicitly from fresh observations. Check MCAP for the requested handoff, the actual ownership change, and the first accepted command from each owner. Exercise a stale leader or camera input during handoff and verify that the transition waits for valid input or enters the existing stop path.
2. **Correction export.** Follow one approved recovery from the selected MCAP ticks through to the exported camera frames, joint state, and human action. Inject a stale frame and a gap at takeover. Verify that playback marks both and export excludes any training window crossing either defect or the handoff boundary.
3. **Checkpoint evaluation.** Fine-tune on the original demonstrations plus approved corrections. Compare the candidate with the frozen ACT baseline on the targeted failure and on familiar placements. Keep the sealed test set for milestone evaluation. Log the elapsed time from saving a correction to evaluating the candidate. Approve promotion between trials and verify that rollback restores the selected baseline.

Save one short, known-good MCAP trial and a matching faulty fixture with documented timestamps, ownership boundaries, and expected export rows. Run both through offline replay and export after changes to the controller, viewer, or dataset tooling. This gives the team a repeatable way to detect alignment regressions between bench sessions.
