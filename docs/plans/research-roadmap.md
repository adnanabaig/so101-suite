# SO-101 research roadmap

[Research whiteboard](research-whiteboard.md) · [Documentation home](../README.md)

Started 2026-12-08. The current phase is
hardware bring-up, with software development and bring-up running in parallel.
Start with one block-and-tray pick-and-place task on the G15. The two tracks
meet at the evidence checkpoints below.

## Starting evidence

The fixed workspace D435i and wrist D405 recovered at about 29–30 fps. A
stationary dual-camera MCAP finalized and decoded on SigmaDrive, and a
historical leader-teleop episode passed the five-point playback screen. The
D405 previously timed out and still negotiates USB 2.1. The latest real
preflight lacks the follower serial adapter during mechanical work. Fresh
motion capture, camera-to-arm alignment through motion, accepted training
export, real GPU ACT training, and trained-policy rollout remain unverified.
[Request ledger](../requests.md) · [Pilot runbook](../operations/supervised-trial.md) · [G15 status](../validation/g15.md)

## Parallel tracks and shared checkpoints

While the follower is offline, the software track can use mock, simulation and
saved recordings to exercise playback, export validation, ACT loading and
evaluation, and intervention handling. Record the source of each result so
the next bench session can supply the corresponding physical evidence.

| Checkpoint | Hardware and operator track | Software track and evidence to advance |
| --- | --- | --- |
| **1. Fresh supervised motion MCAP** | After reassembly, confirm the mounted cameras, cable clearance, restored follower power and USB, correct joint correspondence, both live feeds and ready storage. Resolve required real preflight checks and relevant wrist-reference or clipping issues for the approved envelope. With the operator's setup confirmation and cutoff reachable, use Operate for short leader motion, known poses, pauses and gripper transitions, then one block-and-tray attempt. | Rehearse capture and review on saved episodes. Save fresh episode IDs and segment hashes. Decode both views alongside encoder and command traces across the episode and at a segment boundary when present. Measure camera rate, age and skew, tick gaps, and command latency. The existing five-point 50 ms skew and 100 ms tick-gap limits screen playback. [Pilot runbook](../operations/supervised-trial.md) |
| **2. Accepted training export** | Record camera identities and settings, intrinsics, measured camera-to-base and camera-to-wrist transforms, and calibration/model revisions. Confirm reprojection at held poses and during motion. Review episode outcomes and exclusions. | Preserve raw MCAP. Define observation-to-action pairing and timestamp domains, and trace source ticks to the guard-accepted action and authoritative owner. Freeze quality tolerances from the motion evidence. Demonstrate a known-good fixture and a faulty fixture that exposes stale or missing samples and blocks invalid windows, including gaps, handoffs and episode boundaries. Produce a versioned LeRobot export manifest with approved episodes or windows, hashes, exclusions and split assignments. Verify one dataset load and training batch. [Alignment and export gates](../so101-dagger-research-brief.md#alignment-and-training-export-gates) |
| **3. ACT feasibility pilot** | Collect 10–20 accepted leader demonstrations on the stable rig. Freeze the block, tray, reset positions, workspace, camera configuration, control rate and trial timeout before baseline scoring. Record rejected episodes and reasons. | Train an RGB-plus-proprioception ACT checkpoint and verify load and offline inference, recording config, dataset hash, seed, metrics and checkpoint. Split by whole placements or sessions into training, development and sealed final test. Use this pilot to estimate failure modes and sample needs for the comparison. Operator decision 2026-12-08: run this as a learning pilot first (15–20 demos, fixed tray, small numbered placement grid split by whole placement into train, dev and sealed test). If the capture-to-checkpoint pipeline works but the policy learns too little, first fix any capture or control defects, then scale to a 50–100 demonstration baseline; on a physical SO-101, ACT from scratch scored 1/40 at 12 demos, 11/40 at 25 and 37/40 at 100 ([Cowling 2026](https://arxiv.org/abs/2610.37170)). Placement protocol research: `gemini-research-response-002.md` in the local agent handoff directory. [Training workflow](../learning.md) |
| **4. Fixed evaluation and bounded rollout** | Start with operator-supervised trials in an approved envelope after fresh preflight and stop checks. Hold task conditions fixed. Stop on stale sensing, tracking faults or unsafe motion under the existing RobotManager controls. | Rehearse rollout and fault response in simulation, then verify real attempt capture, command ownership and checkpoint identity before scoring physical runs. Apply a fixed reset schedule and log trial outcomes. A success is a block released wholly inside the tray and stable for two seconds within the timeout, unaided. Count interventions and safety aborts as failures, track assisted outcomes and equipment outages separately, and record cycle time and failure tags. Expand the envelope only after lead review of bench evidence and operator approval. |
| **5. Corrective demonstration study** | Choose recurring failures from development trials. Use supervised stop-and-record recoveries first, linking original attempts and marking any recreated state. | Trace approved human actions into the export and evaluate one batch-trained candidate against the frozen baseline. Continuous takeover is a later gate after simulation checks for single ownership, queued command discard, fresh feedback, pose continuity, explicit resume and timestamped handoff. [Correction protocol](../so101-dagger-research-brief.md#implementation-and-research-order) |

## Research comparison

Test whether failure-targeted corrections improve unaided held-out success
more per operator minute than additional broadly sampled demonstrations. Keep
the starting dataset and checkpoint, ACT configuration, training budget and
rig fixed. Give both groups equal operator time and count selection, reset,
teaching and annotation. Freeze the analysis and evaluation placements before
collection, choose corrections from development failures, and use the sealed
set once for the final comparison. Score identical placements with randomized
trial order. Report absolute success counts and paired differences with
uncertainty, minutes, interventions, safety aborts, failure tags and cycle time.
A tied, negative or inconclusive comparison leaves the proposed advantage
unsupported. [Experiment protocol](2026-10-27-manipulation-roadmap.md#research-thesis-better-learning-per-minute-of-teaching)

## Work split

- **Claude project lead** owns the roadmap, integration priorities, assignment
  and checkpoint decisions. **Codex** independently reviews evidence and claims.
- **Claude mechanical session** owns CAD, fit and mounting preparation and
  provides clearance and alignment evidence with the operator.
- **Gemini research agent** is a planned role for surveying related work,
  comparing methods, and outlining reproducible experiments for lead review.
- **Capture quality** owns recording diagnostics, timing and spatial evidence,
  replay fixtures, acceptance rules and export provenance.
- **Policy evaluation** owns ACT reproducibility, fixed trial scoring, failure
  analysis and the equal-time comparison. The lead assigns these software roles.
- **Operator** authorizes and supervises physical work, teaches demos, performs
  resets and reviews recovery labels. [Project ownership](../workflows/project-ownership.md)

## Resume here

- **Hardware:** Finish the follower mechanical work. Restore power and USB,
  verify the camera framing and both feeds, then run real preflight.
- **Software:** Use existing episodes and mock or sim while the follower is
  offline. Verify the recording catalog, replay and service failure displays.
- **Next shared result:** One fresh supervised motion MCAP with both task
  views, aligned encoder and command samples, and a recorded disposition.
  Add the episode ID and the checks that actually passed before moving on.
