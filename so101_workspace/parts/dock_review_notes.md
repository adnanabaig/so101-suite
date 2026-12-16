# D405 dock manufacturing review

**DFM_PASS for prototype slicing.** The captured rails, forward stops, and release detent work in the nominal geometry. Mount rigidity, actual cable travel, and spring life still need a bench check.

| Reviewed STL | SHA-256 | Envelope, mm |
| --- | --- | --- |
| Wrist adapter | `0490f30c43fb9e51b99ed5fd89a4f41883157f5c44d4d503bec0cbb42ffbaccc` | 47.82 × 51.08 × 32.63 |
| Rear case | `b7f8c76b2f4684618073a02380ebe27beabedd560c79ff384c8585178a6013ab` | 29.10 × 54.50 × 50.65 |
| Front bezel | `83a4bff80be1ad9c1544978c3c3b718a81610bf17afe9d41ad25f6d64dbab200` | 44.27 × 56.20 × 18.40 |

All three STL meshes are single watertight volumes. The bezel is the same reviewed geometry and orientation as the preceding shell design. The adapter retains the stock locator geometry, 3.3 mm nominal screw shank passages, and 6.2 mm nominal driver passages. Both fasteners are accessible before the case is fitted.

## Clearance and retention

- The loaded case with its bezel moves rearward along the camera axis to release. The modeled travel cleared the forearm, wrist, nearby motors, and jaw when sampled every 2 mm over 36 mm in the nominal review pose and four additional poses, including approximately ±90° wrist flex. Allow a full hand and cable clearance check with the actual plug fitted.
- The installed dock, bezel and nominal camera envelope showed no intersections above 0.20 mm³ in the 715 sampled combinations of wrist flex, wrist roll and jaw angle spanning the stock model limits. The retained nominal stock locator interface has the same sub-threshold contact as the earlier mount. This is sampled rigid-body CAD evidence.
- Each rail reaches its hard insertion stop after about 0.27 mm of forward movement from the modeled installed position. On rearward withdrawal, the rail itself clears while the dock detent contacts after about 0.32 mm of movement. Translating the spring outward by 1.10 mm clears the modeled insertion sweep, with 1.15 mm used in the CAD verification sweep. The thumb extends approximately 2.7 mm past the adjacent case wall and sits below the modeled USB plug envelope.
- The rail section provides about 0.29–0.33 mm side clearance and 0.28 mm under-rail clearance. Shape and taper allow approximately 0.59 mm of upward lift before the geometry contacts. The joint therefore has plausible motion under load changes, even with the latch engaged. If the mounted camera visibly wobbles with ordinary handling, revise the dock with preload before relying on a fixed viewpoint. Verify spring release effort and repeat engagement on the bench.
- The principal rear shell and bezel walls stay 2.4 mm or thicker, and the nominal adapter has 2.42 mm of deck beneath an unpierced rail slot. The screw, rail and catch relief areas are intentional local exceptions. The old wrist interface and broad physical validation caveats remain.

## Slicer review

[Isometric, top, bottom and side STL renders](dock_review_views.png) show the supplied export frames. Directional face screening below is an orientation comparison. It does not predict the actual amount of support.

- The adapter export is effectively edge-down. Try the broad rail-deck face on the bed. That changes the broad flat bed patch from approximately zero to 955 mm² and reduces steep downward facing area above the bed from approximately 1,914 to 1,123 mm². Check that the adapter neck is supported as needed and that first-layer expansion at the rail mouths will not close the fit. Keep support off the mating track flanks where possible.
- The rear case export is rails-down with the bottom shelf elevated about 3.25 mm above the bed. The broad back face down (camera-local +X face on the bed) reduces the screened downward area from about 1,341 to 233 mm², but makes the integral spring beam vertical across layer lines. Compare the actual preview. Rails-down is preferable for spring layer direction when supports can be kept off the rail faces and out of the spring gap.
- Leave the bezel broad front face down. The two hook tips account for most of the ~17.5 mm² of screened downward faces. Check the latch details in Preview before releasing the plate.

No slice or printer action was performed in this review.
