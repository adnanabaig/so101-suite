# Run the Suite while you use it

[Operations guide](README.md)

From the Suite checkout:

```bash
./so101
```

This starts the Suite, opens SoTeleop, and stays in that terminal until shutdown.
It does not arm motors or reset safety latches. Only one foreground session can
own the services at a time. The existing `up`, `down`, `restart`, and `status`
commands remain available. Run `./so101 session --open` to select this mode
explicitly. The `./` selects the launcher in this checkout.

The suite target starts four groups: the motor API, `so101-camera.service`,
`so101-visualization.service`, and the MCAP recorder. Individual camera relays
keep their own health and journals. Visualization groups Foxglove and the
local CAD review browser when review files are available.

```bash
systemctl --user status so101-camera.service so101-visualization.service
journalctl --user -u so101-d405.service -u so101-realsense.service -b
```

Restart camera workers while capture is idle. Use `./so101 restart` for a
suite restart guarded by the motor and recorder status.

## Startup checks

The terminal reports each user systemd service as it starts or changes state.
It opens SoTeleop when the motor API answers, even while the camera or recorder
is coming up. The launcher runs real preflight through the server and prints
the checks that need attention. A silent arm may indicate power, cabling or
motor identification. A silent API indicates a separate software problem and
leaves torque state unknown.

```bash
./so101 status
./so101 status --json
./so101 camanalyze
./so101 camanalyze --json
./so101 camanalyze --inventory
journalctl --user -u so101-d405.service -b --no-pager
```

CamAnalyze reads the existing camera relays. It shows capture and preview rates,
frame freshness, and device, driver and firmware details where the hardware
reports them. USB declared maximum power comes from the device descriptor.
Measuring actual current needs hardware instrumentation.

The real motor driver checks motor identity and firmware at connection. Before
motion, the follower must return a fresh supply reading from each servo within
the configured critical limits. Leader teleop also checks the passive arm's
supply. Arming remains an explicit operator action.

## First Ctrl+C: Halt, then safe shutdown

The launcher immediately requests the motor manager's existing Halt: motion
stops and powered motors hold. The manager's existing hold timer, supervision
watchdog and bounded Collapse to the saved rest pose remain in charge. The
launcher does not extend that timer, command a new pose or disable torque itself.
The terminal does not send a supervision heartbeat: the normal unsupervised
hold is about five seconds, then the existing rest descent begins. This is a
bounded hold rather than an indefinite freeze.
The motor service stays alive through this sequence. Once it reports confirmed
torque off, the launcher stops cameras, recording, simulation/visualization
publishers and the motor API. The recorder gets its normal close path.

## Second Ctrl+C: E-stop and forced worker shutdown

While shutdown is waiting for confirmed torque-off, a second Ctrl+C sends E-stop
through its separate existing API
path, even if the earlier Halt request is still blocked. E-stop cuts torque and
can let the arm drop. Camera and recording workers are force-stopped immediately;
the current MCAP may remain incomplete. The motor server is killed only after
fresh torque-off confirmation and an E-stop acknowledgement/latch. Killing a
server before it can send torque-off is not a hardware emergency stop.

If E-stop cannot confirm torque off, use the physical cutoff. The launcher
reports the uncertainty and leaves the motor API alive to finish the stop.
A stopped or unreachable process is never treated as proof of torque off.
Software requests depend on a functioning host, USB bus and motor controller.
SIGTERM uses the same staged stop path; SIGKILL cannot run cleanup.

An E-stop remains latched on the next start. Clear it through the normal UI
confirmation after checking the rig; the launcher never clears it automatically.
Independently launched tools, such as the phone alignment guide, have their own
terminal lifetime and are not started by this command.
