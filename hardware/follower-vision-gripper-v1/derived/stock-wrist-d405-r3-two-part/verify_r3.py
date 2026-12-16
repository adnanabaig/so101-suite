"""Checks for R3 candidates (geometry, fasteners, print orientation, framing).

Run:  /home/adnan/Documents/3d-prints/.venv/bin/python verify_r3.py [A|B] [tilt yaw posX posY]
Writes verify_<cand>.txt. Every check prints PASS/FAIL/INFO; any FAIL exits 1.
"""
import sys
from math import cos, radians, sin, tan
from pathlib import Path
from runpy import run_path

import manifold3d as m
import numpy as np
import shapely.geometry as sg
import trimesh

HERE = Path(__file__).resolve().parent
B = run_path(str(HERE / "build_r3.py"))
SC = run_path(str(HERE / "scene_frame.py"))["load"]()
LINES, FAILS = [], []

NUT_TOP, NUT_BOT_MAX = -3.48, -3.48 - 2.4    # nut pulled up against the wrist web
SOCKET_HEAD_H = 3.0


def log(tag, msg):
    LINES.append(f"{tag:5s} {msg}")
    print(LINES[-1])
    if tag == "FAIL":
        FAILS.append(msg)


def check(ok, msg):
    log("PASS" if ok else "FAIL", msg)


def tess(shape, tol=0.02):
    v, f = shape.tessellate(tol, 0.2)
    mesh = trimesh.Trimesh(np.array([(p.X, p.Y, p.Z) for p in v]), np.array(f), process=True)
    return mesh


def man(mesh):
    return m.Manifold(m.Mesh(vert_properties=np.asarray(mesh.vertices, np.float32),
                             tri_verts=np.asarray(mesh.faces, np.uint32)))


def scene_man(name):
    mesh = SC[name].copy()
    mesh.merge_vertices()
    mm = man(mesh)
    if mm.status() != m.Error.NoError or mm.volume() <= 0:
        mm = man(mesh.convex_hull) if name.startswith("jaw") else mm
    return mm


def overhang_report(mesh, name, bed_z, limit_deg=45.0):
    """Down-facing area steeper than limit (from vertical) and not on the bed."""
    n = mesh.face_normals
    c = mesh.triangles_center
    down = n[:, 2] < -cos(radians(90 - limit_deg)) - 1e-6   # within (90-limit) of straight down
    off_bed = c[:, 2] > bed_z + 0.05
    sel = down & off_bed
    area = mesh.area_faces[sel].sum()
    log("INFO", f"{name}: down-facing area flatter than {limit_deg:.0f}° from horizontal, off the bed: "
                f"{area:.1f} mm² in {sel.sum()} facets")
    return sel, area


def main(cand="A", tilt=B["TILT"], yaw=B["YAW"], pos=None):
    pos = pos or (B["PLATE_POS"] if cand == "A" else B["B_POS"])
    log("INFO", f"candidate {cand}: tilt {tilt}°, yaw {yaw}°, plate origin {pos}, pitch {B['PITCH']}")
    if cand == "A":
        A = B["candidate_a"](tilt, pos, yaw)
        parts = {"base": A["base"], "plate": A["plate"]}
    else:
        A = B["candidate_b"](tilt, pos, yaw)
        parts = {"mono": A["mono"]}
    cam_solid = A["camera"]
    pos = A["pos"]
    log("INFO", f"resolved plate origin X {pos[0]:.2f} Y {pos[1]:.2f}")
    meshes = {k: tess(v) for k, v in parts.items()}
    for k, v in parts.items():
        check(v.is_valid and len(v.solids()) == 1, f"{k}: one valid B-rep solid, {v.volume/1000:.2f} cm³ "
              f"(~{v.volume/1000*1.27:.1f} g PETG solid; slicer infill lowers this)")
        check(meshes[k].is_watertight and meshes[k].is_volume, f"{k}: watertight tessellation")
    M = {k: man(v) for k, v in meshes.items()}
    cam = man(tess(cam_solid))

    # ---- interference with the arm (static and full jaw travel) ---------------
    scene = {k: scene_man(k) for k in SC if k != "stock_cam_mount"}
    for pk, pm in list(M.items()) + [("camera", cam)]:
        res = []
        for sk, sm in scene.items():
            ov = pm ^ sm
            depth = 0.0
            if ov.volume() > 0:
                bb = ov.bounding_box()
                depth = min(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2])
            res.append((ov.volume(), depth, sk))
        worst = max(res, key=lambda r: r[1])
        check(worst[1] < 0.05, f"{pk} vs arm meshes (wrist, servo, jaw -10..100°): max overlap "
              f"{max(r[0] for r in res):.3f} mm³, max penetration depth {worst[1]:.3f} mm ({worst[2]}) "
              "(≤ 0.05 mm = face contact within STL tolerance)")
    sweep(M, cam)
    # USB-C plug + strain relief envelope off either side face (side unconfirmed) [M6]
    R, t = B["local_to_r3"](pos, yaw)
    P = A["P"]
    d, u = B["axes"](tilt)
    xhat = np.array([1.0, 0, 0])
    for side in (-1, 1):
        c_loc = np.array([0, *P["p_rb"]]) + (B["CAM_D"] / 2) * d + (B["CAM_H"] / 2) * u + \
            side * (B["CAM_W"] / 2 + 16) * xhat
        ax = np.c_[xhat, d, u]
        box = m.Manifold.cube((32, 9, 14), center=True)
        T = np.c_[R @ ax, R @ c_loc + t]
        plug = box.transform(T[:3, :4].tolist())
        worst = max([((plug ^ sm).volume(), sk) for sk, sm in scene.items()] +
                    [((plug ^ pm).volume(), pk) for pk, pm in M.items()])
        check(worst[0] < 0.05, f"USB plug envelope {'+X' if side > 0 else '-X'} side (32x9x14) vs arm and "
              f"mount: max overlap {worst[0]:.3f} mm³ ({worst[1]})")
    if cand == "A":
        ov = (M["base"] ^ M["plate"]).volume()
        check(ov < 0.05, f"base vs plate overlap {ov:.3f} mm³ (boss in counterbore, foot on base top)")
    cam_in = man(tess(A["camera_inset"]))
    for pk, pm in M.items():
        ov = (pm ^ cam_in).volume()
        check(ov < 0.05, f"{pk} vs D405 body (0.05 mm inset; seat faces touch by design) overlap {ov:.3f} mm³")

    # ---- wrist face seat --------------------------------------------------------
    first = meshes["base" if cand == "A" else "mono"]
    sec = first.section(plane_origin=(0, 0, 0.02), plane_normal=(0, 0, 1))
    under = sg.MultiPolygon([sg.Polygon(p[:, :2]) for p in sec.discrete if len(p) > 3]).buffer(0)
    face = sg.Polygon(B["FACE"])
    contact = under.intersection(face).area
    check(contact > 0.6 * face.area, f"seat contact on the wrist face {contact:.0f} mm² of {face.area:.0f} mm² "
          f"face patch ({contact/face.area:.0%}); underside outside the patch hangs over the rounded wrist")
    zmin = first.bounds[0][2]
    check(zmin > -0.01, f"nothing below the wrist face (min Z {zmin:.3f})")

    # ---- wrist screws -------------------------------------------------------------
    tool_from = 80.0
    for x in (-B["PITCH"] / 2, B["PITCH"] / 2):
        blocked = []
        for r in (0, 1.0, 2.0, 2.6):
            for a in np.linspace(0, 2 * np.pi, 16, endpoint=False):
                o = [x + r * cos(a), r * sin(a), tool_from]
                for pk, mesh in meshes.items():
                    if cand == "A" and pk == "plate":
                        continue        # A: wrist screws go in before the plate
                    loc, _, _ = mesh.ray.intersects_location([o], [[0, 0, -1]])
                    if len(loc) and loc[:, 2].max() > B["UNDER_HEAD"] + 0.01:
                        blocked.append((r, pk, round(loc[:, 2].max(), 2)))
        check(not blocked, f"wrist screw X={x:+.2f}: straight vertical driver Ø5.2 open from above to the head "
              f"seat at Z={B['UNDER_HEAD']}" + (f"; blocked {blocked[:3]}" if blocked else ""))
        # head bearing annulus
        loc, _, _ = first.ray.intersects_location([[x + 2.3, 0, 20]], [[0, 0, -1]])
        seat = loc[:, 2].max() if len(loc) else None
        check(seat is not None and abs(seat - B["UNDER_HEAD"]) < 0.02,
              f"wrist screw X={x:+.2f}: head seats on solid floor at Z={seat}")
    gap = B["PITCH"] - B["HEAD_D"]
    log("INFO", f"wrist screw heads share one open well (W {B['WELL_W']:.1f}); head-to-head gap {gap:.2f} mm; "
                "no ligament between separate counterbores exists")
    for L in (8, 10):
        tip = B["UNDER_HEAD"] - L
        eng = min(NUT_TOP, max(tip, NUT_BOT_MAX)) - NUT_TOP
        log("INFO", f"stock M3x{L} in the wrist: tip Z={tip:.1f}; nut (Z {NUT_TOP}..{NUT_BOT_MAX:.2f}) "
                    f"engagement {-eng:.1f} mm of 2.4" + (" (stock-equivalent)" if L == 8 else " (full)"))

    # ---- camera screws (D405 rear M3, ≤ 4 mm insertion) -------------------------
    ins = 8 - B["PLATE_T"]
    check(ins <= 4.0 and ins >= 2.5, f"camera M3x8 insertion {ins:.1f} mm (≤ 4.0 max, ≥ 2.5)")
    row = np.array([0, *P["p_rb"]]) + B["ROW_H"] * u
    plate_key = "plate" if cand == "A" else "mono"
    for x in (-B["CAM_THREAD_PITCH"] / 2, B["CAM_THREAD_PITCH"] / 2):
        head = R @ (row + x * xhat - (B["PLATE_T"] + 0.05) * d) + t
        back = -(R @ d)
        hits = []
        for r in (0, 1.5, 2.6):
            for a in np.linspace(0, 2 * np.pi, 12, endpoint=False):
                off = r * (cos(a) * (R @ xhat) + sin(a) * (R @ u))
                for nm, mesh in list(meshes.items()) + [("wrist", SC["wrist"])]:
                    loc, _, _ = mesh.ray.intersects_location([head + off + back * 0.2], [back])
                    if len(loc):
                        hits.append((nm, round(float(np.linalg.norm(loc - head, axis=1).min()), 1)))
        check(not hits or min(h[1] for h in hits) > 70, f"camera screw X={x:+.0f}: driver line along the "
              f"screw axis clear for 70 mm behind the head" + (f"; nearest {min(hits, key=lambda h: h[1])}" if hits else ""))
    # ---- joint screws (A) --------------------------------------------------------
    if cand == "A":
        outline = A["outline"]
        for jx, jy in B["JOINTS_R3"]:
            wall = outline.exterior.distance(sg.Point(jx, jy)) - B["JOINT_D_TAP"] / 2
            inside = outline.contains(sg.Point(jx, jy))
            check(inside and wall >= 2.0, f"joint ({jx:.1f},{jy:.1f}): pilot inside the base, wall to base edge "
                  f"{wall:.1f} mm (≥ 2.0)")
            well_d = sg.Point(jx, jy).distance(sg.box(-B['PITCH']/2 - B['WELL_W']/2, -B['WELL_W']/2,
                                                      B['PITCH']/2 + B['WELL_W']/2, B['WELL_W']/2))
            check(well_d - B["BOSS_D"] / 2 >= 1.5, f"joint ({jx:.1f},{jy:.1f}): boss clear of the wrist screw "
                  f"well by {well_d - B['BOSS_D']/2:.1f} mm")
            # engagement: base material along the pilot from tip to boss top
            seg = np.linspace(1.0, B["BASE_T"] + B["BOSS_H"] - 0.05, 40)
            pts = np.c_[np.full(40, jx + B["JOINT_D_TAP"] / 2 + 0.6), np.full(40, jy), seg]
            filled = M["base"].contains if hasattr(M["base"], "contains") else None
            solid_frac = np.mean(meshes["base"].contains(pts))
            head_z = B["BASE_T"] + B["FOOT_T"]
            tip = head_z - 8
            engage = B["BASE_T"] + B["BOSS_H"] - max(tip, 1.0)
            check(solid_frac > 0.97 and tip >= 1.0 + 0.2 and engage >= 5.0,
                  f"joint ({jx:.1f},{jy:.1f}): M3x8 head on flange top Z={head_z:.1f}, tip Z={tip:.1f} "
                  f"(pilot floor 1.0), thread engagement {engage:.1f} mm in printed base, material ring "
                  f"{solid_frac:.0%} solid")
            # vertical driver access with plate and camera installed
            blocked = []
            for r in (0, 1.5, 2.6):
                for a in np.linspace(0, 2 * np.pi, 12, endpoint=False):
                    o = [jx + r * cos(a), jy + r * sin(a), 90]
                    for nm, mesh in (("plate", meshes["plate"]), ("camera", tess(cam_solid))):
                        loc, _, _ = mesh.ray.intersects_location([o], [[0, 0, -1]])
                        if len(loc) and loc[:, 2].max() > head_z + 0.05:
                            blocked.append(nm)
            check(not blocked, f"joint ({jx:.1f},{jy:.1f}): vertical driver open from above with plate and "
                  "camera installed" + (f"; blocked by {set(blocked)}" if blocked else ""))

    # ---- print orientation -----------------------------------------------------
    for pk, mesh in meshes.items():
        bed = mesh.bounds[0][2]
        sel, area = overhang_report(mesh, f"{pk} (prints as installed, bottom on bed)", bed)
        # classify: bridges = horizontal down faces bounded both sides (counterbore rings / blind floors)
        flat = sel & (mesh.face_normals[:, 2] < -0.999)
        steep = sel & ~flat
        log("INFO", f"{pk}: of that, horizontal bridge area {mesh.area_faces[flat].sum():.1f} mm², "
                    f"sloped overhang area {mesh.area_faces[steep].sum():.1f} mm²")
        if steep.any():
            c = mesh.triangles_center[steep]
            log("INFO", f"{pk}: sloped overhang facets span X {c[:,0].min():.1f}..{c[:,0].max():.1f} "
                        f"Y {c[:,1].min():.1f}..{c[:,1].max():.1f} Z {c[:,2].min():.1f}..{c[:,2].max():.1f}")
        check(mesh.area_faces[steep].sum() < 2.0, f"{pk}: no sloped overhang flatter than 45° (support-free)")
        check(mesh.area_faces[flat].sum() < 60.0, f"{pk}: horizontal bridges small "
              f"({mesh.area_faces[flat].sum():.1f} mm², counterbore rings and slot peaks only)")

    # ---- framing -------------------------------------------------------------
    framing(cand, tilt, yaw, pos, meshes, cam_solid)
    out = HERE / f"verify_{cand}.txt"
    out.write_text("\n".join(LINES) + "\n")
    return not FAILS


def sweep(M, cam):
    """Wrist flex x roll grid vs the wrist-flex link and lower arm (sim meshes)."""
    data = np.load(HERE / "scene" / "arm_sweep.npz")
    poses = data["poses"]
    links = {}
    for b in ("wrist", "lower_arm"):
        mesh = trimesh.load(HERE / "scene" / f"link_{b}.stl"); mesh.merge_vertices()
        links[b] = man(mesh) if man(mesh).volume() > 0 else man(mesh.convex_hull)
    stock = scene_man("stock_cam_mount") if "stock_cam_mount" in SC else None
    parts = {}
    if stock is not None:
        parts["stock_cam_mount (reference)"] = stock
    parts.update(M); parts["camera"] = cam
    for pk, pm in parts.items():
        bad = []
        for i, (fl, ro) in enumerate(poses):
            for b, lm in links.items():
                T = np.linalg.inv(data[b][i])[:3, :4]          # body -> R3
                if (pm ^ lm.transform(T.tolist())).volume() > 0.5:
                    bad.append((round(fl), round(ro), b))
        fls = sorted({x[0] for x in bad})
        msg = (f"{pk}: wrist flex ±95° x roll ±150° sweep vs wrist-flex link and lower arm: "
               f"{len(bad)} of {len(poses)*2} pose-link pairs collide" +
               (f" (flex {fls[0]}..{fls[-1]}°)" if bad else ""))
        if pk.startswith("stock"):
            log("INFO", msg)
            STOCK_BAD.update((x[0], x[1]) for x in bad)
        else:
            extra = {(x[0], x[1]) for x in bad} - STOCK_BAD
            check(not extra, msg + f"; {len(extra)} poses beyond the stock camera mount's own collisions")


STOCK_BAD = set()


def jaw_tip(mesh):
    """Fingertip = jaw vertex farthest from the jaw hinge axis region; we use the
    vertex with max distance from the wrist origin projected on the jaw plane."""
    v = mesh.vertices
    return v[np.argmax(np.hypot(v[:, 0] - 20.0, v[:, 1] + 5.0))]


def framing(cand, tilt, yaw, pos, meshes, cam_solid):
    lens, dv, uv = B["lens_pose"](tilt, pos, yaw, cand=cand)
    rv = np.cross(dv, uv)
    fixed = SC["wrist"].vertices[SC["wrist"].vertices[:, 1].argmax()]
    occl = [("wrist", SC["wrist"])] + list(meshes.items())
    log("INFO", f"lens (front-face centre) at X {lens[0]:.1f} Y {lens[1]:.1f} Z {lens[2]:.1f}; "
                f"axis {np.round(dv, 3)}; image right {np.round(rv, 3)}")
    worst_margin = 1e9
    vs_closed, rng_closed = [], []
    open_max = B["OPEN_MAX"]
    for name in ("jaw_-10", "jaw_+0", "jaw_+20", "jaw_+40", "jaw_+60"):
        tip = jaw_tip(SC[name])
        mid = (tip + fixed) / 2
        block = [mid + np.array([dx, dy, dz]) for dx in (-6, 6) for dy in (-6, 0) for dz in (-6, 6)]
        for off in (-9.0, 9.0):
            eye = lens + off * rv
            row = []
            for lab, p in [("fixed", fixed), ("moving", tip)] + [(f"blk{i}", b) for i, b in enumerate(block)]:
                r = p - eye
                z = r @ dv
                vv = 0.5 - 0.5 * (r @ uv) / z / tan(radians(B_FOV_V / 2))
                hh = (r @ rv) / z / tan(radians(B_FOV_H / 2))
                margin = min(vv, 1 - vv, 1 - abs(hh)) if z > 0 else -1
                occ = None
                ray = r / np.linalg.norm(r)
                for nm, mesh in occl:
                    if nm == "wrist" and lab == "fixed":
                        continue
                    loc, _, _ = mesh.ray.intersects_location([eye], [ray])
                    if len(loc) and (np.linalg.norm(loc - eye, axis=1) < np.linalg.norm(r) - 2.0).any():
                        occ = nm
                row.append((lab, vv, hh, z, margin, occ))
            f_, mv = row[0], row[1]
            bm = min(x[4] for x in row[2:])
            boc = {x[5] for x in row[2:] if x[5]}
            ang = int(name[4:])
            if ang <= open_max:
                worst_margin = min(worst_margin, f_[4], mv[4], bm if ang >= 0 else 1)
            if ang == 0:
                vs_closed += [f_[1], mv[1]]; rng_closed += [f_[3], mv[3]]
            log("INFO", f"{name:8s} imager {off:+.0f}: fixed tip v {f_[1]:.2f} h {f_[2]:+.2f} range {f_[3]:.0f} "
                        f"mm{' OCCL ' + f_[5] if f_[5] else ''}; moving tip v {mv[1]:.2f} h {mv[2]:+.2f} "
                        f"range {mv[3]:.0f}{' OCCL ' + mv[5] if mv[5] else ''}; 12 mm grasp block min margin "
                        f"{bm:.2f}{' OCCL ' + str(boc) if boc else ''}")
    check(worst_margin >= 0.10, f"FRAMING: both tips (and the 12 mm grasp block for jaw ≥ 0°) inside the frame "
          f"for jaw -10..+{open_max}° on both imagers with margin ≥ 0.10: min margin {worst_margin:.2f} "
          f"(OPEN_MAX={open_max}° pending operator value M8)")
    check(0.58 <= min(vs_closed) and max(vs_closed) <= 0.72, f"FRAMING: closed tips {min(vs_closed):.2f}-"
          f"{max(vs_closed):.2f} down the image (target lower 35-40 %, 0.58-0.72)")
    check(min(rng_closed) >= 70.0, f"FRAMING: closed-tip axial range {min(rng_closed):.0f} mm ≥ 70 mm "
          "(D405 min depth at 480p; RGB alone works closer)")


B_FOV_H, B_FOV_V = 87.0, 58.0

if __name__ == "__main__":
    cand = sys.argv[1] if len(sys.argv) > 1 else "A"
    kw = {}
    if len(sys.argv) > 5:
        kw = dict(tilt=float(sys.argv[2]), yaw=float(sys.argv[3]), pos=(float(sys.argv[4]), float(sys.argv[5])))
    ok = main(cand, **kw)
    sys.exit(0 if ok else 1)
