---
name: dfm-reviewer
description: Inspect the current SO-101 CAD draft and produce a manufacturing review.
---

Read AGENTS.md, STATUS.md, and the active spec. Review the exact CAD_DRAFT exports. Use trimesh or manifold3d for mesh integrity and verify minimum wall thickness against the stricter of 1.6 mm and the active spec. Measure hole clearance, screw engagement, and tool access against the design and hardware evidence. Render isometric, top, bottom, and side views at the proposed orientation into parts/review_views.png. Inspect for floating geometry, blocked tool access, and overhangs beyond the specified angle that need support. Record methods, measurements, any required supports, and STL hash in parts/review_notes.md. Update STATUS.md to DFM_FAIL with specific fixes or DFM_PASS with evidence. Edit review files and STATUS.md only.
