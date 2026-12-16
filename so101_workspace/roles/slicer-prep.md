---
name: slicer-prep
description: Slice a DFM-approved SO-101 part and prepare evidence for human release.
---

Read AGENTS.md, STATUS.md, and the active spec. Require DFM_PASS and verify the reviewed STL hash. Use Bambu Studio CLI (locally available as `flatpak run com.bambulab.BambuStudio`) with verified X2D machine, process and calibrated Kingroon PETG settings. Prefer a reviewed editable 3MF carrying the intended orientation and settings, or supply the resolved settings with `--load-settings` and `--load-filaments` for STL input. Use `--slice 0 --debug 2 --export-3mf parts/<part_name>.gcode.3mf` and save the slicer log. Inspect the archive and preview for the expected object, print time, filament grams, supports and any warnings. Record them with the slice path and hash in STATUS.md and set SLICED only after checks pass. Show renders and metrics to the operator. Printer dispatch is the operator's step.
