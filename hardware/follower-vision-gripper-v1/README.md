# Follower D405 and upgraded gripper: review package

Status: engineering review, not released for installation or motion. Source
geometry is unmodified upstream work, not a newly designed or fit-verified
Suite gripper. The original Robonine candidate and stock-wrist D405 holder
are retained for source review; they are separate architectures.

Selection update: Robonine is the initial staged candidate, not a frozen kit.
The [coordinated rig plan](../../docs/plans/2026-11-25-rig-rework.md) selects
Norma as the prototype design candidate after comparing the operator's links
with Claude's existing ggao50 work. No complete kit is released for printing.
Claude owns revisioned generated CAD under `derived/`; keep `upstream/` intact.

Read the [engineering work plan](../../docs/plans/2026-11-25-follower-vision-gripper.md)
before choosing files to manufacture. It includes the gripper decision,
measurement requirements, camera interfaces, load/clearance/cable review,
coupons, calibration/model implications and acceptance gates.

## Files to review

- [Parallel-gripper editable STEP assembly](<upstream/parallel-gripper/models/RB9.01.062.000 Gripper.STEP>).
- [Parallel-gripper D405 holder STL](<upstream/parallel-gripper/models/parts/RB9.01.060.110 D405 holder.STL>).
- [Main frame STL](<upstream/parallel-gripper/models/parts/RB9.01.062.010 Main frame.STL>).
- [Rod-fit coupon STL](<upstream/parallel-gripper/models/parts/Gripper test plate star holes 6.0-6.3.STL>).
- [Stock-wrist alternative STEP](upstream/stock-wrist-d405/Optional/Wrist_Cam_Mount_RealSense_D405/Wrist_Roll_D405_Holder.step)
  and [STL](upstream/stock-wrist-d405/Optional/Wrist_Cam_Mount_RealSense_D405/Wrist_Roll_D405_Holder.stl).
- [Source manifest with commits and hashes](source-manifest.json).
- [Mesh inspection results](mesh-inspection.json).

![Separate source parts; not an assembled fit check](cad-review.png)

The original multi-part tray and all diameter variants are included as source
references, not a selected print bill of materials. Choose variants after the
fit coupon and reconcile the selected assembly with the STEP model.

## Known issues

Basic checks found non-two edge incidences in the upstream camera spacer
RB9.01.060.090 (192 edges) and nail RB9.01.062.100 (12 edges). Investigate and
re-export any needed parts before print release. Do not silently repair or
claim the entire source set is watertight. A pass on the other files does not
prove assembly fit, absence of self-intersections, strength or printability.
The STEP assembly has not yet been validated in a solid CAD kernel.
It also names older clamp/rack parts than the current assembly guide; do not
use it as proof that the newer clamp/rack/nail and D405 parts fit together.

To repeat the local mesh inspection and preview using the existing workstation
environment (NumPy and Pillow):

```bash
cd /home/adnan/so101-suite
env -u PYTHONPATH .venv/bin/python -I hardware/follower-vision-gripper-v1/inspect_meshes.py
```

Upstream licence and attribution files are retained beside their sources.
Hardware, software and documentation licences differ in the Robonine project;
consult its LICENSING.md and NOTICE before redistribution. Staging this package
does not publish it to GitHub. Embedded upstream assembly instructions are
reference material and do not override this workstation's motor ownership,
calibration, physical confirmation or stop contracts.
