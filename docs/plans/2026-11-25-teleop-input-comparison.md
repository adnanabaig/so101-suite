# SO-101 teleoperation input comparison

Compare leader arm, Quest controller and camera hand tracking on the same
pick-and-place task. Treat Quest bare hands as another input condition when
testing the headset. Use the same follower tool, starting pose, objects,
placements and recording setup. Counterbalance the order and report completion,
time, regrips, tracking losses, interventions and control timing per method.

## Input paths

| Mode | First test | Control design to evaluate in simulation |
| --- | --- | --- |
| Quest controller | Inspect grip pose, tracking quality, trigger, grip button and axes in Quest & Hands over trusted HTTPS | Hold grip to clutch, trigger for jaw opening, relative translation and only orientation axes the five-joint arm can reach |
| Quest bare hands | Inspect tracked and inferred joints, recenter and pinch in the existing WebXR preview | Pinch for jaw control and a separate deliberate hold-to-run input |
| Camera hands | Run the existing local MediaPipe preview with a dedicated view of the operator's hands | Calibrated movement from a neutral pose. Keep metric Z experimental until aligned depth or another distance reference is verified |
| Headset-free controller | With headset off, verify paired device identity and standard Linux HID reports for a known controller | Use stick-based velocity commands and a hold-to-run button. The G15 sees an 8BitDo USB device, with its input events still to be verified |

Meta documents Touch Plus pairing to a Quest headset. A BLE advertisement can
confirm discovery. A separate test must establish a usable input service and
whether it carries tracked pose. QuestPad documents an alternative Rust dongle
for Quest 1/2 buttons, axes and IMU, with Quest 3/3S and Linux still unverified
in its support table. Its gamepad/gyro output does not establish position.
Use the existing Quest pairing for the first controller-pose trial.

## Tracking and recording

For Constellation-style tracking, capture the fused grip pose the Quest runtime
provides to WebXR, in metres and quaternion, and the runtime's inferred-position
flag. WebXR gives us the result of tracking. For a headset-free optical trial,
evaluate a rigid printed fiducial on the controller and a calibrated external
camera with a clear view of the operator. An IMU and a fixed-camera pose estimate
are separate signals. Keep both timestamps and identify their coordinate frames.

The current controller panel is a diagnostic preview. Add episode input streams
before comparing motion or training data. Store timestamp, sequence, source,
handedness, pose, reference-space ID and reset events, tracking state, buttons,
axes, and operator clutch state. For hands, store landmarks and pinch validity.
Keep only task-relevant signals. Capture source time and server receive time
separately, and measure clock offset before claiming end-to-end latency.

Proposed MCAP topics are `/teleop/operator_input` and `/teleop/operator_events`.
Join by episode and command sequence to existing `/robot/control_tick` records
for the requested action, accepted action and measured joints. Keep D435i and
D405 as explicit training views when the grasp camera is qualified. OBSBOT is
monitoring only. Inspect drops, gaps, resets and inferred pose during replay.

## Transport and development

Use WebXR inside Quest Browser and the existing local preview for first capture.
Benchmark WebRTC for the headset video path and, when streaming poses across the
LAN, a data channel with latest-sample handling, sequence checks and staleness
limits. Keep arm permission and deadman handling in the existing robot service.
Use Rust for a native HID adapter or dongle integration if the input hardware
requires one. Physical motion follows simulation, tracking-loss rehearsal and
operator verification through the existing lease and stop paths.

References: [Meta controller pairing](https://www.meta.com/help/quest/967070027432609/),
[Meta WebXR controller support](https://developers.meta.com/vr/documentation/web/webxr-pro-controller/),
[QuestPad support and transport](https://github.com/Jakey-Jakey/questpad).
