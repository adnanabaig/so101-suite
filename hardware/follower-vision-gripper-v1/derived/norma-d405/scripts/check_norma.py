"""Norma gripper (upstream STEP assembly) on the SO-101: folded-rest clearance and mass/CoM.

Interface (from the upstream STEP): the base's top face (z = 62.78) seats on the
wrist-roll horn; 4x M3 clearance holes on r = 7 mm around (24.8, -2.5); the tool
points -z. Horn indexing on the follower is NOT measured: all 4 hole indexings
(90 deg) plus intermediate roll offsets are checked. Jaws slide along y.

Usage: python check_norma.py <arm_rest.npz>
"""
import json
import os
import sys
import numpy as np
import trimesh
from manifold3d import Manifold, Mesh

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
ASM = os.path.join(PKG, ".work", "asm")
AXIS = np.array([24.8, -2.5])
HORN_Z = 62.78              # base top face (STEP)
HORN_Z_G = 0.95             # stock fixed jaw's horn-face offset in the MuJoCo gripper body (mm), assumed equal
STROKE = 27.0               # per jaw (upstream README)
SOLIDS = {"base": 0, "gear": 1, "jaw_a": 2, "jaw_b": 3, "shield_a": 4, "shield_b": 5, "wiring_bracket": 7, "servo": 31}


def mf(tm):
    tm = tm.copy(); tm.merge_vertices()
    return Manifold(Mesh(vert_properties=np.asarray(tm.vertices, np.float32), tri_verts=np.asarray(tm.faces, np.uint32)))


def load(i):
    return trimesh.load(os.path.join(ASM, f"s{i:02d}.stl"))


def to_gripper(phi):
    """STEP frame -> MuJoCo gripper body (mm). Tool -z stays -z; roll offset phi about the horn axis."""
    c, s = np.cos(np.radians(phi)), np.sin(np.radians(phi))
    T = np.eye(4); T[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
    T[:3, 3] = T[:3, :3] @ np.array([-AXIS[0], -AXIS[1], -HORN_Z]) + np.array([0, 0, HORN_Z_G])
    return T


def jaws(closed):
    a, b = load(SOLIDS["jaw_a"]), load(SOLIDS["jaw_b"])
    if closed:   # jaw_a sits at -y, jaw_b at +y: close toward the axis
        a.apply_translation([0, STROKE, 0]); b.apply_translation([0, -STROKE, 0])
    return trimesh.util.concatenate([a, b])


def rest_check(npz):
    d = np.load(npz)
    arm = trimesh.Trimesh(d["V"] * 1000, d["F"], process=True)
    parts = [p for p in arm.split(only_watertight=False) if len(p.faces) > 20]
    hulls = [mf(p.convex_hull) for p in parts]
    G = np.eye(4); G[:3, :3] = d["gmat"]; G[:3, 3] = d["gpos"] * 1000
    table = arm.vertices[:, 2].min()
    tool = {n: load(i) for n, i in SOLIDS.items() if not n.startswith("jaw")}
    tool["jaws open"] = jaws(False); tool["jaws closed"] = jaws(True)
    res = {}
    for phi in range(0, 360, 15):
        for n, m in tool.items():
            w = m.copy(); w.apply_transform(G @ to_gripper(phi))
            wm = mf(w)
            hit = 0.0
            for p, h in zip(parts, hulls):
                if (wm ^ h).volume() > 0.5:                 # hull overlap: confirm on the real mesh
                    pts = w.sample(3000)
                    inside = trimesh.proximity.ProximityQuery(p).signed_distance(pts) > 0 if p.is_watertight else np.zeros(len(pts), bool)
                    hit = max(hit, inside.mean())
            low = w.vertices[:, 2].min() - table
            r = res.setdefault(n, {"max_inside_fraction": 0.0, "at_phi": None, "min_height_above_table_mm": 1e9})
            if hit > r["max_inside_fraction"]:
                r["max_inside_fraction"], r["at_phi"] = round(float(hit), 4), phi
            r["min_height_above_table_mm"] = round(min(r["min_height_above_table_mm"], float(low)), 1)
    return res


def mass(plates):
    """Printed masses from the slicer (minus support share) split by solid volume; bought items marked."""
    printed = {"N1_body": ["base", "shield_a", "shield_b", "wiring_bracket"], "N2_jaws": ["jaw_a", "jaw_b"], "N3_gear": ["gear"]}
    items = []
    for plate, names in printed.items():
        p = plates[plate]
        g = p["filament_g"] * (1 - p["support_minutes"] / p["minutes"])
        ms = {n: load(SOLIDS[n]) for n in names}
        v = sum(m.volume for m in ms.values())
        for n, m in ms.items():
            items.append((n, g * m.volume / v, m.center_mass, "slicer estimate"))
    items.append(("STS3215 servo (reuse motor 6)", 55.0, load(SOLIDS["servo"]).center_mass, "typical value, MEASURE"))
    items.append(("idler + servo horn", 6.0, np.array([AXIS[0], AXIS[1], 37.0]), "typical value, MEASURE"))
    items.append(("9x M3x8 + 6x M2x6", 6.0, np.array([AXIS[0], AXIS[1], 40.0]), "typical value"))
    m = np.array([i[1] for i in items]); c = np.array([i[2] for i in items])
    com = (m[:, None] * c).sum(0) / m.sum()
    return {"items": [{"part": n, "mass_g": round(float(w), 1), "com_mm_step_frame": np.round(p, 1).tolist(), "basis": b} for n, w, p, b in items],
            "total_g": round(float(m.sum()), 1), "com_mm_step_frame": np.round(com, 1).tolist(),
            "com_below_horn_face_mm": round(float(HORN_Z - com[2]), 1),
            "com_offset_from_roll_axis_mm": round(float(np.linalg.norm(com[:2] - AXIS)), 1),
            "note": "Gripper only (no camera, no cable). Upstream claim: ~91 g PLA consumption; not a tool mass."}


def main(npz):
    plates = json.load(open(os.path.join(PKG, "print", "slice-report.json")))["plates"]
    out = {"assumptions": {"horn_face_offset_mm": HORN_Z_G, "horn_indexing": "unmeasured; all roll offsets checked",
                           "rest_pose": "data/real/rest_pose.json"},
           "rest": rest_check(npz), "mass": mass(plates)}
    json.dump(out, open(os.path.join(PKG, "fit-and-mass.json"), "w"), indent=2)
    for n, r in out["rest"].items():
        print(f"  rest {n:16s} arm contact {100 * r['max_inside_fraction']:.1f}% of samples (phi {r['at_phi']}), "
              f"min {r['min_height_above_table_mm']} mm above table")
    mm = out["mass"]
    print(f"  mass {mm['total_g']} g; CoM {mm['com_below_horn_face_mm']} mm below horn face, {mm['com_offset_from_roll_axis_mm']} mm off roll axis")


if __name__ == "__main__":
    main(sys.argv[1])
