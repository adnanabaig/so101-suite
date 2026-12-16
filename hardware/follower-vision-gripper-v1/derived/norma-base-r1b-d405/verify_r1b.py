"""Verify the Norma base R1b halves and the L1' D405 bracket (WO-014; R1 gates ported). Reads cad/*.stl.
HX-30HM fit/insertion/retention gates live in screen_insertion_r1b.py and hx_check.py.

Exit 1 on any FAIL. Values marked ESTIMATE are hand calculations, not FEA or test.
"""

import sys
from math import radians, tan
from pathlib import Path
from runpy import run_path

import numpy as np
import shapely.geometry as sg
import trimesh

HERE = Path(__file__).resolve().parent
TS = run_path(str(HERE / "trade_study.py"))
NR = run_path(str(HERE / "norma_r1b.py"))
CN, man = TS["CN"], TS["man"]
CAD = HERE / "cad"
RESULTS = []


def log(level, msg):
    RESULTS.append((level, msg))
    print(f"{level:5s} {msg}")


def check(ok, msg):
    log("PASS" if ok else "FAIL", msg)
    return ok


def load(name):
    return trimesh.load(CAD / f"{name}.stl")


def overlap(a, b):
    return (man(a) ^ man(b)).volume()


def box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    return trimesh.creation.box(extents=hi - lo).apply_translation((lo + hi) / 2)


def oriented_box(c, axes, ext):
    T = np.eye(4); T[:3, :3] = np.column_stack(axes); T[:3, 3] = c
    return trimesh.creation.box(extents=ext, transform=T)


def loops_to_geom(loops):
    """Even-odd fill of section loops by nesting depth (robust to touching rings)."""
    from shapely.ops import unary_union
    polys = [sg.Polygon(p).buffer(0) for p in loops if len(p) > 3]
    polys = [q for q in polys if q.area > 1e-6]
    even, odd = [], []
    for i, q in enumerate(polys):
        rp = q.representative_point()
        depth = sum(1 for j, o in enumerate(polys) if j != i and o.area > q.area and o.contains(rp))
        (even if depth % 2 == 0 else odd).append(q)
    return unary_union(even).difference(unary_union(odd)) if odd else unary_union(even)


def steep_down(mesh, down, bed_level, region=None, limit=45.0):
    """Area facing print-down steeper than `limit` from vertical, off the bed. `down` is a unit
    vector in assembly coords; the bed is the plane down·p = bed_level."""
    n, c = mesh.face_normals, mesh.triangles_center
    s = n @ down
    sel = (s > np.cos(radians(90 - limit)) + 0.01) & (c @ down < bed_level - 0.05)
    if region is not None:
        sel &= region(c)
    flat = sel & (s > 0.995)
    return mesh.area_faces[sel].sum(), mesh.area_faces[flat].sum(), sel


def main():
    carrier, face, bracket = load("NormaR1b_base_carrier_L1pad"), load("NormaR1b_base_gearside_face"), \
        load("NormaR1b_D405_bracket")
    camera = load("D405_body_envelope_on_bracket")
    parts, jaws = TS["scene"]()
    base0 = parts.pop("base")
    lens, d, u = NR["lens_pose"]()
    r = np.cross(d, u)
    cam_c = lens - d * 11.5

    # ---- integrity ---------------------------------------------------------------
    for nm, m in (("carrier", carrier), ("face", face), ("bracket", bracket)):
        check(m.is_watertight and m.is_volume and m.body_count == 1, f"{nm}: one closed solid "
              f"({m.volume / 1000:.2f} cm³)")
    log("INFO", f"lens (D405 front-face centre) {np.round(lens, 2).tolist()}, axis {np.round(d, 3).tolist()}, "
                f"tilt {np.degrees(np.arccos(-d[2])):.1f}° from -z toward the jaws")

    # ---- split: halves equal the original base + pad features ------------------------
    # R1b removes the HX pocket/relief/window and adds the clamp pads inside the HX zone; compare outside it
    hxz = man(box((13.5, -16.0, 50.0), (66.0, 11.0, 66.0)))
    lowz = man(box((13.0, -16.5, 18.0), (63.0, 11.5, 53.0)))   # lateral pocket growth + end relief
    keep = lambda m_: m_ - hxz - lowz
    whole = man(carrier) + man(face)
    lost = (keep(man(base0)) - whole).volume()
    holes_m = None
    cyl = lambda x, y, r_, z0, z1: man(trimesh.creation.cylinder(radius=r_, height=z1 - z0, sections=64)
                                       .apply_translation((x, y, (z0 + z1) / 2)))
    for x, y in NR["SPLIT_SCREWS"]:
        for c_ in (cyl(x, y, NR["M2_CLEAR"] / 2, -10, 25), cyl(x, y, NR["M2_PILOT"] / 2, 25, 25 + NR["M2_PILOT_DEPTH"]),
                   cyl(x, y, NR["M2_HEAD_D"] / 2 * 1.42, 10, 25 - 5.47)):
            holes_m = c_ if holes_m is None else holes_m + c_
    for x, y in NR["DOWELS"]:
        holes_m += cyl(x, y, NR["DOWEL_SLIP_D"] / 2, NR["DOWEL_FACE_Z0"], 25) + cyl(x, y, NR["DOWEL_PRESS_D"] / 2, 25, 25 + NR["DOWEL_DEPTH_CARRIER"])
    expected = (keep(man(base0)) ^ holes_m).volume()
    check(lost <= expected + 10, f"outside the HX zone the split removes only the fastener/dowel holes: {lost:.1f} mm³ "
                                 f"removed vs ≤ {expected:.1f} mm³ (teardrop-peak bound) from the hole list")
    log("INFO", f"HX zone: base {(man(base0) ^ (hxz + lowz)).volume():.0f} mm³ -> halves "
                f"{(whole ^ (hxz + lowz)).volume():.0f} mm³ (pocket, relief, window minus pads)")
    check(overlap(carrier, face) < 0.5, f"carrier / face do not interpenetrate ({overlap(carrier, face):.2f} mm³)")
    # captive-horn check (norma-captive-horn/check_split.py) on the real halves, nominal horn
    horn = man(CN["load"](32)) + man(CN["load"](33))
    mx = max((man(carrier) ^ horn.translate((dx, 0, 0))).volume() for dx in np.linspace(0, 47, 189))
    check(mx < 0.5, f"nominal horn passes the carrier along +x 0..47 mm (max overlap {mx:.2f} mm³)")
    mz = max((horn ^ man(face).translate((0, 0, dz))).volume() for dz in np.linspace(-20, 0, 81))
    check(mz < 0.5, f"face reinstalls axially over the seated horn (max overlap {mz:.2f} mm³)")
    log("INFO", "operator values A/B/C: rerun with norma-captive-horn/check_split.py --horn-od A "
                "--projection B --center-screw-projection C")

    # fastener and dowel walls on the split
    def wall(mesh, xy, rad, zs, tear=False):
        """Min wall around a hole of radius rad; tear=True: teardrop hole, the hole is filled out to its
        peak (rad·√2) and the wall is counted from the peak radius (conservative)."""
        if tear:
            rad = rad * 2 ** 0.5
        worst = 9.0
        for z in zs:
            sec = mesh.section(plane_origin=(0, 0, z), plane_normal=(0, 0, 1))
            if sec is None:
                return -1
            g = loops_to_geom([p[:, :2] for p in sec.discrete])
            pt = sg.Point(xy)
            hole = pt.buffer(rad + 0.05)
            solid = g.union(hole)
            if not solid.buffer(-1e-3).contains(pt):
                return -1
            worst = min(worst, solid.exterior.distance(pt) - rad if solid.geom_type == "Polygon"
                        else min(gg.exterior.distance(pt) for gg in solid.geoms) - rad)
            for gg in ([solid] if solid.geom_type == "Polygon" else solid.geoms):
                for ring in gg.interiors:
                    if not sg.Polygon(ring).contains(pt):
                        worst = min(worst, sg.Polygon(ring).exterior.distance(pt) - rad)
        return worst
    for x, y in NR["SPLIT_SCREWS"]:
        wc = wall(carrier, (x, y), NR["M2_PILOT"] / 2, np.linspace(25.3, 25 + NR["M2_PILOT_DEPTH"] - 0.3, 6))
        seat_hits, _, _ = face.ray.intersects_location([[x + NR["M2_CLEAR"] / 2 + 0.5, y, -50]], [[0, 0, 1]])
        z_seat = seat_hits[:, 2].min()           # counterbore ceiling
        wf = wall(face, (x, y), NR["M2_CLEAR"] / 2, np.linspace(z_seat + 0.2, 24.7, 5))
        check(wc >= 1.0 and wf >= 0.8, f"M2 split screw at ({x}, {y}): wall {wc:.2f} mm around the pilot, "
                                       f"{wf:.2f} mm around the clearance hole")
    for x, y in NR["DOWELS"]:
        zf = face.ray.intersects_location([[x, y, 25.5]], [[0, 0, -1]])[0]
        wf = wall(face, (x, y), NR["DOWEL_SLIP_D"] / 2, np.linspace(NR["DOWEL_FACE_Z0"] + 0.2, 24.7, 5))
        wc = wall(carrier, (x, y), NR["DOWEL_PRESS_D"] / 2, np.linspace(25.3, 25 + NR["DOWEL_DEPTH_CARRIER"] - 0.2, 5))
        check(wf >= 1.5 and wc >= 1.5, f"steel Ø{NR['DOWEL_D']} x 8 dowel at ({x}, {y}): carrier press socket wall "
                                       f"{wc:.2f} mm ({NR['DOWEL_DEPTH_CARRIER']} deep), face slip hole wall {wf:.2f} mm "
                                       f"(round blind slip hole from z {NR['DOWEL_FACE_Z0']}) — P1-3 needs ≥ 1.5")
    # head stack: head sits flush with the face underside; screw and head bodies vs jaws/gear
    screws = []
    for x, y in NR["SPLIT_SCREWS"]:
        ray_hits, _, _ = face.ray.intersects_location([[x + NR["M2_CLEAR"] / 2 + 0.5, y, -50]], [[0, 0, 1]])
        zb = ray_hits[:, 2].min()
        head = trimesh.creation.cylinder(radius=NR["M2_HEAD_D"] / 2, height=NR["M2_HEAD_H"]).apply_translation(
            (x, y, zb - NR["M2_HEAD_H"] / 2))           # zb = head seat (counterbore ceiling); head hangs below
        L = 25 + NR["M2_PILOT_DEPTH"] - 0.5 - zb
        shank = trimesh.creation.cylinder(radius=1.0, height=L).apply_translation((x, y, zb + L / 2))
        screws += [head, shank]
        log("INFO", f"split screw ({x}, {y}): head seat z {zb:.2f}; length under head to 0.5 mm short of the "
                    f"pilot bottom {L:.1f} mm -> M2x{int(L)} ({int(L) - (25 - zb):.1f} mm in the carrier)")
        check(zb - NR["M2_HEAD_H"] >= 17.4, f"split screw head ({x}, {y}) bottom z {zb - NR['M2_HEAD_H']:.2f} "
                                            f"is recessed above the jaw tops (z 17.0)")
    for k, (a, b) in jaws.items():
        for s in screws:
            v = overlap(s, a) + overlap(s, b) + overlap(s, parts["gear"])
            if v > 0.05:
                check(False, f"split screw body hits jaws/gear ({k}): {v:.2f} mm³")
                break
        else:
            check(True, f"split screw bodies clear the jaws ({k}) and gear")
    log("INFO", "split screws go in from below with the jaws and gear off; they sit outside the rack rails "
                "(x 2-8, 43-49) and outside the servo pocket (x 14.8-59.8, y -14.8..9.7)")

    # ---- interference: bracket, camera, USB plugs ----------------------------------------
    plugs = [oriented_box(cam_c + s * r * (21 + NR["PARAMS"]["M6_usb_overmold"] / 2), (r, d, u),
                          (NR["PARAMS"]["M6_usb_overmold"], 7.5, 12.5)) for s in (-1, 1)]
    others = dict(parts); others["carrier"] = carrier; others["face"] = face
    movers = dict(bracket=bracket, camera=camera, usb_plug_neg=plugs[0], usb_plug_pos=plugs[1])
    for mn, mm in movers.items():
        for on, om in others.items():
            if mn == "bracket" and on == "carrier":
                continue
            v = overlap(mm, om)
            check(v < 0.5, f"{mn} / {on}: {v:.2f} mm³")
        worst = 0.0
        for frac in np.linspace(0, 1, 11):
            a, b = CN["load"](2), CN["load"](3)
            a.apply_translation((0, TS["STROKE"] * frac, 0)); b.apply_translation((0, -TS["STROKE"] * frac, 0))
            worst = max(worst, overlap(mm, a) + overlap(mm, b))
        check(worst < 0.5, f"{mn} / jaws over the full 54 mm stroke: {worst:.2f} mm³")
    backed = bracket.copy().apply_translation((-0.05, 0, 0))     # coplanar seat face -> test penetration
    v = overlap(backed, carrier)
    check(v < 0.5, f"bracket / carrier (pad and key) penetration > 0.05 mm: {v:.2f} mm³")
    # seating: flange on pad face, key in groove
    sb = bracket.section(plane_origin=(NR["PAD_FACE_X"] - 0.02, 0, 0), plane_normal=(1, 0, 0))
    sp = carrier.section(plane_origin=(NR["PAD_FACE_X"] + 0.02, 0, 0), plane_normal=(1, 0, 0))

    def fill(sec, ax=(1, 2)):
        return loops_to_geom([p[:, list(ax)] for p in sec.discrete])
    contact = fill(sb).intersection(fill(sp)).area
    check(contact > 300, f"bracket flange seats on the pad face: {contact:.0f} mm² contact")
    kg = man(carrier) ^ man(bracket.copy().apply_translation((0.3, 0, 0)))
    log("INFO", f"key engagement: overlap if the bracket slid 0.3 mm onto the pad = {kg.volume():.1f} mm³ "
                f"(key flanks + pad face; confirms the key is inside the groove)")
    # key location: lateral play and vertical stop
    for dy in (-0.25, 0.25):
        v = (man(carrier) ^ man(bracket.copy().apply_translation((0, dy, 0)))).volume()
        log("INFO", f"bracket shifted {dy:+.2f} mm in y: overlap {v:.2f} mm³ (key flanks take up the play)")
    play = None
    for dz in np.arange(0.05, 1.01, 0.05):
        if (man(carrier) ^ man(backed.copy().apply_translation((0, 0, -dz)))).volume() > 0.5:
            play = dz
            break
    check(play is not None and play <= 0.5, f"key stop: the bracket's 45° groove end lands on the key top after "
                                           f"{play} mm of downward (-z) travel: backup vertical location to the screws")

    # ---- pad screws: positions, driver line, stack -------------------------------------
    holes = [np.asarray(h) for h in NR["pad_and_key"]()[2]]
    sp_ = abs(holes[0][1] - holes[1][1])
    check(24.0 <= sp_ <= 28.0, f"pad screw spacing {sp_:.1f} mm (24-28 required)")
    for h in holes:
        hit, _, _ = bracket.ray.intersects_location([h + (0.5, 2.3, 0)], [[-1, 0, 0]])   # under the head rim
        xs_hit = sorted(hit[:, 0], reverse=True) if len(hit) else []
        seat = round(float(xs_hit[0] - xs_hit[1]), 2) if len(xs_hit) >= 2 else None   # flange thickness
        far = []
        for oy, oz in ((0, 0), (3.0, 0), (-3.0, 0), (0, 3.0), (0, -3.0)):   # Ø6 driver/head envelope
            hh, _, _ = bracket.ray.intersects_location([h + (-NR["FLANGE_T"] - 0.05, oy, oz)], [[-1, 0, 0]])
            far += [float(np.linalg.norm(q - h)) for q in hh if np.linalg.norm(q - h) < 80]
        clear = not far
        for nm, mm in (("camera", camera), *[(f"plug{i}", p) for i, p in enumerate(plugs)]):
            if len(mm.ray.intersects_location([h + (-6, 0, 0)], [[-1, 0, 0]])[0]):
                clear = False
        check(seat is not None and abs(seat - NR["FLANGE_T"]) < 0.3 and clear,
              f"pad screw at y {h[1]:.1f}, z {h[2]:.1f}: head seats on the flange ({seat}) and the driver "
              f"line along -x is clear for 80 mm")
    log("INFO", f"pad screws: M3x10 through a {NR['FLANGE_T']} mm flange -> {10 - NR['FLANGE_T']:.1f} mm in a "
                f"{NR['PAD_PILOT_D']} mm self-tap pilot {NR['PAD_PILOT_DEPTH']} mm deep (pad {NR['PAD_BACK_X'] - NR['PAD_FACE_X']:.1f} mm thick)")
    log("INFO", f"camera screws: 2 x M3x8 through the {NR['R3']['PLATE_T']} mm plate -> "
                f"{8 - NR['R3']['PLATE_T']:.1f} mm insertion (D405 limit 4 mm)")
    check(8 - NR["R3"]["PLATE_T"] <= 4.0, "camera screw insertion ≤ 4 mm")

    # ---- print orientation: overhang gates ------------------------------------------------
    zdown = np.array([0, 0, 1.0])
    near = lambda c, hs, rad: np.any([np.linalg.norm(c[:, 1:] - h[1:], axis=1) < rad for h in hs], axis=0) \
        & (c[:, 0] < NR["PAD_BACK_X"] + 0.6)
    a, f_, _ = steep_down(carrier, zdown, 62.78, lambda c: near(c, holes, NR["PAD_PILOT_D"] / 2 + 0.6))
    check(a < 0.5, f"pad pilot holes (horizontal in the flipped print, teardrop peak to print-up): "
                   f"{a:.2f} mm² steeper than 45° (bridged {f_:.2f} mm²)")
    pad_region = lambda c: (c[:, 0] < 9.5) & (c[:, 2] > 24.9)
    a0, _, _ = steep_down(base0, zdown, 62.78, pad_region)
    a1, f1, _ = steep_down(carrier, zdown, 62.78, pad_region)
    check(a1 <= a0 + 0.5, f"pad + key region (x < 9.5, z > 25): {a1:.2f} mm² steeper than 45° "
                          f"(upstream base same region {a0:.2f} mm²)")
    for nm, m, bed in (("carrier", carrier, 62.78), ("face", face, 25.0)):
        a_new, fl, _ = steep_down(m, zdown, bed)
        a_old, _, _ = steep_down(base0, zdown, 62.78, (lambda c: c[:, 2] > 25) if nm == "carrier" else
                                 (lambda c: c[:, 2] < 25))
        log("INFO", f"{nm} (prints seat-side down): {a_new:.1f} mm² steeper than 45° vs upstream base same "
                    f"half {a_old:.1f} mm² in its native orientation (top face on the bed)")
    xdown = np.array([1.0, 0, 0])
    ab, fb, _ = steep_down(bracket, xdown, NR["PAD_FACE_X"])
    check(ab - fb < 2.0, f"bracket (prints foot down): sloped overhang {ab - fb:.1f} mm²")
    check(fb < 150.0, f"bracket horizontal bridges {fb:.1f} mm² (key-groove roof, slot peaks)")

    # ---- framing ----------------------------------------------------------------------------
    tipset = TS["tips"](jaws)
    worst, rng, (v0, v1) = TS["framing"](lens, d, u, r, tipset, np.array([24.8, -2.5, -34.0]))
    check(worst >= 0.05, f"framing: both tips open/mid/closed + grasp block in view on both imagers, "
                         f"worst margin {worst:.3f}")
    check(rng >= 70.0, f"range to tips ≥ 70 mm ({rng:.1f})")
    log("INFO", f"tips {v0:.2f}-{v1:.2f} down the image (M12 target {NR['PARAMS']['M12_tips_v']})")
    solids = dict(parts); solids.update(carrier=carrier, face=face, bracket=bracket)
    occ = TS["occluded"](lens + d * 0.5, tipset, solids, jaws)
    check(occ is None, f"no occlusion of the tips: {occ}")

    # ---- arm sweep at all four horn indexings ---------------------------------------------
    pad_only = man(carrier) - man(base0)
    assy = man(bracket) + man(camera) + man(plugs[0]) + man(plugs[1]) + pad_only
    data = np.load(TS["R3DIR"] / "arm_sweep.npz")
    links = {b: man(trimesh.load(TS["R3DIR"] / f"link_{b}.stl")) for b in ("wrist", "lower_arm")}
    for phi in (0, 90, 180, 270):
        T = TS["G2R"] @ np.diag([1e-3, 1e-3, 1e-3, 1]) @ CN["to_gripper"](phi)
        s = assy.transform(T[:3, :4].tolist())
        bad, worst_v = 0, 0.0
        for i in range(len(data["poses"])):
            for b, lm in links.items():
                v = (s ^ lm.transform(np.linalg.inv(data[b][i])[:3, :4].tolist())).volume()
                if v > 0.5:
                    bad += 1; worst_v = max(worst_v, v)
        check(bad == 0, f"arm sweep (flex ±95° x roll ±150°, 420 poses) at horn indexing {phi}°: "
                        f"{bad} collisions (bracket + D405 + both USB plugs + pad)")

    # ---- stiffness ESTIMATE ------------------------------------------------------------------
    E = 1.8e3        # N/mm², printed PETG, conservative (PLA ~2.3e3)
    m_cam, rho = 0.060, 1.27e-6     # kg (D405 nominal), kg/mm³ PETG
    g = 9.81
    lever = NR["PAD_FACE_X"] - cam_c[0]
    # integrate root -> the camera's nearest face; beyond it the bolted D405 body (42x42x23, Al shell)
    # clamped on the rib-braced plate and seated on the rails is taken as rigid
    x_end = camera.bounds[1][0]
    xs = np.linspace(NR["PAD_FACE_X"] - 0.2, x_end, 60)
    log("INFO", f"ESTIMATE model: cantilever root x {NR['PAD_FACE_X']} -> camera near face x {x_end:.1f}; "
                f"camera + plate rigid beyond; load at the camera CG x {cam_c[0]:.1f}")
    Iy, Iz, cz, cy = [], [], [], []
    for x in xs:
        sec = bracket.section(plane_origin=(x, 0, 0), plane_normal=(1, 0, 0))
        G = fill(sec) if sec is not None else None
        if G is None or G.area < 1:
            Iy.append(np.nan); Iz.append(np.nan); continue
        from shapely import affinity
        cyz = np.array(G.centroid.coords[0])
        Gc = affinity.translate(G, -cyz[0], -cyz[1])

        def I(poly, axis):
            tot = 0.0
            for gg in (poly.geoms if poly.geom_type == "MultiPolygon" else [poly]):
                for ring, sgn in [(gg.exterior, 1)] + [(ri, -1) for ri in gg.interiors]:
                    c = np.array(ring.coords)
                    yy, zz = c[:, 0], c[:, 1]
                    cr = yy[:-1] * zz[1:] - yy[1:] * zz[:-1]
                    if axis == "y":    # about the horizontal (y) axis: ∫ z² dA
                        val = np.sum(cr * (zz[:-1] ** 2 + zz[:-1] * zz[1:] + zz[1:] ** 2)) / 12
                    else:
                        val = np.sum(cr * (yy[:-1] ** 2 + yy[:-1] * yy[1:] + yy[1:] ** 2)) / 12
                    tot += sgn * abs(val)
            return tot
        Iy.append(I(Gc, "y")); Iz.append(I(Gc, "z"))
    Iy, Iz = np.array(Iy), np.array(Iz)
    ok = ~np.isnan(Iy)
    s = NR["PAD_FACE_X"] - xs                     # distance from the root
    F = (m_cam + bracket.volume * rho * 0.6) * g  # camera + outboard share of bracket
    for nm, II in (("vertical (about y)", Iy), ("lateral (about z)", Iz)):
        integ = np.where(ok, (lever - s) / (E * np.where(ok, II, 1)), 0)
        slope = np.trapezoid(F * integ, s)
        defl = np.trapezoid(F * integ * (lever - s), s)
        log("INFO", f"ESTIMATE bracket bending {nm}, 1 g: camera-centre deflection {defl * 1000:.2f} µm, "
                    f"slope {np.degrees(slope) * 3600:.1f} arcsec; min section I {np.nanmin(II):.0f} mm⁴")
        check(np.degrees(slope) * 5 < 0.05, f"ESTIMATE {nm} at 5 g: camera tilt {np.degrees(slope) * 5:.4f}° (< 0.05°)")
    # root stress across layers (bracket layers are normal to the cantilever axis)
    k0 = np.argmax(ok)
    Groot = fill(bracket.section(plane_origin=(xs[k0], 0, 0), plane_normal=(1, 0, 0)))
    c_max = max(Groot.bounds[3] - Groot.centroid.y, Groot.centroid.y - Groot.bounds[1])
    sig = 5 * F * lever * c_max / Iy[k0]
    check(sig < 20.0 / 4, f"ESTIMATE root bending stress across layers at 5 g: {sig:.3f} MPa "
                          f"(PETG interlayer ~20 MPa, ÷4 margin)")
    # bolt prying: rotation about the flange edge farthest from the screw line
    zs_fl = fill(sb).bounds
    edge = max(abs(holes[0][2] - zs_fl[1]), abs(holes[0][2] - zs_fl[3]))
    T_bolt = 5 * F * lever / (2 * edge)
    check(T_bolt < 400 / 4, f"ESTIMATE pad screw tension at 5 g: {T_bolt:.1f} N per screw "
                            f"(M3 self-tap 5.5 mm in PETG ~400 N pull-out, ÷4 margin)")
    log("INFO", f"lever pad face -> camera centre {lever:.1f} mm; load {F:.2f} N at 1 g")
    # twist about the cantilever axis: lateral load at the camera CG offset in z from each section centroid
    Gm = E / (2 * 1.35)
    tw = 0.0
    for x, II in zip(xs, Iy):
        if np.isnan(II):
            continue
        sec = bracket.section(plane_origin=(x, 0, 0), plane_normal=(1, 0, 0))
        G = fill(sec)
        J = 0.0
        for gg in (G.geoms if G.geom_type == "MultiPolygon" else [G]):
            A, P = gg.area, gg.length
            Ip = sum(np.array(gg.centroid.coords[0]) * 0) + 0
            cx, cy = gg.centroid.x, gg.centroid.y
            pts = np.array(gg.exterior.coords)
            Ipol = A * ((pts[:, 0] - cx) ** 2 + (pts[:, 1] - cy) ** 2).mean() / 2      # rough polar moment
            j_sv = A ** 4 / (40 * max(Ipol, 1e-6))                                     # compact section
            t = 2 * A / P
            j_thin = (P / 2) * t ** 3 / 3                                              # thin strip
            j = min(j_sv, j_thin)
            for ring in gg.interiors:                                                  # closed cell: Bredt
                hole = sg.Polygon(ring)
                tc = A / ((gg.exterior.length + hole.length) / 2)
                Am = (sg.Polygon(gg.exterior).area + hole.area) / 2
                j = max(j, 4 * Am ** 2 * tc / ((gg.exterior.length + hole.length) / 2))
            J += j
        arm = abs(cam_c[2] - G.centroid.y)
        tw += F * arm / (Gm * J) * (xs[1] - xs[0]) * -1 if False else F * arm / (Gm * J) * abs(xs[1] - xs[0])
    check(np.degrees(tw) * 5 < 0.05, f"ESTIMATE twist about the reach axis, 5 g lateral: {np.degrees(tw) * 5:.4f}° "
                                     f"(< 0.05°; J = min(compact, thin-strip) per section)")
    log("INFO", "load path: D405 -> 2 x M3x8 rear threads -> 5 mm plate -> rails + rear ribs -> flange -> "
                "key (shear, vertical stop) + 2 x M3x10 (tension) -> pad -> fixed carrier. The removable gear-side "
                "face carries no camera load; the camera plate is removable without touching the base.")

    import subprocess
    out = subprocess.run([sys.executable, str(HERE / "d_study.py"), str(NR["PARAMS"]["D_throat_inside_width"]), "40.5"],
                         capture_output=True, text=True).stdout
    for line in out.strip().splitlines():
        if line.strip():
            log("INFO", "D study: " + line.strip())
    fails = [m for lv, m in RESULTS if lv == "FAIL"]
    print(f"\n{sum(lv == 'PASS' for lv, _ in RESULTS)} PASS, {len(fails)} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
