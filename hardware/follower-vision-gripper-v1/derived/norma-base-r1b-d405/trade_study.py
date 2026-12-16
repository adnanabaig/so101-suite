"""WO-013 trade study: where the removable D405 bracket fastens to the Norma base.

Norma STEP frame (pinned norma-core 6b494f77): base top face z = 62.78 seats on
the wrist-roll horn, roll axis at (24.8, -2.5), tool points -z, jaws slide in y
(54 mm total stroke), motor 6 lies along x with its horn on z. The base prints
upside down (top face on the bed), so holes along z print vertical.

For each interface location the script searches camera poses (lens position and
tilt toward the jaws) whose D405 envelope plus a bracket hull to the pad
  * clears base, gear, shields, servo, horn and both jaws over the full stroke,
  * clears the wrist-flex link and lower arm over flex ±95° x roll ±150° at the
    best of the four horn indexings (sim meshes; contact of the base itself with
    the horn is by design and is not part of this check),
and scores framing (both fingertips + a 12 mm block at the grasp, open/mid/closed,
both ±9 mm imagers, margin and range), lever arm and fastener spacing.

Run: /home/adnan/Documents/3d-prints/.venv/bin/python trade_study.py
"""
import json
from math import cos, radians, sin, tan
from pathlib import Path
from runpy import run_path

import manifold3d as m
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
CN = run_path(str(HERE.parent / "norma-d405/scripts/check_norma.py"))
R3DIR = HERE.parent / "stock-wrist-d405-r3-two-part" / "scene"
FOV_H, FOV_V = 87.0, 58.0
CAM = np.array([42.0, 23.0, 42.0])        # width (image right), depth (along axis), height (image up)
STROKE = 27.0

# Norma -> R3 (stock-wrist frame used by the arm sweep)
S2N = np.load(R3DIR / "sim_to_native.npy")
HMX, HZ, FY = (-5.00 + 3.12) / 2, 24.33, -24.2
N2R = np.array([[1, 0, 0, -HMX], [0, 0, 1, -HZ], [0, -1, 0, FY], [0, 0, 0, 1.0]])
G2I = np.array([[0, 0, 1000, 23.4085], [1000, 0, 0, -4.051], [0, 1000, 0, -28.4], [0, 0, 0, 1.0]])
G2R = N2R @ S2N @ G2I

# interface candidates: pad centre, fastener axis, fastener positions, side the camera sits on
LOCATIONS = {
    "L1 -X wall (upstream CameraMount face)": dict(
        pad=(9.5, -2.5, 37.7), axis=(1, 0, 0), screws=[(9.5, -9.5, 37.7), (9.5, 4.5, 37.7)],
        side=-1, print_holes="horizontal in the base print (upstream holes, bridged)",
        access="from -X along the screw axis with the bracket off; bracket blocks nothing of the gripper",
        cable="USB exits beside the base -X wall, routes up past the top plate to the arm"),
    "L2 -X top-plate tongue (new, z-screws)": dict(
        pad=(-1.0, -2.5, 57.8), axis=(0, 0, 1), screws=[(-1.0, -12.5, 57.8), (-1.0, 7.5, 57.8)],
        side=-1, print_holes="vertical in the base print (tongue lies on the bed)",
        access="from below (-Z) at X = -1, outside the jaw rack ends (X ≥ -6.8 only at Z < 17)",
        cable="USB exits at the -X end next to the wrist horn: shortest route to the arm"),
    "L3 +X top-plate fork ends (over servo tail)": dict(
        pad=(60.0, -2.5, 55.5), axis=(1, 0, 0), screws=[(60.0, -16.0, 55.5), (60.0, 11.0, 55.5)],
        side=+1, print_holes="horizontal in the base print",
        access="from +X; the bracket must come off to slide motor 6 out (insertion path is +X)",
        cable="USB shares the motor-6 cable exit at the wiring bracket"),
    "L4 ±Y shield side": dict(
        pad=(26.0, -32.0, 40.0), axis=(0, 1, 0), screws=[(20.0, -32.0, 40.0), (32.0, -32.0, 40.0)],
        side=0, print_holes="horizontal in the base print",
        access="from -Y; shield screws nearby",
        cable="USB exits on the jaw side"),
}


def man(t):
    t = t.copy(); t.merge_vertices()
    return m.Manifold(m.Mesh(vert_properties=np.asarray(t.vertices, np.float32),
                             tri_verts=np.asarray(t.faces, np.uint32)))


def scene():
    parts = {n: CN["load"](i) for n, i in CN["SOLIDS"].items() if not n.startswith("jaw")}
    parts["horn"] = trimesh.util.concatenate([CN["load"](32), CN["load"](33)])
    parts["gear_sweep"] = trimesh.creation.cylinder(radius=14.5, height=7.0).apply_translation((24.8, -2.5, 14.3))
    jaws = {}
    for k, frac in (("open", 0.0), ("mid", 0.5), ("closed", 1.0)):
        a, b = CN["load"](2), CN["load"](3)
        a.apply_translation((0, STROKE * frac, 0)); b.apply_translation((0, -STROKE * frac, 0))
        jaws[k] = (a, b)
    return parts, jaws


def tips(jaws):
    out = {}
    for k, (a, b) in jaws.items():
        ta = a.vertices[a.vertices[:, 2] < a.bounds[0, 2] + 0.5]
        tb = b.vertices[b.vertices[:, 2] < b.bounds[0, 2] + 0.5]
        # inner fingertip edge: the vertex nearest the jaw centre line
        ia = ta[ta[:, 1] > ta[:, 1].max() - 0.3]; ib = tb[tb[:, 1] < tb[:, 1].min() + 0.3]
        pa = ia.mean(0) + (0, 0.5, 0.5); pb = ib.mean(0) + (0, -0.5, 0.5)   # inner bottom edge midpoint, in the gap
        out[k] = (pa, pb)
    return out


def cam_axes(side, tau, yaw=0.0):
    """Optical axis tilted tau from -Z toward the gripper; image up points away from it."""
    if side == 0:        # camera on -Y looking +Y
        d = np.array([0, sin(radians(tau)), -cos(radians(tau))])
        u = np.array([0, -cos(radians(tau)), -sin(radians(tau))])
    else:
        s = -side        # side -1 (camera at -X) looks toward +X
        d = np.array([s * sin(radians(tau)), 0, -cos(radians(tau))])
        u = np.array([-s * cos(radians(tau)), 0, -sin(radians(tau))])
    u = -u if u[2] < 0 and False else u
    r = np.cross(d, u)
    return d, u, r


def camera_box(lens, d, u, r):
    c = lens - d * CAM[1] / 2
    T = np.eye(4); T[:3, 0] = r; T[:3, 1] = d; T[:3, 2] = u; T[:3, 3] = c
    return m.Manifold.cube(tuple(CAM), center=True).transform(T[:3, :4].tolist())


def bracket_hull(lens, d, u, r, pad, axis):
    """Convex envelope from the D405 rear face to a 26 x 12 pad patch (bracket stand-in)."""
    rear = lens - d * CAM[1]
    pts = [rear + a * r * 19 + b * u * 19 - d * 5 for a in (-1, 1) for b in (-1, 1)]
    ax = np.asarray(axis, float)
    e1 = np.cross(ax, [0, 0, 1]) if abs(ax[2]) < 0.9 else np.array([0, 1.0, 0])
    e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
    side = -ax if ax @ (rear - np.asarray(pad)) < 0 else ax
    for a in (-1, 1):
        for b in (-1, 1):
            p = np.asarray(pad) + a * e1 * 13 + b * e2 * 6
            pts += [p, p + side * 5]
    return m.Manifold.hull_points([tuple(p) for p in pts])


def framing(lens, d, u, r, tipset, block_c):
    worst, ranges, vs = 9.0, [], []
    for k, (pa, pb) in tipset.items():
        pts = [pa, pb]
        if k == "closed":
            pts += [block_c + np.array([dx, dy, dz]) for dx in (-6, 6) for dy in (-6, 6) for dz in (-6, 6)]
        for off in (-9.0, 9.0):
            e = lens + off * r
            for p in pts:
                q = p - e; z = q @ d
                if z <= 0:
                    return -1, 0, (0, 0)
                v = 0.5 - 0.5 * (q @ u) / z / tan(radians(FOV_V / 2))
                h = (q @ r) / z / tan(radians(FOV_H / 2))
                worst = min(worst, v, 1 - v, 1 - abs(h))
            for p in (pa, pb):
                q = p - e; ranges.append(q @ d)
                vs.append(0.5 - 0.5 * (q @ u) / (q @ d) / tan(radians(FOV_V / 2)))
    return worst, min(ranges), (min(vs), max(vs))


def occluded(lens, tipset, solids, jaws):
    for k, (pa, pb) in tipset.items():
        state = dict(solids); state.update({f"jaw_{k}_{i}": j for i, j in enumerate(jaws[k])})
        for p in (pa, pb):
            ray = p - lens; L = np.linalg.norm(ray); ray /= L
            for nm, t in state.items():
                loc, _, _ = t.ray.intersects_location([lens], [ray])
                if len(loc) and (np.linalg.norm(loc - lens, axis=1) < L - 3).any():
                    return f"{k} tip by {nm}"
    return None


def arm_sweep(solid):
    data = np.load(R3DIR / "arm_sweep.npz")
    links = {b: man(trimesh.load(R3DIR / f"link_{b}.stl")) for b in ("wrist", "lower_arm")}
    best = None
    for phi in (0, 90, 180, 270):
        T = G2R @ np.diag([1e-3, 1e-3, 1e-3, 1]) @ CN["to_gripper"](phi)
        s = solid.transform(T[:3, :4].tolist())
        bad = 0
        for i in range(len(data["poses"])):
            for b, lm in links.items():
                if (s ^ lm.transform(np.linalg.inv(data[b][i])[:3, :4].tolist())).volume() > 0.5:
                    bad += 1
        if best is None or bad < best[1]:
            best = (phi, bad)
    return best


def main():
    parts, jaws = scene()
    tipset = tips(jaws)
    block_c = np.array([24.8, -2.5, -34.0])
    obst = {k: man(v) for k, v in parts.items()}
    for k, (a, b) in jaws.items():
        obst[f"jaw_a_{k}"] = man(a); obst[f"jaw_b_{k}"] = man(b)
    occl_meshes = {k: v for k, v in parts.items() if k != "gear_sweep"}
    results = {}
    for name, L in LOCATIONS.items():
        cands, why = [], {"framing": 0, "envelope": 0, "best_framing_any": -9}
        pad = np.array(L["pad"])
        if L["side"] == 0:
            grid = [(x, y, z, t) for x in (20, 24.8, 30) for y in (-80, -70, -60, -50) for z in (20, 30, 40, 50)
                    for t in (15, 25, 35, 45)]
        else:
            xs = np.arange(-60, -10, 5) if L["side"] < 0 else np.arange(65, 115, 5)
            grid = [(x, y, z, t) for x in xs for y in (-2.5,) for z in np.arange(-20, 75, 5) for t in range(6, 70, 4)]
        for x, y, z, t in grid:
            lens = np.array([x, y, z], float)
            d, u, r = cam_axes(L["side"], t)
            f = framing(lens, d, u, r, tipset, block_c)
            why["best_framing_any"] = max(why["best_framing_any"], f[0] if f[1] >= 70 else -9)
            if f[0] < 0.05 or f[1] < 70:
                why["framing"] += 1
                continue
            cb = camera_box(lens, d, u, r)
            env = cb + bracket_hull(lens, d, u, r, pad, L["axis"])
            hit = max(((env ^ o).volume(), k) for k, o in obst.items() if k != "base")
            hit_base = (cb ^ obst["base"]).volume()
            if hit[0] > 0.5 or hit_base > 0.5:
                why["envelope"] += 1
                continue
            lever = float(np.linalg.norm((lens - d * CAM[1] / 2) - pad))
            score = min(f[0], 0.25) * 4 - max(0, lever - 30) / 40
            cands.append(dict(score=score, lens=lens.tolist(), tilt=t, margin=f[0], range=f[1], v=f[2],
                              lever=lever, env=env, d=d.tolist()))
        best = None
        tried = 0
        for c in sorted(cands, key=lambda c: -c["score"]):
            lens = np.array(c["lens"]); d, u, r = cam_axes(L["side"], c["tilt"])
            if occluded(lens, tipset, occl_meshes, jaws):
                continue
            tried += 1
            phi, bad = arm_sweep(c["env"])
            if bad == 0:
                best = c; break
            if tried >= 12:
                break
        if best is None:
            results[name] = dict(feasible=False, rejected_framing=why["framing"], rejected_envelope=why["envelope"],
                                 best_margin_any_pose=why["best_framing_any"], candidates=len(cands))
            print(f"{name}: no feasible pose; grid rejections framing {why['framing']}, envelope {why['envelope']}, "
                  f"{len(cands)} clear candidates (none occlusion- and sweep-clean among the top 12); "
                  f"best margin at any pose with range ≥ 70: {why['best_framing_any']:.2f}")
            continue
        best.pop("env"); lens = np.array(best["lens"])
        occ = None
        sp = float(np.linalg.norm(np.subtract(*L["screws"])))
        best.update(feasible=True, occlusion=occ, sweep_best_indexing=phi, sweep_collisions=bad,
                    screw_spacing=sp, print_holes=L["print_holes"], access=L["access"], cable=L["cable"])
        results[name] = best
        print(f"{name}: lens {np.round(lens,1)} tilt {best['tilt']}° | margin {best['margin']:.2f} "
              f"range {best['range']:.0f} tips v {best['v'][0]:.2f}-{best['v'][1]:.2f} | lever {best['lever']:.0f} mm, "
              f"screws {sp:.0f} mm apart | occlusion {occ} | sweep: {bad} collisions at indexing {phi}°")
    (HERE / "trade_study.json").write_text(json.dumps(results, indent=2, default=float) + "\n")


if __name__ == "__main__":
    main()
