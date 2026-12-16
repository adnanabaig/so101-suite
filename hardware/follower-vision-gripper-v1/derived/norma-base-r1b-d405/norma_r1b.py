"""Norma base R1b for the measured Hiwonder HX-30HM (WO-014): split carrier + removable gear-side
face with the L1' D405 pad, and the removable D405 bracket. Built from R1 (WO-013, frozen).
R1b changes: HX seated pocket from the registered vendor reference + measured spans, rear idler-horn
pocket and insertion channel, OEM-hole M2 retention pads, steel dowel pins, face holes teardropped for
a +/-Y face print, bracket key-groove mouth chamfer. CAD only (not released for print).

Frame: Norma assembly STEP frame (pinned norma-core 6b494f77). Base top face
z = 62.78 seats on the wrist-roll horn, roll axis (24.8, -2.5), tool -z, jaws
slide in y, motor 6 along x with its horn on z. The base and both of its R1
halves print upside down (print-up = assembly -z).

Bracket local frame = the WO-012 camera-plate frame (build_r3.py) laid on the
pad face: local X -> +Y, local Y -> -Z, local Z (out of the foot) -> -X.

Every physical value that needs an operator measurement is in PARAMS.
"""

from math import cos, radians, sin
from pathlib import Path
from runpy import run_path

import numpy as np
from build123d import (Box, Cylinder, Location, Plane, Polyline, export_step, export_stl, extrude,
                       import_step, make_face)
from OCP.gp import gp_Trsf

HERE = Path(__file__).resolve().parent
NORMA = HERE.parent / "norma-d405"
# run_path returns a COPY of the module globals; the WO-012 functions read their own
# __globals__, so overrides must be written there (R3 below is that live dict).
R3 = run_path(str(HERE.parent / "stock-wrist-d405-r3-two-part" / "build_r3.py"))["profile_points"].__globals__

# ============================ PARAMS ============================================
PARAMS = dict(
    # operator diagram docs/hardware/assembly-media/norma-fit-measurements.png
    A_horn_disk_od=None,            # [A] needs operator measurement (nominal: upstream horn 19.2)
    B_case_to_disk_face=None,       # [B] needs operator measurement
    C_case_to_screw_head=None,      # [C] needs operator measurement ("flush" -> equal to B)
    D_throat_inside_width=37.5,     # [D] operator nominal 2026-12-09 (IMG_7827: 36.66 at jaw contacts); see d_study.py
    M5_row_height=21.0,             # D405 rear thread row above the camera bottom (not dimensioned)
    M6_usb_overmold=32.0,           # USB-C plug + strain relief length used for the keep-out
    M7_screws={"camera": "M3x8", "pad": "M3x10", "split": "M2x10 self-tap"},  # on hand? (operator)
    M8_motor6="STS3215 (Norma CAD); HX-30HM possible: needs operator confirmation",
    M11_max_opening_mm=54.0,        # full Norma stroke kept in frame
    M12_tips_v=0.64,                # tips fraction down the image (operator: jaws in the lower 35-40 %)
)
TILT = 45.0                 # optical axis 45° from -z toward the jaws; ≤ 45 keeps the foot-down print support-free
LENS_X, LENS_Z = -40.0, 7.5  # pose search (pose_search in report 016): tips 0.64 down, margin 0.20, range 79.5
Y0 = -2.5

# ---- L1' pad on the -X wall ----------------------------------------------------
PAD_FACE_X = 3.0
PAD_BACK_X = 9.3            # stays 0.2 short of the shields (x ≥ 9.5)
PAD_Y = (-23.0, 18.0)
PAD_Z = (25.0, 62.78)         # pad grows from the seat-face bed in the flipped print ...
PAD_ROOF_Z = 50.0            # ... but is roofed at 45° from (x 3, z 50): above z ~51 it meets the wrist link in the sweep
PAD_FUSE_X, PAD_FUSE_HALF_W = 11.2, 11.5   # pad root merges into the cage wall
PAD_SCREW_SPACING = 25.0    # 24-28 mm per the lead
PAD_PILOT_D = 2.6           # M3 self-tap pilot, teardrop top (print-up = -z)
PAD_PILOT_DEPTH = 6.0
KEY_W0, KEY_W1, KEY_H = 7.0, 3.0, 2.0    # trapezoid key on the pad face, 45° flanks
KEY_FIT = 0.15

# ---- split at z = 25 (norma-captive-horn study) ---------------------------------
SPLIT_Z = 25.0
# ---- R1b: HX-30HM fit (vendor reference registered with the drive-horn face at z 18.827) ----------
HX_DRIVE_HORN_Z = 18.827          # gear datum: drive-horn outer face (unchanged from Norma)
HX_LIP_EXCESS = 0.4               # measured 33.5 main span vs vendor 33.1 at the lips (horn axis)
HX_CLEAR = 0.2                    # per side / per face printed clearance (0.4 total)
HX_REAR_SPAN = 38.5               # [single default]
HX_INSERT_DROP = 0.8              # slide in this far below the seated height (face off), then lift onto the pads
# drive-horn face -> rear screw head, measured
                                  # (both horns, rear screw in, front screw out). Rear direct reading pending.
HX_REAR_HORN_D = 20.6             # Ø20 disk + 0.6
HX_REAR_HEAD_D = 6.4              # rear screw head / shaft-boss pocket
HX_PAD_R = 3.5                    # OEM-hole clamp pads (crescents outside the horn path)
HX_SCREW = dict(d_clear=2.3, head_d=4.2, under_head=2.0, length=5.0, hole_depth=5.0)  # M2x5 self-tap
WINDOW_X0 = 33.08                 # deck window for the HX connector plugs (x 36.4-41) starts here
FACE_PRINT_UP = (0.0, 1.0, 0.0)   # face prints on its -Y side (print-up +Y); teardrops point here
DOWELS = ((6.7, 11.7), (56.3, -17.95))         # steel Ø2 x 8 pins: press 5 deep in the carrier, slip 3 into a 4.8 blind face hole
# The carrier walls taper to 2-3 mm within 6 mm above z 25; only two -X spots keep >= 2 mm of wall
# around an M2 axis in both halves, so the +X end gets two bosses beside the servo (0.5 mm off it),
# beyond the shields (x <= 40) and off the rack-rail band (x 43-49).
SPLIT_BOSSES = (((49.5, 10.2, 18.0), (59.0, 15.5, 32.0)), ((49.5, -20.6, 18.0), (59.0, -15.3, 32.0)))
DOWEL_D, DOWEL_PRESS_D, DOWEL_SLIP_D, DOWEL_DEPTH_CARRIER = 2.0, 2.0, 2.2, 5.0   # steel pin Ø2 x 8
DOWEL_FACE_Z0 = 20.2     # face slip hole is blind, 4.8 deep (pin: 5 in the carrier, 3 in the face)
SPLIT_SCREWS = ((11.8, 8.8), (11.8, -13.9), (52.5, 12.85), (52.0, -17.95))   # M2 from below, jaws/gear off
M2_CLEAR, M2_PILOT, M2_HEAD_D, M2_HEAD_H = 2.3, 1.6, 4.2, 1.8
M2_PILOT_DEPTH = 6.0

# ---- bracket ---------------------------------------------------------------------
R3["PLATE_T"] = 5.0          # camera M3x8 -> 3.0 mm insertion
R3["ROW_H"] = PARAMS["M5_row_height"]
R3["FOOT_BACK"] = 9.0
R3["RIB_H"] = 30.0
FLANGE_T = 4.5
FRONT_WEB_T = 3.0
GROOVE_MOUTH_CHAMFER = 0.45
JOINT_CLEAR = 3.4


def halfspace(point, normal, size=400.0):
    """Big box occupying the side of the plane (point, normal) that the normal points to."""
    from build123d import Align
    pl = Plane(origin=tuple(map(float, point)), z_dir=tuple(map(float, normal)))
    return Box(size, size, size, align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(pl.location)


def wedge_for_lens_x(tilt=TILT, lens_x=LENS_X):
    t = radians(tilt)
    z_lens = PAD_FACE_X - lens_x                       # local Z of the lens
    h_rb = z_lens + R3["CAM_D"] * sin(t) - (R3["CAM_H"] / 2) * cos(t)
    return h_rb - ((R3["CAM_D"] + 0.3 + R3["LIP_T"]) * sin(t) + R3["LIP_H"] * cos(t))


def local_origin(tilt=TILT, lens_z=LENS_Z):
    t = radians(tilt)
    y_lens = R3["CAM_D"] * cos(t) + (R3["CAM_H"] / 2) * sin(t)
    return np.array([PAD_FACE_X, Y0, lens_z + y_lens])


M_L2N = np.array([[0, 0, -1], [1, 0, 0], [0, -1, 0]], float)     # columns: local X, Y, Z in Norma


def trsf(R, t):
    g = gp_Trsf()
    g.SetValues(R[0, 0], R[0, 1], R[0, 2], t[0], R[1, 0], R[1, 1], R[1, 2], t[1],
                R[2, 0], R[2, 1], R[2, 2], t[2])
    return Location(g)


def to_norma(shape, tilt=TILT, lens_z=LENS_Z):
    return shape.moved(trsf(M_L2N, local_origin(tilt, lens_z)))


def l2n(p, tilt=TILT, lens_z=LENS_Z):
    return M_L2N @ np.asarray(p, float) + local_origin(tilt, lens_z)


def n2l(p, tilt=TILT, lens_z=LENS_Z):
    return M_L2N.T @ (np.asarray(p, float) - local_origin(tilt, lens_z))


def bracket_geometry(tilt=TILT, lens_x=LENS_X):
    R3["WEDGE_TIP"] = wedge_for_lens_x(tilt, lens_x)
    P = R3["profile_points"](tilt)
    W = R3["PLATE_W"] / 2
    back_y = P["back"][0]
    joint_y = P["y_rear"] + 4.5
    joints_lx = (-PAD_SCREW_SPACING / 2, PAD_SCREW_SPACING / 2)
    return P, W, back_y, joint_y, joints_lx


def bracket_local(tilt=TILT, lens_x=LENS_X):
    P, W, back_y, joint_y, joints_lx = bracket_geometry(tilt, lens_x)
    body, _ = R3["camera_body"](tilt)
    body -= R3["camera_slots"](tilt)
    flange = Box(2 * W, back_y - P["y_rear"] + 0.01, FLANGE_T, align=None).moved(
        Location((-W, P["y_rear"], 0)))
    body += flange
    # full-width front web at the rail fronts: with the back wall and the outer rails it closes a box
    # section along the reach (torsion), and it stays below the camera seat line
    lf = P["lip_f"]
    body += Box(2 * W, FRONT_WEB_T, lf[1], align=None).moved(Location((-W, lf[0] - FRONT_WEB_T, 0)))
    body -= R3["camera_box"](tilt)[0]
    for x in joints_lx:
        body -= Cylinder(JOINT_CLEAR / 2, 40, align=None).moved(Location((x, joint_y, -1)))
    # trapezoid groove for the pad key along local y; its blind end is a 45° plane that
    # matches the chamfered key top, so the bracket rests on the key (vertical location)
    g0, g1, gh = KEY_W0 + 2 * KEY_FIT, KEY_W1 + 2 * KEY_FIT, KEY_H + KEY_FIT
    k = (g0 - g1) / (2 * gh)                 # flank run per unit depth; width is g0 at the foot face (z = 0)
    xz = make_face(Polyline(*[(x, -100, z) for x, z in [(-g0 / 2 - k, -1), (g0 / 2 + k, -1), (g1 / 2, gh), (-g1 / 2, gh)]],
                            close=True))
    groove = extrude(xz, amount=400, dir=(0, 1, 0))
    y_end = key_end_local_y()
    c = GROOVE_MOUTH_CHAMFER                  # 45° mouth chamfer against first-layer squish binding the key
    mouth = make_face(Polyline(*[(x, -100, z) for x, z in [(-g0 / 2 - c - 1, -1), (g0 / 2 + c + 1, -1), (g0 / 2, c), (-g0 / 2, c)]],
                               close=True))
    groove = groove + extrude(mouth, amount=400, dir=(0, 1, 0))
    groove = groove & halfspace((0, y_end, 0), (0, 1 / 2 ** 0.5, -1 / 2 ** 0.5))
    body -= groove
    return body, P


def key_top_norma_z(tilt=TILT, lens_x=LENS_X, lens_z=LENS_Z):
    """Key top (at the pad face) sits a little below the bracket flange's rear edge."""
    P, W, back_y, joint_y, joints_lx = bracket_geometry(tilt, lens_x)
    return l2n((0, P["y_rear"] + 3.0, 0), tilt, lens_z)[2]


def key_end_local_y(tilt=TILT, lens_x=LENS_X, lens_z=LENS_Z):
    """Groove end plane in bracket-local coords: y - z = this (matches the key chamfer + 0.15)."""
    z_top = key_top_norma_z(tilt, lens_x, lens_z)
    return local_origin(tilt, lens_z)[2] - z_top - KEY_FIT


def camera_local(tilt=TILT, inset=0.0):
    return R3["camera_box"](tilt, inset)[0]


def pad_and_key(tilt=TILT, lens_x=LENS_X, lens_z=LENS_Z):
    P, W, back_y, joint_y, joints_lx = bracket_geometry(tilt, lens_x)
    pad = Box(PAD_BACK_X - PAD_FACE_X, PAD_Y[1] - PAD_Y[0], PAD_Z[1] - PAD_Z[0], align=None).moved(
        Location((PAD_FACE_X, PAD_Y[0], PAD_Z[0])))
    # fuse into the -X cage wall (x 9.53 .. 14.8) between the shields; shields sit at |y + 2.5| > 15
    pad += Box(PAD_FUSE_X - PAD_FACE_X, 2 * PAD_FUSE_HALF_W, PAD_Z[1] - PAD_Z[0], align=None).moved(
        Location((PAD_FACE_X, Y0 - PAD_FUSE_HALF_W, PAD_Z[0])))
    pad -= halfspace((PAD_FACE_X, Y0, PAD_ROOF_Z), (-1 / 2 ** 0.5, 0, 1 / 2 ** 0.5))
    # key: trapezoid along z on the pad face, top end chamfered 45° (no overhang in the flipped print)
    key_top_z = key_top_norma_z(tilt, lens_x, lens_z)
    prof = [(Y0 - KEY_W0 / 2, PAD_FACE_X + 0.01), (Y0 + KEY_W0 / 2, PAD_FACE_X + 0.01),
            (Y0 + KEY_W1 / 2, PAD_FACE_X - KEY_H), (Y0 - KEY_W1 / 2, PAD_FACE_X - KEY_H)]
    face = make_face(Polyline(*[(x, y, PAD_Z[0] + 2) for y, x in prof], close=True))
    key = extrude(face, amount=key_top_z - (PAD_Z[0] + 2), dir=(0, 0, 1))
    key = key - halfspace((PAD_FACE_X, Y0, key_top_z), (-1 / 2 ** 0.5, 0, 1 / 2 ** 0.5))
    holes = []
    for lx in joints_lx:
        c = l2n((lx, joint_y, 0), tilt, lens_z)
        holes.append(c)
    return pad, key, holes


def teardrop_x(c, d, depth, x0):
    """Horizontal hole along +x from x0, with a 45° peak toward -z (print-up)."""
    r = d / 2
    n = 32
    pts = [(c[1] + r * cos(a), c[2] + r * sin(a)) for a in np.linspace(0, 2 * np.pi, n, endpoint=False)
           if not (sin(a) < -0.7072)]
    pts.append((c[1], c[2] - r * 2 ** 0.5))
    pts.sort(key=lambda p: np.arctan2(p[1] - c[2], p[0] - c[1]))
    face = make_face(Polyline(*[(x0, y, z) for y, z in pts], close=True))
    return extrude(face, amount=depth, dir=(1, 0, 0))


def base_asm():
    T = np.load(HERE / "step_to_asm.npy")
    s = import_step(str(NORMA / "upstream-norma/STEP/individual/Gripper_Base.stp"))
    return s.moved(trsf(T[:3, :3], T[:3, 3]))


def teardrop_z(x, y, d, z0, z1, up=FACE_PRINT_UP):
    """Hole along z from z0 to z1, its cross-section peaked 45° toward the print-up vector (in xy)."""
    r = d / 2
    ux, uy = up[0], up[1]
    ang_up = np.arctan2(uy, ux)
    pts = []
    for a_ in np.linspace(0, 2 * np.pi, 48, endpoint=False):
        if np.cos(a_ - ang_up) > 0.7072:
            continue
        pts.append((x + r * cos(a_), y + r * sin(a_)))
    pts.append((x + ux * r * 2 ** 0.5, y + uy * r * 2 ** 0.5))
    pts.sort(key=lambda p: np.arctan2(p[1] - y, p[0] - x))
    face = make_face(Polyline(*[(px, py, z0) for px, py in pts], close=True))
    return extrude(face, amount=z1 - z0, dir=(0, 0, 1))


def hx_reference():
    """Vendor HX-30HM meshes posed in the Norma frame, and the posed OEM housing holes."""
    from hx_ref import parts_norma
    P, T = parts_norma()
    holes = [tuple((T @ [xv, yv, 0, 1])[:2]) for xv, yv in ((10.24, 8.3), (-10.24, 8.3), (10.24, 32.74), (-10.24, 32.74))]
    return P, T, holes


def hx_pocket():
    """Seated HX pocket + rear horn/screw pocket + insertion channel, and the clamp pads (material)."""
    import trimesh
    from shapely.geometry import box as sbox
    from shapely.ops import unary_union
    P, T, holes = hx_reference()
    H = trimesh.util.concatenate([P[k] for k in ("drive_side_housing", "gearbox_middle_housing", "connector_side_housing")])
    hb = H.bounds
    c, e = HX_CLEAR, HX_LIP_EXCESS
    pocket = Box(61.5 - (hb[0, 0] - c - 0.15), (hb[1, 1] + c) - (hb[0, 1] - c), 52.6 - 20.6, align=None).moved(
        Location((hb[0, 0] - c - 0.15, hb[0, 1] - c, 20.6)))
    # stepped rear relief: wherever vendor top + excess + clearance exceeds 52.3
    pitch = 0.25
    xs = np.arange(hb[0, 0], 65.0, pitch); ys = np.arange(hb[0, 1], hb[1, 1], pitch)   # out through the +x end
    G = np.array([(x_, y_) for y_ in ys for x_ in xs])
    loc, idx, _ = H.ray.intersects_location(np.column_stack([G, np.full(len(G), 100.0)]),
                                            np.tile([0, 0, -1.0], (len(G), 1)))
    top = np.full(len(G), -np.inf); np.maximum.at(top, idx, loc[:, 2])
    need = top + e + c
    # sweep along the insertion path: every cell must clear whatever housing passes under it on the way
    # in from +x (running max toward +x)
    Zn = need.reshape(len(ys), len(xs))
    Zn = np.maximum.accumulate(np.where(np.isfinite(Zn), Zn, -np.inf), axis=1)
    need = Zn.ravel()
    for lvl in np.arange(52.6, need[np.isfinite(need)].max() + 0.3, 0.3):
        sel = need > lvl - 0.3
        if not sel.any():
            continue
        poly = unary_union([sbox(x_ - pitch / 2, y_ - pitch / 2, x_ + pitch / 2, y_ + pitch / 2) for x_, y_ in G[sel]])
        poly = poly.buffer(c, join_style=2).simplify(0.05)
        for g in (poly.geoms if hasattr(poly, "geoms") else [poly]):
            f_ = make_face(Polyline(*[(px, py, 50.0) for px, py in list(g.exterior.coords)[:-1]], close=True))
            for ring in g.interiors:
                f_ -= make_face(Polyline(*[(px, py, 50.0) for px, py in list(ring.coords)[:-1]], close=True))
            pocket += extrude(f_, amount=lvl + 0.3 - 50.0, dir=(0, 0, 1))
    ax_ = (24.781, -2.539)
    horn = P["rear_idler_horn"].bounds
    horn_top = horn[1, 2] + e + 0.3                     # also clears the up-clamped case (+0.4)
    screw_top = HX_DRIVE_HORN_Z + HX_REAR_SPAN + e + 0.3
    R = HX_REAR_HORN_D / 2
    for x0 in (ax_[0],):
        pocket += Cylinder(R, horn_top - 50.0, align=None).moved(Location((ax_[0], ax_[1], 50.0)))
        pocket += Cylinder(HX_REAR_HEAD_D / 2, screw_top - 50.0, align=None).moved(Location((ax_[0], ax_[1], 50.0)))
        # insertion channel along +x (motor slides in along -x from the open +x end)
        pocket += Box(65.0 - ax_[0], 2 * R, horn_top - 50.0, align=None).moved(Location((ax_[0], ax_[1] - R, 50.0)))
        pocket += Box(65.0 - ax_[0], HX_REAR_HEAD_D, screw_top - 50.0, align=None).moved(
            Location((ax_[0], ax_[1] - HX_REAR_HEAD_D / 2, 50.0)))
    # no feather edge where the sloped boss rim (r > 11, below the z 62.78 seat face) meets the screw channel
    rim = Box(65.0 - ax_[0], HX_REAR_HEAD_D, 64.0 - 50.0, align=None).moved(
        Location((ax_[0], ax_[1] - HX_REAR_HEAD_D / 2, 50.0)))
    pocket += rim - Cylinder(11.3, 20.0, align=None).moved(Location((ax_[0], ax_[1], 45.0)))
    # connector plug window: deck below the boss level only (the boss sliver above prints fine seat-down)
    # y edges through the M2 counterbore centres (edges meet the bores at 90°, no cusps)
    # full height: also trims the sloped boss foot (r > 11.3, below the seat face) so no rim feathers remain
    window = Box(65.0 - WINDOW_X0, 7.70 + 12.78, 64.0 - 50.0, align=None).moved(Location((WINDOW_X0, -12.78, 50.0)))
    window -= Cylinder(11.3, 20.0, align=None).moved(Location((ax_[0], ax_[1], 45.0)))   # never undercut the boss rim
    pocket += window
    # pads: crescents around each OEM hole, outside the horn path band, from the clamp face up
    pad_z = 53.17 + e                 # vendor lip top + measured excess -> keeps the drive-horn datum
    band = (ax_[1] - R - 0.0, ax_[1] + R + 0.0)
    pads = None
    for hx, hy in holes:
        disk = Cylinder(HX_PAD_R, 57.78 - pad_z, align=None).moved(Location((hx, hy, pad_z)))
        keep = halfspace((0, band[1], 0), (0, 1, 0)) if hy > ax_[1] else halfspace((0, band[0], 0), (0, -1, 0))
        tab = Box(2 * HX_PAD_R + 0.2, 3.4, 57.78 - pad_z, align=None).moved(
            Location((hx - HX_PAD_R - 0.1, hy if hy > ax_[1] else hy - 3.4, pad_z)))
        piece = (disk + tab) & keep
        pads = piece if pads is None else pads + piece
    return pocket, pads, holes, dict(pad_z=pad_z, horn_top=horn_top, screw_top=screw_top, band=band)


def base_r1(tilt=TILT, lens_x=LENS_X, lens_z=LENS_Z):
    base = base_asm()
    pad, key, holes = pad_and_key(tilt, lens_x, lens_z)
    base = base + pad + key
    for lo, hi in SPLIT_BOSSES:
        base += Box(*(np.subtract(hi, lo)), align=None).moved(Location(lo))
    for c in holes:
        base -= teardrop_x(c, PAD_PILOT_D, PAD_PILOT_DEPTH + 0.5, PAD_FACE_X - 0.5)
    pocket, pads, hx_holes, hx = hx_pocket()
    base = base - pocket + pads
    S = HX_SCREW
    for hx_, hy_ in hx_holes:
        base -= Cylinder(S["d_clear"] / 2, 20, align=None).moved(Location((hx_, hy_, hx["pad_z"] - 1)))
        seat = hx["pad_z"] + S["under_head"]
        base -= Cylinder(S["head_d"] / 2 + 0.1, 20, align=None).moved(Location((hx_, hy_, seat)))
    big = 300
    lower = Box(big, big, SPLIT_Z + 50, align=None).moved(Location((-big / 2, -big / 2, -50)))
    face = base & lower
    carrier = base - lower
    for x, y in DOWELS:
        # carrier: blind press hole opening at the split face (prints open-upward, seat-side down)
        carrier -= Cylinder(DOWEL_PRESS_D / 2, DOWEL_DEPTH_CARRIER, align=None).moved(Location((x, y, SPLIT_Z)))
        # face: round through slip hole (Ø2.2 bridges fine in the ±Y print; a teardrop peak would cut the
        # boss wall below 1.5 mm). Pass a Ø2.2 drill by hand if the bridged top sags.
        # blind from z 20.2: stays above the neighbouring split-screw head counterbore (z 18-20)
        face -= Cylinder(DOWEL_SLIP_D / 2, SPLIT_Z + 1 - DOWEL_FACE_Z0, align=None).moved(Location((x, y, DOWEL_FACE_Z0)))
    for x, y in SPLIT_SCREWS:
        face -= Cylinder(M2_CLEAR / 2, SPLIT_Z + 11, align=None).moved(Location((x, y, -10)))
        carrier -= Cylinder(M2_PILOT / 2, M2_PILOT_DEPTH, align=None).moved(Location((x, y, SPLIT_Z)))
    return dict(carrier=carrier, face=face, holes=holes, hx=hx, hx_holes=hx_holes)


def head_counterbores(face):
    """Counterbore each M2 head into the underside of the face material at its spot."""
    import trimesh
    out = face
    v, f = face.tessellate(0.05, 0.3)
    mesh = trimesh.Trimesh(np.array([(p.X, p.Y, p.Z) for p in v]), np.array(f))
    info = []
    for x, y in SPLIT_SCREWS:
        loc, _, _ = mesh.ray.intersects_location([[x + M2_CLEAR / 2 + 0.4, y, -50]], [[0, 0, 1]])
        zb = loc[:, 2].min()
        out -= teardrop_z(x, y, M2_HEAD_D, zb - 0.01, zb + M2_HEAD_H + 0.2)
        info.append((x, y, round(float(zb), 2), round(SPLIT_Z - zb - M2_HEAD_H - 0.2, 2)))
    return out, info


def build(tilt=TILT, lens_x=LENS_X, lens_z=LENS_Z):
    B = base_r1(tilt, lens_x, lens_z)
    face, cb = head_counterbores(B["face"])
    br_local, P = bracket_local(tilt, lens_x)
    return dict(carrier=B["carrier"], face=face, bracket=to_norma(br_local, tilt, lens_z),
                camera=to_norma(camera_local(tilt), tilt, lens_z),
                camera_inset=to_norma(camera_local(tilt, 0.05), tilt, lens_z),
                pad_holes=B["holes"], split_cb=cb, P=P, wedge=R3["WEDGE_TIP"], hx=B["hx"], hx_holes=B["hx_holes"])


def export(parts):
    import trimesh
    out = HERE / "cad"
    out.mkdir(exist_ok=True)
    names = {"carrier": "NormaR1b_base_carrier_L1pad", "face": "NormaR1b_base_gearside_face",
             "bracket": "NormaR1b_D405_bracket"}
    for k, name in names.items():
        s = parts[k]
        assert s.is_valid and len(s.solids()) == 1, f"{k}: {len(s.solids())} solids, valid {s.is_valid}"
        step, stl = out / f"{name}.step", out / f"{name}.stl"
        export_step(s, str(step))
        back = import_step(str(step))
        assert back.is_valid and len(back.solids()) == 1 and abs(back.volume - s.volume) < 1e-3 * s.volume
        export_stl(s, str(stl), tolerance=0.01, angular_tolerance=0.1)
        mesh = trimesh.load(stl)
        assert mesh.is_watertight and mesh.is_volume and abs(mesh.volume - s.volume) < 5e-3 * s.volume
        print(f"{name}: one valid solid {s.volume:.0f} mm³; STEP re-import OK; STL closed")
    export_stl(parts["camera"], str(out / "D405_body_envelope_on_bracket.stl"))


def lens_pose(tilt=TILT, lens_z=LENS_Z, lens_x=LENS_X):
    R3["WEDGE_TIP"] = wedge_for_lens_x(tilt, lens_x)    # profile_points reads this global
    t = radians(tilt)
    d_l = np.array([0, cos(t), -sin(t)]); u_l = np.array([0, sin(t), cos(t)])
    P = R3["profile_points"](tilt)
    o = np.array([0, *P["p_rb"]]) + R3["CAM_D"] * d_l + (R3["CAM_H"] / 2) * u_l
    return l2n(o, tilt, lens_z), M_L2N @ d_l, M_L2N @ u_l


if __name__ == "__main__":
    parts = build()
    print("wedge (rail standoff)", round(parts["wedge"], 2), "lens", np.round(lens_pose()[0], 2))
    print("pad holes", [np.round(h, 2).tolist() for h in parts["pad_holes"]])
    print("split screw counterbores (x, y, face underside z, material under head)", parts["split_cb"])
    print("HX", {k: (np.round(v, 2).tolist() if not isinstance(v, float) else round(v, 2)) for k, v in parts["hx"].items()}, "holes", np.round(parts["hx_holes"], 2).tolist())
    export(parts)
