# WO-015 R2 candidate study: D405 framing for gripper visibility

**Status:** CAD candidate study only, from nominal geometry. Not sliced, not printed, and not a physical-fit claim. The installed WO-015 bracket stays on the arm.

**Requested by:** the operator, via the ME reviewer (term_20c3780b) and the Codex lead (term_687cdaa1), 2026-12-10. The brief is `.artifacts/agent-comms/claude-reviewer-to-me-framing-r2.md`.

**Gates:** all WO-015 gates are kept, plus the reviewer's F1 arm-sweep clearance gate (≥ 1.5 mm). `verify_r2.py` passes 46 and fails 1; the failure is a conditional USB item, below.

**Review:** ME reviewer ACCEPT as the design basis (`.artifacts/agent-comms/claude-me-review-r2-framing-study.md`). Must-fix F1 is done and CLOSED by the reviewer after an independent re-run (msg_bc824c29fc2a: bracket 2.04 mm, D405 6.47 mm). No print release.

## Answer in short
1. **The recorded 96 % opening (≈ 128° of jaw travel) cannot be kept in frame with the pinch in the lower third, from any feasible pose.**
   - The follower calibration `adnan-suite-follower.json` gives gripper range 1314..2836 ticks = 133.8°. 96.1 % ≈ 128°, assuming 0 % = closed [M13].
   - At 128° the moving tip is at R3 (92, −41, −24): beside and behind the wrist face.
   - Any pose that frames it (lens Z ≥ 60) pushes the closed pinch to the extreme image corner (h ≈ −0.9, v ≈ 0.9).
   - **Largest opening achievable with the R2 framing:**
     - 99° with the lens at Z 40 (this candidate);
     - 110° with the lens at Z 60 (taller mast, Pareto table below).
2. **Recommended candidate (roll 0, so the bracket still prints flat with no supports):**
   - Lens (front-face centre) at R3 (−5, −20, 40): 11 mm toward −X, 24 mm back toward the wrist pivot and 12 mm higher than WO-015.
   - Tilt 23.75° down (WO-015: 26°).
   - Yaw 35° toward the moving jaw (WO-015: 0°).
   - On the colour imager [M12]:
     - closed fixed tip, moving tip and gap at v 0.74 / 0.68 / 0.71, i.e. in the lower third;
     - gap at h −0.44, left of centre;
     - moving fingertip in frame and visible to **99°** (WO-015: **43°**, which matches the episode 8 frames);
     - 68 % of the image height above the pinch (operator target ≈ 70 %).
3. **Moments, R2 vs the installed WO-015 bracket:**
   - wrist_flex −19 % at roll 0, and +1 % worst case over wrist roll;
   - shoulder_lift −1 % at roll 0, and +6 % worst case over roll.
   - The R2 bracket is about 8 g heavier (≈ 19 g vs 10.6 g), which offsets most of the shorter lever.
4. **The operator's "shift back 10–15 mm and/or tilt 5–10° steeper" does not by itself recover the moving tip.** The miss is horizontal; yaw toward the moving jaw is the lever.
   - Back-shift alone (−10 / −15 mm) reaches 47–50° in this model (the reviewer's model gives 44–46°).
   - A steeper tilt raises the pinch toward the image centre: v 0.58 at 26°, 0.50 at 31°, 0.42 at 36°.
   - The study confirms the reviewer's finding.

## Pose study (`study/`)
- **Model**
  - R3 scene; moving tip on the fitted hinge (axis R3 Z through (21.13, 0.03), residual 1e-5 mm), extrapolated to 135°.
  - Pinhole 87 × 58° FOV, colour imager at −9 mm along the camera's across axis [M12], edge margin 0.05.
- **Feasibility of a pose:**
  - D405 envelope (+2 mm) clear of the wrist, servo, jaws −10..135° and the 420-pose wrist_flex × roll arm sweep;
  - fixed fingertip top, grasp gap and moving fingertip top not hidden by another body;
  - closed pinch range ≥ 70 mm.
- **R2 framing requirement:**
  - all three closed pinch points at v 0.667–0.85;
  - grasp gap |h| ≤ 0.45;
  - tilt 15–40°, |roll| ≤ 10° (the table stays in view ahead).

| Pose (lens R3; yaw / tilt) | Moving tip in frame (colour) | Closed pinch v / gap h | Notes |
| --- | --- | --- | --- |
| WO-015 installed (6, 4, 28; 0 / 26) | 43° | 0.63 / +0.04 | matches the episode 8 frames |
| Back-shift only (6, −6 / −11, 28; 0 / 26–36) | 47–50° | 0.58 → 0.42 as tilt steepens | the operator's literal suggestion; reviewer's model: 44–46° |
| Reviewer A (6, −6, 28; 30 / 21) | 82° geometric, fingertip top visible to 80° | 0.71–0.76 / −0.47 | D405 envelope hits the arm sweep (87 mm³) |
| Reviewer B (6, −11, 33; 30 / 21) | 86° geometric, fingertip top visible to 85° | 0.72–0.78 / −0.47 | envelope clear; pinch slightly off-centre |
| Reviewer C (6, −6, 28; 25 / 26) | 77° geometric, fingertip top visible to 75° | 0.61–0.65 / −0.37 | envelope hits the arm sweep (20 mm³); pinch above the lower third |
| Lowest mast, Z ≤ 30 (−5, 5, 30; 38.75 / 26.25) | 85° | 0.69–0.78 / −0.45 | wrist_flex lever 82 mm (+5) |
| **R2 candidate (−5, −20, 40; 35 / 23.75)** | **99°** | **0.68–0.74 / −0.44** | lever 56.6 mm; the chosen Pareto point |
| Taller mast (−5, −20, 60; 37.5 / 32.5) | 110° | 0.67–0.73 / −0.44 | +20 mm mast, heavier, softer |
| Any pose framing 128° | — | pinch at h ≈ −0.9, v ≈ 0.9 | lens Z ≥ 60; rejected: pinch in the corner |

- **Side and lateral placements (lead directive):**
  - A camera on the +X side looking across the jaw plane (lens X ≥ 40) can frame the full opening (135°), but only with the closed pinch at the far image edge (h −0.8 to −0.94).
  - With the pinch centred (|h| ≤ 0.45), the only +X-side result reached 93°, from (80, −20, 80) with a 30° roll. That is a long, heavy arm, worse than the candidate on every count.
  - A lateral (+X) lens offset on its own does not help: the binding constraint is the fixed tip at the left image edge. That is why the candidate sits at X −5.
  - **Recommendation:** retire full-open visibility as a requirement and rely on proprioception (gripper.pos) above about 100°.
- **Pareto (roll 0, `study/roll0_v2.jsonl`), wrist_flex lever vs opening kept in frame:**
  - 50 mm → 95°;
  - 56 mm → 99–103°;
  - 57 mm → 110°.
- **Method corrections in this study (disclosed):**
  - The first constrained search (`csearch.py` v1) used a sight-line test that called a tip hidden whenever the ray touched its own finger. Its results were discarded (`study/search.json` is the earlier unconstrained geometric pass, kept for reference only).
  - v2 tested the tip-end vertex at mid-height, which still penalised low cameras. The final runs (`roll0_v2.jsonl`, `verify_r2.py`) test the fingertip **top edge**, which is what a camera above sees.
  - `csearch2_10.jsonl` and `balanced_h0.45.jsonl` used v2; they are kept, and their low-Z results are pessimistic.

## Candidate geometry (`build_r2.py`)
- **Construction:** same as WO-015. One profile is extruded along the camera's across axis r; with yaw, r = Rz(−35°)·X, so the extrusion direction is still horizontal.
  - The part still prints on its side (local x0 face on the bed, +r up). Every seat face is a vertical wall: 0 mm² overhang, no bridges, all four holes teardropped toward +r.
  - A full-width tab would swing over the wrist-flex link. The profile is therefore split at local z 16:
    - upper part: full width, 32.4 mm;
    - lower part: narrow, 17.5 mm, around the wrist screws.
- **Carried over from WO-015:**
  - wrist interface: pitch 8.12 [M1], Ø3.4 holes, 4 mm tab, M3×10 into the captive nuts;
  - plate 5 mm, M3×8 camera screws (3.0 mm insertion), slots ±0.7 mm, row height 21 mm [M5], ledge 6 × 3 mm.
- **Changes from WO-015:**
  - yaw 35°, tilt 23.75°, lens (−5, −20, 40);
  - web 6.5 mm (WO-015: 5);
  - knee at local (y −17, z 19);
  - step at local y −7.5. The yawed tab puts the screws at local y ∓2.11;
  - tab rear edge at local y −15 (WO-015: −16).
- **Size:** 14.84 cm³ (≈ 19 g at the WO-015 slice fill ratio). Envelope 50 × 69 × 67 mm.

## Gates (`verify_r2.py` → `verify.txt`: 46 PASS, 1 FAIL)
- **Jaw clearance:**
  - bracket and D405 vs wrist, servo and jaws −10..100°: penetration ≤ 0.02 mm (face contact);
  - closest bracket point to a jaw: 1.85 mm (WO-015: 1.49).
- **Seats:**
  - tab on the wrist face patch: 286 mm² (78 %);
  - D405 rear face: 1172 mm²;
  - ledge: 745 mm².
- **Wrist screws:** vertical Ø5.2 driver open to both head seats, and the heads bear on the tab.
  - M3×10: full 2.4 mm nut engagement, tip at Z −6.0 (pocket to −6.78).
- **Camera screws:** M3×8 at 3.0 mm insertion (D405 maximum 4.0), driver line clear for 70 mm, heads bear on the plate.
- **USB plug envelope (32 × 9 × 14 mm) vs the static scene and bracket:** clear on both sides.
- **Arm sweep (420 poses):** no overlap for the bracket, the D405 or the −X plug.
  - **F1 clearance gate:** minimum gap (exact `manifold.min_gap`) is **2.04 mm** for the bracket (gate ≥ 1.5 mm) and 6.44 mm for the D405.
  - The bracket's closest pose is wrist_flex −25° / roll −45°, at the tab's rear +x corner.
  - Reference: the installed WO-015 bracket is at **0.40 mm** (wrist_flex −25° / roll −15°, at its knee). This is advisory: look for rubbing marks by hand, torque off.
  - **FAIL: plug +X, 3 poses**, all at wrist_flex +95° with roll 105–135° (plug against the lower arm).
  - A plug body of 24 mm or less (short straight or right-angle USB-C) clears all 420 poses. This only matters if the USB-C port is on the +r side [M6].
- **Print:** on its side with +r up, height 32.4 mm, 547 mm² on the bed; 0 mm² overhang, 0 mm² bridges, all bores open.
- **Framing:** as in the short answer.
  - The right IR imager (+9) keeps the moving tip in frame to 109°.
  - The bracket tab shows in the bottom of the image (h ≈ 0, v ≈ 0.85–1.0, `views/predicted_view_r2_vs_wo015.png`). It hides neither fingertip.
- **Structure (hand estimate):**
  - worst optical-axis sag 0.137° at 1 g (≤ 0.15°);
  - 5 g stress 2.6 MPa in-layer and 1.6 MPa across the layer bond (÷4 margin limits 11.2 / 5.0);
  - wrist screw tension ≤ 11 N.

## F1 rework (reviewer must-fix, 2026-12-11)
- **Finding:** the first R2 version had 0 overlapping poses, but its minimum gap to the wrist-flex link was 0.08 mm (my `min_gap`; the reviewer's sampled value was ≤ 0.23 mm). It was at the underside of the wide section, at the local z 14 split, at wrist_flex −95° / roll −15°.
- **Changes:**
  - split raised to local z 16;
  - narrow lower section ends at local x 8 (was 9);
  - tab rear edge at local y −15 (was −16).
- **Effect:**
  - minimum clearance 0.08 → **2.04 mm**;
  - stiffness estimate 0.137° → 0.139° (≤ 0.15°);
  - tab seat 311 → 286 mm²;
  - volume 15.25 → 14.84 cm³;
  - framing unchanged.
- **New gate:** `verify_r2.py` now enforces a ≥ 1.5 mm arm-sweep clearance (`CLEAR_MIN`) alongside the overlap check.

## Moments (`verify_r2.py` MOMENT lines)
- **Axes:** the joint axes from MuJoCo `so101.xml`, mapped into R3 (`study/joints.py`), are parallel to R3 Z:
  - wrist_flex through (1.8, −84.5);
  - shoulder_lift through (−115.8, −247.4).
- **Payload:** D405 64 g (+10 %), 10 g plug/cable share, plus the bracket.

| | WO-015 installed | R2 candidate | Change |
| --- | --- | --- | --- |
| Payload | 84 g, CG (5.9, −7.8, 32.0) | 93 g, CG (−11.7, −28.7, 41.6) | +9 g |
| wrist_flex, roll 0 | 63.8 N·mm (lever 77.1) | 51.4 N·mm (lever 56.5) | −12.4 N·mm (−19 %) |
| wrist_flex, worst over roll | 78.7 N·mm | 79.1 N·mm | +1 % |
| shoulder_lift, roll 0 | 223.9 N·mm | 221.9 N·mm | −1 % |
| shoulder_lift, worst over roll | 245.2 N·mm | 260.1 N·mm | +6 % |

For scale, the STS3215 is rated about 2.9 N·m (≈ 2900 N·mm) stall, so these changes are under 1 % of it.

## Physical verification procedure (only after the review and the operator's go; nothing in this study touches the rig)
1. **Measure [M1, M5, M6, M12, M13]:**
   - wrist screw pitch;
   - D405 rear thread row height above its bottom face;
   - which side the USB-C port is on, and the plug body length;
   - which imager feeds the colour stream: the colour image should match the left imager's view; cover one lens and watch;
   - the gripper encoder-to-angle map: command 0 / 25 / 50 / 75 / 96 % and photograph the jaw angle against a protractor.
2. **Before any print, a framing mock-up with no new part:**
   - Hold the D405 by hand or with a jig at the candidate pose: lens about 24 mm behind and 12 mm above the current one, turned 35° toward the moving jaw and tilted 24° down.
   - Record frames at 0 / 60 / 100 % gripper.
   - Accept if the closed tips sit in the lower third and the moving tip stays in frame up to the angle matching about 99°.
3. **If it is printed later (after a separate print release):**
   - **Fit check, torque off, arm at rest:**
     - tab flat on the wrist face (no rock; 0.05 mm feeler);
     - M3×10 to snug, then the camera with M3×8;
     - D405 flat on the plate and on the ledge.
   - **Clearance check, torque off, by hand:**
     - jaw −10 to full open: no contact, with a paper shim at the hub (design minimum 1.85 mm);
     - wrist_flex through its full range at roll 0, ±90° and 105–135°: watch the +X plug against the lower arm.
   - **Live framing:** record the same 0 / 60 / 100 % sequence as episode 8 and compare with `views/predicted_view_r2_vs_wo015.png`.

## Unmet constraints and open items
- **96 % (≈ 128°) full-open visibility:** not met, and documented as unachievable with the R2 framing (the lead directive). The candidate reaches about 99°. Above that, rely on gripper.pos.
- **Table view:** 68 % of the image height above the pinch, against the operator's about 70 %.
- **Lower-third margin is thin:** closed moving tip at v 0.68 (the reviewer's convention gives 0.65). The hand-held mock-up decides; a 1–2° steeper tilt adds margin at a small cost in opening angle.
- **Pinch centring:** the grasp gap is at h −0.44, left of centre. Centring it costs opening angle, because the fixed tip is the left-edge constraint.
- **Moments:** shoulder_lift and wrist_flex do not drop in the worst-case roll. The heavier bracket cancels the shorter lever. Roll-0 wrist_flex drops 19 %.
- **Conditional fail:** the +X USB plug at wrist_flex +95° needs a plug body of 24 mm or less [M6].
- **Measurements still open:** [M1] pitch, [M5] row height, [M6] USB side and plug, [M12] colour imager side, [M13] encoder-to-angle map.
- **Model limits:** point-projection framing with no lens distortion; sim jaw sweep (sim meshes registered to the native wrist); a hand stiffness estimate, not FEA.

## Files
- **Build and check:**
  - `build_r2.py`: parametric candidate;
  - `verify_r2.py` → `verify.txt`;
  - `render_r2.py` → `views/`.
- **CAD:** `cad/D405_StockWrist_R2candidate.step` and `.stl`, plus `cad/D405_body_envelope_R2.stl`.
- **Views:**
  - `views/assembled_r2_vs_wo015.png`;
  - `views/predicted_view_r2_vs_wo015.png`;
  - `views/print_orientation_r2.png`.
- **`study/`:** search scripts and results.
  - The keep-out meshes are not stored (56 MB); `keepout.py` regenerates them in about 4 min.
  - Run from a scratch copy with `hinge.npz` and `joints.npz`. Use `OMP/OPENBLAS/TBB_NUM_THREADS=1`, 6 workers, nice 19.
- **`SHA256SUMS`.**
