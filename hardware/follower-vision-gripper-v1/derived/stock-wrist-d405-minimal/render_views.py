"""Review renders (matplotlib, flat-shaded trimesh). Writes views/*.png."""
import sys
from pathlib import Path
from runpy import run_path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

HERE = Path(__file__).resolve().parent
R3D = HERE.parent / "stock-wrist-d405-r3-two-part"
SC = run_path(str(R3D / "scene_frame.py"))["load"]()
BM = run_path(str(HERE / "build_minimal.py"))
br = trimesh.load(HERE / "cad" / "D405_StockWrist_Minimal.stl")
cam = trimesh.load(HERE / "cad" / "D405_body_envelope.stl")
LIGHT = np.array([0.3, -0.5, 0.8]); LIGHT /= np.linalg.norm(LIGHT)


def draw(ax, mesh, color, alpha=1.0, decimate=None):
    m = mesh
    if decimate and len(m.faces) > decimate:
        m = m.simplify_quadric_decimation(face_count=decimate) if hasattr(m, "simplify_quadric_decimation") else m
    shade = 0.45 + 0.55 * np.clip(m.face_normals @ LIGHT, 0, 1)
    c = np.array(matplotlib.colors.to_rgb(color))
    fc = np.clip(shade[:, None] * c, 0, 1)
    pc = Poly3DCollection(m.triangles, facecolors=np.c_[fc, np.full(len(fc), alpha)], linewidths=0)
    ax.add_collection3d(pc)


def scene_axes(ax, elev, azim, lim=((-45, 75), (-50, 90), (-55, 65)), title=""):
    ax.view_init(elev=elev, azim=azim)
    ax.set_xlim(*lim[0]); ax.set_ylim(*lim[1]); ax.set_zlim(*lim[2])
    ax.set_box_aspect([lim[i][1] - lim[i][0] for i in range(3)])
    ax.set_xlabel("X"); ax.set_ylabel("Y (to tips)"); ax.set_zlabel("Z (out of wrist face)")
    ax.set_title(title, fontsize=10)


def assembled(jaw, fname, title, extra=None):
    fig = plt.figure(figsize=(16, 7))
    for i, (el, az) in enumerate(((20, -60), (5, 180), (60, -120))):
        ax = fig.add_subplot(1, 3, i + 1, projection="3d")
        draw(ax, SC["wrist"], "0.75", 0.35)
        draw(ax, SC["servo"], "0.3", 0.25)
        draw(ax, SC[jaw], "tab:blue", 0.6)
        draw(ax, br, "tab:orange")
        draw(ax, cam, "0.15", 0.55)
        if extra:
            extra(ax)
        scene_axes(ax, el, az, title=f"{title} (elev {el}, azim {az})")
    fig.tight_layout()
    fig.savefig(HERE / "views" / fname, dpi=90)
    plt.close(fig)


if __name__ == "__main__":
    (HERE / "views").mkdir(exist_ok=True)
    assembled("jaw_+0", "assembled_jaw_closed.png", "jaw closed (0 deg)")
    assembled("jaw_+40", "assembled_jaw_open40.png", "jaw open +40 deg")


def cyl_between(p0, p1, r=2.6):
    v = np.asarray(p1) - np.asarray(p0); L = np.linalg.norm(v)
    c = trimesh.creation.cylinder(radius=r, height=L, sections=24)
    T = trimesh.geometry.align_vectors([0, 0, 1], v / L); T[:3, 3] = (np.asarray(p0) + np.asarray(p1)) / 2
    c.apply_transform(T); return c


def access_and_cable():
    d, u, prb = BM["frame"](); r = np.cross(d, u)
    drivers_w = [cyl_between(c + [0, 0, BM["T_TAB"] + 3.0], c + [0, 0, 90]) for c in BM["wrist_screws"]()]
    drivers_c = [cyl_between(c - (BM["PLATE_T"] + 3) * d, c - 75 * d) for c in BM["camera_screws"]()]
    centre = prb + 11.5 * d + 21 * u
    plugs = [trimesh.creation.box(extents=(32, 9, 14), transform=np.r_[np.c_[np.column_stack((r, d, u)),
             centre + s * 37 * r], [[0, 0, 0, 1]]]) for s in (-1, 1)]
    fig = plt.figure(figsize=(16, 7))
    ax = fig.add_subplot(1, 2, 1, projection="3d")
    draw(ax, SC["wrist"], "0.75", 0.35); draw(ax, br, "tab:orange")
    for c in drivers_w:
        draw(ax, c, "tab:green", 0.5)
    scene_axes(ax, 25, -50, title="step 1: bracket on the wrist, camera OFF\n2 x M3x10 straight down (green = Ø5.2 driver)")
    ax = fig.add_subplot(1, 2, 2, projection="3d")
    draw(ax, SC["wrist"], "0.75", 0.35); draw(ax, SC["jaw_+0"], "tab:blue", 0.5)
    draw(ax, br, "tab:orange"); draw(ax, cam, "0.15", 0.6)
    for c in drivers_c:
        draw(ax, c, "tab:green", 0.5)
    for p in plugs:
        draw(ax, p, "tab:red", 0.35)
    p1 = centre - 53 * r
    cable = np.array([p1, p1 + [0, -35, 0], p1 + [0, -50, -20]])
    ax.plot(*cable.T, "r-", lw=3)
    scene_axes(ax, 25, -150, title="step 2-3: D405 on the ledge, 2 x M3x8 along the screw axis (green)\n"
                                   "USB-C plug keep-out both sides (red); cable exits sideways, back along the arm")
    fig.tight_layout(); fig.savefig(HERE / "views" / "driver_access_cable_exit.png", dpi=90); plt.close(fig)


def predicted_view():
    from math import radians, tan
    d, u, prb = BM["frame"](); r = np.cross(d, u)
    lens = np.asarray(BM["LENS"], float)
    fig, axs = plt.subplots(1, 2, figsize=(15, 5.6))
    for ax, jaw in zip(axs, ("jaw_+0", "jaw_+40")):
        tris, cols = [], []
        for nm, col in (("wrist", "0.7"), ("servo", "0.4"), (jaw, "tab:blue")):
            m = SC[nm]
            q = m.triangles - lens
            z = q @ d
            ok = (z > 5).all(axis=1)
            x = (q @ r) / z / tan(radians(87 / 2)); y = (q @ u) / z / tan(radians(58 / 2))
            shade = 0.45 + 0.55 * np.clip(-(m.face_normals @ d), 0, 1)
            for i in np.where(ok)[0]:
                tris.append((z[i].mean(), np.c_[x[i], y[i]], np.clip(shade[i] * np.array(matplotlib.colors.to_rgb(col)), 0, 1)))
        tris.sort(key=lambda t: -t[0])
        from matplotlib.collections import PolyCollection
        ax.add_collection(PolyCollection([t[1] for t in tris], facecolors=[t[2] for t in tris], linewidths=0))
        ax.set_xlim(-1, 1); ax.set_ylim(-1, 1); ax.set_aspect(58 / 87 * 1.0 / (58 / 87))
        ax.axhline(1 - 2 * 0.64, color="g", ls="--", lw=0.8)
        ax.set_title(f"predicted D405 view (centre, 87 x 58 deg), {jaw.replace('jaw_', 'jaw ')} deg\n"
                     "green dashed: tips target 0.64 down", fontsize=10)
        ax.set_xticks([]); ax.set_yticks([])
    fig.tight_layout(); fig.savefig(HERE / "views" / "predicted_view_closed_open40.png", dpi=90); plt.close(fig)


def profile_sheet():
    P, info = BM["profile"]()
    d, u, prb = info["d"], info["u"], info["prb"]
    fig, ax = plt.subplots(1, 2, figsize=(16, 8))
    a = ax[0]
    sec = SC["wrist"].section(plane_origin=(BM["LENS"][0], 0, 0), plane_normal=(1, 0, 0))
    if sec is not None:
        for p in sec.discrete:
            a.plot(p[:, 1], p[:, 2], "0.6", lw=0.8)
    for k, c in (("jaw_+0", "tab:blue"),):
        s = SC[k].section(plane_origin=(20, 0, 0), plane_normal=(1, 0, 0))
        if s is not None:
            for p in s.discrete:
                a.plot(p[:, 1], p[:, 2], c, lw=0.6)
    yv, zv = P.exterior.xy
    a.fill(yv, zv, color="tab:orange", alpha=0.8)
    cq = [prb[1:] + aa * d[1:] + bb * u[1:] for aa, bb in ((0, 0), (23, 0), (23, 42), (0, 42), (0, 0))]
    a.plot(*np.array(cq).T, "k-", lw=1)
    lens = np.asarray(BM["LENS"])
    a.annotate("", xy=(lens[1] + 60 * d[1], lens[2] + 60 * d[2]), xytext=(lens[1], lens[2]),
               arrowprops=dict(arrowstyle="->", color="g"))
    a.plot([-22, -50], [12, 12], "r--", lw=0.8); a.text(-50, 9.5, "wrist-flex link sweep: Y<-22, Z<=12", color="r", fontsize=8)
    a.text(lens[1] + 3, lens[2] + 2, f"lens ({lens[0]:.0f}, {lens[1]:.0f}, {lens[2]:.0f})\ntilt {BM['TILT']:.0f}° below the face", fontsize=8)
    for c in BM["wrist_screws"]()[:1]:
        a.plot([0, 0], [BM["T_TAB"], 40], "g:", lw=1); a.text(0.5, 38, "wrist screw driver", fontsize=8, color="g")
    a.set_aspect("equal"); a.grid(alpha=0.3); a.set_xlim(-60, 90); a.set_ylim(-50, 65)
    a.set_xlabel("Y (to the fingertips)"); a.set_ylabel("Z (out of the wrist face)")
    a.set_title(f"profile at X = {BM['LENS'][0]:.0f} (the part is this profile extruded "
                f"X {BM['x0']():.1f}..{BM['x1']():.1f}; tab trimmed at X {BM['TAB_X1']:.0f})", fontsize=10)
    b = ax[1]; b.axis("off")
    txt = [
        "D405 minimal stock-wrist bracket (WO-015), CAD only, not released",
        "",
        f"strip {BM['T']:.0f} mm; tab {BM['T_TAB']:.0f} mm under the heads; plate {BM['PLATE_T']:.0f} mm; "
        f"width {BM['x1']() - BM['x0']():.0f} mm; radii R{BM['R_IN']:.0f} inside / R{BM['R_OUT']:.0f} outside",
        f"wrist holes Ø{BM['WRIST_HOLE_D']} on {BM['PITCH']} mm (native CAD [M1]); camera slots Ø{BM['CAM_SCREW_D']} "
        f"±{BM['ROW_SLOT']} on {BM['CAM_THREAD_PITCH']:.0f} mm,",
        f"   {BM['ROW_H']:.0f} mm above the camera bottom [M5, not dimensioned by RealSense]",
        "",
        "INSTALL ORDER",
        " 1. camera off: seat the tab on the wrist face, 2 x M3x10 socket head",
        "    straight down into the captive nuts (2.4 mm full engagement)",
        " 2. set the D405 on the ledge, rear face flat on the plate",
        " 3. 2 x M3x8 from behind along the screw axis into the rear M3x0.5",
        "    threads: 3.0 mm insertion (max 4); 0.4 N·m (RealSense note)",
        " 4. USB-C out the side, cable back along the wrist; leave a",
        "    loop for roll ±150° (plug side unconfirmed [M6])",
        " removal: reverse (camera first; it sits over the wrist screws)",
        "",
        "PRINT: on its side, the X-min profile face on the bed, +X up;",
        " all seat faces are walls; holes teardropped to +X; no supports",
    ]
    b.text(0, 1, "\n".join(txt), va="top", family="monospace", fontsize=10)
    fig.tight_layout(); fig.savefig(HERE / "views" / "profile_and_install.png", dpi=90); plt.close(fig)


def print_orientation():
    fig = plt.figure(figsize=(8, 7)); ax = fig.add_subplot(projection="3d")
    m = br.copy()
    T = np.eye(4); T[:3, :3] = [[0, 1, 0], [0, 0, 1], [1, 0, 0]]   # +X -> +Z (up)
    m.apply_transform(T); m.apply_translation(-m.bounds[0])
    draw(ax, m, "tab:orange")
    e = m.bounds[1]
    ax.set_xlim(0, max(e)); ax.set_ylim(0, max(e)); ax.set_zlim(0, max(e)); ax.set_box_aspect([1, 1, 1])
    ax.view_init(25, -60)
    ax.set_title(f"print orientation: on its side, profile face on the bed\n{e[0]:.0f} x {e[1]:.0f} mm footprint, "
                 f"{e[2]:.0f} mm tall; no supports", fontsize=10)
    fig.tight_layout(); fig.savefig(HERE / "views" / "print_orientation.png", dpi=90); plt.close(fig)


if __name__ == "__main__":
    access_and_cable()
    predicted_view()
    profile_sheet()
    print_orientation()
