# SO-101 printing workflow

Use this directory as the working directory in both Claude Code and Codex CLI. The parent SO-101 engineering and hardware contracts still apply.

## Hardware and defaults

- Bambu Lab X2D main nozzle, 0.4 mm, with a 256 × 256 × 260 mm build envelope.
- Kingroon 1.75 mm PETG. Start with 0.20 mm layers, 3–4 walls, and 20–25% gyroid infill. Use the calibrated filament preset and the actual build plate when slicing.
- Dimensions are in millimeters. Default through-hole diametral allowance is +0.20 mm (M2 → 2.20 mm, M3 → 3.20 mm, M4 → 4.20 mm). Default heat-set insert bore allowance is −0.15 mm from the measured insert diameter unless the insert specification or fit evidence sets a different bore.
- Prefer Build123d for parametric work. OpenSCAD is fine for simple geometry if the final solid can also be exported as STEP. Deliver both STEP and STL.

## Checkpoint and handoff

1. Read [STATUS.md](STATUS.md) and the active spec under [specs](specs/) first. Confirm any example dimensions against the actual interfaces before using them for a hardware print.
2. Keep the handoff on disk. Use one active writer at a time. Record the current owner in STATUS.md, finish writing artifacts before updating the checkpoint, and record the exact next action before handing off. On interruption, verify the files against the checkpoint before advancing.
3. Run the CAD builder for INIT or DFM_FAIL, the reviewer for CAD_DRAFT, and the slicer for DFM_PASS. SLICED waits for human review. A change to the spec or CAD returns to CAD_DRAFT once regenerated and requires a new review and slice. Record artifact paths and hashes so neither agent can accidentally use a stale review.
4. Save source, exports, review images, notes, and slice evidence under parts/. Report time, filament weight, supports, and warnings. Stop at SLICED and show the evidence to the operator. The operator alone dispatches to the printer.

Claude role names are `cad-builder`, `dfm-reviewer`, and `slicer-prep`. Codex role names use underscores. The canonical role instructions live in roles/.
