# D405 rear screw plate, slice R2 (support-safe)

**SLICED, awaiting Codex ME slice review, then the operator.** This is a new slice
of the unchanged reviewed geometry. Work order 010. Prepared 2026-12-08 by the
Claude mechanical session.

## Revision identity

| Artifact | SHA-256 |
| --- | --- |
| Reviewed STL (unchanged) `D405_Rear_Screw_Plate_Draft.stl` | `cba209895a77b45eb1875b8ea23f3cf2c3c2df6b7c336a093e4d7db884a17c0c` |
| Reviewed STEP (unchanged) `D405_Rear_Screw_Plate_Draft.step` | `fb55b78183c683a66cf37af054b4cb21284af90b6c35028f2d73c8f07e7315b8` |
| Superseded slice R1 (kept intact) `D405_Rear_Screw_Mount_X2D_PETG.3mf` | `90fb7d5bdd08800e2fdd239d16a046e7db2be6e120eff14b7abb469f7c9c9b05` |
| **New slice R2** `D405_Rear_Screw_Mount_X2D_PETG_R2_SupportSafe.3mf` | `d8c3921d4b8bdc1bb15916fce85eef0947260397d9a11bfc00cf6ebec81ff366` |
| R2 pre-slice project (input to the CLI) `…/stock-wrist-d405-rear-plate/slice-r2/D405_Rear_Screw_Mount_X2D_PETG_R2_input.3mf` | `6ebb33cba164ec146b2884c5b2b1339d9faa212d75b6ab2c8d22de662e81be73` |

The part mesh object inside R2 is byte-identical to the one in R1, so the
orientation is the same: rear face down, as R1's DFM notes give it. The embedded
G-code MD5 `AE59B37D186A5CBD92F6362028A28D5F` matches the package entry.

## What changed from R1

There are only two changes. Everything else is carried over from the R1 project.

1. **Two support-blocker volumes** (`subtype="support_blocker"`). Each is a Ø8.0 mm
   cylinder, 48 facets, on one wrist-driver axis. The axes are installed-frame
   x = 0, y = ±4.05 mm, running along +z from z = 1 to z = 62 mm. The blocker
   radius of 4.0 mm covers the Ø6.2 mm driver envelope with 0.9 mm margin.
2. **`support_style` changed from `default` (organic) to `tree_strong`.**

Neither change works alone, as the tests below show. Organic tree support
ignores the blockers when it routes branches: one trunk still climbed the
Y = −4.05 passage from the bed. `tree_strong` without blockers still put support
in both passages. Gaps were left at R1 values on purpose. Raising the top Z gap
to 0.20 mm and the XY gap to 0.45 mm put a trunk back into the Y = −4.05 passage.
**The routing is sensitive to small setting changes, so do not retune supports
on this project without re-running `slice-r2/verify.py`.**

## Slicer settings (resolved from the R2 project)

- Bambu Studio CLI 02.09.02.62 (flatpak), headless `--slice 0 --debug 2 --export-3mf`.
- Machine `Bambu Lab X2D 0.4 nozzle`, Textured PEI Plate at 70 °C.
- Filament `Generic PETG @BBL X2D 0.4 nozzle`, 255 °C nozzle, 1.27 g/cm³.
  **No Kingroon PETG preset exists**, neither in the Bambu system profiles nor in
  any user preset on this machine. Generic PETG stays as the nearest base. The
  operator should confirm that the spool on the printer is PETG, or calibrate a
  Kingroon preset first. A preset change requires a re-slice and a re-run of
  `verify.py`.
- Process `D405 rear screw plate PETG`: 0.20 mm layers, 0.20 mm first layer,
  5 walls, 30% gyroid, elephant-foot compensation 0.15 mm.
- Support: enabled, `tree(auto)`, style `tree_strong`, build plate only,
  threshold 25°, top/bottom Z 0.16 mm, XY 0.35 mm, 2 top interface layers.
- Estimate: **1 h 10 min 44 s, 18.65 g, 6.11 m**. R1 was 1 h 13 min and 18.96 g.

## Slicer warnings (verbatim)

```
[warning] [BambuStudio.cpp:8177 run] plate 1: found NON_CRITICAL slicing warnings: Unsupported overhangs were detected.
Model "D405_Rear_Screw_Plate_Bed_Oriented.stl" has 1 overhang region(s). Because "Support on build plate only" is enabled, supports cannot grow down to the build plate. Try turning this option off.
```

Environment lines also appear: preset-file lookups for `machine_full`/`process_full`,
"no filament colors found", "Invalid OpenGL version 3.5" and "Failed to create GLFW
window". They are the same as in R1, the thumbnail renderer is unavailable
headless, and none of them affects slicing. Full logs are in
`slice-r2/slice_r2_run1.log` and `slice_r2_run2.log`.

**Disposition of the overhang warning.** It is caused by the Y = +4.05 blocker.
With only that blocker the warning appears. With only the Y = −4.05 blocker, or
with no blockers, it does not. The region is the mouth of the +4.05 driver
approach, at bed Z ≈ 15–19.5 mm. Its downward faces are at most 52° from
vertical, with no flat ceilings: 53.6 mm² lies between 45° and 52°. Every one of
those faces is ≥ 5.1 mm from the driver axis, about 2 mm outside the Ø6.2 mm
envelope. Expect a rougher surface there. Any PETG sag stays outside the driver
line. This is a deliberate trade: the mouth gets no support, in exchange for no
support inside the passage.

## Toolpath evidence (from the produced G-code, not settings)

`slice-r2/gsup.py` samples every extrusion move, including G2/G3 arcs, at 0.1 mm.
It maps the samples into the installed part frame. That transform is fitted
against the 3MF mesh with a residual of 3×10⁻⁶ mm, and the builder reproduces the
reviewed STL exactly. Results for R2 (`slice-r2/verify_r2.txt`):

| Check | R1 (baseline re-slice) | **R2** |
| --- | --- | --- |
| Support closest approach to the Y = −4.05 driver axis | 0.00 mm (9,785 samples < 4.1 mm) | **14.99 mm (0 samples)** |
| Support closest approach to the Y = +4.05 driver axis | 0.53 mm (8,813 samples < 4.1 mm) | **14.98 mm (0 samples)** |
| Any extrusion, any feature, within r < 2.9 mm of either axis | 6,654 / 6,094 samples, all support | **0 / 0** |
| Support or other extrusion in the camera slots and rear head/driver paths | 0 | **0** |
| Support in wrist head recesses and shank bores (r < 3.5 mm, z < 0.5) | 0 | **0** |

**Retained support.** The only support left is one tree under the wrist neck, the
camera-side downward face near installed x = 12–31 mm. It roots on the plate
outside the part and is open on its sides. It is extractable directly, without
working inside any passage. Coverage against R1 shows no region newly supported.
Of the 1,149-point screen of downward faces, 90 points lost support. Most are the
driver-passage mouths, as intended. Twelve are on the x = 15 neck face, which was
already sparsely tip-supported in R1. Inspect that face after removal.

**Screw seats and slots.** The first layer is the camera-screw head-bearing face.
There, the nearest extrusion centerline is 0.39 mm from the nominal 3.4 × 4.8 mm
slot edge: 0.25 mm half line width plus 0.15 mm elephant-foot compensation. On
later layers it is 0.20 mm, which is nominal. No extrusion enters either slot on
any checked layer. The opening at the bearing face is therefore relieved, not
constricted. The wrist screw-seat layers (bed Z 29–31) show clean wall contours
along the driver envelope and no support.

Preview images (rendered from the G-code; the GUI preview is unavailable headless):

- [Passage layers, R1 vs R2](D405_Rear_Screw_Plate_R2_preview_passages.png):
  bed Z 1, 4, 8, 10, 13, 16 and 18 mm. Blue dashed = Ø6.2 driver envelope in the
  layer plane, red = support.
- [Screw seats](D405_Rear_Screw_Plate_R2_preview_seats.png): first two layers and
  wrist seat layers.
- [Side projection](D405_Rear_Screw_Plate_R2_preview_projection.png): installed
  X–Z, support against the driver envelope band.

Reproducibility: two CLI runs of the same input produced identical toolpaths.
They differ only in M73 progress-estimate lines.

## Interface provenance

The wrist interface does **not** come from the pinned upstream stock holder,
`upstream/stock-wrist-d405/Optional/Wrist_Cam_Mount_RealSense_D405/Wrist_Roll_D405_Holder.{step,stl}`.
That holder is pinned at TheRobotStudio/SO-ARM100 `141aea7b`, and its hashes
match `source-manifest.json`. Through `build_plate.py`, the interface instead
comes from object 1, "35 degree stock wrist bracket", of the local print plate
`derived/stock-wrist-d405/D405_35deg_bracket_screw_and_bed_scraper.3mf`
(SHA-256 `6e5626e9338ea9d0026c96a6dcc25f302bca279bbb292fd9c3be1beeadf0d2d7`).
The chain runs build_shell → snap-r1 → integrated-r2 → integrated-r1, which loads both
wedge-r1 and r4 → r3 → r2 → fit-r1. The two meshes differ: 17,011 vs 65,017 mm³,
with different extents. The local plate has **no entry in `source-manifest.json`**.
The MuJoCo meshes in `src/so101/simulation/assets/robotstudio_so101/` are used
only for the arm-interference screen. They are not used for the interface
geometry.

## Not claimed

Everything above is nominal CAD and toolpath evidence. Support adhesion,
extraction force, PETG bridge and overhang quality, passage condition, screw
protrusion (≤ 4.0 mm), wrist seating and USB clearance are operator bench
observations. They are recorded against this revision only after a print.
