# Supervised pick-and-place pilot

[Research briefing](../so101-dagger-research-brief.md) · [Teleop and MCAP](../teleop-workflow.md)

## First capture

1. Run `./so101 status` and `./so101 camanalyze`. Check that the D435i table
   and D405 wrist feeds are live and that MCAP is ready on the intended drive.
2. In SoTeleop, open **Errors** beside Halt and run **Preflight** with the arm idle and supported. Resolve
   required failures. Keep the physical cutoff reachable during motion.
3. In SoTeleop, enter a task such as “Pick and place alignment pilot” and
   start leader teleop. Wait for episode recording to be acknowledged. Move
   through several known poses, pause at each, open and close the gripper in
   both views, then save through **Stop Teleop**.
4. Open **SoBrain → Episode playback** after motion stops. Inspect both
   feeds and the encoder-driven arm. Record the full episode ID and any
   misalignment. The CLI screens five positions against recorded control
   timestamps and decodes both images at each position.

```bash
./so101 trial check <episode-id> --data-dir data/real
```

The default screening limits are 50 ms for sampled video skew and 100 ms for
the largest control-tick gap. These values screen playback for the pilot.
Training export still needs full timestamp and label validation.

On the G15, historical episode `685e4c7476cd4460be1105c8a017cb7e` is a usable
playback reference. It is leader teleop. A separate stationary diagnostic
verified both live camera streams and finalized MCAP storage.

## Link an attempt and a correction

Use one finalized policy-attempt recording and one subsequent saved leader
teleop recovery. Choose `recreated` when a stop, reset, or repositioning
changed the state before the recovery. Keep that provenance in the trial
manifest even if the recovery itself succeeds.

```bash
./so101 trial link <attempt-id> <recovery-id> \
    --data-dir data/real --checkpoint <model-checkpoint> \
    --origin recreated --outcome failure
```

The command writes a trial manifest under the selected data directory. The
attempt currently needs an explicit policy MCAP integration before this step
can be completed on the physical rig. The manifest records provenance and
keeps the trial pending training review.
