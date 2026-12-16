# Operations

[Documentation home](../README.md)

For an already configured rig, follow these in order.

1. [Start the Suite](suite-session.md) and open **Operate**.
2. In **Diagnostics**, run **Hardware preflight** while idle, disarmed, and
   torque off. See the [preflight runbook](../start-here.md#7-preflight-stops-and-the-first-real-episode)
   for the report and qualification steps.
3. [Teleoperate and record an MCAP](../teleop-workflow.md). Wait for **Episode
   recording** before the demonstration and use **Stop Teleop** to save.
4. [Review the first pilot](ten-episode-session.md) before collecting a batch.

## While operating

- [Operator dashboard](../operator-ui.md) explains the controls and stops.
- **Learn → SoBrain** opens the episode log and playback from the workstation storage.
  Play, scrub, or step the timeline to inspect camera frames, the recorded
  follower pose, joint plots, and retained MCAP messages together. The **Live
  streams** tab reads the existing cameras and control telemetry. Episode
  replay is visual. For independent MCAP analysis, open the selected episode
  in Foxglove Desktop from the explorer.
- [Foxglove](foxglove-operations.md) covers camera, joint, and recorded views.
- [MCAP storage](mcap-storage.md) covers SigmaDrive, capacity, and recovery.
- [Troubleshooting](../troubleshooting.md) covers connectivity and faults.
- [Workstation bring-up notes](../local-bringup.md) capture the G15-specific setup.
