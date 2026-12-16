# G15 phase 1 audit

[Validation index](README.md) · [Research whiteboard](../plans/research-whiteboard.md) · [G15 bench evidence](g15.md)

Read-only review of SO-101 `v0.2.2rc5` on December 9, 2026. The local checkout
was `ui/restyle-pr0-primitives` at `76b253b` with ongoing working changes.
Codex checked the source and ran software checks. Antigravity synthesized
the supplied evidence and recommended an execution order. Real arms and physical
cameras were outside the test scope.

## Environment and checks

| Check | Result |
| --- | --- |
| Antigravity | CLI `1.5.27`, DeepMind `robotics` plugin `0.1.14` enabled with 19 skills and three rules. Eight upstream MuJoCo skills installed for Antigravity. |
| Backend | Python `3.12.13`, LeRobot `0.6.1`, MuJoCo `3.16.0`. The suite documentation cites the earlier MuJoCo `3.14` validation. The package allows MuJoCo `>=3.3,<4`. |
| Frontend | The shell uses Node `22.23.3`. The required Node 24 toolchain is available as `24.22.0`. |
| Lint | The initial run found two E501 errors in the MCAP reviewer and its test. After the line breaks were fixed, `make lint` passed Ruff, the format check, and mypy. |
| Backend pytest baseline | 3,778 passed, 55 failed, 9 skipped, and 23 subtests passed. This run predates the malformed FPS fix. Some child processes inherited the G15's ROS Python path, so this count describes the local run. |
| Targeted regression and smoke | 59 episode review and service lifecycle tests passed. After fixing invalid FPS handling and isolating two subprocess test fixtures from workstation settings, 130 data, configuration, Makefile, and health tests passed with the inherited ROS Python path unset. The throwaway mock API smoke passed through stops, health polling, and collapse to rest. |
| MuJoCo graphics | Linux EGL rendered one 640 × 480 RGB frame from each of `front` and `wrist_cam` in the stock `pick_place` scene. The render used simulated cameras and the default seed. |

The largest individual failure groups were sim demo manifests (6), evaluation
gates (4), script contracts (4), and standalone bus ownership (4). Three
hardware adapter tests still use fakes that lack the current torque read-back
or calibration signatures. Review each failure against the current contract
before changing fixtures. The G15's ROS path can reach subprocesses even when
the parent Python uses isolated mode, so repeat the affected checks with that
path unset. This audit ran no full CI, wheel, hardware-in-loop, or Ubuntu 24.04
qualification.

The exact malformed FPS test also failed on both Python versions in the saved
public CI logs. It now passes on the G15. The two subprocess fixture fixes
address workstation `.env` exposure. The full post-change failure count remains
to be established on a clean checkout.

## Continuous checks

The local [workflow](../../.github/workflows/ci.yml) now schedules the full
software pipeline weekly on the default branch, in addition to pull requests,
configured pushes, and manual runs. Backend coverage and Thor host tests run
after dependency installation even when an earlier check fails. Failures still
fail the job. The hosted changes take effect once merged into the default
branch. These jobs use mock and simulation and have no robot deployment step.

The isolated candidate from public `main` passed lint, 66 Thor host tests,
and the mock HTTP smoke test. Node 24 exposed an inconsistent camera status
fixture. After correcting it, all 769 frontend tests, the build, and the
dependency audit passed. The first backend coverage run was interrupted near
completion by the workstation restart, so its partial output is not a baseline.

The renderer fix binds the owning OpenGL context before deleting scene
resources. Its regression reproduced corrupted frames under GLFW before the
fix, and the combined renderer and engine tests passed under GLFW and EGL
afterward. Dataset discovery now handles overflowing counters in native and
interrupted manifests, with four cases reproduced before the fix and verified
afterward. The simulation layout checks now read both native LeRobot and
fallback manifests. Antigravity passed 118 focused tests in each environment,
and the integrated candidate passed 106 simulation and dataset checks in each
format. The
separate ownership and standalone fixture runs passed 207 and 246 cases.
The second coverage attempt terminated before the summary. The following
run under a transient systemd user unit was interrupted by another G15 restart
at 51%. The candidate and partial test logs are saved locally. The hosted
rollout awaits review and a complete coverage run.

## Process ownership

- The [service launcher](../../scripts/service_suite.py) asks the G15 user
  systemd to manage the motor API, camera relays, recorder, and visualization.
  [Foreground shutdown](../../scripts/suite_session.py) uses the motor API's
  stop paths and requires torque read-back before it stops the motor service.
- [RobotManager](../../src/so101/services/robot_manager.py) owns the physical
  runtime motor buses and applies the existing arbitration, watchdog, joint
  limits, and stop contracts. [Standalone access](../../src/so101/bringup/standalone.py)
  gates calibration and diagnostic bus access. Current code refuses real
  standalone motion for teleop, recording, replay, rollout, and evaluation.
- The local [camera relay](../../scripts/arm_camera.py) publishes RealSense
  color. The [native RealSense adapter](../../src/so101/hardware/realsense.py)
  already configures optional depth and alignment to color. Verify what
  reaches production MCAP, its units and timestamps, and its transform to
  the robot before extending the capture path. [Recording guide](../operations/mcap-storage.md)
- [Simulation](../simulation.md) and [learning](../learning.md) run through
  the existing mock and MuJoCo backends. The [Thor worker](../../thor-worker/SCOPE.md)
  is for batch work and cannot directly operate the rig under its current scope.

## Execution order

1. **A · Software first.** Reproduce and group failing tests, prioritize motor
   ownership, stop/read-back, recording/export, and simulation contracts that
   affect the pilot, then run full CI on a clean snapshot with Node 24. Fix
   underlying regressions or update demonstrably stale fixtures. Maintain
   the coverage floors, skip budget, and sample evidence.
2. **B · Rehearse the pilot in parallel.** Use saved captures and simulation to
   check camera and control timing, export one synthetic RGB episode, load
   a training batch, and test rejection of missing or stale frames and
   unmatched actions. Existing alignment code and scope come first.
3. **C · Real rig after reassembly.** Complete Norma and D405 fit, verify cables,
   joint correspondence, new jaw calibration, and rest clearance, and run
   fresh preflight and supervised stop checks. Resolve the leader wrist-roll
   `4201`-tick observation within the intended operating envelope before full
   leader-driven capture. Save one clean dual-camera motion MCAP before the
   15–20 demonstration ACT learning pilot. The historical follower shoulder
   rest reading of `−105.05°` was superseded by the `−98.99°` rest pose and
   October 27 preflight. The assembled Norma rig needs its own verification.
4. **B · Depth and rig-specific simulation.** Once camera positions are stable,
   measure intrinsics/extrinsics, prove metric depth and timestamps through a
   bounded recording, and match the MuJoCo tabletop and cameras. Keep this
   follow-on work outside the RGB pilot critical path.
