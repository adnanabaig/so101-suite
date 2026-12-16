"""R2 candidate review renders (matplotlib). Writes views/*.png. Study only.
  assembled_r2_vs_wo015.png   R2 candidate vs the installed WO-015 bracket, jaw closed and 100 deg
  predicted_view_r2_vs_wo015.png   colour-imager (-9 mm) view of wrist + jaws at 0/60/100/128 deg, both mounts
  print_orientation_r2.png    the part on its side (local x0 face on the bed, +r up)
"""
from math import radians, tan
from pathlib import Path
from runpy import run_path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "stock-wrist-d405-minimal"
RV = run_path(str(OLD / "render_views.py"))          # draw / scene_axes helpers (WO-015, read-only)
draw, scene_axes, SC = RV["draw"], RV["scene_axes"], RV["SC"]
B2 = run_path(str(HERE / "build_r2.py"))
B1 = run_path(str(OLD / "build_minimal.py"))
br2 = trimesh.load(HERE / "cad" / "D405_StockWrist_R2candidate.stl")
cam2 = trimesh.load(HERE / "cad" / "D405_body_envelope_R2.stl")
br1 = trimesh.load(OLD / "cad" / "D405_StockWrist_Minimal.stl")
cam1 = trimesh.load(OLD / "cad" / "D405_body_envelope.stl")
HUB = np.load(HERE / "hinge.npz")["p"]
FOV_H, FOV_V = 87.0, 58.0


def jaw_at(th):
    m = SC["jaw_+0"].copy()
    m.apply_transform(trimesh.transformations.rotation_matrix(np.radians(-th), [0, 0, 1], [HUB[0], HUB[1], 0]))
    return m


def assembled():
    fig = plt.figure(figsize=(16, 12))
    lim = ((-45, 110), (-70, 90), (-55, 90))
    for row, (nm, br, cam) in enumerate((("WO-015 installed", br1, cam1), ("R2 candidate", br2, cam2))):
        for col, (th, el, az) in enumerate(((0, 20, -60), (100, 20, -60), (0, 5, 180))):
            ax = fig.add_subplot(2, 3, row * 3 + col + 1, projection="3d")
            draw(ax, SC["wrist"], "0.75", 0.35); draw(ax, SC["servo"], "0.3", 0.25)
            draw(ax, jaw_at(th), "tab:blue", 0.6); draw(ax, br, "tab:orange"); draw(ax, cam, "0.15", 0.55)
            scene_axes(ax, el, az, lim=lim, title=f"{nm}: jaw {th}° (elev {el}, azim {az})")
    fig.tight_layout(); fig.savefig(HERE / "views" / "assembled_r2_vs_wo015.png", dpi=80); plt.close(fig)


def predicted():
    fig, axs = plt.subplots(2, 4, figsize=(18, 8))
    mounts = (("WO-015", B1["frame"](), np.asarray(B1["LENS"], float), br1),
              ("R2 candidate", B2["frame"]()[:3], np.asarray(B2["LENS"], float), br2))
    wrist = SC["wrist"].copy(); wrist = wrist.slice_plane([0, 0, -60], [0, 0, 1])
    for row, (nm, (d, u, prb), lens, br) in enumerate(mounts):
        r = np.cross(d, u); eye = lens - 9.0 * r
        for col, th in enumerate((0, 60, 100, 128)):
            ax = axs[row, col]
            for mesh, c in ((wrist, "0.6"), (jaw_at(th), "tab:blue"), (br, "tab:orange")):
                v = mesh.vertices[::3] if len(mesh.vertices) > 30000 else mesh.vertices
                q = v - eye; z = q @ d; ok = z > 5
                h = (q[ok] @ r) / z[ok] / tan(radians(FOV_H / 2)); vv = 0.5 - 0.5 * (q[ok] @ u) / z[ok] / tan(radians(FOV_V / 2))
                ax.scatter(h, vv, s=0.3, c=c, alpha=0.4)
            ax.add_patch(plt.Rectangle((-1, 0), 2, 1, fill=False, ec="k", lw=1.5))
            ax.axhline(2 / 3, color="g", ls=":", lw=1)
            ax.set_xlim(-1.6, 1.6); ax.set_ylim(1.4, -0.2); ax.set_aspect(2 / 3 * FOV_V / FOV_H * 1.5)
            ax.set_title(f"{nm}: jaw {th}°" + ("  (96 % ≈ 128°)" if th == 128 else ""), fontsize=9)
            ax.set_xlabel("h (−1 left .. +1 right)"); ax.set_ylabel("v (0 top .. 1 bottom)")
    fig.suptitle("Predicted colour-imager view (−9 mm imager, 87×58° FOV). Black box = image; green = lower-third line. "
                 "Point projection, not a render.", fontsize=10)
    fig.tight_layout(); fig.savefig(HERE / "views" / "predicted_view_r2_vs_wo015.png", dpi=80); plt.close(fig)


def print_orientation():
    up = B2["r_axis"](); R = trimesh.geometry.align_vectors(up, [0, 0, 1.0])
    m = br2.copy().apply_transform(R); m.apply_translation(-m.bounds[0])
    fig = plt.figure(figsize=(9, 7)); ax = fig.add_subplot(projection="3d")
    draw(ax, m, "tab:orange")
    e = m.extents; scene_axes(ax, 25, -50, lim=((0, max(e)), (0, max(e)), (0, max(e))),
                              title=f"print on its side, +r up: {e[0]:.0f} × {e[1]:.0f} × {e[2]:.0f} mm, no supports")
    fig.tight_layout(); fig.savefig(HERE / "views" / "print_orientation_r2.png", dpi=80); plt.close(fig)


if __name__ == "__main__":
    (HERE / "views").mkdir(exist_ok=True)
    assembled(); predicted(); print_orientation()
    print("views written")
