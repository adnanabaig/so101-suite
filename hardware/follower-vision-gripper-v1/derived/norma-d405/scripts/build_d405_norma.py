"""DRAFT D405 adapter for the Norma pgripper (B-rep, build123d). Reversible CAD, not released.

Base side: the upstream CameraMount flange (cut from the pinned STEP assembly, so
the 2x Ø3.5 holes at y -9.5 / +4.5, z 37.7 and the contact face at x = 9.5 are
exactly upstream), thickened toward -x with counterbores that keep the upstream
1.9 mm under the screw heads (manual step 11 screws unchanged). Two screws 14 mm
apart give positive retention and anti-rotation.

Camera side: RealSense D405 rear 2x M3 x 0.5 (20 mm centres, max insertion 4.0 mm,
Intel MD0603901 rev 02) through a rear plate, plus a ledge under the body as a
hard stop. Width of the camera runs along y, the jaw travel axis.

Frame = the pinned Norma STEP assembly: tool points -z, jaws slide along y, the
roll / gripper axis is (24.8, -2.5), the horn face is z = 62.78.

Usage: python build_d405_norma.py [sweep]
"""
import os
import sys
import numpy as np
import trimesh
from build123d import Box, Cylinder, Location, Plane, Polyline, export_step, export_stl, extrude, import_step, make_face

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
ASM = os.path.join(PKG, ".work", "asm")
AXIS = np.array([24.8, -2.5])

# --- camera placement (from sweep(); see report 008) ---------------------------
TILT = 24.0                    # optical axis tilted from the tool axis (-z) toward the jaws (+x)
LENS = (-32.0, -2.5, 36.0)     # centre of the D405 front face

CAM, CAM_D = 42.0, 23.0
M3_PITCH, M3_MAX_INSERT = 20.0, 4.0
FOV_H, FOV_V = 87.0, 58.0
PLATE_T, UNDER_HEAD, CB_D, HOLE_D = 6.0, 2.5, 6.5, 3.4
LEDGE_T, LEDGE_D, FIT = 3.0, 8.0, 0.3
SCREW_LEN = 6.0
# flange (upstream): contact x = 9.5, back face x = 7.6; we thicken to x = FLANGE_X0
FLANGE_X0, FLANGE_BACK, FLANGE_FACE = 4.0, 7.6, 9.5
FLANGE_HOLES = [(-9.5, 37.7), (4.5, 37.7)]
FLANGE_Z = (35.0, 47.4)
Y0, Y1 = -16.5, 11.5           # strut / rear-plate width along y


def frame(deg=TILT, lens=LENS):
    """Camera looks down the tool axis (-z), tilted by deg toward the jaws; image-up points away (-x),
    so the gripper sits at the bottom of the image and the fingertips ahead."""
    a = np.radians(deg)
    f = np.array([np.sin(a), 0, -np.cos(a)])
    u = np.array([-np.cos(a), 0, -np.sin(a)])
    return np.array(lens, float), f, u


def cam_loc(deg=TILT, lens=LENS):
    o, f, u = frame(deg, lens)
    assert np.allclose(np.cross(u, [0, -1, 0]), -f)
    return Location(Plane(origin=tuple(o), x_dir=(0, -1, 0), z_dir=tuple(u)))


def cam_box(x0, x1, d0, d1, h0, h1, deg=TILT, lens=LENS):
    """Box in camera coords: x along +y (image right), y back from the front face, z image-up."""
    b = Box(x1 - x0, d1 - d0, h1 - h0).moved(Location(((x0 + x1) / 2, (d0 + d1) / 2, (h0 + h1) / 2)))
    return b.moved(cam_loc(deg, lens))


def cam_pt(d, h, deg=TILT, lens=LENS):
    o, f, u = frame(deg, lens)
    return o - d * f + h * u


def camera_body(deg=TILT, lens=LENS):
    return cam_box(-CAM / 2, CAM / 2, 0, CAM_D, -CAM / 2, CAM / 2, deg, lens)


def usb_plug(side, deg=TILT, lens=LENS):
    x0 = CAM / 2 if side > 0 else -CAM / 2 - 32.0
    return cam_box(x0, x0 + 32.0, CAM_D / 2 - 4.5, CAM_D / 2 + 4.5, -7.0, 7.0, deg, lens)


def hull2d(pts):
    P = sorted(set(map(tuple, pts)))
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in P:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(P):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def build(deg=TILT, lens=LENS):
    up = import_step(os.path.join(PKG, "upstream-norma", "STEP", "Gripper.stp")).solids()[6]   # CameraMount_square32mm
    flange = up & Box(FLANGE_FACE - FLANGE_BACK, 60, 60).moved(Location(((FLANGE_FACE + FLANGE_BACK) / 2, -2.5, 41)))
    h = CAM / 2
    # side profile (x, z) of flange block + strut + rear plate + ledge, extruded along y
    pts = [(FLANGE_X0, FLANGE_Z[0]), (FLANGE_BACK + 0.01, FLANGE_Z[0]), (FLANGE_BACK + 0.01, FLANGE_Z[1]), (FLANGE_X0, FLANGE_Z[1])]
    for d, hh in [(CAM_D, h), (CAM_D + PLATE_T, h), (CAM_D + PLATE_T, -h - LEDGE_T), (CAM_D - LEDGE_D, -h - LEDGE_T)]:
        p = cam_pt(d, hh, deg, lens)
        pts.append((p[0], p[2]))
    prof = make_face(Polyline(*[(x, 0, z) for x, z in hull2d(pts)], close=True))
    strut = extrude(prof, amount=Y1 - Y0, dir=(0, 1, 0)).moved(Location((0, Y0, 0)))
    body = flange + strut
    body -= cam_box(-CAM / 2 - FIT, CAM / 2 + FIT, -60, CAM_D + FIT, -h - FIT, h + 60, deg, lens)    # camera pocket
    for x in (-M3_PITCH / 2, M3_PITCH / 2):                                                       # D405 rear M3
        hole = Cylinder(HOLE_D / 2, 80).moved(Location((x, CAM_D + 20, 0), (90, 0, 0)))
        cb = Cylinder(CB_D / 2, 80).moved(Location((x, CAM_D + UNDER_HEAD + 40, 0), (90, 0, 0)))
        body -= (hole + cb).moved(cam_loc(deg, lens))
    for y, z in FLANGE_HOLES:                                                                     # base screws
        body -= Cylinder(3.5 / 2, 40).moved(Location((FLANGE_FACE - 20 + 1, y, z), (0, 90, 0)))
        body -= Cylinder(CB_D / 2, 80).moved(Location((FLANGE_BACK - 40, y, z), (0, 90, 0)))      # driver channel
    body -= Box(100, 200, 200).moved(Location((FLANGE_FACE + 50, 0, 0)))                         # nothing past the contact face
    return body


# --- analysis ----------------------------------------------------------------
def tm(shape):
    import tempfile
    p = tempfile.mktemp(suffix=".stl"); export_stl(shape, p, tolerance=0.02, angular_tolerance=0.1)
    m = trimesh.load(p); os.unlink(p); return m


def mf(t):
    from manifold3d import Manifold, Mesh
    t = t.copy(); t.merge_vertices()
    return Manifold(Mesh(vert_properties=np.asarray(t.vertices, np.float32), tri_verts=np.asarray(t.faces, np.uint32)))


def asm(i):
    return trimesh.load(os.path.join(ASM, f"s{i:02d}.stl"))


def jaw_positions(n=5):
    a, b = asm(2), asm(3)
    out = []
    for s in np.linspace(0, 27.0, n):
        A, Bm = a.copy(), b.copy(); A.apply_translation([0, s, 0]); Bm.apply_translation([0, -s, 0]); out.append((s, A, Bm))
    return out


def framing(deg=TILT, lens=LENS):
    o, f, u = frame(deg, lens)
    res = {}
    for s, A, Bm in jaw_positions(2):
        v = np.vstack([A.vertices, Bm.vertices]); d = v - o; zf = d @ f
        vv = -(d @ u) / zf / np.tan(np.radians(FOV_V / 2)); uu = (d @ [0, 1, 0]) / zf / np.tan(np.radians(FOV_H / 2))
        vis = (zf > 0) & (np.abs(vv) <= 1) & (np.abs(uu) <= 1)
        tips = v[:, 2] < v[:, 2].min() + 2
        res["open" if s == 0 else "closed"] = dict(
            gripper_top=float((vv[vis].min() + 1) / 2) if vis.any() else float("nan"),
            tips_down=float(((vv[tips] + 1) / 2).mean()), tips_x=(float((uu[tips].min() + 1) / 2), float((uu[tips].max() + 1) / 2)),
            tips_in_view=bool(vis[tips].all()), tip_range_mm=float(np.linalg.norm(d[tips], axis=1).mean()))
    return res


def clearances(body, deg=TILT, lens=LENS):
    B, cam = mf(tm(body)), mf(tm(camera_body(deg, lens)))
    plugs = {s: mf(tm(usb_plug(s, deg, lens))) for s in (-1, 1)}
    fixed = {"base": 0, "gear": 1, "shield_a": 4, "shield_b": 5, "wiring_bracket": 7, "servo": 31}
    rep = {}
    for n, i in fixed.items():
        m = mf(asm(i))
        rep[f"adapter vs {n}"] = (B ^ m).volume(); rep[f"D405 vs {n}"] = (cam ^ m).volume()
        for s, p in plugs.items():
            rep[f"plug {'+y' if s > 0 else '-y'} vs {n}"] = (p ^ m).volume()
    jaws = [(mf(A), mf(Bm)) for _, A, Bm in jaw_positions(5)]
    rep["adapter vs jaws (travel)"] = max((B ^ a).volume() + (B ^ b).volume() for a, b in jaws)
    rep["D405 vs jaws (travel)"] = max((cam ^ a).volume() + (cam ^ b).volume() for a, b in jaws)
    for s, p in plugs.items():
        rep[f"plug {'+y' if s > 0 else '-y'} vs jaws (travel)"] = max((p ^ a).volume() + (p ^ b).volume() for a, b in jaws)
        rep[f"plug {'+y' if s > 0 else '-y'} vs adapter"] = (p ^ B).volume()
    rep["adapter vs D405"] = (B ^ cam).volume()
    return rep


def sweep():
    for deg in range(0, 40, 4):
        for x in (-44, -40, -36, -32):
            for z in (20, 28, 36, 44):
                fr = framing(deg, (x, -2.5, z))
                o, c = fr["open"], fr["closed"]
                if o["tips_in_view"] and c["tips_in_view"] and 0.58 <= o["gripper_top"] <= 0.72:
                    print(f"tilt {deg} x {x} z {z} | top {100*o['gripper_top']:.0f}% tips {100*o['tips_down']:.0f}% "
                          f"open x {100*o['tips_x'][0]:.0f}-{100*o['tips_x'][1]:.0f}% range {o['tip_range_mm']:.0f}/{c['tip_range_mm']:.0f} mm")


def main():
    if sys.argv[1:] == ["sweep"]:
        return sweep()
    body = build()
    print(f"valid {body.is_valid}, volume {body.volume / 1000:.1f} cm3, bbox {[round(v, 1) for v in body.bounding_box().size]}")
    ins = SCREW_LEN - UNDER_HEAD
    print(f"D405: M3x{SCREW_LEN:g} -> {ins:.1f} mm insertion (max {M3_MAX_INSERT}); base: upstream 1.9 mm under head kept")
    for k, v in framing().items():
        print(f"  {k}: gripper top {100 * v['gripper_top']:.0f}%, tips {100 * v['tips_down']:.0f}% down, "
              f"tips across {100 * v['tips_x'][0]:.0f}-{100 * v['tips_x'][1]:.0f}%, in view {v['tips_in_view']}, lens-tip {v['tip_range_mm']:.0f} mm")
    bad = []
    for k, v in clearances(body).items():
        print(f"  {k:36s} {v:8.2f} mm3" + ("  <-- CHECK" if v > 0.5 else "")); bad += [k] if v > 0.5 else []
    os.makedirs(os.path.join(PKG, "cad"), exist_ok=True)
    export_step(body, os.path.join(PKG, "cad", "D405_adapter_norma_DRAFT.step"))
    export_stl(body, os.path.join(PKG, "cad", "D405_adapter_norma_DRAFT_assembled.stl"), tolerance=0.01, angular_tolerance=0.1)
    export_step(camera_body(), os.path.join(PKG, "cad", "D405_envelope_on_norma.step"))
    print("CLEARANCE OK" if not bad else f"CLEARANCE ISSUES: {bad}")


if __name__ == "__main__":
    main()
