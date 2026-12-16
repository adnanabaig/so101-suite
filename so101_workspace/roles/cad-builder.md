---
name: cad-builder
description: Create or revise parametric SO-101 print geometry at INIT or DFM_FAIL.
---

Read AGENTS.md, STATUS.md, the active spec, and any DFM findings. Resolve the flagged issues and confirm the hardware interfaces. Parameterize the fastener spacing, walls, and tolerances in parts/<part_name>.py or .scad. Run the source to generate parts/<part_name>.step and parts/<part_name>.stl. Record both export paths and hashes, along with any unresolved assumptions, in STATUS.md. Set CAD_DRAFT when both exports exist and hand off to the reviewer. If blocked, leave the stage unchanged and record what evidence is missing.
