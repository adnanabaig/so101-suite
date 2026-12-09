# SO-101 research roadmap

Started December 8, 2026. Hardware bring-up and software development run in
parallel. Our first task is a fixed block-and-tray pick and place. The
[G15 validation record](../validation/g15.md) documents what has been exercised.
Fresh motion capture, accepted training export, ACT training, and trained-policy
rollout each have a separate checkpoint.

| Checkpoint | Bench work | Software work |
| --- | --- | --- |
| 1. Supervised motion capture | Fit the cameras, check clearance, confirm both arms and preflight, then record known poses, gripper transitions, and a short task attempt. | Replay both task views alongside measured joints and accepted commands. Measure camera rate and skew, control gaps, and command latency. |
| 2. Accepted export | Record calibration and camera settings. Review task outcomes and exclusions. | Preserve raw MCAP and produce a versioned manifest, observation/action joins, split assignments, and a verified dataset load. Reject stale and missing samples. |
| 3. ACT feasibility pilot | Collect 15–20 reviewed demonstrations on a fixed rig. | Train a reproducible ACT checkpoint with RGB and joint state. Verify offline inference and hold out whole placements or sessions. Run this first as a learning pilot on a fixed tray and a small numbered placement grid split into training, development and sealed test placements. If the capture-to-checkpoint pipeline works but the policy learns too little, first fix any capture or control defects, then scale to a 50–100 demonstration baseline; on a physical SO-101, ACT trained from scratch scored 1/40 at 12 demonstrations and 37/40 at 100 ([Cowling 2026](https://arxiv.org/abs/2610.37170)). |
| 4. Supervised evaluation | Run bounded trials with an operator, fixed reset positions, and the physical cutoff reachable. | Record success, interventions, safety aborts, failure type, and cycle time against a frozen checkpoint. |
| 5. Corrective demonstrations | Revisit common failures with supervised demonstrations. | Compare failure-targeted corrections with broadly sampled demonstrations at equal operator time. Freeze test placements and report uncertainty. |

While the follower is offline, use mock, simulation, and saved recordings to
verify capture tooling, replay, export validation, and evaluation logic.
Record the evidence and its source for the next bench session.

**Resume here.** Complete mechanical work, run real preflight, and capture one
fresh supervised motion episode with both task views. Verify it in SoBrain
before starting a training batch. See the [teleop workflow](../teleop-workflow.md)
and the [experiment protocol](2026-10-27-manipulation-roadmap.md).

The project lead owns priorities and integration. The mechanical workstream
owns fit and camera clearance. The software reviewer checks implementation
and evidence independently. Gemini is the planned research agent for public
baselines and experiment methods. The operator owns the physical setup,
motion authorization, and review of demonstrations.
