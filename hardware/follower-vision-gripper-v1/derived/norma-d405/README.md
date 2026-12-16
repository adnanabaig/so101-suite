# Norma pgripper (gripper-only first pass) for the SO-101 follower: derived package

Status: **staged for operator review. Not released for printing or installation.**
This is the selected design candidate (lead decision, operator agreement 2026-11-25).
Gripper only, with the source 44 mm fingers and 54 mm total stroke. The D405 adapter follows
once the gripper fits. Owner: Claude mechanical session.

## Provenance and licence

`upstream-norma/` is the unmodified `norma-core/norma-core` `hardware/pgripper` folder at
commit `6b494f77fac366a878ae71222458b196f8400dee`. `source-manifest.json` holds per-file
git-blob SHA-1 (verified on download) and sha256.
**Licence: the hardware folder carries its own `LICENSE`, Apache-2.0**, which governs these files.
The repository root `LICENSE` is MIT (Copyright (c) 2026 NormaCore). It is kept as
`LICENSE.repository-root-MIT`. An earlier manifest wrongly said MIT only; this is now corrected.

## Print set (Bambu X2D, 0.4 mm nozzle, Generic PLA; headless slices with fully resolved X2D presets)

| Plate | Parts | Profile (overrides on the X2D preset) | Time* | Filament* |
| --- | --- | --- | --- | --- |
| `N3_gear_READY.3mf` | gear x1 | 0.12 mm High Quality, 3 walls, **100%** | 20 min | 2.8 g |
| `N1_body_READY.3mf` | base x1, base shield x2, wiring bracket x1 | 0.20 mm Standard, 4 walls, 30% gyroid, tree supports, auto brim | 2 h 49 | 58.1 g |
| `N2_jaws_READY.3mf` | jaw x2 | 0.20 mm Standard, **6 walls** (designer's jaw override), 30% gyroid, tree supports | 2 h 03 | 35.2 g |

*Slicer estimates, not measurements. Upstream claim: about 91 g, 4.5 h on an A1 at 2 walls/15%.
The two sets of numbers use different profiles and printers, so they are not a controlled comparison.

- Orientations are the designer's, from `upstream-norma/STL/print/basic.3mf`. The designer's A1 process
  settings are not reused. The four camera mounts in that file are omitted.
- No slicer warnings on any plate. The bed type defaults to Cool Plate in headless mode,
  so select your real plate in Studio before slicing again.
- `print/stl/` has each part as a labelled STL in print orientation. `print/superseded/` holds
  earlier slices made before the profile fix. **Do not use them:** the CLI had silently applied
  generic defaults (500 mm/s2, 60 mm/s walls).
- Suggested order: **N3 + N1 first**, then the fit checks below, **then N2 jaws**. The real base
  answers the servo press-fit and horn questions, so no separate gauge is needed.

## Hardware (manual cross-checked against the STEP assembly)

| Item | Qty | Use (manual step) | Status |
| --- | --- | --- | --- |
| M3 screws (manual: M3x8) | 4 | base to the arm's wrist-roll horn (1) | **length to confirm: see blocker B1** |
| M3 screw | 1 | servo horn centre (7) | servo pack |
| M3 screws (manual: M3x8) | 4 | gear to servo horn (9) | buy/pack |
| M2x6 self-tapping | 2 | servo to base (5) | buy/pack |
| M2x6 self-tapping | 2 | wiring bracket (6) | buy/pack |
| M2x6 self-tapping | 2 | base shields (12) | buy/pack |
| STS3215 (ST3215) servo + motor wire | 1 | gripper drive (3-4) | **reuse follower motor 6** after inspection |
| Servo horn + idler horn | 1 + 1 | (7) / (2) | B2: is an idler horn on hand? |
| Arm wrist-roll horn | 1 | existing on motor 5 | reuse |

Total for gripper only: **9x M3 (manual length 8 mm) + 6x M2x6 self-tapping**, matching the lead's list.
The 4 camera-board screws and 2 camera-mount screws in the manual are not used.

## Interface evidence and assumptions

- **Horn bolt circle:** the base's top floor has 4x Ø3.5 clearance holes on r = 7.0 mm, 90 deg apart.
  The stock follower jaw's holes sit on r = 7.07 mm (10 mm square), the same circle, so the
  pattern matches (CAD vs CAD, not measured on the arm).
- **Screw stack:** each hole is counterbored, leaving 3.2 mm of floor under the head. The upstream
  STEP models **M3x6** here (2.75 mm into the horn). The manual's **M3x8** would put 4.75 mm into the horn.
- **Indexing:** 4 positions at 90 deg. Which one aligns the jaw axis with the old jaw plane is a
  calibration/teleop choice (lead), not a fit question.
- **Folded rest** (`data/real/rest_pose.json`, suite MuJoCo arm, every 15 deg roll offset, horn-face
  offset ASSUMED equal to the stock jaw's 0.95 mm): servo, gear, shields, bracket and jaws
  (open/closed) have no contact and stay at least 54 mm above the table. **The base edge touches the wrist mesh at
  one roll offset (about 285 deg, 1.6% of samples)**, so check it by hand (C4).
- **Mass/CoM (estimate):** gripper only **about 145 g** (printed about 77 g from the slicer net of supports,
  servo 55 g typical, horns/screws about 12 g). CoM about **36 mm below the horn face, 5 mm off the roll axis**.
  Details are in `fit-and-mass.json`. MEASURE on a scale and compare with the stock jaws being removed.

## Blockers before assembly (printing itself is not blocked)

- **B1:** M3 length into the wrist-roll horn. Measure the thread depth available in the horn
  (or the length of the screws now holding the stock jaw, plus that jaw's flange thickness). Use the
  length that gives at most the horn's thread depth, not the manual's M3x8 by default.
- **B2:** an idler horn and a servo horn for motor 6, plus the screw inventory (9x M3, 6x M2x6 self-tap).
- **B3:** object envelope. The opening is 0-54 mm. Larger objects need the long-finger variant (separate review).

## Unpowered arm checks (operator, arm supported, bus not driving)

- C1: the servo presses fully into the base footprint (manual step 4) without cracking it. The idler horn seats.
- C2: the base sits flat on the wrist-roll horn, and the screws bite without bottoming (B1).
- C3: turn the gear by hand. Both jaws slide the full 27 mm each without binding and meet symmetrically.
- C4: rotate wrist roll by hand through its accepted range. Note any contact near the base edge
  (CAD flagged one offset). Check the servo cable does not snag or wind.
- C5: fold to the rest pose by hand. Nothing touches the arm or table. Photograph open, closed and rest.
- C6: weigh the old jaws plus motor-6 assembly vs the new gripper (mass/CoM inputs for the load review).

Calibration of motor 6, the open/closed mapping and the D405 stream are lead-owned and come after C1-C6.

## Files

`scripts/slice_gripper.py` (plates and slicing), `scripts/bambu_profiles.py` (resolves X2D presets for
the CLI), `scripts/check_norma.py` (rest/mass), `.work/asm/` (STEP assembly solids as STL),
`fit-and-mass.json`, `print/slice-report.json`, `rest/arm_rest_real.npz`.

## D405 adapter (DRAFT, report 008; not for print release)

| Path | Contents |
| --- | --- |
| `cad/D405_adapter_norma_DRAFT.step` | **Editable B-rep** in the Norma STEP frame |
| `cad/D405_envelope_on_norma.step`, `cad/D405_adapter_norma_DRAFT_assembled.stl` | D405 envelope and mesh for review |
| `print/A1_D405_adapter_DRAFT_READY.3mf` | Test slice, lying on its side: 40 min, 16.7 g, 2 min support, no warnings |
| `scripts/build_d405_norma.py`, `scripts/check_adapter_arm.py`, `scripts/render_adapter.py` | Source, arm check, render |
| `renders/d405_adapter_draft.png`, `adapter-arm-clearance.json`, `mass-with-d405.json` | Evidence |

- **Base side:** the upstream CameraMount flange is cut from the pinned STEP (contact face x = 9.5,
  2x Ø3.5 at y -9.5 / +4.5, z 37.7), thickened to 5.5 mm with counterbores that keep the upstream
  1.9 mm under the head. Manual step-11 screws are unchanged. Two screws 14 mm apart give retention and anti-rotation.
- **Camera side:** rear 2x M3 at 20 mm. **M3x6 gives 3.5 mm insertion vs 4.0 mm max**. A ledge hard stop sits under the body.
- **Optics (D405 87 x 58 deg):** looks down the tool axis, 24 deg toward the jaws, front face at (-32, -2.5, 36).
  Gripper top edge 62% down the image. Fingertips 70% down, 34-66% across open, both in view open and closed.
  Lens to tip 99 mm open, 95 mm closed (vendor ideal 7-50 cm).
- **Clearance (CAD):** adapter, D405 and USB-C plugs on both sides are at 0 mm3 against the base, gear,
  shields, bracket, servo and both jaws over full travel. Arm (rest + wrist flex -90/-45/0/45/90, every 15 deg
  roll offset): D405 and plugs clear. **The adapter touches the wrist at one horn indexing (about 270 deg; about 15 deg at rest), about 1% of samples.**
  This is the same region the base edge flagged, so choose a horn indexing that avoids it.
- **Mass (estimate):** gripper + adapter + D405 about **223 g**, CoM about 28.5 mm below the horn face and **16.7 mm off the roll axis**.
