# Thor build releases

Thor runs the installed build for the whole operator session. Development, compilation, tests and staging take place outside the active Thor runtime. Never replace runtime source, UI assets, service configuration, or calibration while the operator is using the rig.

A numbered build carries its source revision, exact payload checksums, and expected baseline checksums. The installer verifies the package, checks that the robot is idle with confirmed torque off and any recording is finalized, then stops the managed services. The console shows progress and service journal output during shutdown. The installer moves the entire previous software directory to a backup before putting the fresh release in place. The recorder stores the build number in new MCAP metadata.

## Switch builds after the operator hands over the rig

1. Save the episode. Wait for the recorder to finalize and confirm the robot is idle and torque is off. Keep the physical cutoff available.
2. Install the staged build. Wait for the installer to finish before running any service start or model selection. The installer handles the SO-101 motor/API, recorder, camera, preview and dedicated simulator units.

   ```bash
   sudo roboinstall build 0007
   ```

3. Select Model 02 on that build. Check the printed build number and UI URL. Confirm the orchestrator and preflight pass before arming.

   ```bash
   sudo roboselect base -m 02
   ```

## First installer setup

The release archive contains the `0001` directory and both launcher files. Copy the archive to Thor and extract it into a new working directory. From that directory, as the Thor operator:

```bash
install -d "$HOME/.local/bin" "$HOME/.local/share/so101/builds"
cp -r -n 0001 "$HOME/.local/share/so101/builds/"
install -m 0755 roboinstall.py "$HOME/.local/bin/roboinstall"
sudo install -m 0755 -o root -g root roboinstall-system /usr/local/bin/roboinstall
```

The root launcher drops to the Thor operator before accessing staged files. Installer setup and staging leave the running build alone. Installation leaves the managed units stopped and preserves recordings, datasets, outputs, rig configuration and calibration. Model selection starts the real stack and preview again. Start the dedicated simulation service separately if needed.

The release bundle carries `roboinstall.py` separately from the runtime payload. When a release updates the installer, refresh the operator's `~/.local/bin/roboinstall` from that bundle before invoking the new installer. The root launcher continues to delegate to that file.

## Build 0001

[Clean release archive](../../.artifacts/releases/so101-thor-build-0001-clean.tar.gz) · SHA-256 `45c7a18197593570a884da958890e52ff2f0bbb024788730b807f349188a5040`

This package reassembles Thor's software from its inspected baseline plus the reviewed 0001 changes. It contains the persistent OBSBOT MCAP stream and both status topics, required task labels remembered in the current browser tab, Model 02 D405 JPEG quality 95, and local ACT loading for simulation evaluation. A dry install verified all 304 file hashes, removed an obsolete test file from the active tree, and preserved a calibration fixture. One inference loaded a real ACT checkpoint through the simulation adapter. The full closed-loop evaluation and post-install camera benchmark are pending. The release preserves the current physical calibration and joint limits.

## Build 0002

[Release archive](../../.artifacts/releases/so101-thor-build-0002.tar.gz) · SHA-256 `086474bcbd387392aec2d56edc0ce4ca97840ad9bc68ecc42ac0f95a104dc31a`

Installs over build 0001: the baseline checksums are build 0001's copies of the six replaced files. It is 0001's software tree plus these reviewed files (the manifest lists them under `overlay`) and a rebuilt UI:

- D405 camera controls use the sensor that streams color, so exposure and white balance can be set.
- `so101 mcap export-lerobot` turns accepted MCAP episodes into a LeRobot dataset, with `table`/`wrist` image keys, recorded crop and resize, an outcomes sidecar, an initial-state summary and a stats check. `so101 mcap stamp-checkpoint` records the crop beside trained weights.
- Policy rollout, real and simulated, applies the training crop and resize. It refuses a missing camera, a wrong source resolution or a shape mismatch before the policy sees a frame. The simulator renders each camera at its recorded size (up to 1920x1080).
- Episode review gating: a saved episode must be accepted or declined before the next recording. Episodes saved on build 0001 show "Not reviewed" in SoBrain and take one review there.
- SoTeleop keys: z start, x stop and save, c accept, v decline, b not sure (declined, "operator unsure"). Each key presses its button and does nothing when the button is disabled. Escape and H stay E-stop and Halt.
- SoBrain playback: panels keep the last data while refreshing, camera stills no longer blank at the end, the player no longer re-renders on every poll, and a briefly stale status no longer unloads the player.

A rehearsal installed the archive over an extracted copy of build 0001 with service control stubbed. It preserved `data/`, kept the previous tree as a backup, and the installed tree imported, created the app and listed the new commands. Real hardware, the D405 control change on Thor, browser rendering and a trained-policy rollout are not verified by this rehearsal.

## Build 0003

[Release archive](../../.artifacts/releases/so101-thor-build-0003.tar.gz) · SHA-256 `882c6065db86f5319af4aabb96cdb08e1ece046e9cb99da3ef3a6bd7a01740d5`

Installs over build 0002 (base checksums are 0002's copies of the six replaced files). It overlays `robot_manager.py`, `routers/robot.py` and `schemas.py` on 0002, with a rebuilt UI. Operator request, 2026-12-11:

- Robot status carries `home_ready`: true after a Home that finished at rest with torque-off confirmed and no fault, or after a read-only check that an idle, motors-off arm rests within 10° of the rest pose (`POST /api/robot/home/confirm`). It is false at service start, when any loop starts or control is armed, when a Home starts, and while E-stopped.
- SoTeleop has a Home button above Start Teleop. Start stays disabled until `home_ready`.
- Stop Teleop saves, Halts, then requests Home automatically (reason `auto Home after Stop`). A failed Halt never requests Home.
- While the arm homes, the review panel takes left-click = accept (confirms all three checks) and right-click = decline. Clicks on controls inside the panel, modified clicks and repeats are ignored. c, v and b still work.

The rehearsal installed it over an extracted 0002 with service control stubbed, kept `data/`, and confirmed `home_ready` false at start and true after the confirm route. Not verified in a browser or on the arm.

## Build 0004

[Release archive](../../.artifacts/releases/so101-thor-build-0004.tar.gz) · SHA-256 `e25166ceb5a37b4bbd31dc2a4544ffdd4bd0ca4503661bd20dc2c447df85e7e9`

Build 0004 added automatic MCAP review and review-aware LeRobot export. It is the baseline for the 0005 installer.

## Build 0005

[GitHub release](https://github.com/adnanabaig/so101-suite/releases/tag/thor-build-0005) · [Drive archive](https://drive.google.com/file/d/1QvY3FLARSKUnFjAg8f6iQQh6n3S1hLot/view) · [Drive checksum](https://drive.google.com/file/d/135oFTiiEZ9KckIS6beKL4g7ktViHKjVm/view) · [Local archive](../../.artifacts/releases/so101-thor-build-0005.tar.gz) · SHA-256 `7931cc70f21c647e01d084cb5472b239e4c5637c4c098ef00295175fc3d8cd47` · source `c8eda2f`

Build 0005 adds supervised CUDA ACT evaluation, per-trial MCAP capture, operator score and failure notes, and an explicit reset between trials. Configure `SO101_GPU_EVAL_PYTHON` to the installed CUDA environment's interpreter to expose the GPU runner. The runner requires an ACT checkpoint, an observable idle robot at Home, a live owning operator heartbeat, and a working MCAP recorder before starting a real trial. The lease client releases its lease at the end of a trial. It has no direct motor-bus access.

The build includes the Collapse convergence and Home recovery fixes, separate operator and automatic labels, the D435i twin viewpoint, the artifact manifest tool, repeatable `--task` selection for multi-batch exports, and opt-in aligned depth capture and export. Configure `SO101_RELAY_DEPTH=d405` for a separate bench validation before relying on depth during collection. Depth-trained policy execution and physical camera calibration are separate checks.

The G15 rehearsal installed over an extracted 0004 archive with service control stubbed, verified all 314 payload files, and preserved calibration, dataset and output fixtures. The installed SoTeleop page and Eval API returned HTTP 200 in mock mode, and the installed runtime passed the mock API smoke test. The single-rollout Models UI, automated eval scoring, D405 depth bench validation, and a supervised Thor CUDA eval remain open.

**Installed on Thor.** The release revision passed local `make ci` on Python 3.12, including 4,003 backend tests, all 86 coverage floors, 66 Thor-worker tests, 848 frontend tests, the npm audit, mock smoke, and the clean wheel install. The original candidate `e7d3d55` was held and preserved locally. The operator installed 0005. All 314 installed files matched the manifest, and Model 02 reported both camera feeds live with the recorder ready.

## Build 0006

[Local archive](../../.artifacts/releases/so101-thor-build-0006.tar.gz) · [Checksum file](../../.artifacts/releases/so101-thor-build-0006.sha256) · SHA-256 `fb15408713b959027f9e4f1d6813e916d9d0b4a908db10cb50473ebecb96a52f` · source `10b821d`

Model 02 matches D405 depth and RGB dimensions when `SO101_RELAY_DEPTH=d405` is enabled. The D405 skips SDK alignment only when the active profiles describe the same pixel rays and an identity transform. The relay adds `/depth-native.png`, an aligned uint16 Z16 snapshot. Multiply each nonzero sample by the response's `X-SO101-Depth-Scale-M` to get meters. The sequence and capture-time headers identify its RGB frame. The existing depth snapshot and MCAP recording retain millimeter units.

The Models page can launch one bounded CUDA ACT or SmolVLA rollout on Thor, with Stop available while the checkpoint loads. The runner requires fresh preflight, Home, confirmed torque off, a live operator heartbeat, and an idle MCAP recorder. Models and Eval share startup admission. Finalized diagnostic recordings open in SoBrain and stay out of the training export.

On the first supervised Thor check, verify the D405 RGB/depth pair opens, check the native depth scale and capture rate, and compare color-to-depth registration against a known target. The reported 0.1 mm value is the native sample increment. Top-flap targeting still needs camera-to-robot calibration and a physical error measurement.

**Verified and staged on Thor.** Full local CI passed 4,011 backend tests, all 86 coverage floors, 66 Thor-worker tests, 850 frontend tests, audit, mock smoke, and the clean wheel install. The 0005 → 0006 rehearsal verified 316 files and preserved its calibration, dataset, and output fixtures. Thor staging verified the transferred archive, 316 staged payload hashes, and six installed baseline hashes. Install with `sudo roboinstall build 0006` during the next idle, disarmed handover.

## Build 0007

[GitHub release](https://github.com/adnanabaig/so101-suite/releases/tag/thor-build-0007) · [Drive archive](https://drive.google.com/file/d/1hxSK1ivTkiE4TgrZ_EMbBfz4EoDafaNo/view) · [Drive checksum](https://drive.google.com/file/d/1m5EFhPgpmVsX8GdUp4b-2lZiQIBimzlC/view) · [Local archive](../../.artifacts/releases/so101-thor-build-0007.tar.gz) · [Checksum file](../../.artifacts/releases/so101-thor-build-0007.sha256) · SHA-256 `73ff85caf86a70d169754e03d928e7b75feac97bc6790d388341e366d4c3a148` · source `e886461`

Installs over build 0006: the baseline checksums are 0006's copies of the six replaced files. The overlay is eight reviewed source files, `scripts/roboselect.py` and a rebuilt UI. Operator requests of 2026-12-12 and 2026-12-13:

- SoTeleop fits one screen at every window size with no page scroll. A status board above the cameras cycles through every fault, warning, preflight, diagnostic and service note without a click. Clicking it opens the full panel with services, their recent journal lines and events. Every camera zooms with the scroll wheel and pans by dragging. The latest saved episode shows as a card with its thumbnail, task and "Watch now". The icSpring cameras and the duplicate calibration section are gone from SoTeleop.
- Tools → CV lab shows OpenCV pipelines on the live cameras: Canny edges, ArUco motor tags, the yellow cloth mask, a depth colour map and near-field. Each view reports its frame rate, timing and detections. It is read only (`GET /api/cv/*`, never the motor bus), runs at most six views at 15 fps each, and fetches one frame per request so Halt and E-stop keep their connections.
- SoTeleop offers a 30 Hz (default) or 60 Hz control rate for the next episode. `so101 mcap export-lerobot OUT --task TASK --fps 30` exports 30 Hz and 60 Hz episodes as one 30 Hz dataset after checking the source control sequence.
- The digital twin keeps the last usable encoder sample for 3 s in idle and teleop, so brief read failures no longer flash "Last known pose". This is display only.
- `roboinstall` and `roboselect` print each step and name the gate or device that blocked them. The installer's gates are unchanged.
- A failed Home or idle encoder check names the motor, reading and installed range. `SO101_HOME_GRIPPER_CLOSED_TOLERANCE_TICKS` (default 0) is opt-in; no configuration change ships.

This release updates the out-of-tree installer; the root launcher is unchanged. During the idle, disarmed handover, refresh the installer from the staged bundle, then install and select the model:

```bash
install -m 0755 ~/.local/share/so101/releases/0007/roboinstall.py ~/.local/bin/roboinstall
sudo roboinstall build 0007
sudo roboselect base -m 02
```

**Verified and staged on Thor.** Full `make ci` passed on the release revision `e886461` from a clean checkout: 4,041 backend tests (10 skipped, within budget), all 86 coverage floors, 66 Thor-worker tests, 859 frontend tests, no audit findings, the mock smoke test and the clean wheel install. The offline 0006 → 0007 rehearsal ran the bundled installer with service control stubbed. It refused a tampered baseline and an armed, recording rig without changing files. It installed and verified all 318 payload files, preserved calibration, recording, dataset and output fixtures, and kept 0006 as the backup. The installed tree then served the API, SoTeleop and the CV routes in mock mode, refused CV POSTs and exposed `--fps`. Thor staging verified the transferred archive, 318 staged payload hashes and the six installed baseline hashes while the operator kept running 0006. The staged build is at `~/.local/share/so101/builds/0007`, and the archive, checksum and installer are at `~/.local/share/so101/releases/0007/`.

**Installed on Thor.** Build 0007 was installed on 2026-12-13, and the suite service has run it since 20:48 PST with no restarts. Codex's post-install read-only check matched all 318 installed files to the manifest, showed Model 02 with the recorder ready and both task cameras at about 30 fps, automatic preflight passed, and the robot idle with torque off and no fault. A read-only check on 2026-12-15 confirmed the install record (`0007`, `e886461`), the refreshed installer (`fd8ab023…`, the bundled copy) and the 0006 backup in `before-build-0007`.

**Published.** The sanitized source snapshot is on GitHub `main` under tag `thor-build-0007`, a pre-release with the archive and checksum attached, and the archive and checksum are in the SO-101 Drive folder under `releases/`. The snapshot leaves out agent coordination files (`STATUS.md`, `codex.md`, the full `AGENTS.md`), the local bring-up notes, and the ggao50 D405 sources, which carry no redistribution licence.

Not yet verified: SoTeleop in a browser on Thor, 60 Hz on the arm (cycle and recorder completeness, camera skew), and CV lab depth views with `SO101_RELAY_DEPTH` enabled.

