# Optional Thor compute: connection and qualification

[Learning guide](README.md)

Use the G15 for motor ownership, control, stops, capture and operator sessions.
Use Thor first as an offline compute worker for validated datasets and measured
training/processing workloads. The checked-in [worker pack](../../thor-worker/README.md)
currently collects qualification evidence; it does not yet supply a complete
locked training runtime or authorize remote arm-action proposals.

## First login after a clean flash

1. Boot Thor normally with a keyboard and a monitor attached to Thor's HDMI or
   DisplayPort output. Finish the first boot Ubuntu setup and create a local
   administrator account. `adnan` is a
   suggested username for this rig. Choose a password and keep it in your
   password manager. If setup has already run, sign in with the account you
   created and use `whoami` to confirm its username. The previous image's
   credentials do not carry over after an erase.
2. Check the SSH service from Thor's local console. If OpenSSH Server is
   missing, connect Thor to the Internet temporarily to install the package.
   Then enable the service and note the public host key fingerprint.

   ```bash
   whoami
   sudo systemctl status ssh --no-pager
   # Run only when openssh-server is absent.
   sudo apt install openssh-server
   sudo systemctl enable --now ssh
   ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
   ```

3. From the G15, connect over the USB data link. Substitute your actual Thor
   username if you chose a different one. Compare the fingerprint shown by
   SSH with what the Thor console printed before accepting the connection.

   ```bash
   ping -c 3 192.168.55.1
   ssh adnan@192.168.55.1
   ```

   A clean flash can change the SSH host key. If SSH warns about a changed
   key, compare the new fingerprint with the Thor console first. Once it
   matches, remove the old entry with `ssh-keygen -R 192.168.55.1` and retry.
   A refusal on port 22 while ping works means the network path is up. Check
   the SSH service and whether first boot setup is complete on Thor.

4. After the first successful login, copy a G15 public key if you want key
   login. Create the key with `ssh-keygen -t ed25519` if you do not already
   have one. Keep the private key on the G15.

   ```bash
   ssh-copy-id -i ~/.ssh/id_ed25519.pub adnan@192.168.55.1
   ssh -o BatchMode=yes adnan@192.168.55.1 'hostname; uname -m'
   ```

NVIDIA documents account creation in the [Thor quick start](https://docs.nvidia.com/jetson/agx-thor-devkit/user-guide/latest/quick_start.html)
and serial console setup under [headless first boot](https://docs.nvidia.com/jetson/archives/r39.2/DeveloperGuide/SD/FlashingSupportJetsonThor.html).

## Choose a connection

| Connection | What to expect |
| --- | --- |
| Thor USB-C device-mode port to G15 data-capable USB | A USB network interface on the G15; the usual Jetson address is `192.168.55.1` |
| Thor RJ45 to Ethernet cable to G15 USB-C Ethernet adapter | A dedicated wired link; it needs its own addresses or an existing DHCP network |
| Both computers on the same trusted LAN | Use Thor's actual LAN address, not the USB address |

Thor's USB-C host/device roles and the separate debug connector matter. Consult
the [NVIDIA connector layout](https://docs.nvidia.com/jetson/agx-thor-devkit/user-guide/latest/hardware_layout.html).
Keep the board normally booted; recovery/flashing is not a networking setup
step. The [NVIDIA SSH discussion](https://forums.developer.nvidia.com/t/how-to-ssh-to-jetson-thor/355021)
explains USB virtual networking versus ordinary Ethernet.

On the G15, inspect before attempting SSH:

```bash
ip -brief address
ip route get 192.168.55.1
lsusb
```

For a working USB connection, the route should use the USB network interface.
If it goes through Wi-Fi's default gateway and there is no Jetson USB device,
the USB network link has not been established. Check the data cable, device-mode
port and boot state before changing SSH configuration.

For the robot devices, identify the motor adapters with `ls /dev/serial/by-id`
and the cameras with `lsusb -t`. Put high bandwidth cameras on a USB 3 link.
The serial adapters can share a USB 2 hub and the arms use their own motor
supplies. If a hub disappears through USB-C, check the same hub on a known
working USB-A port. Seeing both motor adapters there isolates the issue to the
USB-C path. This bench verified both cameras together on the two USB-A ports
and both motors together through the hub on USB-A in separate tests. Verify
the final topology with all four devices connected before moving the arm.

### USB-C host mode on Jetson Linux R39.2.2

NVIDIA lists a USB-C enumeration issue on the Thor recovery port. Check the
role with `cat /sys/class/usb_role/usb2-0-role-switch/role`. This bench reported
`device` while the USB-A cameras worked and a hub on the USB-C recovery port
was absent. [NVIDIA release notes, issue 5251623](https://docs.nvidia.com/jetson/archives/r39.2.2/ReleaseNotes/Jetson_Linux_Release_Notes_r39.2.2.pdf#page=7)

Use a Wi-Fi, Ethernet, or local terminal session. Leave the power supply
connected. Unplug the data hub from the USB-C recovery port beside HDMI.
Run the first command, plug the hub into that port, then run the second.

```bash
printf 'none\n' | sudo tee /sys/class/usb_role/usb2-0-role-switch/role
# Plug the hub into the USB-C recovery port here.
printf 'host\n' | sudo tee /sys/class/usb_role/usb2-0-role-switch/role
lsusb
```

Check `ls /dev/serial/by-id` for both adapters. This switches the port's data
role for the running system. Check the role again after reboot. For USB gadget
access from the G15, restore `device` from a local or LAN session.

### Restore host mode automatically at boot

Thor's R39.2.2 recovery port returned to `device` after a power cycle. The
SO-101 boot unit reapplies host mode after NVIDIA's USB device setup. Install
it once from a local terminal or an SSH session over Wi-Fi or Ethernet. Stop
the robot service while it is idle and torque off before applying the role.

```bash
sudo install -m 0644 ~/so101-thor-smoke/runtime/so101-thor-usb-host.service \
  /etc/systemd/system/so101-thor-usb-host.service
sudo systemctl enable --now so101-thor-usb-host.service
systemctl status so101-thor-usb-host.service
ls /dev/serial/by-id
```

The source unit lives in [the repository](../../config/services/so101-thor-usb-host.service).
Verify that the motor adapters appear with the hub left connected, then run the
same check after a reboot. If the role reports `host` and the adapters are still
absent, use the manual replug sequence above. Disable the automatic role change
with `sudo systemctl disable --now so101-thor-usb-host.service`. To restore USB
gadget networking immediately, switch back to `device` from a LAN or local
terminal after stopping the robot service.

For Ethernet, check the adapter and cable link using
`nmcli device status` and `ip -brief address`. Connecting two Ethernet interfaces
directly does not guarantee either provides DHCP. Keep Wi-Fi's default route
for Internet access; the private wired link need not become the default route.

For everyday access through the router, find Thor's Wi-Fi address with
`ip -brief -4 address` on Thor. Test it from the G15 before unplugging the USB
data cable. If you already verified the same Thor host key over USB, SSH can
reuse that identity at the new address. Substitute your username, current
Wi-Fi address, and the private key path you use for Thor.

```bash
ssh -i ~/.ssh/so101_thor_ed25519 -o HostKeyAlias=192.168.55.1 THOR_USER@THOR_WIFI_IP
```

The G15 can be wired to the router while Thor uses Wi-Fi. The two computers
need to be able to reach each other on the local network. The router can
assign Thor a different address after a reboot. Find the new address on Thor
or in the router's device list.

If both ends need static addresses, choose an unused subnet. For example, if
`192.168.56.0/24` is not already routed on either computer, use Thor
`192.168.56.1/24` and G15 `192.168.56.2/24`, without a gateway or DNS on that
link. Configure the specific wired interface in each computer's network settings;
do not apply those values to Wi-Fi or copy the example onto an existing subnet.
Use a monitor/local terminal on Thor for its first network setup if SSH is not
reachable yet. Internet sharing and public port forwarding are not required.

## Verify the host, then inventory it

Find Thor's actual username and address from its local session. From the G15:

```bash
ping -c 3 THOR_IP
ssh THOR_USER@THOR_IP
```

Replace those placeholders. Verify the SSH host fingerprint against Thor's
local console before accepting a first connection; do not disable host-key
checking. On Thor the public fingerprint can be read with:

```bash
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

On Thor, clone the public source and select the same reviewed commit used for
the G15 experiment. Do not transfer the laptop's private `.env`, robot data,
credentials or entire working directory as a setup shortcut. In that checkout:

```bash
cd thor-worker
bash collect-host-facts.sh > host-facts.txt
python3 scripts/runtime_probe.py \
  --source-commit "$(git rev-parse HEAD)" \
  --container-image HOST-NATIVE \
  --output compatibility.json
python3 scripts/dependency_probe.py --print-command
```

These inventory/probe steps do not install training dependencies, open motor
buses or prove acceleration. Collect the actual SKU, architecture, JetPack/L4T,
Python, CUDA and library availability before choosing an image. The G15's
x86-64 wheels cannot simply be copied into an ARM64 runtime.

## First useful work, and the promotion gate

Start with one reviewed dataset bundle. Create and verify its manifest before
transfer, copy it into a new staging directory on Thor, verify it again and
retain dataset, source and checkpoint hashes. Only selected artifacts move
between machines; raw recording storage remains on the configured recording
drive. See the worker's [artifact round-trip instructions](../../thor-worker/README.md#immutable-artifact-round-trip).

The next engineering steps are to lock an appropriate NVIDIA image and ARM64
wheelhouse, validate correctness on a shared small workload, compare G15/Thor
throughput and perform the defined thermal/memory soak. The current pack's
placeholder image and qualification-only runtime cannot pass the benchmark
promotion gate; do not relabel them as production-ready.

Training, dataset processing and synthetic inference are candidate workloads,
not measured wins yet. Remote inference that proposes arm actions needs a
separate bounded latency/freshness/failure contract and remains outside the
current worker scope. Loss of Thor must leave local stops and G15 operation
available. See [worker scope](../../thor-worker/SCOPE.md) and
[security boundaries](../../thor-worker/SECURITY.md).

## Qualify Thor before moving the robot connections

Moving the arms and cameras to Thor is a separate host migration from setting
up the batch worker. The G15 is the current qualified robot host. Keep the rig
on it through these first two checks:

1. Confirm password or key login, `uname -m`, `/etc/os-release`, and
   `dpkg-query -W nvidia-l4t-core nvidia-jetpack`. A clean BSP flash may need
   additional SDK packages. Treat the package inventory and a GPU smoke test
   as separate evidence.
2. Build the intended SO-101 revision on native ARM64 with its supported
   Python environment. Verify LeRobot, MuJoCo, the Feetech adapter and
   RealSense dependencies. The current RealSense pin is `>=2.56.4,<2.57.0`.
   PyPI's [2.56.4 files](https://pypi.org/project/pyrealsense2/2.56.4.9191/#files)
   and [2.56.5 files](https://pypi.org/project/pyrealsense2/2.56.5.9235/#files)
   have no Linux ARM64 wheel for the suite's Python 3.12 or 3.13. Qualify a
   build of the pinned SDK or a reviewed pin update before connecting the
   cameras. Bring up the dashboard and verify the record and
   replay path with the mock or simulation backend. Check systemd start,
   status and shutdown without arms attached. The batch worker container does
   not include the control plane.
3. After that software check, schedule a powered-off transfer. Stage Thor's
   own rig configuration, device ownership rules, calibration references and
   recording storage, then attach and identify each device. Run the hardware
   preflight, verify both camera streams and record a supervised test MCAP.
   Confirm that local stop behavior works before relying on Thor for teleop.
   Keep the working G15 setup available for rollback.

## Start the migrated dashboard after a power cycle

On the G15, open an SSH session with a local dashboard tunnel. Use the
current Thor Wi-Fi address and your configured Thor username and key.

```bash
ssh -i ~/.ssh/so101_thor_ed25519 -o HostKeyAlias=192.168.55.1 \
  -L 127.0.0.1:18000:127.0.0.1:8000 THOR_USER@THOR_WIFI_IP
```

On Thor, check that both adapters have returned. If they are absent after
reboot and the USB-C role reads `device`, check the USB host boot service
above. Select the installed physical model from the SSH session.

```bash
ls /dev/serial/by-id
roboselect base -m 01
systemctl --user status so101-thor.service so101-thor-table.service so101-thor-wrist.service
```

Use `~/.local/bin/roboselect` if the command is not yet on your shell's `PATH`.
To support `sudo roboselect base -m 01`, install the system launcher on Thor
from a copy of `config/services/roboselect-system`:

```bash
sudo install -o root -g root -m 0755 ./roboselect-system /usr/local/bin/roboselect
sudo roboselect base -m 01
```

The system launcher drops back to the signed-in operator before running the
existing selector and talking to the operator's systemd user services.

`roboselect` checks the installed software version, detects the cameras
expected for the selected model, and brings up the dashboard and recorder.
Selecting the current model again restarts the dashboard, both camera relays,
and the recorder when the rig is idle and disarmed.
The camera relays repeat device detection whenever their services start.

| Model | Follower hardware | Table camera | Wrist camera |
| --- | --- | --- | --- |
| `01` | Stock SO-101 | D435i | icSpring USB |
| `02` | Stock SO-101 | D435i | D405 |
| `03` | Norma gripper | D435i | D405 |

Allocate a new model number for a different installed hardware combination.
Models 01 and 02 use the stock follower calibration and rest pose. Model 03
keeps the separate Norma follower calibration and run state. After switching
hardware, verify the calibration, physical travel, and recorded rest pose
before arming. MCAP segments include the model number and software version.

While the SSH session stays open, use [Thor's dashboard](http://127.0.0.1:18000/operate)
in the G15 browser. Verify both views, run preflight, and check the displayed
idle and torque-off state. Start motion only after the physical setup is ready
and you are at the rig. When both arms are idle and disarmed, stop the service
with `systemctl --user stop so101-thor.service` before powering Thor down.

The recorder is a separate user unit, `so101-thor-recording.service`. On the
current Thor rig it writes to `~/so101-thor-smoke/runtime/recordings` on
the internal NVMe SSD and reserves 50 GiB of free space. Start it from the
same SSH session and check that it is ready.

```bash
systemctl --user start so101-thor-recording.service
systemctl --user status so101-thor-recording.service
curl --fail --silent --show-error http://127.0.0.1:8000/api/mcap/status
```

In the dashboard, confirm MCAP is ready before starting the first supervised
episode. After stopping the episode, confirm it appears in SoBrain and opens
for playback.

## Run MuJoCo separately on Thor

The Thor simulation service uses a separate loopback port and stores simulation
data, datasets, and output in `~/so101-thor-smoke/sim-runtime`.

```bash
systemctl --user start so101-thor-sim.service
~/so101-thor-smoke/sim-runtime/thor-sim sim info --json
~/so101-thor-smoke/sim-runtime/thor-sim sim eval --policy expert --episodes 20 --seed 1000
```

Forward G15 port 18001 to Thor port 8001 over SSH, then open the
[simulation workspace](http://127.0.0.1:18001/simulation). See the
[Thor simulation and perception pilot](../validation/thor-mujoco-pilot.md)
for the measured baseline.

## Check or adjust follower wrist calibration

From a Thor SSH session, inspect the arm while the dashboard is idle.

```bash
wrist="$HOME/so101-thor-smoke/runtime/wrist-calibration"
"$wrist" inspect
```

The table shows all six motors' reported encoder ticks, uncompensated ticks
(reported position plus the homing offset), native min and max, offset, and
torque. If the wrist's original indexing is uncertain, check the physical
alignment and cable travel before using the table to pick endpoints. Take
readings at each safe end with the arm supported and torque off.

For an adjustment, stop the dashboard first with
`systemctl --user stop so101-thor.service`. Support the follower and manually
hold the wrist in its desired neutral orientation for `home`. Choose one mode.

| Command | Result |
| --- | --- |
| `"$wrist" home` | Preview the homing offset and translate the existing permitted travel into the new frame. |
| `"$wrist" limits MIN MAX` | Preview measured software limits in current **reported** ticks, keeping the offset. |
| `"$wrist" home --raw-limits MIN MAX` | Preview homing and measured software limits together, using **uncompensated** endpoint ticks. |

Add `--apply` to the chosen command to save an accepted preview. It checks torque
and reads back the changed register and files. Backups and the transaction
record are saved under `runtime/data/wrist_calibration_adjustments/`. The
wrist's native motor limits stay 0–4095. The Suite enforces the measured
software limits within its conservative bounds. The tool refuses a neutral or
range that cannot fit in the encoder frame.

An offset change invalidates the follower's saved rest pose reference. Record
and check a new supported rest pose before arming. Restart the dashboard and
recorder and rerun preflight before a supervised jog or episode.

Return to [the bring-up guide](../start-here.md) to qualify teleop and one real
episode before starting a large training campaign.
