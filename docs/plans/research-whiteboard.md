# SO-101 research whiteboard

[Documentation home](../README.md) · [Research roadmap](research-roadmap.md) · [Model 02 development checklist](model-02-development.md) · [Request ledger](../requests.md)

**Current goal:** collect a clean dual-camera episode and use it to prove the path from teleop to a supervised ACT pick-and-place attempt. **Next bench result:** one fresh motion MCAP with both camera views, aligned encoder and command samples, and an acceptance decision.

## Next at the bench

- [ ] Review the replacement D405 mount. The R2a fit print was rejected after physical inspection. Review the new design around the two stock wrist screws, then dry-fit the next approved prototype and confirm the camera screws enter at most 4 mm. [Print checkpoint](../../so101_workspace/STATUS.md)
- [ ] Confirm wrist camera framing through grasp and release, USB clearance, and a stable overhead D435i view. Restore follower power and USB, then rerun preflight. [Camera alignment](../hardware/camera-alignment.md) · [Pilot runbook](../operations/supervised-trial.md)
- [ ] Record and review one fresh block-and-tray motion MCAP. Save the episode ID, camera timing, encoder and command timing, and the acceptance decision. [Pilot runbook](../operations/supervised-trial.md)
- [ ] Measure the placement grid origin, tray pose, and reach on the rig. Freeze the placement manifest before the pilot. Keep the held-out placements with the evaluator. [Research roadmap](research-roadmap.md)

## In parallel in simulation

- [x] Run a seeded MuJoCo scripted-expert baseline on the G15. It completed 20/20 state-only attempts on seeds 1000–1019 at 33× real time. [Simulation guide](../simulation.md)
- [ ] Render the wrist and table views on the G15. Benchmark RGB throughput and verify one synthetic episode exports and loads with the policy's camera, joint, and action fields. Match camera geometry to the fitted rig once measurements are available.
- [ ] Generate scripted demos and evaluate on fixed seeds with varied block placement, lighting, friction, and actuator delay. Save failure seeds and example replays for review.

## After capture is accepted

- [ ] Validate the training export, then collect 15–20 accepted real demos on the frozen grid. Train and load the real-only ACT baseline. [Learning workflow](../learning.md)
- [ ] Compare it with synthetic pretraining followed by fine-tuning on the same real demos. Start with simulated evaluation and compare both policies under the same supervised physical trial conditions. Track unaided placements, drops, interventions, and cycle time. [Research roadmap](research-roadmap.md)
- [ ] Use development trial failures to choose recovery demos for the follow-on corrective demonstration study. [Research brief](../so101-dagger-research-brief.md)

Update this checklist at handoff. Add the evidence link when checking an item off, and record operator requests and decisions in the [request ledger](../requests.md).
