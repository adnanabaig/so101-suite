# Start here: from a fresh clone to a reviewed robot episode

[Documentation home](README.md) · [Daily operations](operations/README.md)

This is the entry point for a new owner. Start with the software preview,
identify and configure your own hardware, establish calibration and stops,
then record and inspect one real demonstration. A successful installation
does not qualify an arm for motion. This repository is a development preview;
see the dated [validation report](validation/development-preview.md).

## What you are building

| Component | Job |
| --- | --- |
| Leader arm | Passive teaching input: you move it by hand during teleop |
| Follower arm | Powered manipulator, commanded through the Suite server |
| Suite dashboard and RobotManager | Operator controls, exclusive motor ownership, limits, stops and telemetry |
| Camera relays | Capture each camera once; share frames with the dashboard, viewers and recorder |
| MCAP recorder | Save explicit episodes/diagnostics with images, control samples and provenance |
| Recording drive | Store raw MCAPs; local metadata indexes episodes and recorder health |
| MuJoCo / encoder viewer | Physics simulation / rendering measured joints; these are different views |
| Foxglove | Optional inspection and recorded playback |
| Thor | Optional compute worker, qualified separately; the G15 remains the robot host |

An SO-101 has five arm joints and a gripper. Motor numbers are 1 shoulder pan,
2 shoulder lift, 3 elbow flex, 4 wrist flex, 5 wrist roll, 6 gripper. Encoder
ticks, joint angles, gripper percentages and camera coordinates are different
measurements. Repeated endpoint sweeps do not establish all their transforms.

## 1. Download and run without hardware

Use Python 3.12 or 3.13, Node 24 LTS, npm, Git and Make. Ubuntu 24.04 x86-64 is
the qualification target; the recorded G15 bench used Ubuntu 22.04.5. Other
platforms have unqualified paths. A GPU is useful for later training, but is
not required to inspect the mock dashboard.

```bash
git clone https://github.com/adnanabaig/so101-suite.git
cd so101-suite
make bootstrap
SO101_BACKEND=mock SO101_MOCK=1 \
  SO101_HOME="$PWD/.artifacts/mock-home" \
  SO101_DATA_DIR="$PWD/.artifacts/mock/data" \
  SO101_DATASETS_DIR="$PWD/.artifacts/mock/datasets" \
  SO101_OUTPUTS_DIR="$PWD/.artifacts/mock/outputs" \
  make suite
```

Open <http://127.0.0.1:8000/operate>. Expected result: a dashboard explicitly
showing mock hardware, with no real motor connection. Explore the controls
and simulation before connecting a powered arm. Stop this preview with Ctrl+C
before starting another server. Keep mock data separate from real evidence.

If a prerequisite is missing, install it before continuing. `make bootstrap`
installs project dependencies; it does not install your system Python or Node.
Use [installation details](install.md) for OS packages, drivers and the
alternative installed-application workflow. Do not mix that installation's
settings with a checkout accidentally: the commands below name the checkout
explicitly.

## 2. Assemble and identify your rig

You need an assembled leader/follower pair, USB servo adapters, supplies matched
to each arm's actual motor variant, a stable mounting surface, cameras for the
task and enough recording storage. Keep both motor supplies off while tracing
cables and establishing the workspace. Clamp the bases, clear the sweep, place
a padded mechanical catch beneath the follower and keep its power cutoff
reachable. Torque-off can let unsupported links drop.

Verify the labels on both arms and supplies. Do not infer the leader voltage
from the follower, or copy the bench's 12 V setting onto another motor variant.
For new/unconfigured motors, follow [hardware setup](hardware-setup.md) to
establish IDs/baud rate before calibration. `make setup-motors` prints the
upstream setup commands; inspect them and follow the one-motor-at-a-time
procedure. It is not a discovery or calibration command.

On Linux, inspect connected USB devices and stable names:

```bash
lsusb
ls -l /dev/serial/by-id/
ls -l /dev/v4l/by-id/
```

Trace or unplug one cable at a time to establish which serial adapter is the
leader and which is the follower. A missing directory usually means no matching
device is enumerated. Do not substitute a guessed `/dev/ttyACM0`: numbering can
change on reboot. Record the USB serial and arm role in your private rig notes.

Install hardware dependencies in this checkout:

```bash
make install-robot
```

For RealSense, additionally install the project's pinned extra and follow its
udev/USB instructions:

```bash
./.venv/bin/python -m pip install -e '.[realsense]'
```

See [RealSense setup](realsense.md). Choose a supported model/stream mode and
measure delivered frames. A color preview does not establish depth, IMU,
synchronization or camera-to-robot alignment.

## 3. Create your private configuration

Copy `.env.example` to `.env` only if `.env` does not already exist, then edit
it for this rig. Existing configuration should be reviewed and preserved.

```bash
cp -n .env.example .env
chmod 600 .env
pwd
```

Set these fields using your real device paths and the absolute checkout path
printed by `pwd`. The example values below are placeholders to replace:

```dotenv
SO101_MOCK=0
SO101_BACKEND=real
SO101_FOLLOWER_PORT=/dev/serial/by-id/YOUR_FOLLOWER_ADAPTER
SO101_LEADER_PORT=/dev/serial/by-id/YOUR_LEADER_ADAPTER
SO101_FOLLOWER_ID=my-suite-follower
SO101_LEADER_ID=my-suite-leader
SO101_HOME=/absolute/path/so101-suite/data/real-home
SO101_DATA_DIR=/absolute/path/so101-suite/data/real
SO101_DATASETS_DIR=/absolute/path/so101-suite/datasets/real
SO101_OUTPUTS_DIR=/absolute/path/so101-suite/outputs/real
SO101_HOST=127.0.0.1
SO101_PORT=8000
```

Also select `SO101_HEALTH_FOLLOWER_SUPPLY` and
`SO101_HEALTH_LEADER_SUPPLY` from the verified motor/supply labels, and configure
camera entries. `SO101_CAMERA_CAPTURE_MODE=shared` is the multi-service MCAP
workflow below; `direct` is the core native-camera workflow. Do not let both
workflows open the same cameras. `.env` values must contain real absolute paths;
do not assume a literal `$PWD` is expanded there.

The installed application can also read a data-folder `.env`. Environment
variables and a checkout `.env` can override it. Use `./.venv/bin/so101 info`
to inspect the effective backend, device identities and data location before
hardware operations. The checkout's root wrappers set their real data folder
to `data/real`; use that same layout for the workstation workflow.

Linux motor access requires current `dialout` membership and the shared
ownership namespace. The installer provisions these with confirmation. For
source-only setup, review these equivalent administrative steps:

```bash
sudo usermod -aG dialout "$USER"
sudo install -d -o root -g dialout -m 3770 \
  /var/lib/so101/device-ownership-v2 \
  /var/lib/so101/device-ownership-v2/locks \
  /var/lib/so101/device-ownership-v2/intent-events \
  /var/lib/so101/device-ownership-v2/intent-events/aliases
```

Log out and back in after a group change. These shared locks prevent competing
processes from controlling the same arm. Do not run the whole Suite as root or
relax device permissions to bypass a failed ownership check.

## 4. Configure the full camera/recording workstation

The checked-in `config/services/` units describe the example G15 bench: one
overview/OBSBOT relay, two icSpring relays and a D435i color relay. They contain
that bench's absolute checkout path, camera paths and RealSense serial. They
are templates to adapt, not a portable hardware autodetection result. The
current service overview expects those four feeds; a different camera count
requires an explicit service/capture configuration change.

Before running `./so101` on a fresh machine:

1. Build the UI with `make build-ui`.
2. In each file under `config/services/`, replace the example checkout path
   with your absolute checkout path. Review `WorkingDirectory`, Python paths,
   script paths and the recording profile path. Keep the non-reloading server.
3. Set each camera relay's `--device` to the stable path or RealSense serial
   you identified. Keep its assigned relay port consistent with the recorder
   and viewer. Confirm the overview device selection too.
4. Create the SDK environment and prepare viewer assets using the commands
   below. This is separate from the application `.venv`.
5. Create the ignored recording storage profile as described next.

```bash
./.venv/bin/python -m venv .artifacts/foxglove-venv
./.artifacts/foxglove-venv/bin/python -m pip install \
  -r config/visualization/requirements.txt
./.artifacts/foxglove-venv/bin/python -I scripts/prepare_foxglove_models.py
```

Mount the recording drive, then inspect its exact mount point and UUID:

```bash
findmnt -o TARGET,SOURCE,FSTYPE,UUID
df -h
```

Create `config/rigs/mcap-storage.local.json` with your actual values:

```json
{
  "output": "/your/mounted/drive/so101-suite/mcap",
  "state_dir": "/absolute/path/so101-suite/data/real/mcap",
  "required_mount": "/your/mounted/drive",
  "required_volume_uuid": "YOUR_VOLUME_UUID",
  "min_free_gib": 50
}
```

This profile stays out of Git. It prevents a missing/wrong/full recording drive
from silently redirecting data onto the internal disk. Choose a reserve your
drive can satisfy. The drive is primary storage, not a backup; see
[storage and recovery](operations/mcap-storage.md). Do not copy SigmaDrive's UUID onto
another volume. Upload is disabled until a destination and data are selected.

For a smaller/core-only setup, use the installed application/native recording
workflow in [hardware setup](hardware-setup.md) instead of claiming these
four-camera service templates fit your rig unchanged. The integrated MCAP
episode workflow requires its recorder and shared capture services.

## 5. Establish calibration and a rest pose

Power the arms only after the physical setup, supply identities and cable
mapping have been confirmed. Stop the motor server before standalone
calibration; no other process may own its buses. Starting the dashboard does
not calibrate a newly assembled arm.

The standard manual flow is:

```bash
./.venv/bin/so101 calibrate follower
./.venv/bin/so101 calibrate leader
./.venv/bin/so101 rest-pose record
```

Follow every physical confirmation and printed phase. Calibration disables
torque, captures a midpoint and samples gentle manual travel. Do not force
mechanical stops or wind wrist cables. Capture rest only after calibration,
with the arm supported and hands clear, and require no clamping warning.

For repeated joint-by-joint evidence, the resumable workflow is:

```bash
./calibrate-arm-manual --arm follower --validations 5
./calibrate-arm-manual --arm leader --validations 5
```

Each arm prints a session folder. A new reference plus five validations is
six accepted sweeps per joint. These tools save recipes and restore original
registers; they do not install full-arm calibration. Review and install each
completed session separately, using its printed path:

```bash
./install-arm-calibration --arm follower --session 'FOLLOWER_SESSION_PATH'
./install-arm-calibration --arm leader --session 'LEADER_SESSION_PATH'
./verify-arm-manual --arm follower --source 'FOLLOWER_SESSION_PATH'
./verify-arm-manual --arm leader --source 'LEADER_SESSION_PATH'
```

Four further accepted verification sweeps bring the evidence to ten per joint.
Resume using the printed session/resume arguments rather than restarting passed
joints. The standard flow and evidence workflow are alternatives; do not rerun
one over an installed reference casually. `calibrate-leader` is a convenience
wrapper for the confirmed 12 V bench and should not be assumed to fit every kit.

Ten sweeps support repeatability and observed min/max; they do not make hard
stops exact or prove a geometric zero. Compare joint directions/poses with the
encoder model. An out-of-range or contradictory result remains a failed check
even if earlier sweeps passed. Preserve it for investigation. Physical automatic
end-stop calibration is not qualified.

## 6. Start the dashboard and all configured services

After configuring your own service templates and mounting storage:

```bash
./so101
```

Keep that terminal open. It starts the services, opens Operate and owns the
foreground session until shutdown. From a second terminal in the checkout:

```bash
./so101 status
```

| Surface | Address / expected state |
| --- | --- |
| Operate | <http://127.0.0.1:8000/operate>; real backend, initially disarmed |
| Overview camera | Port 8765; fresh image and measured frame rate |
| Camera 1 / camera 2 | Ports 8768 / 8769; fresh images |
| D435i color relay | Port 8770; fresh RGB image; depth is a separate qualification |
| Foxglove publisher / model assets | `ws://127.0.0.1:8766` / HTTP port 8767 |
| MCAP recorder | Ready, healthy, waiting for an explicit activity |

Ready software does not mean connected/qualified motors. Keep the API on
loopback for this local workflow. The state after a restart may contain an
E-stop or fault; resolve its cause before deliberate recovery. A restart never
clears the safety latch for you.

If you want background services rather than terminal lifecycle management,
`./so101 up` starts them and `./so101 status` inspects them. The foreground
command is the recommended daily entry point. See [session shutdown](operations/suite-session.md).

## 7. Preflight, stops and the first real episode

Open **Diagnostics → Hardware preflight → Run preflight** while the robot is
idle, disarmed and torque is off. The dashboard checks both arms and saves
the report. Review the device identities, calibration, supply profiles, health,
cameras and rest target. Every required check must pass before motion.

In **Operate**, expand **Preflight** below the teleop buttons to see the saved
report or follow the link back to Diagnostics. Use **Refresh report** to reload
the result immediately. For terminal use with the same real profile, run:

```bash
./so101 preflight --require-hardware
```

The CLI asks the idle server to lend bus access when the dashboard is running.

Before data collection or rollout, complete the operator HIL groups in this
order through the running server:

```bash
./.venv/bin/so101 hil run --operator 'YOUR_NAME' --group gate
./.venv/bin/so101 hil run --operator 'YOUR_NAME' --group stop
./.venv/bin/so101 hil run --operator 'YOUR_NAME' --group verification
```

Proceed only after the prior group passed. These are guided physical tests,
including power/stop scenarios; read [hardware bring-up](bring-up.md) before
running them and follow its cutoff/catch arrangements. The runner observes;
the operator performs the physical actions. Full software CI is a separate
required qualification gate, and currently has published unresolved failures.

Then qualify one simple, supervised demonstration before collecting ten:

1. Compare the physical pose and directions with **Calibration & pose checks**.
2. Confirm live camera views, a ready recorder and the correct task label.
3. Press **Start Teleop**. Wait for **Episode recording** before demonstrating.
4. Make a short, slow, bounded movement with pauses; press **Stop Teleop**.
5. Review camera playback, desired/accepted/measured joint values, clipping,
   health and capture timing. Mark the outcome and retain failed evidence.

The real integrated workflow automatically starts/saves its MCAP episode with
teleop. Previewing cameras does not record idle video. MCAP episodes are not
automatically approved LeRobot training datasets. See the
[ten-episode acceptance guide](operations/ten-episode-session.md) for review/export and
timing requirements. Train or run a policy only after its dataset and hardware
gates pass. Autonomous pick-and-place remains an experimental goal.

## 8. Know the stops and shut down

| Action | Meaning |
| --- | --- |
| Halt / H | Stop movement and hold with torque; the existing hold timer later requests rest descent |
| Collapse | Bounded descent toward the verified saved rest, then torque off; not a collision-free route from arbitrary poses |
| E-stop / Escape | Request immediate torque-off and latch; unsupported links can fall |
| Physical cutoff | Operator power stop when software cannot act or confirm state |

In the foreground launch terminal, press Ctrl+C once and let the stop/shutdown
sequence finish. It requests Halt, leaves the manager running through its
bounded hold/rest transition, then stops workers after confirmed torque off.
A second Ctrl+C requests E-stop escalation; it is not a normal exit shortcut.
Do not unplug storage until recording has closed and the volume is ejected.

`./so101 down` is available for background services after the operator stop
has finished and torque off is confirmed. Killing a process is not a physical
power cutoff. See [stop semantics](control-plane-safety.md).

## Troubleshooting by symptom

| Symptom | Inspect / next action |
| --- | --- |
| Dashboard does not open | `./so101 status`; port 8000 and motor service journal; ensure UI was built |
| Wrong Python or imports from ROS | Use the checkout `.venv`; clear inherited `PYTHONPATH`/`LEROBOT_HOME`; do not reinstall into unrelated environments |
| Missing arms | `lsusb` and `/dev/serial/by-id/`; check data cables, verified roles and current dialout membership |
| Bus owned / server running | Stop the owning session safely before standalone calibration; never bypass its lock |
| Supply fault | Check actual motor/supply labels and the selected health profile; do not widen thresholds to clear a fault |
| Camera service offline | Check its stable device/serial and exclusive capture owner; inspect that unit's journal |
| Requested 30 fps, delivered fewer | Inspect actual format/exposure/USB/timing; keep the lower measured rate visible |
| Recorder blocked | Mount the configured UUID, check reserve and local profile; then restart only the recorder |
| Model differs from arm | Check motor mapping, signs and geometric reference; do not hide it by rotating a viewer or widening limits |
| Wrist-roll dead zone | Compare desired/accepted/measured values and clipping; keep cable limits and investigate the reference |
| Need detailed logs | `journalctl --user -u so101-motor.service -n 80 --no-pager`; substitute the affected unit |

## Optional Thor and the current G15 bench

Use [Thor setup](learning/thor-setup.md) to establish a private link, collect runtime
facts and qualify a workload. Thor is optional; it does not own the motor buses
or replace the G15 stop controller.

On the already configured G15, the daily commands are simply:

```bash
cd /home/adnan/so101-suite
./so101
```

In another terminal: `./so101 status`. The public repository does not contain
that machine's `.env`, storage profile or calibration data. Its passed follower
sweeps and historical preflight do not qualify a newly downloaded kit. The
[G15 report](validation/g15.md) records its unresolved wrist-roll/reference,
camera-rate and physical qualification work separately from this runbook.
