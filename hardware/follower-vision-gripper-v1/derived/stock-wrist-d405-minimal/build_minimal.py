"""Minimal one-piece D405 bracket for the stock SO-101 follower wrist (WO-015). CAD only.

Shape: a stepped strip after the original white camera mount (operator photos IMG_7841-7844):
a flat two-hole wrist tab -> a short rising web -> the camera plate, with a small ledge
under the camera. The whole part is ONE YZ profile extruded along X, so it prints on its
side (the X = X0 face on the bed): every seat face is a vertical wall, the bends carry
bending in-plane with the layers, and nothing needs support.

Frame: R3 (stock-wrist-d405-r3-two-part/scene_frame.py), on the native TheRobotStudio wrist:
origin = midpoint of the two stock wrist holes on the mounting face, X across the holes,
Y toward the fingertips, Z out of the face. mm.

Every value that needs an operator measurement carries [M#] (see README).
"""

from math import cos, radians, sin
from pathlib import Path

import numpy as np
import shapely.affinity as sa
import shapely.geometry as sg
from build123d import (Box, Location, Plane, Polyline, export_step, export_stl, extrude,
                       import_step, make_face)

HERE = Path(__file__).resolve().parent

# ============================ PARAMS ============================================
# ---- wrist interface (native CAD, WO-012 report 014) ----
PITCH = 8.12            # [M1] wrist screw centres (native CAD; sim mesh reads 8.3)
WRIST_HOLE_D = 3.4      # clearance for the stock M3 (+0.2 default allowance on 3.2)
T_TAB = 4.0             # tab under the wrist screw heads (stock 2.8); M3x10 still fully engages the nut
HEAD_D, HEAD_H = 5.5, 3.0   # [M2] DIN 912 M3 socket head (stock M3 per upstream BOM)
TAB_Y = (-16.0, 5.0)    # tab spans the wrist face patch (Y -16.0 .. 5.1)
TAB_X1 = 9.0            # the moving-jaw hub reaches Z = 0 at X >= 10 (Y -10..12.5)
STEP_Y = -5.5           # strip steps up to T behind the heads (head edge Y -2.75, driver r 2.6)

# ---- D405 (datasheet 337029-017 table 3-54 + rear drawing: 42 x 42 x 23, 58 g +-10 %,
#      2 x M3x0.5 on 20.00 mm, maximum insert 4) ----
CAM_W, CAM_H, CAM_D = 42.0, 42.0, 23.0
CAM_MASS = 0.058 * 1.10     # kg, nominal +10 %
CAM_THREAD_PITCH = 20.0
ROW_H = 21.0            # [M5] rear thread row above the camera bottom (drawing: not dimensioned)
ROW_SLOT = 0.7          # +- slot travel along the row
CAM_SCREW_D = 3.4

# ---- pose (pose search: tips 0.63 down, range 92 mm, +40 deg margin ~0.2, sweep-clean) ----
TILT = 26.0             # optical axis below the wrist face plane, toward the fingertips
LENS = (6.0, 4.0, 28.0)     # D405 front-face centre; X offset toward the jaw-opening side

# ---- strip ----
T = 5.0                 # strip thickness (web, step, plate)
PLATE_T = 5.0           # under the camera screw heads: M3x8 -> 3.0 mm insertion
PLATE_TOP = 38.0        # plate height above the camera bottom (camera is 42)
LEDGE_D, LEDGE_H = 6.0, 3.0  # ledge under the camera's rear-bottom edge
R_IN, R_OUT = 3.0, 1.0  # light radii: inside bends, outside corners
WEB_KNEE = (-17.5, 17.0)    # riser top (Y, Z): the wrist-flex link sweeps Y <= -22 up to Z 12 (arm sweep map)
STRIP_HALF_W = 15.5     # strip spans lens X +- this (covers both camera screw heads + 2.5 mm)


def axes(tilt=TILT):
    t = radians(tilt)
    return np.array([0, cos(t), -sin(t)]), np.array([0, sin(t), cos(t)])


def frame(tilt=TILT, lens=LENS):
    """Camera axes in R3 and the camera's rear-bottom edge point p_rb (YZ) at X = lens X."""
    d, u = axes(tilt)
    lens = np.asarray(lens, float)
    prb = lens - CAM_D * d - (CAM_H / 2) * u
    return d, u, prb


def yz(p):
    return (float(p[1]), float(p[2]))


def profile(tilt=TILT, lens=LENS):
    d, u, prb = frame(tilt, lens)
    d2, u2, p = d[1:], u[1:], prb[1:]

    def quad(a0, a1, b0, b1):          # region in the camera (d, u) coordinates
        return sg.Polygon([tuple(p + a * d2 + b * u2) for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))])
    tab = sg.box(TAB_Y[0], 0.0, TAB_Y[1], T_TAB)
    step = sg.box(TAB_Y[0], 0.0, STEP_Y, T)
    plate = quad(-PLATE_T, 0.0, -LEDGE_H, PLATE_TOP)
    ledge = quad(0.0, LEDGE_D, -LEDGE_H, 0.0)
    A = (TAB_Y[0] + T / 2, T / 2)
    B = tuple(p - (PLATE_T / 2) * d2 - (LEDGE_H / 2) * u2)
    web = sg.LineString([A, WEB_KNEE, B]).buffer(T / 2, cap_style=2, join_style=2)
    P = tab.union(step).union(plate).union(ledge).union(web)
    P = P.buffer(R_IN, join_style=1).buffer(-R_IN, join_style=1)      # inside radii
    P = P.buffer(-R_OUT, join_style=1).buffer(R_OUT, join_style=1)    # outside radii
    cam = quad(0.0, CAM_D, 0.0, CAM_H)                                  # exact camera seat faces
    P = P.difference(cam)
    P = P.intersection(sg.box(-200, 0.0, 200, 200))                    # tab seat stays flat on Z = 0
    P = sg.Polygon(P.exterior.coords) if P.geom_type == "Polygon" else max(P.geoms, key=lambda g: g.area)
    return P.simplify(0.01), dict(A=A, K=WEB_KNEE, B=B, prb=prb, d=d, u=u)


def x0(lens=LENS):
    """Bed face of the side print."""
    return lens[0] - STRIP_HALF_W


def x1(lens=LENS):
    return lens[0] + STRIP_HALF_W


def teardrop_prism(axis, centre, radius, length, start, half_len=0.0, up=(1, 0, 0), n=48):
    """Hole along `axis` with a 45 deg peak toward `up` (print-up = +X); half_len > 0 makes it a
    slot elongated along axis x up (in the hole's cross-section)."""
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    up = np.asarray(up, float)
    up = up - axis * (up @ axis); up /= np.linalg.norm(up)
    side = np.cross(axis, up)        # slot elongation direction
    pts = []
    for s in (-half_len, half_len):
        for a in np.linspace(0, 2 * np.pi, n, endpoint=False):
            if sin(a) < -0.7072:     # the plane's local y is -up: this quarter becomes the 45 deg peak
                continue
            pts.append((s + radius * cos(a), radius * sin(a)))
    pts.append((0.0, -(radius * 2 ** 0.5 + half_len)))   # one 45 deg apex: no flat ceiling even on a slot
    hull = sg.MultiPoint(pts).convex_hull
    o = np.asarray(centre, float) + axis * start
    pl = Plane(origin=tuple(o), x_dir=tuple(side), z_dir=tuple(axis))
    face = make_face(Polyline(*[tuple(pl.from_local_coords((a, b, 0))) for a, b in hull.exterior.coords[:-1]],
                              close=True))
    return extrude(face, amount=length, dir=tuple(axis))    # explicit: the face normal's sign is not reliable


def wrist_screws():
    return [np.array([s * PITCH / 2, 0.0, 0.0]) for s in (-1, 1)]


def camera_screws(tilt=TILT, lens=LENS):
    d, u, prb = frame(tilt, lens)
    row = prb + ROW_H * u
    return [row + np.array([s * CAM_THREAD_PITCH / 2, 0, 0]) for s in (-1, 1)]


def bracket(tilt=TILT, lens=LENS):
    P, info = profile(tilt, lens)
    face = make_face(Polyline(*[(x0(lens), y, z) for y, z in P.exterior.coords[:-1]], close=True))
    body = extrude(face, amount=x1(lens) - x0(lens), dir=(1, 0, 0))
    # trim the tab beside the jaw hub (leaves an up-facing face in the side print)
    body -= Box(100, TAB_Y[1] - (TAB_Y[0] + 1.0) + 10, T + 1.5, align=None).moved(
        Location((TAB_X1, TAB_Y[0] + 1.0, -1.0)))
    for c in wrist_screws():
        body -= teardrop_prism((0, 0, 1), c, WRIST_HOLE_D / 2, T + 4, -2)
    d = info["d"]
    for c in camera_screws(tilt, lens):
        body -= teardrop_prism(d, c, CAM_SCREW_D / 2, PLATE_T + 2, -PLATE_T - 1, half_len=ROW_SLOT)
    return body, info


def camera(tilt=TILT, lens=LENS, inset=0.0):
    d, u, prb = frame(tilt, lens)
    o = prb + (CAM_D / 2) * d + (CAM_H / 2) * u
    pl = Plane(origin=tuple(o), x_dir=(1, 0, 0), z_dir=tuple(u))
    return Box(CAM_W - 2 * inset, CAM_D - 2 * inset, CAM_H - 2 * inset).moved(pl.location)


def export():
    import trimesh
    out = HERE / "cad"
    out.mkdir(exist_ok=True)
    body, info = bracket()
    assert body.is_valid and len(body.solids()) == 1, f"{len(body.solids())} solids, valid {body.is_valid}"
    step, stl = out / "D405_StockWrist_Minimal.step", out / "D405_StockWrist_Minimal.stl"
    export_step(body, str(step))
    back = import_step(str(step))
    assert back.is_valid and len(back.solids()) == 1 and abs(back.volume - body.volume) < 1e-3 * body.volume
    export_stl(body, str(stl), tolerance=0.01, angular_tolerance=0.1)
    mesh = trimesh.load(stl)
    assert mesh.is_watertight and mesh.is_volume and abs(mesh.volume - body.volume) < 5e-3 * body.volume
    export_stl(camera(), str(out / "D405_body_envelope.stl"))
    print(f"bracket: one valid solid {body.volume:.0f} mm3; STEP re-import OK; STL closed")
    print("camera rear-bottom edge (R3)", np.round(info["prb"], 2), "web", np.round(info["A"], 2), "->",
          np.round(info["B"], 2))


if __name__ == "__main__":
    export()
