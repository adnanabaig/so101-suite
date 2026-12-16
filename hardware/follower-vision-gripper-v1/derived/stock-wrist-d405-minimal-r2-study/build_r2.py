"""R2 CANDIDATE (study only, not for print): yawed D405 bracket for the stock SO-101 wrist.

Pose from the framing study (study/, 2026-12-11), roll 0:
  lens (front-face centre) (-5, -20, 40) in R3, yaw 35 deg toward the moving jaw (+X), tilt 23.75 deg down.
  -> pinch (both tips + gap) in the lower third (v 0.68-0.74), gap at h -0.44 on the colour imager,
     moving fingertip in frame and visible to ~99 deg; lens 24 mm further back toward the wrist pivot
     and 12 mm higher than WO-015. (Pareto pick from study/roll0_v2.jsonl: lens Z 40 instead of 55 for
     2 deg less opening; shorter mast.)
Construction: as WO-015 (build_minimal.py), the part is a YZ profile extruded along the camera's
across axis r, so it still prints on its side with every seat face a vertical wall and no supports.
With yaw the across axis is r = Rz(-yaw) X, so the design is built in a LOCAL frame (yaw 0) and
rotated about Z. Because a full-width tab would swing over the wrist-flex link, the profile is split:
  upper (local Z >= Z_SPLIT): full width X0..X1 (camera plate, ledge, upper web)
  lower (local Z <  Z_SPLIT): narrow  X0..X_TAB1 (wrist tab, step, lower web) around the wrist screws
Frame R3 (stock-wrist-d405-r3-two-part/scene_frame.py). mm. [M#] = needs an operator measurement.
"""
from math import cos, radians, sin
from pathlib import Path
from runpy import run_path

import numpy as np
import shapely.geometry as sg
from build123d import (Box, Location, Plane, Polyline, export_step, export_stl, extrude, import_step,
                       make_face)

HERE = Path(__file__).resolve().parent
BM = run_path(str(HERE.parent / "stock-wrist-d405-minimal" / "build_minimal.py"))   # WO-015 params + helpers (read-only)

# ---- carried over from WO-015 unchanged ----
PITCH, WRIST_HOLE_D, T_TAB, HEAD_D, HEAD_H = BM["PITCH"], BM["WRIST_HOLE_D"], BM["T_TAB"], BM["HEAD_D"], BM["HEAD_H"]
CAM_W, CAM_H, CAM_D, CAM_MASS = BM["CAM_W"], BM["CAM_H"], BM["CAM_D"], BM["CAM_MASS"]
CAM_THREAD_PITCH, ROW_H, ROW_SLOT, CAM_SCREW_D = BM["CAM_THREAD_PITCH"], BM["ROW_H"], BM["ROW_SLOT"], BM["CAM_SCREW_D"]
T, PLATE_T, PLATE_TOP, LEDGE_D, LEDGE_H, R_IN, R_OUT = (BM[k] for k in
                                                       ("T", "PLATE_T", "PLATE_TOP", "LEDGE_D", "LEDGE_H", "R_IN", "R_OUT"))
TAB_X1_WORLD = BM["TAB_X1"]      # the moving-jaw hub reaches Z = 0 at world X >= 10

# ---- R2 pose ----
YAW, TILT = 35.0, 23.75
LENS = (-5.0, -20.0, 40.0)
# ---- R2 strip (local frame: x along the camera across axis, y = horizontal toward the tips, z up) ----
TAB_Y = (-15.0, 7.5)     # local; screws at local y -/+2.11, heads r 2.75; rear edge -15 (F1: 2 mm off the wrist-flex link)
STEP_Y = -7.5            # local; behind the head of the rear screw (-2.11 - 2.75 - driver clearance)
WEB_KNEE = (-17.0, 19.0)  # local (y, z): rise steeply off the tab before turning back toward the plate [tuned in verify]
T_WEB = 6.5              # web thickness (WO-015: 5); the taller R2 mast needs more stiffness [tuned in verify]
Z_SPLIT = 16.0           # local z: below it the part is narrow (F1: was 14, 0.08 mm from the wrist-flex link)
X0 = -9.5                # local x of the bed face (covers the -x screw head + 3.3 mm)
X_TAB1 = 8.0             # local x end of the narrow lower part (F1: rear corner clears the wrist-flex link by 2 mm)
STRIP_HALF_W = 15.5      # upper part spans lens x +- this


def Mw(yaw=YAW):
    """local -> world rotation (turns local +Y toward world +X by yaw)."""
    c, s = cos(radians(yaw)), sin(radians(yaw))
    return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1.0]])


def lens_local():
    return Mw().T @ np.asarray(LENS, float)


def frame():
    """World camera axes d (optical), u (up in image), the rear-bottom edge midpoint prb, and r (across)."""
    t = radians(TILT)
    d0, u0 = np.array([0, cos(t), -sin(t)]), np.array([0, sin(t), cos(t)])
    M = Mw()
    d, u = M @ d0, M @ u0
    prb = np.asarray(LENS, float) - CAM_D * d - (CAM_H / 2) * u
    return d, u, prb


def r_axis():
    d, u, _ = frame()
    return np.cross(d, u)


def x1():
    return lens_local()[0] + STRIP_HALF_W


def profile():
    """Local YZ profile (same construction as WO-015, with the R2 knee) and the key points."""
    t = radians(TILT)
    d2, u2 = np.array([cos(t), -sin(t)]), np.array([sin(t), cos(t)])
    L = lens_local()
    p = L[1:] - CAM_D * d2 - (CAM_H / 2) * u2

    def quad(a0, a1, b0, b1):
        return sg.Polygon([tuple(p + a * d2 + b * u2) for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))])
    tab = sg.box(TAB_Y[0], 0.0, TAB_Y[1], T_TAB)
    step = sg.box(TAB_Y[0], 0.0, STEP_Y, T)
    plate = quad(-PLATE_T, 0.0, -LEDGE_H, PLATE_TOP)
    ledge = quad(0.0, LEDGE_D, -LEDGE_H, 0.0)
    A = (TAB_Y[0] + T / 2, T / 2)
    B = tuple(p - (PLATE_T / 2) * d2 - (LEDGE_H / 2) * u2)
    web = sg.LineString([A, WEB_KNEE, B]).buffer(T_WEB / 2, cap_style=2, join_style=2)
    P = tab.union(step).union(plate).union(ledge).union(web)
    P = P.buffer(R_IN, join_style=1).buffer(-R_IN, join_style=1)
    P = P.buffer(-R_OUT, join_style=1).buffer(R_OUT, join_style=1)
    P = P.difference(quad(0.0, CAM_D, 0.0, CAM_H))
    P = P.intersection(sg.box(-200, 0.0, 200, 200))
    P = sg.Polygon(P.exterior.coords) if P.geom_type == "Polygon" else max(P.geoms, key=lambda g: g.area)
    return P.simplify(0.01), dict(A=A, K=WEB_KNEE, B=B, prb_local=p)


def _extrude(poly, xa, xb):
    face = make_face(Polyline(*[(xa, y, z) for y, z in poly.exterior.coords[:-1]], close=True))
    return extrude(face, amount=xb - xa, dir=(1, 0, 0))


def wrist_screws():
    return [np.array([s * PITCH / 2, 0.0, 0.0]) for s in (-1, 1)]


def camera_screws():
    d, u, prb = frame()
    r = r_axis()
    row = prb + ROW_H * u
    return [row + s * CAM_THREAD_PITCH / 2 * r for s in (-1, 1)]


def _rot_world(shape):
    return shape.rotate(axis=__import__("build123d").Axis.Z, angle=-YAW)


def bracket():
    P, info = profile()
    upper = P.intersection(sg.box(-200, Z_SPLIT, 200, 200))
    lower = P.intersection(sg.box(-200, -1, 200, Z_SPLIT))
    parts = []
    for poly, xa, xb in ((upper, X0, x1()), (lower, X0, X_TAB1)):
        geoms = [poly] if poly.geom_type == "Polygon" else list(poly.geoms)
        for g in geoms:
            if g.area > 1.0:
                parts.append(_extrude(g, xa, xb))
    body = parts[0]
    for b in parts[1:]:
        body = body + b
    body = _rot_world(body)      # local -> world
    # trim beside the moving-jaw hub (world X > 9 at low Z, as WO-015)
    body -= Box(100, 40, T + 1.5, align=None).moved(Location((TAB_X1_WORLD, -15.0, -1.0)))
    up = r_axis()
    for c in wrist_screws():
        body -= BM["teardrop_prism"]((0, 0, 1), c, WRIST_HOLE_D / 2, T + 4, -2, up=tuple(up))
    d, _, _ = frame()
    for c in camera_screws():
        body -= BM["teardrop_prism"](d, c, CAM_SCREW_D / 2, PLATE_T + 2, -PLATE_T - 1, half_len=ROW_SLOT, up=tuple(up))
    return body, info


def camera(inset=0.0):
    d, u, prb = frame()
    r = r_axis()
    o = prb + (CAM_D / 2) * d + (CAM_H / 2) * u
    pl = Plane(origin=tuple(o), x_dir=tuple(r), z_dir=tuple(u))
    return Box(CAM_W - 2 * inset, CAM_D - 2 * inset, CAM_H - 2 * inset).moved(pl.location)


def export():
    import trimesh
    out = HERE / "cad"
    out.mkdir(exist_ok=True)
    body, info = bracket()
    assert body.is_valid and len(body.solids()) == 1, f"{len(body.solids())} solids, valid {body.is_valid}"
    step, stl = out / "D405_StockWrist_R2candidate.step", out / "D405_StockWrist_R2candidate.stl"
    export_step(body, str(step))
    back = import_step(str(step))
    assert back.is_valid and len(back.solids()) == 1 and abs(back.volume - body.volume) < 1e-3 * body.volume
    export_stl(body, str(stl), tolerance=0.01, angular_tolerance=0.1)
    mesh = trimesh.load(stl)
    assert mesh.is_watertight and mesh.is_volume and abs(mesh.volume - body.volume) < 5e-3 * body.volume
    export_stl(camera(), str(out / "D405_body_envelope_R2.stl"))
    print(f"bracket: one valid solid {body.volume:.0f} mm3; STEP re-import OK; STL closed")


if __name__ == "__main__":
    export()
