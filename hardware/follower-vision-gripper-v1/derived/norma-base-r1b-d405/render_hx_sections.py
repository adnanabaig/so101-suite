"""HX-30HM vendor reference (posed, nominal) over carrier + face sections. Writes renders/r1b_hx_sections.png."""
from pathlib import Path
import sys
import numpy as np, trimesh, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
from hx_ref import parts_norma
P, _ = parts_norma(); hx = trimesh.util.concatenate(list(P.values()))
car = trimesh.load(HERE / "cad/NormaR1b_base_carrier_L1pad.stl"); face = trimesh.load(HERE / "cad/NormaR1b_base_gearside_face.stl")
cuts = [("y = -2.54 (horn axis), x right / z up", (0, 1, 0), (0, -2.54, 0), (0, 2)),
        ("x = 33.08 (near M2 clamp screws), y right / z up", (1, 0, 0), (33.08, 0, 0), (1, 2)),
        ("x = 48 (rear bulge + window), y right / z up", (1, 0, 0), (48, 0, 0), (1, 2))]
fig, axs = plt.subplots(1, 3, figsize=(21, 7))
for ax, (t, n, o, a) in zip(axs, cuts):
    for m, col, lw in ((car, "k", 0.8), (face, "0.45", 0.8), (hx, "tab:blue", 0.6)):
        s = m.section(plane_origin=o, plane_normal=n)
        if s is not None:
            for e in s.discrete: ax.plot(e[:, a[0]], e[:, a[1]], color=col, lw=lw)
    ax.axhline(18.827, color="tab:red", ls="--", lw=0.7); ax.axhline(53.57, color="tab:green", ls=":", lw=0.7)
    ax.set_aspect("equal"); ax.grid(alpha=0.25); ax.set_title(t, fontsize=10); ax.set_ylim(5, 66)
axs[0].legend(handles=[plt.Line2D([], [], color=c, label=l) for c, l in (("k", "carrier"), ("0.45", "face"),
              ("tab:blue", "HX-30HM vendor ref (nominal)"), ("tab:red", "drive-horn datum z 18.827"), ("tab:green", "clamp pads z 53.57"))],
              loc="lower left", fontsize=8)
plt.tight_layout(); plt.savefig(HERE / "renders/r1b_hx_sections.png", dpi=100)
