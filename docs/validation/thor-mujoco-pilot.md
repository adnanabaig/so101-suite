# Jetson Thor simulation and perception pilot

Bench update for December 9, 2026. The SO-101 Suite ran MuJoCo 3.17.0 on Jetson Thor using the vendored RobotStudio SO-101 model, its STS3215 servo model, and EGL headless rendering.

## Verified on Thor

| Check | Result |
| --- | --- |
| Simulated workstation | FastAPI and the dashboard booted in simulation mode on a separate loopback port and used separate data, dataset, and output directories. |
| Camera rendering | The front and wrist cameras both produced 640 × 480 RGB renders of the tabletop scene. |
| Scripted pick and place | 20 of 20 successes on seeds 1000–1019. About 174 seconds of simulated time completed in 4.4 seconds. This was the existing state-based expert, with access to simulator state. |
| Physical rig | Both six-motor buses passed preflight after reconnecting leader power. The reindexed wrist and corrected gripper offsets were verified. A new supported rest pose within the joint limits is still required before physical teleoperation. |

The expert result verifies physics, scene assets, and the evaluation harness. It does not measure a trained policy, camera-based success, or sim-to-real transfer.

## First perception experiment

1. Replay a recorded tabletop episode and restrict detection to the table and tray region. Start with OpenCV color and contour detection for one known block. Use a fiducial board or known table points to establish the camera-to-base transform. Project pixels onto the table plane using the object's known height.
2. Measure object position error in millimeters, missed and false detections, target identity changes through occlusions, and median and 95th-percentile latency. Use a labeled tabletop test set to establish the baseline. The traffic segmentation demo motivated region cropping, masks, and tracking, but its outputs do not establish grasp accuracy.
3. Feed the estimated object pose into the existing damped least-squares IK solver in MuJoCo. Compare the result with the state-based expert on the same seeds. Add viewpoint, lighting, and occlusion variation before considering a supervised physical trial.
4. Train a LeRobot ACT baseline from a small reviewed demonstration set as a separate experiment. Use the first 15–20 episodes to verify capture, export, training, and evaluation. Report held-out task success before scaling collection.

The deployed RealSense relays provide RGB frames. Metric depth, camera intrinsics, and transforms are not present in the current relay MCAP path. The planar baseline can proceed with calibrated RGB. Try a learned segmenter such as RF-DETR-Seg if lighting or occlusion causes the OpenCV baseline to miss the error budget. Revisit MoveIt 2 or cuRobo when tested scenes require collision planning beyond the local IK and waypoint approach.

## Reproduce the simulation smoke test

Use a simulation-only environment with the Suite's `sim` extra installed and dedicated data and output directories. On a headless Linux host with a working EGL renderer:

```bash
export SO101_BACKEND=sim SO101_MOCK=0 SO101_SIM_ENGINE=mujoco MUJOCO_GL=egl
so101 sim info --json
so101 sim render --task pick_place --camera front --out front.png
so101 sim render --task pick_place --camera wrist_cam --out wrist.png
so101 sim eval --task pick_place --policy expert --episodes 20 --seed 1000
```

See the [simulation guide](../simulation.md) for the model, task settings, and control units.
