# How SO101 works

[Development guide](README.md)

SO101 is the workstation around the leader and follower arms. The Suite UI is
the primary operator interface. Python owns hardware control and records the
evidence needed to inspect an experiment. MuJoCo provides physics simulation;
the UI's encoder view renders joint readings using the robot geometry.

## Read in this order

1. [Folder map](#folder-map) and [where each process runs](#what-runs-when-you-start-the-workstation).
2. [Teleoperation workflow](../teleop-workflow.md): starting, stopping and capturing.
3. [Architecture](../architecture.md): runtime ownership and data boundaries.
4. [Motor tuning evidence](../validation/teleop-performance-benchmark.md): measured settings,
   camera findings and the limits of the current evidence.
5. [Contributing](../../CONTRIBUTING.md): editing and checking the implementation.

## Folder map

| Looking for | Start here |
| --- | --- |
| Robot software and API | [`src/so101/`](../../src/so101/) is the Python package. [`services/`](../../src/so101/services/) hosts the API and motor owner. [`hardware/`](../../src/so101/hardware/) contains device adapters. |
| Teleop and operator screens | [`src/so101/teleop/`](../../src/so101/teleop/) contains the control loop. [`frontend/src/pages/`](../../frontend/src/pages/) contains SoTeleop, SoBrain, and the other screens. [Frontend components](../../frontend/src/components/) hold shared controls. |
| Agents | [`src/so101/agents/`](../../src/so101/agents/) contains the application's planner. [Agent workflow](../workflows/multi-agent.md), [ownership](../workflows/project-ownership.md), and [workspace status](../../STATUS.md) cover the engineering agents and their handoffs. |
| Services and configuration | [`config/services/`](../../config/services/) has systemd templates. [`config/`](../../config/) has workstation integration files, [`configs/`](../../configs/) has reference presets, and [`.env.example`](../../.env.example) documents runtime settings. |
| Operator and developer tools | The [script index](../../scripts/README.md) groups commands for cameras, calibration, recording, CI, and packaging. Root commands such as [`so101`](../../so101), [`services`](../../services), and [`agent-comms`](../../agent-comms) are launchers. |
| Simulation, training, and evaluation | [Simulation](../../src/so101/simulation/), [datasets](../../src/so101/data/), [training](../../src/so101/training/), [policy inference](../../src/so101/policy/), and [evaluation](../../src/so101/eval/) live in the Python package. [`thor-worker/`](../../thor-worker/) contains the separate compute worker. |
| Fabrication and test evidence | [`hardware/`](../../hardware/) contains mechanical source material. [`tests/`](../../tests/) contains backend tests. [Validation](../validation/README.md) and the [request ledger](../requests.md) link to project evidence. |

```text
so101-suite/
├── so101, services, start       Stable workstation entry commands
├── src/so101/                  Robot software and packaged runtime (the robot brain)
│   ├── agents/                 Application planner and bounded skill catalog
│   ├── services/               API, RobotManager, state and observation routes
│   ├── hardware/               Leader/follower adapters, calibration, guard
│   ├── teleop/                 Leader → bounded follower control loop
│   ├── bringup/                Preflight and exclusive standalone ownership
│   ├── data/                   Dataset recording, inspection and replay
│   ├── simulation/             MuJoCo, robot geometry and joint conversions
│   └── training/, policy/, eval/  Learning, inference and evaluation
├── frontend/
│   ├── src/                    Dashboard, shared controls and telemetry
│   └── public/assets/hardware-library/  CAD viewer, guides and selected plates
├── scripts/                    Service entry points and operator tools
├── config/
│   ├── services/               Systemd templates for this workstation
│   ├── rigs/                   Rig profiles and local storage settings
│   └── visualization/          Optional Foxglove and OBS layouts
├── configs/
│   ├── robot/                  Reference robot presets
│   └── simulation/             Reference simulation presets
├── hardware/                   Mechanical design sources and working revisions
├── tests/                      Backend and integration regressions
├── docs/                       Guides, contracts, evidence and historical plans
├── install, docker/            Installer command and container tooling
├── extensions/, thor-worker/   Optional integrations and remote worker
└── .artifacts/                 Local analysis, reports and archived build files
```

`src/so101/` is the canonical robot software folder. The repository root
`so101` is the operator's launch command. The dashboard, service definitions,
and rig settings support the runtime from outside the package. Hardware CAD,
development tests, and project records live beside it in their own folders.

`config/` and `configs/` currently serve different purposes. The former holds
workstation integration files; the latter holds reference presets. Runtime
settings come from [config.py](../../src/so101/config.py), documented by
[.env.example](../../.env.example). The local `.env` is private. The folder names
remain stable because existing tools and deployments reference them.

Use [System → Hardware 3D](http://127.0.0.1:8000/hardware) for the asset
library. The [hardware library index](../hardware/library.md) identifies the
CAD, diagrams and print plates the dashboard serves. The mechanical working
files stay under `hardware/`. The [script index](../../scripts/README.md)
groups the existing tools by job.

## What runs when you start the workstation

| Host | Entry point | Process and data locations |
| --- | --- | --- |
| G15 workstation | [Foreground session](../operations/suite-session.md) via `./so101` | The launcher supervises user systemd services and opens SoTeleop on port 8000. Service templates come from [`config/services/`](../../config/services/). |
| Thor robot runtime | [Build install and model selection](../operations/thor-releases.md) via `roboinstall` and `roboselect` | Installed software lives in `~/so101-thor-smoke/g15-runtime`. Model selection configures the services for the rig. Thor serves on port 8000, and the documented SSH forward uses port 18000 on the G15. |
| Thor training and simulation | [Thor setup](../learning/thor-setup.md) and [simulation guide](../simulation.md) | Training uses the separate GPU environment. Dedicated simulation can run with its own service and simulated devices. |
| Development and CI | [Contributing](../../CONTRIBUTING.md) | Use the source checkout with mock or simulation settings and isolated test data. GitHub workflow definitions live in [`.github/workflows/`](../../.github/workflows/). |

Arming and teleop are explicit operator actions. Use the preflight result to
check motion readiness after the services start.

| Service | Implementation | Responsibility |
| --- | --- | --- |
| Motor/API | [motor_service.py](../../scripts/motor_service.py) | Serve UI/API and host the sole motor owner |
| Camera relays | [arm_camera.py](../../scripts/arm_camera.py) | Capture frames once and share them with UI/recording |
| MCAP recording | [record_mcap.py](../../scripts/record_mcap.py) | Record explicit episodes, calibration or diagnostics |
| Supervisor | [service_suite.py](../../scripts/service_suite.py) | Start, stop and inspect services |

The external Foxglove adapter and layouts remain available for compatibility.
New inspection work is focused on the Suite UI. A running service means its
process is available; it does not prove motion readiness or clean data.

## Follow a teleoperation command

```mermaid
flowchart LR
    UI[Suite UI: Start Teleop] --> API[FastAPI operation route]
    API --> Manager[RobotManager: sole bus owner]
    Leader[Leader encoder positions] --> Loop[TeleopController]
    Manager --> Loop
    Loop --> Guard[SafetyGuard: position and velocity bounds]
    Guard --> Driver[LeRobot / Feetech adapter]
    Driver --> Follower[Follower motors]
    Follower --> Trace[Measured state and accepted command]
    Trace --> UI
    Trace --> MCAP[Activity MCAP on configured storage]
    Cameras[Shared camera relays] --> UI
    Cameras --> MCAP
```

Start with [McapWorkflow.tsx](../../frontend/src/components/McapWorkflow.tsx), then
[the operation routes](../../src/so101/services/routers/operations.py),
[RobotManager](../../src/so101/services/robot_manager.py),
[TeleopController](../../src/so101/teleop/controller.py), and
[the follower adapter](../../src/so101/hardware/follower.py).
The browser requests operations; it never opens a motor serial port.

Start Teleop coordinates motion startup and MCAP acknowledgement. Stop Teleop
saves the episode and Halts. The global Halt and E-stop remain separate,
immediate controls; the configured hold-to-Collapse behavior also applies.
The safety contracts are in [control-plane-safety.md](../control-plane-safety.md).

## Where the data lives

| Data | Location / role |
| --- | --- |
| Private rig settings | `.env` and ignored local rig profiles |
| Calibration, rest pose and audit state | Configured data directory. The workstation profile uses `data/real/`, while Thor uses its runtime data directory. |
| Episode identities and boundaries | `data/real/mcap/episodes.json` |
| Raw activity MCAPs | Configured recording storage. Thor uses onboard storage under `~/so101-thor-smoke/runtime/recordings`. Open files end in `.active`. |
| Derived review MCAPs and reports | `episode-reviews/` beside the configured raw MCAP directory |
| Training datasets | `datasets/`; selected and validated data, separate from raw MCAP |
| Models and run outputs | `outputs/` |
| Local analysis and old release archive | `.artifacts/` |

Raw recordings retain original timestamps. Episode export and analysis are
read-only with respect to motor control. Playback must never be confused with
the separate feature that commands a physical arm to replay a dataset.

## How to interpret the evidence

- A calibrated encoder range does not independently prove geometric alignment.
- The encoder view is measured joint data rendered on a model, not computer vision.
- A saved tuning episode is not automatically a successful task demonstration.
- Camera-requested FPS and measured capture FPS are different values.
- Current targeted test results do not establish the complete CI/HIL gate.

Historical specifications are listed in the [archive index](../archive/README.md).
[G15 validation](../validation/g15.md) records qualification scope. The
[teleop benchmark](../validation/teleop-performance-benchmark.md) records measured
observations. Read dates before treating an older limitation as current.
