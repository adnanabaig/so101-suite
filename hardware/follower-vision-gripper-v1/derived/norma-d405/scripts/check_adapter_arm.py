"""Adapter + D405 + plugs (+ gripper) vs the SO-101 arm at the folded rest pose and sampled wrist-flex poses,
every 15 deg of horn roll offset (horn indexing unmeasured). Arm parts as convex hulls, confirmed on real meshes."""
import json, os, sys
import numpy as np, trimesh
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_d405_norma as N, check_norma as C   # noqa: E402

def main(npzs):
    tool = {"D405 adapter": N.tm(N.build()), "D405": N.tm(N.camera_body()),
            "USB plug -y": N.tm(N.usb_plug(-1)), "USB plug +y": N.tm(N.usb_plug(1))}
    out = {}
    for npz in npzs:
        d = np.load(npz); arm = trimesh.Trimesh(d["V"] * 1000, d["F"], process=True)
        parts = [p for p in arm.split(only_watertight=False) if len(p.faces) > 20]
        hulls = [C.mf(p.convex_hull) for p in parts]
        G = np.eye(4); G[:3, :3] = d["gmat"]; G[:3, 3] = d["gpos"] * 1000
        table = arm.vertices[:, 2].min()
        key = os.path.basename(npz)
        for n, m in tool.items():
            worst, at, low = 0.0, None, 1e9
            for phi in range(0, 360, 15):
                w = m.copy(); w.apply_transform(G @ C.to_gripper(phi)); wm = C.mf(w)
                for p, h in zip(parts, hulls):
                    if (wm ^ h).volume() > 0.5 and p.is_watertight:
                        frac = float((trimesh.proximity.ProximityQuery(p).signed_distance(w.sample(2000)) > 0).mean())
                        if frac > worst: worst, at = frac, phi
                low = min(low, float(w.vertices[:, 2].min() - table))
            out.setdefault(key, {})[n] = {"max_inside_fraction": round(worst, 4), "at_roll_offset": at, "min_above_table_mm": round(low, 1)}
            print(f"{key:20s} {n:14s} arm contact {100*worst:5.1f}% (roll {at})  lowest {low:6.1f} mm above table")
    json.dump(out, open(os.path.join(N.PKG, "adapter-arm-clearance.json"), "w"), indent=2)

if __name__ == "__main__":
    main(sys.argv[1:])
