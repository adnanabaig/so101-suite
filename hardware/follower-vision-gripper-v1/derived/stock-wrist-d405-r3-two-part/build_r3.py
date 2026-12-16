"""D405 stock-wrist mount R3: candidate A (two-part) and candidate B (monolithic).

Frame: see scene_frame.py (R3 frame). Origin = midpoint of the two stock wrist
screw holes on the wrist mounting face; X across the holes, Y toward the
fingertips, Z out of the face. All dimensions in mm.

Candidate A
  base   flat plate on the wrist face. Both stock wrist screws go straight down
         into one open-top stadium well (no bores to reach through, no ligament
         between counterbores). Joint holes for the camera plate are vertical.
  plate  camera plate with foot, solid wedge under the camera, rear plate on the
         D405 rear M3 threads and two rear ribs. Prints upright (foot on bed),
         so every load-bearing face prints as a wall or an upward face, the joint
         holes print vertical and nothing touches support.
  joint  foot sits in a 1.2 mm pocket in the base top (positive X/Y/yaw
         location); two vertical M3 screws clamp it.
Candidate B
  one part: same base and camera geometry fused, camera placed forward of the
  wrist screws so both screw columns stay open to the sky (no tunnels).

Values that need an operator measurement are marked [M#] (see README).
"""

from math import cos, radians, sin, tan
from pathlib import Path

import numpy as np
from build123d import (Axis, Box, Cylinder, Location, Plane, Polygon, Pos, Rot,
                       export_step, export_stl, extrude, make_face, Polyline)

HERE = Path(__file__).resolve().parent

# ---- wrist interface (native TheRobotStudio CAD; see scene_frame.py) --------
PITCH = 8.12            # [M1] wrist screw centre distance
WRIST_HOLE_D = 3.4      # clearance for the stock M3
UNDER_HEAD = 3.0        # base material under the wrist screw heads
HEAD_D, HEAD_H = 5.5, 3.0   # [M2] DIN 912 M3 socket head (stock M3x8 per upstream README)
WELL_W = HEAD_D + 1.6   # open-top well around both heads (driver Ø ≤ 5 fits)
# face contact patch (section of the native wrist at Z=-0.05, R3 frame) [M3]
FACE = [(-10.8, 5.18), (3.87, 5.1), (14.47, -14.77), (20.94, -14.77),
        (21.98, -15.38), (20.94, -15.99), (-9.77, -15.99), (-10.73, -15.47)]
JAW_HUB_X = 9.0         # moving-jaw hub reaches Z=0 at X ≥ 10 (Y -10..12.5)
BASE_Y_MIN = -17.5      # wrist-flex link sits behind Y=-18.6 (sweep-checked)

# ---- D405 (Intel D400 datasheet: 42 x 42 x 23, rear 2x M3x0.5 on 20 mm, ≤ 4 mm insertion)
CAM_W, CAM_H, CAM_D = 42.0, 42.0, 23.0
CAM_THREAD_PITCH = 20.0
ROW_H = 21.0            # [M5] rear thread row above the camera bottom face (not dimensioned)
ROW_SLOT = 0.7          # ± slot travel along the row height
CAM_SCREW_D = 3.4

# ---- camera plate -----------------------------------------------------------
TILT = 34.0             # optical axis below the wrist face plane, deg
YAW = 20.0              # optical axis yaw toward +X (jaw opening side), deg
PLATE_T = 5.0           # under the camera screw heads: M3x8 -> 3.0 mm insertion
PLATE_W = 40.0
PLATE_L = 40.0          # plate height along the camera's up axis (camera is 42)
FLOOR_T = 3.0           # floor slab under the support rails
WEDGE_TIP = 3.0         # rail material under the camera's front-bottom corner
LIP_H, LIP_T = 1.2, 1.6  # front stop on the rails at the camera's bottom front edge
RAIL_T = 3.5
RAIL_X = (-PLATE_W / 2 + RAIL_T / 2, 0.0, PLATE_W / 2 - RAIL_T / 2)
FOOT_T = 4.5            # rear flange thickness
FOOT_BACK = 7.0         # ribs reach this far behind the back wall (plate local)
RIB_T = 3.5
RIB_H = 24.0            # rib top, along the plate back, from the camera bottom
# Joint bosses in R3 coordinates: on the wrist face side of the base, clear of the
# wrist screw well, inside X <= JAW_HUB_X and Y >= BASE_Y_MIN with >= 2 mm wall.
JOINTS_R3 = ((-15.5, -13.8), (-1.0, -14.0))
JOINT_D_TAP = 2.6       # M3 self-tapping pilot in the base (4.0 for a heat-set insert)
JOINT_CLEAR = 3.4
BOSS_D, BOSS_H = 6.0, 2.0   # locating spigot on the base top
BOSS_FIT = 0.25
WALL_MARGIN = 0.5       # back wall this far inside BASE_Y_MIN (rib tips are trimmed)
FLANGE_MARGIN = 3.0     # flange material around each boss counterbore

# ---- base -------------------------------------------------------------------
BASE_T = UNDER_HEAD + HEAD_H + 0.3      # plate foot sits on this; clears the wrist screw heads

# ---- placement: camera plate local origin -> R3 ------------------------------
# local origin = foot bottom, below the camera's rear-bottom edge, X centred.
PLATE_POS = (-2.0, None)    # (X, Y) in R3; Y=None -> as far back as BASE_Y_MIN allows
OPEN_MAX = 40           # [M8] largest jaw opening (deg) that must stay in frame
# candidate B: camera forward of the wrist screws so both screw columns stay open
B_POS = (-4.0, None)    # Y=None -> just clear of the wrist screw columns


def axes(tilt=TILT):
    t = radians(tilt)
    return np.array([0, cos(t), -sin(t)]), np.array([0, sin(t), cos(t)])


def profile_points(tilt=TILT):
    """(Y, Z) profiles in the camera-plate local frame (Z=0: foot bottom)."""
    t = radians(tilt)
    d, u = axes(tilt)
    d2, u2 = d[1:], u[1:]
    h_rb = WEDGE_TIP + (CAM_D + 0.3 + LIP_T) * sin(t) + LIP_H * cos(t)
    p_rb = np.array([0.0, h_rb])                       # camera rear-bottom edge
    back = p_rb - PLATE_T * d2                          # plate back at the camera bottom
    f = p_rb + (CAM_D + 0.3) * d2                      # rail top runs under the whole camera bottom
    lip_f = f + LIP_T * d2
    lip_top = f + LIP_H * u2
    lip_top_f = lip_f + LIP_H * u2
    top_front = p_rb + PLATE_L * u2
    top_back = top_front - PLATE_T * d2
    plate = [tuple(back), tuple(p_rb), tuple(top_front), tuple(top_back)]
    rail = [(back[0], 0.0), (lip_f[0], 0.0), tuple(lip_f), tuple(lip_top_f), tuple(lip_top),
            tuple(f), tuple(p_rb), tuple(back)]
    floor = [(back[0], 0.0), (lip_f[0], 0.0), (lip_f[0], FLOOR_T), (back[0], FLOOR_T)]
    y_rear = back[0] - FOOT_BACK
    wall = [(back[0], 0.0), (back[0] + PLATE_T * cos(t), 0.0), (back[0] + PLATE_T * cos(t), back[1]),
            tuple(back)]
    import shapely.geometry as sg
    rib_pts = [(y_rear, FOOT_T), (back[0], FOOT_T), tuple(back), tuple(back + RIB_H * u2)]
    rib = list(sg.MultiPoint(rib_pts).convex_hull.exterior.coords)[:-1]   # hull: the strut
    # region in front of the back wall lies inside the outer rail and plate slab
    return dict(p_rb=p_rb, back=back, plate=plate, rail=rail, floor=floor,
                wall=wall, rib=rib, h_rb=h_rb, f=f, lip_f=lip_f, y_rear=y_rear)


def yz_prism(points, x0, x1):
    face = make_face(Polyline(*[(0, y, z) for y, z in points], close=True))
    return extrude(face, amount=x1 - x0, dir=(1, 0, 0)).moved(Location((x0, 0, 0)))


def slot_along(axis_d, axis_u, centre, half_len, radius, length, start):
    """Stadium slot along axis_d, elongated along axis_u, with a 45° peak toward +u
    (print-up for the upright plate), so no hole has an unsupported ceiling."""
    n = 24
    top = [(radius * cos(np.pi * i / n), half_len + radius * sin(np.pi * i / n)) for i in range(n + 1)]
    keep = [p for p in top if abs(p[0]) >= radius * 0.7071 - 1e-9]
    right = [p for p in keep if p[0] > 0]
    left = [p for p in keep if p[0] < 0]
    peak = (0.0, half_len + radius * 2 ** 0.5)
    bottom = [(radius * cos(np.pi + np.pi * i / n), -half_len + radius * sin(np.pi + np.pi * i / n))
              for i in range(n + 1)]
    outline = right + [peak] + left + bottom
    xd = np.cross(axis_u, axis_d)
    o = np.asarray(centre) + axis_d * start
    pl = Plane(origin=tuple(o), x_dir=tuple(xd), z_dir=tuple(axis_d))
    face = make_face(Polyline(*[tuple(pl.from_local_coords((a, b, 0))) for a, b in outline], close=True))
    return extrude(face, amount=length)


def camera_body(tilt=TILT, ribs=True):
    """Plate, wall, floor, rails (+ rear ribs) in the plate-local frame."""
    P = profile_points(tilt)
    d, u = axes(tilt)
    W = PLATE_W / 2
    body = yz_prism(P["plate"], -W, W) + yz_prism(P["floor"], -W, W) + yz_prism(P["wall"], -W, W)
    for x in RAIL_X:
        body += yz_prism(P["rail"], x - RAIL_T / 2, x + RAIL_T / 2)
    if ribs:
        for x0 in (-W, W - RIB_T):
            body += yz_prism(P["rib"], x0, x0 + RIB_T)
    body -= camera_box(tilt)[0]          # the rib hull must not reach into the camera
    return body, P


def camera_slots(tilt=TILT):
    P = profile_points(tilt)
    d, u = axes(tilt)
    row = np.array([0, *P["p_rb"]]) + ROW_H * u
    out = None
    for x in (-CAM_THREAD_PITCH / 2, CAM_THREAD_PITCH / 2):
        s_ = slot_along(d, u, row + np.array([x, 0, 0]), ROW_SLOT, CAM_SCREW_D / 2, PLATE_T + 2, -PLATE_T - 1)
        out = s_ if out is None else out + s_
    return out


def camera_box(tilt=TILT, inset=0.0):
    """D405 body envelope in the camera-plate local frame (inset > 0 for contact checks)."""
    P = profile_points(tilt)
    d, u = axes(tilt)
    o = np.array([0, *P["p_rb"]]) + (CAM_D / 2) * d + (CAM_H / 2) * u
    pl = Plane(origin=tuple(o), x_dir=(1, 0, 0), z_dir=tuple(u))
    return Box(CAM_W - 2 * inset, CAM_D - 2 * inset, CAM_H - 2 * inset).moved(pl.location), o, d, u


def local_to_r3(pos, yaw=YAW, z=None):
    z = BASE_T if z is None else z
    a = radians(-yaw)
    R = np.array([[cos(a), -sin(a), 0], [sin(a), cos(a), 0], [0, 0, 1]])
    return R, np.array([pos[0], pos[1], z])


def place(solid, pos, yaw=YAW, z=None):
    z = BASE_T if z is None else z
    return solid.rotate(Axis.Z, -yaw).moved(Location((pos[0], pos[1], z)))


def local_footprint(tilt=TILT, ribs=True):
    """Plan outline (local) of what stands on the foot plane."""
    P = profile_points(tilt)
    W = PLATE_W / 2
    y0 = P["y_rear"] if ribs else P["back"][0]
    return np.array([(-W, y0), (W, y0), (W, P["lip_f"][0]), (-W, P["lip_f"][0])])


def footprint_r3(tilt, pos, yaw, ribs=True):
    R, t = local_to_r3(pos, yaw)
    pts = local_footprint(tilt, ribs)
    return np.c_[pts, np.zeros(len(pts))] @ R.T[:, :] + t


def resolve_pos(tilt=TILT, pos=PLATE_POS, yaw=YAW, cand="A"):
    """Fill a None Y: A -> rearmost rib end on BASE_Y_MIN; B -> body just clear of the
    wrist screw columns (Ø WELL_W around both screws, open to the sky)."""
    if pos[1] is not None:
        return (pos[0], pos[1])
    import shapely.geometry as sg
    if cand == "A":
        fp = footprint_r3(tilt, (pos[0], 0.0), yaw, ribs=False)   # back wall on the limit
        return (pos[0], BASE_Y_MIN + WALL_MARGIN - fp[:, 1].min())
    cols = sg.box(-PITCH / 2 - WELL_W / 2, -WELL_W / 2, PITCH / 2 + WELL_W / 2, WELL_W / 2).buffer(0.5)
    for y in np.arange(-10, 40, 0.25):
        poly = sg.Polygon(footprint_r3(tilt, (pos[0], y), yaw)[:, :2])
        # the plate leans forward: its plan shadow reaches the plate top
        P = profile_points(tilt)
        top = P["plate"][3][0]
        R, t = local_to_r3((pos[0], y), yaw)
        W = PLATE_W / 2
        shadow = sg.Polygon((np.array([(-W, P["back"][0], 0), (W, P["back"][0], 0), (W, top, 0),
                                       (-W, top, 0)]) @ R.T + t)[:, :2])
        if not poly.union(shadow).intersects(cols):
            return (pos[0], y)
    raise ValueError("no clear B position")


def allowed_region():
    import shapely.geometry as sg
    return sg.box(-40, BASE_Y_MIN, 40, 60).difference(sg.box(JAW_HUB_X, -11.0, 60, 60))


def flange_outline(tilt, pos, yaw):
    import shapely.geometry as sg
    fp = sg.Polygon(footprint_r3(tilt, pos, yaw, ribs=True)[:, :2])
    rear = sg.Polygon(footprint_r3(tilt, pos, yaw, ribs=True)[:, :2])
    bosses = [sg.Point(j).buffer((BOSS_D + BOSS_FIT) / 2 + FLANGE_MARGIN, 48) for j in JOINTS_R3]
    # flange = rear part of the body footprint (behind the back wall) + bosses, hulled
    P = profile_points(tilt)
    R, t = local_to_r3(pos, yaw)
    W = PLATE_W / 2
    rear = sg.Polygon((np.array([(-W, P["y_rear"], 0), (W, P["y_rear"], 0),
                                 (W, P["back"][0] + PLATE_T * cos(radians(tilt)), 0),
                                 (-W, P["back"][0] + PLATE_T * cos(radians(tilt)), 0)]) @ R.T + t)[:, :2])
    hull = sg.MultiPolygon([rear] + bosses).convex_hull
    return hull.intersection(sg.box(-40, BASE_Y_MIN, 40, 60))


def xy_prism(poly, z0, z1):
    pts = list(poly.exterior.coords)[:-1]
    return extrude(make_face(Polyline(*[(x, y, z0) for x, y in pts], close=True)), amount=z1 - z0)


def wrist_well(depth_top):
    return (Box(PITCH, WELL_W, depth_top, align=None).moved(Location((-PITCH / 2, -WELL_W / 2, UNDER_HEAD)))
            + Cylinder(WELL_W / 2, depth_top, align=None).moved(Location((-PITCH / 2, 0, UNDER_HEAD)))
            + Cylinder(WELL_W / 2, depth_top, align=None).moved(Location((PITCH / 2, 0, UNDER_HEAD))))


def base_outline(extra_polys):
    import shapely.geometry as sg
    hull = sg.MultiPolygon([sg.Polygon(FACE)] + list(extra_polys)).convex_hull
    return hull.intersection(allowed_region()).simplify(0.05)


def base(tilt, pos, yaw):
    import shapely.geometry as sg
    fl = flange_outline(tilt, pos, yaw)
    outline = base_outline([fl])
    if outline.geom_type != "Polygon":
        outline = max(outline.geoms, key=lambda g: g.area)
    b = xy_prism(outline, 0, BASE_T)
    b -= wrist_well(BASE_T + 1)
    for x in (-PITCH / 2, PITCH / 2):
        b -= Cylinder(WRIST_HOLE_D / 2, 20, align=None).moved(Location((x, 0, -5)))
    for jx, jy in JOINTS_R3:
        b += Cylinder(BOSS_D / 2, BOSS_H, align=None).moved(Location((jx, jy, BASE_T)))
        b -= Cylinder(JOINT_D_TAP / 2, BASE_T + BOSS_H, align=None).moved(Location((jx, jy, 1.0)))
    return b, outline


def candidate_a(tilt=TILT, pos=PLATE_POS, yaw=YAW):
    pos = resolve_pos(tilt, pos, yaw, "A")
    body, P = camera_body(tilt)
    plate = place(body - camera_slots(tilt), pos, yaw)
    plate = plate & Box(200, 200, 200, align=None).moved(Location((-100, BASE_Y_MIN, -50)))
    fl = flange_outline(tilt, pos, yaw)
    plate += xy_prism(fl, BASE_T, BASE_T + FOOT_T)
    for jx, jy in JOINTS_R3:
        plate -= Cylinder(JOINT_CLEAR / 2, 60, align=None).moved(Location((jx, jy, BASE_T - 1)))
        plate -= Cylinder((BOSS_D + BOSS_FIT) / 2, BOSS_H + 0.3 + 1, align=None).moved(
            Location((jx, jy, BASE_T - 1)))
    b, outline = base(tilt, pos, yaw)
    cam = place(camera_box(tilt)[0], pos, yaw)
    cam_in = place(camera_box(tilt, 0.05)[0], pos, yaw)
    return dict(base=b, plate=plate, camera=cam, camera_inset=cam_in, outline=outline, P=P, pos=pos)


def candidate_b(tilt=TILT, pos=B_POS, yaw=YAW):
    """Monolith: the same camera body fused onto the base, forward of the wrist screws."""
    import shapely.geometry as sg
    pos = resolve_pos(tilt, pos, yaw, "B")
    body, P = camera_body(tilt)
    fp = sg.Polygon(footprint_r3(tilt, pos, yaw, ribs=True)[:, :2])
    hull = sg.MultiPolygon([sg.Polygon(FACE), fp]).convex_hull.intersection(sg.box(-40, BASE_Y_MIN, 40, 60))
    on_wrist = hull.intersection(allowed_region())
    over_jaw = hull.difference(allowed_region())
    mono = xy_prism(on_wrist, 0, BASE_T)
    if over_jaw.area > 1.0:
        # chamfered underside over the moving-jaw hub: 45° up from X = JAW_HUB_X
        polys = [over_jaw] if over_jaw.geom_type == "Polygon" else list(over_jaw.geoms)
        for poly in polys:
            if poly.area < 1.0:
                continue
            blk = xy_prism(poly, 0.0, BASE_T)
            cut = Box(80, 200, 80, align=None).moved(Location((0, -100, -80)))
            cut = cut.rotate(Axis.Y, -45).moved(Location((JAW_HUB_X + 0.5, 0, 0)))
            mono += blk - cut
    mono += place(body - camera_slots(tilt), pos, yaw)
    mono -= wrist_well(80)
    for x in (-PITCH / 2, PITCH / 2):
        mono -= Cylinder(WRIST_HOLE_D / 2, 20, align=None).moved(Location((x, 0, -5)))
    cam = place(camera_box(tilt)[0], pos, yaw)
    cam_in = place(camera_box(tilt, 0.05)[0], pos, yaw)
    return dict(mono=mono, camera=cam, camera_inset=cam_in, outline=hull, P=P, pos=pos)


def lens_pose(tilt=TILT, pos=None, yaw=YAW, z=None, cand="A"):
    """Front-face centre, optical axis and image up in R3."""
    pos = resolve_pos(tilt, pos if pos is not None else (PLATE_POS if cand == "A" else B_POS), yaw, cand)
    P = profile_points(tilt)
    d, u = axes(tilt)
    o = np.array([0, *P["p_rb"]]) + CAM_D * d + (CAM_H / 2) * u
    R, t = local_to_r3(pos, yaw, z)
    return R @ o + t, R @ d, R @ u


def export(cand="A", tilt=TILT, yaw=YAW):
    out = HERE / "cad"
    out.mkdir(exist_ok=True)
    if cand == "A":
        A = candidate_a(tilt, PLATE_POS, yaw)
        parts = {"R3A_base": A["base"], "R3A_camera_plate": A["plate"]}
    else:
        A = candidate_b(tilt, B_POS, yaw)
        parts = {"R3B_monolith": A["mono"]}
    from build123d import import_step
    import trimesh
    for name, solid in parts.items():
        assert solid.is_valid and len(solid.solids()) == 1, f"{name}: not one valid solid"
        step, stl = out / f"D405_{name}.step", out / f"D405_{name}.stl"
        export_step(solid, str(step))
        back = import_step(str(step))
        assert back.is_valid and len(back.solids()) == 1 and abs(back.volume - solid.volume) < 1e-3 * solid.volume, \
            f"{name}: STEP re-import mismatch"
        export_stl(solid, str(stl), tolerance=0.01, angular_tolerance=0.1)
        mesh = trimesh.load(stl)
        assert mesh.is_watertight and mesh.is_volume and abs(mesh.volume - solid.volume) < 5e-3 * solid.volume, \
            f"{name}: STL not closed or volume off ({mesh.volume:.1f} vs {solid.volume:.1f})"
        print(f"{name}: one valid solid {solid.volume:.1f} mm³; STEP re-import OK; STL closed {mesh.volume:.1f} mm³")
    export_stl(A["camera"], str(out / f"D405_body_envelope_{cand}.stl"))
    return A


if __name__ == "__main__":
    import sys
    for cand in (sys.argv[1:] or ["A", "B"]):
        A = export(cand)
        for k, v in A.items():
            if hasattr(v, "solids") and not k.startswith("camera"):
                print(cand, k, "valid", v.is_valid, "solids", len(v.solids()), "vol", round(v.volume, 1))
        print(cand, "pos", np.round(A["pos"], 2), "lens", np.round(lens_pose(cand=cand)[0], 1))
