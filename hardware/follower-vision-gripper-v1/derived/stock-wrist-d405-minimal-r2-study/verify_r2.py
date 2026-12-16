"""Verify the R2 CANDIDATE yawed D405 bracket (study only; same gates as WO-015). Reads cad/*.stl; writes verify.txt.

Run: /home/adnan/Documents/3d-prints/.venv/bin/python verify_r2.py
Every line is PASS / FAIL / INFO; exit 1 on any FAIL. ESTIMATE = hand calculation, not FEA or test.
Scene, jaw sweep and arm sweep are the WO-012 R3 exports (stock-wrist-d405-r3-two-part/scene).
"""
import sys
from math import cos, radians, sin, tan
from pathlib import Path
from runpy import run_path

import manifold3d as mf
import numpy as np
import shapely.geometry as sg
import trimesh

HERE = Path(__file__).resolve().parent
R3D = HERE.parent / "stock-wrist-d405-r3-two-part"
BM = run_path(str(HERE / "build_r2.py"))
SC = run_path(str(R3D / "scene_frame.py"))["load"]()
FACE = run_path(str(R3D / "build_r3.py"))["FACE"]     # native wrist face patch at Z = -0.05
LINES, FAILS = [], []
FOV_H, FOV_V = 87.0, 58.0
OPEN_MAX = 95            # R2 study target (moving tip in frame, colour imager); 96 % ~ 128 deg is NOT reachable
CLEAR_MIN = 1.5          # F1: arm-sweep minimum clearance gate
NUT_TOP, NUT_BOT = -3.48, -3.48 - 2.4    # captive M3 nut in the wrist (native CAD)


def log(tag, msg):
    LINES.append(f"{tag:5s} {msg}")
    print(LINES[-1])
    if tag == "FAIL":
        FAILS.append(msg)


def check(ok, msg):
    log("PASS" if ok else "FAIL", msg)
    return ok


def man(mesh):
    mesh = mesh.copy(); mesh.merge_vertices()
    mm = mf.Manifold(mf.Mesh(vert_properties=np.asarray(mesh.vertices, np.float32),
                             tri_verts=np.asarray(mesh.faces, np.uint32)))
    if mm.status() != mf.Error.NoError or mm.volume() <= 0:
        mm = man(mesh.convex_hull)
    return mm


def obox(c, ax, ext):
    Tm = np.eye(4); Tm[:3, :3] = np.column_stack(ax); Tm[:3, 3] = c
    return trimesh.creation.box(extents=ext, transform=Tm)


def depth(a, b):
    ov = a ^ b
    if ov.volume() <= 0:
        return 0.0, 0.0
    bb = ov.bounding_box()
    return ov.volume(), min(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2])


def main():
    br = trimesh.load(HERE / "cad" / "D405_StockWrist_R2candidate.stl")
    cam = trimesh.load(HERE / "cad" / "D405_body_envelope_R2.stl")
    d, u, prb = BM["frame"]()
    r = np.cross(d, u)
    lens = np.asarray(BM["LENS"], float)
    log("INFO", f"pose: tilt {BM['TILT']}° below the wrist face toward the tips, yaw {BM['YAW']}° toward the moving jaw, roll 0; lens (front-face centre) "
                f"{lens.tolist()}; camera rear-bottom edge {np.round(prb, 2).tolist()}")

    # ---- integrity -------------------------------------------------------------------
    check(br.is_watertight and br.is_volume and br.body_count == 1,
          f"bracket: one closed solid, {br.volume / 1000:.2f} cm³ (~{br.volume / 1000 * 1.27:.1f} g solid PETG)")
    ext = br.bounds[1] - br.bounds[0]
    log("INFO", f"bracket envelope X {ext[0]:.1f} x Y {ext[1]:.1f} x Z {ext[2]:.1f} mm; strip {BM['T']} mm, "
                f"tab {BM['T_TAB']} mm under the heads, plate {BM['PLATE_T']} mm")
    B, C = man(br), man(cam)

    # ---- interference: wrist, servo, jaws -10..100° -----------------------------------
    scene = {k: man(v) for k, v in SC.items() if k != "stock_cam_mount"}
    for nm, mm in (("bracket", B), ("camera", C)):
        res = [(*depth(mm, sm), k) for k, sm in scene.items()]
        w = max(res, key=lambda x: x[1])
        check(w[1] < 0.05, f"{nm} vs wrist, servo and jaws -10..100°: max penetration {w[1]:.3f} mm ({w[2]}), "
                           f"max overlap {max(x[0] for x in res):.3f} mm³ (≤ 0.05 mm = face contact)")
    jaw_gap = min(trimesh.proximity.signed_distance(SC[k], br.vertices[br.vertices[:, 2] < 8]).max() * -1
                  for k in SC if k.startswith("jaw_"))
    log("INFO", f"closest bracket vertex (Z < 8) to any jaw pose: {jaw_gap:.2f} mm")
    inset = man(trimesh.Trimesh(*[np.array(x) for x in _tess(BM["camera"](inset=0.05))]))
    ov = (B ^ inset).volume()
    check(ov < 0.05, f"bracket vs D405 body (0.05 mm inset) overlap {ov:.3f} mm³ (seat faces touch by design)")

    # ---- seat: wrist face and camera ---------------------------------------------------
    sec = br.section(plane_origin=(0, 0, 0.02), plane_normal=(0, 0, 1))
    under = sg.MultiPolygon([sg.Polygon(p[:, :2]) for p in sec.discrete if len(p) > 3]).buffer(0)
    face = sg.Polygon(FACE)
    contact = under.intersection(face).area
    check(contact > 0.5 * under.area and contact > 200, f"tab seat on the wrist face patch: {contact:.0f} mm² of "
          f"{under.area:.0f} mm² tab underside ({contact / under.area:.0%}); patch {face.area:.0f} mm²")
    check(br.bounds[0][2] > -0.01, f"nothing below the wrist face (min Z {br.bounds[0][2]:.3f})")
    # camera rear face on the plate, bottom on the ledge
    def seat_area(normal, point):
        # normal points from the camera into the bracket
        s = br.section(plane_origin=point + normal * 0.02, plane_normal=normal)
        c = cam.section(plane_origin=point - normal * 0.02, plane_normal=normal)
        if s is None or c is None:
            return 0.0
        T2 = trimesh.geometry.plane_transform(point, normal)
        def polys(sec_):
            out = []
            for p in sec_.discrete:
                q = trimesh.transform_points(p, T2)[:, :2]
                if len(q) > 3:
                    out.append(sg.Polygon(q))
            g = None
            for p in sorted(out, key=lambda p: -p.area):
                g = p if g is None else g.symmetric_difference(p)
            return g
        return polys(s).intersection(polys(c)).area
    a_rear = seat_area(-d, prb + 0.0 * d)
    a_bot = seat_area(-u, prb + 3.0 * d)
    check(a_rear > 400, f"D405 rear face seats flat on the plate: {a_rear:.0f} mm² contact")
    check(a_bot > 60, f"D405 bottom rests on the ledge: {a_bot:.0f} mm² contact (sets the row height datum)")

    # ---- wrist screws ------------------------------------------------------------------------
    for c in BM["wrist_screws"]():
        blocked = []
        for rr in (0, 1.3, 2.6):
            for a in np.linspace(0, 2 * np.pi, 16, endpoint=False):
                o = c + [rr * cos(a), rr * sin(a), 120]
                loc, _, _ = br.ray.intersects_location([o], [[0, 0, -1]])
                if len(loc) and loc[:, 2].max() > BM["T_TAB"] + 0.01:
                    blocked.append(round(float(loc[:, 2].max()), 1))
        check(not blocked, f"wrist screw X={c[0]:+.2f}: vertical Ø5.2 driver open from above to the head seat "
                           f"(bracket fitted, camera off)" + (f"; blocked at Z {blocked[:3]}" if blocked else ""))
        loc, _, _ = br.ray.intersects_location([c - 2.3 * r + [0, 0, 30]], [[0, 0, -1]])   # under the head rim, round side (opposite the +r peak)
        seat = loc[:, 2].max() if len(loc) else None
        check(seat is not None and abs(seat - BM["T_TAB"]) < 0.02, f"wrist screw X={c[0]:+.2f}: head bears on the "
                                                                    f"tab top at Z={seat}")
        head = trimesh.creation.cylinder(radius=BM["HEAD_D"] / 2, height=BM["HEAD_H"]).apply_translation(
            c + [0, 0, BM["T_TAB"] + 0.01 + BM["HEAD_H"] / 2])
        v = (man(head) ^ B).volume()
        check(v < 0.01, f"wrist screw X={c[0]:+.2f}: socket head envelope clear of the strip step ({v:.3f} mm³)")
        cv = (man(head) ^ C).volume()
        log("INFO", f"wrist screw X={c[0]:+.2f}: head vs fitted D405 {cv:.2f} mm³ "
                    f"({'the camera covers the screw: fit the bracket first, the camera second' if cv > 0 else 'clear'})")
    for L_ in (8, 10):
        tip = BM["T_TAB"] - L_
        eng = min(NUT_TOP, max(tip, NUT_BOT)) - NUT_TOP
        log("INFO", f"stock M3x{L_} in the wrist: tip Z {tip:.1f}, captive-nut engagement {-eng:.1f} of 2.4 mm"
                    + (" (full; specified)" if -eng >= 2.39 else " (too short)"))
    tip = BM["T_TAB"] - 10
    check(tip >= -6.78 + 0.2 and BM["T_TAB"] - 10 <= NUT_BOT + 0.2,
          f"wrist screws M3x10: full 2.4 mm nut engagement and tip Z {tip:.1f} stays inside the nut pocket (to -6.78)")

    # ---- camera screws ------------------------------------------------------------------------
    ins = 8 - BM["PLATE_T"]
    check(2.5 <= ins <= 4.0, f"camera screws M3x8 through the {BM['PLATE_T']} mm plate: insertion {ins:.1f} mm "
                             f"(D405 maximum 4.0, ≥ 2.5 = 5 threads of 0.5 pitch)")
    wrist_links = {k: SC[k] for k in ("wrist", "servo")}
    for c in BM["camera_screws"]():
        h = c - (BM["PLATE_T"] + 0.05) * d
        hits = []
        for rr in (0, 1.5, 2.6):
            for a in np.linspace(0, 2 * np.pi, 12, endpoint=False):
                o = h + rr * (cos(a) * r + sin(a) * u) - d * 0.2
                for nm, mesh in [("bracket", br)] + list(wrist_links.items()):
                    loc, _, _ = mesh.ray.intersects_location([o], [-d])
                    if len(loc):
                        hits.append((nm, round(float(np.linalg.norm(loc - h, axis=1).min()), 1)))
        check(not hits or min(x[1] for x in hits) > 70, f"camera screw X={c[0]:+.1f}: driver line along the screw "
              f"axis clear for 70 mm behind the head" + (f"; nearest {min(hits, key=lambda x: x[1])}" if hits else ""))
        o = h - d * 3 - 2.3 * r          # under the head rim, on the round (-X) side of the slot
        loc, _, _ = br.ray.intersects_location([o], [d])
        seat = float(np.linalg.norm(loc - o, axis=1).min()) - 3 if len(loc) else None
        check(seat is not None and abs(seat) < 0.1, f"camera screw X={c[0]:+.1f}: head bears on the plate back "
                                                     f"({seat:.2f} mm off the nominal face)" if seat is not None else
              f"camera screw X={c[0]:+.1f}: no plate under the head")

    # ---- USB plug + strain relief envelopes, both sides (USB side unconfirmed) [M6] -----------
    centre = prb + (BM["CAM_D"] / 2) * d + (BM["CAM_H"] / 2) * u
    plugs = {}
    for s in (-1, 1):
        plugs["+X" if s > 0 else "-X"] = obox(centre + s * (BM["CAM_W"] / 2 + 16) * r, (r, d, u), (32, 9, 14))
    for k, p in plugs.items():
        pm = man(p)
        w = max([(depth(pm, sm)[0], sk) for sk, sm in scene.items()] + [((pm ^ B).volume(), "bracket")])
        check(w[0] < 0.05, f"USB-C plug envelope {k} side (32 x 9 x 14 mm) vs arm, jaws and bracket: "
                           f"{w[0]:.3f} mm³ ({w[1]})")

    # ---- arm sweep -------------------------------------------------------------------------------
    data = np.load(R3D / "scene" / "arm_sweep.npz")
    links = {b: man(trimesh.load(R3D / "scene" / f"link_{b}.stl")) for b in ("wrist", "lower_arm")}
    LT = {b: [links[b].transform(np.linalg.inv(data[b][i])[:3, :4].tolist()) for i in range(len(data["poses"]))]
          for b in links}
    stock_bad = {i for b in LT for i, lm in enumerate(LT[b]) if (man(SC["stock_cam_mount"]) ^ lm).volume() > 0.5}
    log("INFO", f"stock camera mount (reference): {len(stock_bad)} sweep poses collide")
    for nm, mm in (("bracket", B), ("D405", C), ("USB plug -X", man(plugs["-X"])), ("USB plug +X", man(plugs["+X"]))):
        bad = {i for b in LT for i, lm in enumerate(LT[b]) if (mm ^ lm).volume() > 0.5}
        check(not (bad - stock_bad), f"{nm}: wrist flex ±95° x roll ±150° (420 poses) vs wrist-flex link and lower "
                                     f"arm: {len(bad)} poses collide, {len(bad - stock_bad)} beyond the stock mount")
    # F1 (review 2026-12-11): overlap volume alone hid a 0.23 mm near-miss. Exact minimum gap per pose (manifold min_gap).
    for nm, mm in (("bracket", B), ("D405", C)):
        gaps = [(mm.min_gap(lm, 10.0), b, i) for b in LT for i, lm in enumerate(LT[b])]
        g, b, i = min(gaps)
        if nm == "bracket":
            ob = man(trimesh.load(HERE.parent / "stock-wrist-d405-minimal" / "cad" / "D405_StockWrist_Minimal.stl"))
            og, obb, oi = min((ob.min_gap(lm, 10.0), b_, i_) for b_ in LT for i_, lm in enumerate(LT[b_]))
            log("INFO", f"reference: installed WO-015 bracket minimum clearance {og:.2f} mm at {obb} pose wrist_flex "
                        f"{data['poses'][oi][0]:+.0f}° / roll {data['poses'][oi][1]:+.0f}° (advisory: visual check for rubbing)")
        check(g >= CLEAR_MIN, f"{nm}: minimum clearance to the wrist-flex link and lower arm over the 420-pose sweep "
                              f"{g:.2f} mm (≥ {CLEAR_MIN} mm: print tolerance + backlash + registration) at {b} pose "
                              f"wrist_flex {data['poses'][i][0]:+.0f}° / roll {data['poses'][i][1]:+.0f}°")

    # ---- print orientation: on its side, local x0 face on the bed, +r up -------------------------
    up = r / np.linalg.norm(r)
    bed = (br.vertices @ up).min()
    n, cc = br.face_normals, br.triangles_center
    downish = (n @ -up) > cos(radians(45)) + 1e-3          # facing down, flatter than 45° from horizontal
    off_bed = cc @ up > bed + 0.05
    sel = downish & off_bed
    flat = sel & ((n @ -up) > 0.999)
    log("INFO", f"print: on its side, the local x = {bed:.2f} profile face on the bed (+r up), height {np.ptp(br.vertices @ up):.1f} mm; "
                f"bed contact {br.area_faces[(n @ -up > 0.999) & ~off_bed].sum():.0f} mm²")
    check(br.area_faces[sel & ~flat].sum() < 1.0, f"print: sloped overhang flatter than 45°: "
                                                  f"{br.area_faces[sel & ~flat].sum():.2f} mm² (support-free)")
    check(br.area_faces[flat].sum() < 20.0, f"print: horizontal bridges {br.area_faces[flat].sum():.1f} mm² "
                                            f"(slot peaks only)")
    for nm, pts, ax in [("wrist hole", BM["wrist_screws"](), np.array([0, 0, 1.0]))] + \
                       [("camera slot", BM["camera_screws"](), d)]:
        for c in pts:
            near = np.linalg.norm(np.cross(cc - c, ax), axis=1) < 3.0
            a = br.area_faces[sel & near].sum()
            check(a < 1.0, f"print: {nm} at X={c[0]:+.1f} is teardropped toward +r (down-facing > 45° inside: "
                           f"{a:.2f} mm²)")
    # through-bores: sample a core (axis +- 0.6 r) along each hole over the part thickness: no material
    for nm, pts, ax, rad, z0, z1 in [("wrist hole", BM["wrist_screws"](), np.array([0, 0, 1.0]), BM["WRIST_HOLE_D"] / 2,
                                      -0.5, BM["T_TAB"] + 0.5)] + \
                                    [("camera slot", BM["camera_screws"](), d, BM["CAM_SCREW_D"] / 2,
                                      -BM["PLATE_T"] - 0.5, 0.5)]:
        e1 = np.cross(ax, [0.3, 0.5, 0.8]); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
        for c in pts:
            q = np.array([c + a * ax + 0.6 * rad * (cos(t) * e1 + sin(t) * e2) for a in np.linspace(z0, z1, 15)
                          for t in np.linspace(0, 2 * np.pi, 8, endpoint=False)] + [c + a * ax for a in np.linspace(z0, z1, 15)])
            inside = br.contains(q).sum()
            check(inside == 0, f"{nm} at X={c[0]:+.1f}: open through the part (Ø{1.2 * rad:.1f} core, {inside} of "
                               f"{len(q)} probe points in material)")
    log("INFO", "print: tab seat, plate seat and ledge are vertical walls in this orientation; the bends carry "
                "bending in the layer plane, so no bend is loaded across layer lines")

    # ---- framing (R2 requirement: pinch in the lower third near the centre; moving tip in frame on the colour imager) ----
    H = np.load(HERE / "hinge.npz"); hub = H["p"]
    j0 = SC["jaw_+0"]

    def jaw_at(th):
        m = j0.copy()
        m.apply_transform(trimesh.transformations.rotation_matrix(np.radians(-th), [0, 0, 1], [hub[0], hub[1], 0]))
        return m
    tip0 = j0.vertices[np.argmax(np.hypot(j0.vertices[:, 0] - 20.0, j0.vertices[:, 1] + 5.0))]

    def tip(th):
        return trimesh.transform_points([tip0], trimesh.transformations.rotation_matrix(
            np.radians(-th), [0, 0, 1], [hub[0], hub[1], 0]))[0]
    assert np.allclose(tip(100), SC["jaw_+100"].vertices[np.argmax(np.hypot(SC["jaw_+100"].vertices[:, 0] - 20.0,
                                                                            SC["jaw_+100"].vertices[:, 1] + 5.0))], atol=0.05)
    fixed = SC["wrist"].vertices[SC["wrist"].vertices[:, 1].argmax()]
    gap = (fixed + tip0) / 2
    others_static = [("wrist", SC["wrist"]), ("servo", SC["servo"]), ("bracket", br)]

    def proj(eye, p):
        q = p - eye; z = q @ d
        vv = 0.5 - 0.5 * (q @ u) / z / tan(radians(FOV_V / 2)); hh = (q @ r) / z / tan(radians(FOV_H / 2))
        return vv, hh, z, (min(vv, 1 - vv, 1 - abs(hh)) if z > 0 else -1)

    def blocked(eye, p, own, others, tol=3.0, self_r=10.0):
        q = p - eye; L = np.linalg.norm(q); e = q / L
        for nm_, m_ in others:
            loc, _, _ = m_.ray.intersects_location([eye], [e])
            if len(loc) and (np.linalg.norm(loc - eye, axis=1) < L - tol).any():
                return nm_
        if own is not None:
            loc, _, _ = own.ray.intersects_location([eye], [e])
            if len(loc):
                k = np.argmin(np.linalg.norm(loc - eye, axis=1))
                if np.linalg.norm(loc[k] - p) > self_r and np.linalg.norm(loc[k] - eye) < L:
                    return "own finger"
        return None
    def top(mesh, p, rad=6.0):
        vv_ = mesh.vertices; near = vv_[np.linalg.norm(vv_[:, :2] - p[:2], axis=1) < rad]
        return near[near[:, 2].argmax()]
    res = {}
    for off, lab in ((-9.0, "colour (left, -9) [M12]"), (9.0, "right IR (+9)")):
        eye = lens + off * r
        pin = []
        for nm_, p, own, oth in (("fixed tip", fixed, SC["wrist"], [("servo", SC["servo"]), ("jaw", j0), ("bracket", br)]),
                                 ("moving tip", tip0, j0, others_static), ("grasp gap", gap, None, others_static + [("jaw", j0)])):
            # in-frame on the tip-end vertex; visibility on the fingertip TOP edge (what the camera sees from above)
            vv, hh, z, mg = proj(eye, p); occ = blocked(eye, top(own, p) if own is not None else p, own, oth)
            pin.append((nm_, vv, hh, np.linalg.norm(p - eye), mg, occ))
            log("INFO", f"FRAMING {lab}: closed {nm_} v {vv:.2f} h {hh:+.2f} range {np.linalg.norm(p - eye):.0f} mm"
                        + (f"; OCCLUDED by {occ}" if occ else ""))
        thmax = -1
        for th in range(0, 136):
            vv, hh, z, mg = proj(eye, tip(th))
            if mg < 0.05 or (th % 5 == 0 and blocked(eye, top(jaw_at(th), tip(th)), jaw_at(th), others_static)):
                break
            thmax = th
        res[off] = (pin, thmax)
        log("INFO", f"FRAMING {lab}: moving tip in frame (margin ≥ 0.05) and unoccluded from 0 to {thmax}°")
    pin, thc = res[-9.0]
    check(all(x[5] is None and x[4] >= 0.05 for x in pin), "FRAMING colour imager: closed fixed tip, moving tip and "
          "grasp gap in frame (margin ≥ 0.05) and unoccluded")
    vs = [x[1] for x in pin]
    check(0.667 <= min(vs) and max(vs) <= 0.85, f"FRAMING colour imager: closed pinch {min(vs):.2f}-{max(vs):.2f} "
                                                f"down the image (R2 requirement: lower third, 0.667-0.85)")
    check(abs(pin[2][2]) <= 0.45, f"FRAMING colour imager: grasp gap at h {pin[2][2]:+.2f} (|h| ≤ 0.45 of the half-width)")
    check(thc >= OPEN_MAX, f"FRAMING colour imager: moving tip in frame to {thc}° (target {OPEN_MAX}°; WO-015 mount: 43°)")
    check(min(x[3] for x in pin) >= 70, f"FRAMING: closed pinch range {min(x[3] for x in pin):.0f} mm ≥ 70 (D405 minimum depth)")
    log("INFO", f"FRAMING: {min(vs):.0%} of the image height lies above the pinch (operator target ~70 % table view ahead)")
    vv, hh, z, mg = proj(lens - 9 * r, tip(128))
    log("INFO", f"FRAMING: 96 % gripper (≈128° from the 1314..2836 calibration, [M13]) moving tip on the colour imager: "
                f"h {hh:+.2f} v {vv:.2f} (in frame needs |h| ≤ 0.95) -> {'IN' if mg >= 0.05 else 'OUT OF'} frame; "
                "not reachable with the pinch in the lower third from any feasible pose (study/)")

    # ---- structure ESTIMATE: strip as a 3D frame along its centreline ------------------------------
    structure(br, d, u, prb)

    # ---- joint moments vs the installed WO-015 mount ----------------------------------------------------
    J = np.load(HERE / "joints.npz")      # MuJoCo so101.xml joint anchors/axes mapped into R3 (study/joints.py)

    def jm(parts):
        mt = sum(w for w, _ in parts); cg_ = sum(w * np.asarray(c, float) for w, c in parts) / mt
        o = {"g": mt, "cg": cg_}
        for jn in ("wrist_flex", "shoulder_lift"):
            p, a = J[jn + "_p"], J[jn + "_a"]; dd = cg_ - p
            lev = np.linalg.norm(dd - (dd @ a) * a)
            rp, ra = J["wrist_roll_p"], J["wrist_roll_a"]; dr = cg_ - rp; al = (dr @ ra) * ra; rad = np.linalg.norm(dr - al)
            lw = max(np.linalg.norm((rp + al + rad * np.array([cos(t), 0, sin(t)]) - p)
                                    - ((rp + al + rad * np.array([cos(t), 0, sin(t)]) - p) @ a) * a)
                     for t in np.linspace(0, 2 * np.pi, 361))
            o[jn] = (lev, mt * 9.81e-3 * lev, mt * 9.81e-3 * lw)
        return o
    dens = 1.27   # g/cm³ PETG, solid (slicer mass is lower: infill)
    old_br = trimesh.load(HERE.parent / "stock-wrist-d405-minimal" / "cad" / "D405_StockWrist_Minimal.stl")
    old_cam = trimesh.load(HERE.parent / "stock-wrist-d405-minimal" / "cad" / "D405_body_envelope.stl")
    cam_g = (BM["CAM_MASS"] + 0.010) * 1000
    old = jm([(cam_g, old_cam.center_mass), (10.6, old_br.center_mass)])          # WO-015 as sliced: 10.6 g
    new_g = br.volume / 1000 * dens * 10.6 / (8.33 * dens)                       # same fill ratio as the WO-015 slice
    new = jm([(cam_g, cam.center_mass), (new_g, br.center_mass)])
    for jn in ("wrist_flex", "shoulder_lift"):
        log("INFO", f"MOMENT {jn}: WO-015 {old[jn][1]:.1f} N·mm (lever {old[jn][0]:.1f} mm, {old['g']:.0f} g) -> "
                    f"R2 {new[jn][1]:.1f} N·mm (lever {new[jn][0]:.1f} mm, {new['g']:.0f} g): "
                    f"{new[jn][1] - old[jn][1]:+.1f} N·mm ({(new[jn][1] / old[jn][1] - 1):+.0%}); worst over wrist roll "
                    f"{old[jn][2]:.1f} -> {new[jn][2]:.1f} N·mm")
    log("INFO", f"MOMENT: R2 bracket ~{new_g:.1f} g estimated from volume ({br.volume / 1000:.2f} cm³) at the WO-015 slice "
                f"fill ratio; payload CG {np.round(old['cg'], 1).tolist()} -> {np.round(new['cg'], 1).tolist()} (R3); "
                "joint axes are parallel to R3 Z, so the lever is the XY distance to each axis (arm pose 0, roll 0)")

    (HERE / "verify.txt").write_text("\n".join(LINES) + f"\n\n{sum(l.startswith('PASS') for l in LINES)} PASS, "
                                                         f"{len(FAILS)} FAIL\n")
    print(f"\n{sum(l.startswith('PASS') for l in LINES)} PASS, {len(FAILS)} FAIL")
    return 1 if FAILS else 0


def _tess(shape):
    v, f = shape.tessellate(0.01, 0.2)
    return [(p.X, p.Y, p.Z) for p in v], f


def structure(br, d, u, prb):
    """Cantilever from the wrist screws through tab -> step -> web -> plate to the camera CG.
    Each segment: rectangular section width b (along X) x thickness t; small-rotation flexibility
    integral theta = sum( M_local / (E I or G J) ds ). Printed on its side, the in-plane bending
    stress runs along the layers (strong direction); out-of-plane bending and torsion load the
    layer bond, so those use the interlayer strength."""
    E, nu = 1800.0, 0.38                # N/mm², printed PETG (conservative; datasheets 2000-2100)
    G = E / (2 * (1 + nu))
    S_LAYER, S_BOND = 45.0, 20.0        # MPa, PETG along layers / layer bond (conservative)
    m = BM["CAM_MASS"] + 0.010          # + USB plug and cable share at the camera [M6]
    Mw = BM["Mw"]()
    cg_w = prb + (BM["CAM_D"] / 2) * d + (BM["CAM_H"] / 2) * u
    # work in the LOCAL (yaw-0) frame: x along the extrusion (camera across axis), so the WO-015 frame model applies
    d, u, prb, cg = Mw.T @ d, Mw.T @ u, Mw.T @ prb, Mw.T @ cg_w
    P = BM["profile"]()[1]
    A, K, Bp = np.array([0, *P["A"]]), np.array([0, *P["K"]]), np.array([0, *P["B"]])
    W = BM["x1"]() - BM["X0"]
    W_TAB = BM["X_TAB1"] - BM["X0"]
    xm = cg[0]
    pts = [np.array([xm, 0.0, BM["T_TAB"] / 2]), np.array([xm, BM["STEP_Y"], BM["T"] / 2]),
           np.array([xm, A[1], A[2]]), np.array([xm, K[1], K[2]]), np.array([xm, Bp[1], Bp[2]]),
           prb - (BM["PLATE_T"] / 2) * d + ((cg - prb) @ u) * u]
    pts[4] = prb - (BM["PLATE_T"] / 2) * d - (BM["LEDGE_H"] / 2) * u
    pts[4][0] = xm
    secs = [(W_TAB, BM["T_TAB"]), (W_TAB, BM["T"]), (W_TAB, BM["T_WEB"]), (W, BM["T_WEB"]), (W, BM["PLATE_T"])]
    log("INFO", f"ESTIMATE structure: camera {BM['CAM_MASS'] * 1000:.0f} g (58 g +10 %) + 10 g plug/cable share; "
                f"CG (R3) {np.round(cg_w, 1).tolist()}; lever from the wrist screws {np.linalg.norm(cg[1:]):.1f} mm; "
                f"E {E:.0f} MPa, G {G:.0f} MPa")
    worst_tilt, worst_s = {}, {}
    for lab, dirn in (("Z (gravity, arm horizontal)", (0, 0, -1)), ("Y (gravity, arm pointing down)", (0, -1, 0)),
                      ("X (gravity, wrist rolled 90°)", (1, 0, 0))):
        F = m * 9.81 * (Mw.T @ np.asarray(dirn, float))
        th = np.zeros(3)
        smax_layer = smax_bond = 0.0
        for (p0, p1), (b, t) in zip(zip(pts[:-1], pts[1:]), secs):
            L = np.linalg.norm(p1 - p0)
            et = (p1 - p0) / L
            ex = np.array([1.0, 0, 0])
            en = np.cross(et, ex)
            I_in = b * t ** 3 / 12          # bending in the YZ profile plane (about X)
            I_out = t * b ** 3 / 12         # bending about the in-plane normal
            J = b * t ** 3 / 3 * (1 - 0.63 * t / b)
            for s in np.linspace(0, 1, 41)[:-1] + 1 / 80:
                q = p0 + s * (p1 - p0)
                M = np.cross(cg - q, F)
                mt, mx, mn = M @ et, M @ ex, M @ en
                th += (mt / (G * J) * et + mx / (E * I_in) * ex + mn / (E * I_out) * en) * L / 40
                smax_layer = max(smax_layer, abs(mx) * (t / 2) / I_in)
                smax_bond = max(smax_bond, abs(mn) * (b / 2) / I_out + 3 * abs(mt) / (b * t ** 2))
        # camera axis rotation: component of th that moves the optical axis
        tilt = np.degrees(np.linalg.norm(np.cross(th, d)))
        worst_tilt[lab] = tilt
        worst_s[lab] = (smax_layer, smax_bond)
        log("INFO", f"ESTIMATE 1 g along {lab}: optical-axis rotation {tilt:.3f}°; peak stress {smax_layer:.2f} MPa "
                    f"in-layer, {smax_bond:.2f} MPa on the layer bond")
    t1 = max(worst_tilt.values())
    check(t1 <= 0.15, f"ESTIMATE stiffness: worst optical-axis sag change at 1 g {t1:.3f}° (≤ 0.15° ≈ 0.25 mm at "
                      f"the 92 mm tip range)")
    sl = max(v[0] for v in worst_s.values()) * 5
    sb = max(v[1] for v in worst_s.values()) * 5
    check(sl <= S_LAYER / 4 and sb <= S_BOND / 4, f"ESTIMATE strength at 5 g: {sl:.2f} MPa in-layer (≤ {S_LAYER / 4:.1f}), "
                                                  f"{sb:.2f} MPa on the layer bond (≤ {S_BOND / 4:.1f}); ÷4 margin")
    # wrist joint: two M3 into captive nuts, tab pivots about its front edge (Y 5) or rear edge (Y -16)
    Mx = m * 9.81 * 5 * max(abs(cg[2]), abs(cg[1]))
    for edge in (BM["TAB_Y"][1], BM["TAB_Y"][0]):   # local tab edges
        Tn = Mx / abs(edge) / 2
        check(Tn < 300 / 4, f"ESTIMATE wrist screw tension at 5 g, tab pivoting on its Y={edge:+.0f} edge: {Tn:.1f} N "
                            f"per screw (M3 into a captive steel nut, PETG head bearing ~300 N; ÷4 margin)")
    log("INFO", "original white mount: carried a ~10 g PCB camera on a ~3 mm strip (photos; not measured). "
                f"This strip is {BM['T']} mm thick and {W:.0f} mm wide at the bends for a {BM['CAM_MASS'] * 1000:.0f} g camera.")


if __name__ == "__main__":
    sys.exit(main())
