# D405 stock-wrist shell manufacturing review

**DFM_PASS for prototype slicing.** The two exported parts pass the nominal CAD fit and assembly checks below. Fit of the printed spring tabs and installed cable, optical framing, and repeated use need a physical check before operating the arm with the mount.

| Reviewed STL | SHA-256 | Mesh and dimensions |
| --- | --- | --- |
| D405_Shell_Rear_Draft.stl | `2bdc25e86a7f623b65e4d61dad0f5c12a954f16929a3b9641b52e5c051ae4bd9` | One watertight solid, 48.28 × 58.05 × 80.28 mm in the export orientation |
| D405_Shell_Bezel_Draft.stl | `83a4bff80be1ad9c1544978c3c3b718a81610bf17afe9d41ad25f6d64dbab200` | One watertight solid, 44.27 × 56.20 × 18.40 mm, outside face flat on the bed |

## Fit and retention

- The rear shell preserves the original wrist contact face and locators. The nominal 3.3 mm shank and 6.2 mm driver bores remain centered at ±4.05 mm. Independent cylinder checks verified a 3.28 mm shank probe and 6.12 mm driver probe at both locations. Actual screw length and engagement carry over from the existing hardware and still need a flush-seat and bottoming check.
- The 23.15 × 42.15 × 42.18 mm camera envelope clears the shell over the sampled drop-in path. The model leaves 0.225 mm on each side, 0.23 mm at the back and 0.17 mm beneath the front keeper pads at the maximum camera height. The shell floor is 4.4 mm, rear and side walls are about 3.4 mm, and the specified latch beams and wall behind each latch pocket are 2.4 mm.
- Each latch contacts the pocket after about 0.25 mm of forward withdrawal, with 1.50 mm³ interference per hook at 0.65 mm. A rigid translation of each finger clears the insertion sweep at 0.75 mm of outward spread. This is a geometry check. The spring roots remain square and a face-down print stacks the spring arms across layer lines, so release effort and fatigue require a physical check. Support in the hook gap can alter the fit.
- Boolean checks against the stock follower assets at 715 combinations of wrist flex, wrist roll and jaw angle found no new intersections above 0.20 mm³ for the forearm, wrist, moving jaw or nearby motor solids. The registered wrist locator contact is 0.09371 mm³ and identical to the prior base. This sampled CAD check covers the nominal stock arm; it leaves the actual cable route and gaps between sampled poses for physical verification.
- The modeled USB and lens keepouts are clear. Plug in the cable that will be used on the robot to verify connector clearance and bend radius on both the bench and wrist. Preview the actual camera feed before moving the arm.

## Slice preview

See [the orthographic and isometric STL renders](review_views.png). The rear shell needs support under its raised underside and at the horizontal openings. The downward surface screening found about 2,158 mm² of faces steeper than 45° from vertical above the ground reference in the current STL orientation. This is a geometry screen, not an estimate of generated support area. Check that support can be removed from both driver passages and latch pockets. The bezel export is face-down and the same screen flags only about 17.5 mm², mainly under the spring details. Inspect those hooks and use localized support if the slicer preview shows unsupported starts. Keep the wrist hole bores and latch engagement faces clear of support scars.
