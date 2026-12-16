# Fit and print review: D405 minimal stock-wrist bracket (WO-015)

By Claude ME, 2026-12-09. CAD and slice evidence; independent review is pending (Claude ME reviewer, then Codex). Full log: `verify.txt` (43 PASS / 0 FAIL).

## Part
- One piece, 10.45 cm³ (about 13 g solid PETG; less with infill).
- Envelope 31 × 36 × 55 mm.
- Strip 5 mm thick and 31 mm wide. The tab is 4 mm under the wrist screw heads.
- Plate 5 mm, with a 6 × 3 mm ledge under the camera.
- Radii R3 inside the bends and R1 on the outside corners.

## Fastener BOM
| Qty | Fastener | Where | Engagement |
|---|---|---|---|
| 2 | M3×10 socket head (DIN 912), steel | tab → wrist captive nuts | full 2.4 mm nut; tip Z -6.0 stays inside the 6.78 mm pocket. **The stock M3×8 gives only 0.5 mm: do not reuse it.** |
| 2 | M3×8 socket head (DIN 912), steel | 5 mm plate → D405 rear M3×0.5 | **3.0 mm insertion** (6 threads; maximum 4.0). 0.4 N·m (RealSense). |

Measure the actual protrusion through the printed plate before fitting the camera. It must be ≤ 4.0 mm.

## Install order (see `views/profile_and_install.png`, `views/driver_access_cable_exit.png`)
1. **Bracket first, camera off.** Seat the tab on the wrist face and drive both M3×10 screws straight down. A Ø5.2 vertical driver is open to both heads.
2. **Seat the camera.** Set the D405 on the ledge, with its rear face flat on the plate (1153 mm² contact, 414 mm² on the ledge).
3. **Camera screws.** Drive both M3×8 from behind, along the screw axis. The driver line is clear for 70 mm.
4. **Cable.** The USB-C exits sideways. The plug side is unconfirmed, so both 32 × 9 × 14 mm keep-outs are clear of the arm, the jaws and the sweep. Run the cable back along the wrist, with a loop for roll ±150°.
5. **Removal is the reverse.** The camera comes off first, because it sits over the wrist screws.

## Fit (CAD)
- **Contact with the arm:**
  - No penetration of the wrist, servo or jaws at -10…100°. The bracket touches the wrist face to 0.018 mm, which is face contact.
  - The tab seats on 94 % of its underside on the wrist face patch.
  - The tab is trimmed at X 9 beside the moving-jaw hub. **The closest jaw approach is 1.49 mm.** Check this first on the real arm.
- **Arm sweep:** 0 collisions across 420 poses for the bracket, the D405 and both USB plugs. The stock mount also has 0.
  - The rear riser goes up to Z 17 before it turns back, because the wrist-flex link sweeps Y ≤ -22 up to Z 12.
  - An earlier low web hit the link in 120 poses.
- **Framing:**
  - Closed tips sit 0.63 down the image at 92 mm.
  - Both imagers keep both tips and the 12 mm grasp block in frame through +40° (margin 0.13).
  - At -10°, past closure, the fixed finger hides the moving tip. That comes from the stock jaw geometry.
  - **Physical check still needed:** a live D405 frame, closed and open, with the USB cable fitted. Assumptions: the lens is at the front-face centre and the imagers are ±9 mm apart.

## Structure (ESTIMATE, hand calculation; not FEA or test)
**Model:** the bracket as a 3D frame along its centreline, from the wrist screws to the camera CG:
- 64 g camera (58 g +10 %) plus a 10 g plug and cable share;
- 33.6 mm lever;
- E 1800 MPa (conservative PETG).

**Results:**
- **Sag at 1 g:** the worst optical-axis rotation is 0.10°, with gravity along Y (arm pointing down). The limit is ≤ 0.15°.
- **Stress at 5 g:** 2.3 MPa along the layers and 1.3 MPa on the layer bond. The limits are 11 and 5 MPa (÷4 margin).
- **Wrist screw tension at 5 g:** at most 12 N per screw.

**Why this section:** the original mount carried a small PCB camera, estimated from the photos at about 10 g on a strip about 3 mm thick (not measured). This strip is 5 mm thick, and the tab is 4 mm, for a D405 more than 6× heavier. Printed on its side, all in-plane bending at the bends runs along the layers.

## Print
**Orientation:** on its side, with the X = -9.5 profile face on the bed and +X up.
- Height 31 mm; 377 mm² of bed contact.
- Sloped overhang 0.00 mm² and horizontal bridges 0.0 mm²: **no supports**.

**Faces and holes:**
- The tab seat, plate seat and ledge are all vertical walls.
- The wrist holes and camera slots are horizontal in this orientation. They are teardropped to +X, with 0.00 mm² down-facing inside.

**Settings used (lead decision msg_17f6502922ed):**
- Bambu X2D full machine preset, Generic PETG @BBL X2D, 0.4 mm nozzle, Textured PEI.
- 0.20 mm layers, 4 walls, 30 % gyroid.
- Supports off. No brim: the whole 377 mm² profile is on the bed, and a brim would leave burrs on the bottom edges of the seat faces.

**Slice** (`slice_minimal.txt`; `print/D405_StockWrist_Minimal_X2D_PETG.gcode.3mf`, read-only):
- **42 min, 8.33 cm³ = 10.6 g PETG** (1.27 g/cm³). No slicer warning.
- The G-code contains "X2D start gcode". Every setting above was read back from the G-code.
- **0 support extrusion** in the G-code.
- The part registers to the as-sliced mesh to 0.002 mm. The CLI rotated it 164.5° about z, still on its side.
- No extrusion inside any wrist hole or camera slot.
- 91 mm of bridge path, only where the four hole apexes close and on the trimmed tab top. No seat face is affected.

**Defect found and fixed during slicing:** the CAD first sent for review (STEP `443b971f…`, STL `2dafb897…`) had **no camera slots**. The cutter extruded the wrong way along the screw axis, and the earlier verify did not test for an open bore.
- Fixed with an explicit extrusion direction.
- Verify now probes every bore core: 43 PASS / 0 FAIL.
- The slot top is now a single 45° apex instead of a 1.4 mm flat ceiling. The apex reaches 3.1 mm from the screw axis toward +X, just past the Ø5.5 head; the head still bears around the rest of the slot.

## Operator measurements before fit release
- **M1:** wrist screw centre distance on the reinstalled gripper (CAD 8.12).
- **M2:** heads of the wrist screws on hand (DIN 912 Ø5.5 assumed).
- **M5:** D405 thread-row height above the camera bottom (21 assumed; the slots give ±0.7).
- **M6:** USB-C plug side and overmold length (32 mm assumed).
- **M8:** the largest jaw opening that must stay in frame (40° assumed).
- **M12:** the preferred tip height in the image (0.63 now).
