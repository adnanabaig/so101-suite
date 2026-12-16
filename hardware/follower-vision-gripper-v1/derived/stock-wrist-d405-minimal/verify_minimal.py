"""Verify the minimal stock-wrist D405 bracket (WO-015). Reads cad/*.stl; writes verify.txt.

Run: /home/adnan/Documents/3d-prints/.venv/bin/python verify_minimal.py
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
BM = run_path(str(HERE / "build_minimal.py"))
SC = run_path(str(R3D / "scene_frame.py"))["load"]()
FACE = run_path(str(R3D / "build_r3.py"))["FACE"]     # native wrist face patch at Z = -0.05
LINES, FAILS = [], []
FOV_H, FOV_V = 87.0, 58.0
OPEN_MAX = 40            # [M8] largest jaw opening that must stay in frame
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
    br = trimesh.load(HERE / "cad" / "D405_StockWrist_Minimal.stl")
    cam = trimesh.load(HERE / "cad" / "D405_body_envelope.stl")
    d, u, prb = BM["frame"]()
    r = np.cross(d, u)
    lens = np.asarray(BM["LENS"], float)
    log("INFO", f"pose: tilt {BM['TILT']}° below the wrist face toward the tips, yaw 0; lens (front-face centre) "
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
        loc, _, _ = br.ray.intersects_location([c + [0, -2.3, 30]], [[0, 0, -1]])   # under the head rim, beside the +X teardrop peak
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

    # ---- print orientation: on its side, X = x0 face on the bed, +X up -------------------------
    up = np.array([1.0, 0, 0])
    bed = br.bounds[0][0]
    n, cc = br.face_normals, br.triangles_center
    downish = (n @ -up) > cos(radians(45)) + 1e-3          # facing down, flatter than 45° from horizontal
    off_bed = cc[:, 0] > bed + 0.05
    sel = downish & off_bed
    flat = sel & ((n @ -up) > 0.999)
    log("INFO", f"print: on its side, the X = {bed:.2f} profile face on the bed (+X up), height {ext[0]:.1f} mm; "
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
            check(a < 1.0, f"print: {nm} at X={c[0]:+.1f} is teardropped toward +X (down-facing > 45° inside: "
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

    # ---- framing -----------------------------------------------------------------------------------
    fixed = SC["wrist"].vertices[SC["wrist"].vertices[:, 1].argmax()]

    def jaw_tip(mesh):
        v = mesh.vertices
        return v[np.argmax(np.hypot(v[:, 0] - 20.0, v[:, 1] + 5.0))]
    worst, vs, rg = 9.0, [], []
    for name in ("jaw_-10", "jaw_+0", "jaw_+20", "jaw_+40", "jaw_+60"):
        tip = jaw_tip(SC[name]); ang = int(name[4:])
        mid = (tip + fixed) / 2
        block = [mid + np.array([dx, dy, dz]) for dx in (-6, 6) for dy in (-6, 0) for dz in (-6, 6)]
        for off in (-9.0, 9.0):
            eye = lens + off * r
            row = []
            for lab, p in [("fixed", fixed), ("moving", tip)] + [(f"b{i}", b) for i, b in enumerate(block)]:
                q = p - eye; z = q @ d
                vv = 0.5 - 0.5 * (q @ u) / z / tan(radians(FOV_V / 2))
                hh = (q @ r) / z / tan(radians(FOV_H / 2))
                mg = min(vv, 1 - vv, 1 - abs(hh)) if z > 0 else -1
                occ = None
                for on, om in (("wrist", SC["wrist"]), ("bracket", br)):
                    if on == "wrist" and lab == "fixed":
                        continue
                    loc, _, _ = om.ray.intersects_location([eye], [q / np.linalg.norm(q)])
                    if len(loc) and (np.linalg.norm(loc - eye, axis=1) < np.linalg.norm(q) - 2.0).any():
                        occ = on
                row.append((lab, vv, hh, z, mg, occ))
            f_, mv = row[0], row[1]
            bm = min(x[4] for x in row[2:])
            occs = {x[5] for x in row if x[5]}
            if ang <= OPEN_MAX:
                worst = min(worst, f_[4], mv[4], bm if ang >= 0 else 9)
                if occs and ang >= 0:
                    worst = -1
            if ang == 0:
                vs += [f_[1], mv[1]]; rg += [f_[3], mv[3]]
            log("INFO", f"{name:8s} imager {off:+.0f}: fixed tip v {f_[1]:.2f} h {f_[2]:+.2f} range {f_[3]:.0f}; "
                        f"moving tip v {mv[1]:.2f} h {mv[2]:+.2f} range {mv[3]:.0f}; grasp block margin {bm:.2f}"
                        + (f"; OCCLUDED by {occs}" if occs else ""))
    check(worst >= 0.10, f"FRAMING: both tips (+ 12 mm grasp block, jaw ≥ 0°) in frame on both imagers for jaw "
                         f"-10..+{OPEN_MAX}° [M8] and unoccluded for jaw ≥ 0°, margin ≥ 0.10: {worst:.2f}")
    log("INFO", "FRAMING: at -10° (past closure) the moving tip passes behind the fixed finger, so the fixed finger hides it; "
                "that comes from the stock jaw geometry, not the mount")
    check(0.58 <= min(vs) and max(vs) <= 0.72, f"FRAMING: closed tips {min(vs):.2f}-{max(vs):.2f} down the image "
                                               f"(operator: jaws in the lower 35-40 %, 0.58-0.72)")
    check(min(rg) >= 70, f"FRAMING: closed-tip range {min(rg):.0f} mm ≥ 70 (D405 minimum depth)")

    # ---- structure ESTIMATE: strip as a 3D frame along its centreline ------------------------------
    structure(br, d, u, prb)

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
    cg = prb + (BM["CAM_D"] / 2) * d + (BM["CAM_H"] / 2) * u
    P = BM["profile"]()[1]
    A, K, Bp = np.array([0, *P["A"]]), np.array([0, *P["K"]]), np.array([0, *P["B"]])
    W = BM["x1"]() - BM["x0"]()
    W_TAB = BM["TAB_X1"] - BM["x0"]()
    xm = cg[0]
    # centreline: screws -> step -> web foot A -> web top B -> plate up to the CG level along u
    s_cg = (cg - prb) @ u
    pts = [np.array([xm, 0.0, BM["T_TAB"] / 2]), np.array([xm, BM["STEP_Y"], BM["T"] / 2]),
           np.array([xm, A[1], A[2]]), np.array([xm, K[1], K[2]]), np.array([xm, Bp[1], Bp[2]]),
           prb - (BM["PLATE_T"] / 2) * d + s_cg * u]
    pts[4] = prb - (BM["PLATE_T"] / 2) * d - (BM["LEDGE_H"] / 2) * u
    pts[4][0] = xm
    secs = [(W_TAB, BM["T_TAB"]), (W, BM["T"]), (W, BM["T"]), (W, BM["T"]), (W, BM["PLATE_T"])]
    log("INFO", f"ESTIMATE structure: camera {BM['CAM_MASS'] * 1000:.0f} g (58 g +10 %) + 10 g plug/cable share; "
                f"CG {np.round(cg, 1).tolist()}; lever from the wrist screws {np.linalg.norm(cg[1:]):.1f} mm; "
                f"E {E:.0f} MPa, G {G:.0f} MPa")
    worst_tilt, worst_s = {}, {}
    for lab, dirn in (("Z (gravity, arm horizontal)", (0, 0, -1)), ("Y (gravity, arm pointing down)", (0, -1, 0)),
                      ("X (gravity, wrist rolled 90°)", (1, 0, 0))):
        F = m * 9.81 * np.asarray(dirn, float)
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
    for edge in (BM["TAB_Y"][1], BM["TAB_Y"][0]):
        Tn = Mx / abs(edge) / 2
        check(Tn < 300 / 4, f"ESTIMATE wrist screw tension at 5 g, tab pivoting on its Y={edge:+.0f} edge: {Tn:.1f} N "
                            f"per screw (M3 into a captive steel nut, PETG head bearing ~300 N; ÷4 margin)")
    log("INFO", "original white mount: carried a ~10 g PCB camera on a ~3 mm strip (photos; not measured). "
                f"This strip is {BM['T']} mm thick and {W:.0f} mm wide at the bends for a {BM['CAM_MASS'] * 1000:.0f} g camera.")


if __name__ == "__main__":
    sys.exit(main())
