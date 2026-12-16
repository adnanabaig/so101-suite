"""Review render: Norma gripper (upstream assembly) + D405 adapter draft + D405 + USB-C plug envelopes, jaws open/closed."""
import os, sys
import numpy as np, trimesh, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                   # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection           # noqa: E402
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_d405_norma as N                                      # noqa: E402
L = np.array([.3, -.6, .75]) / np.linalg.norm([.3, -.6, .75])

def scene(closed):
    items = [(N.asm(i), (.82, .82, .82)) for i in (0, 1, 4, 5, 7)] + [(N.asm(31), (.3, .3, .3))]
    s = 27.0 if closed else 0.0
    a, b = N.asm(2), N.asm(3); a.apply_translation([0, s, 0]); b.apply_translation([0, -s, 0])
    items += [(a, (.6, .8, .6)), (b, (.6, .8, .6)), (N.tm(N.build()), (.3, .55, .95)), (N.tm(N.camera_body()), (.75, .35, .75)),
              (N.tm(N.usb_plug(1)), (.95, .6, .2)), (N.tm(N.usb_plug(-1)), (.95, .6, .2))]
    return items

def main():
    out = os.path.join(N.PKG, "renders"); os.makedirs(out, exist_ok=True)
    fig = plt.figure(figsize=(18, 11))
    for r, closed in enumerate((False, True)):
        items = scene(closed); b = np.vstack([m.bounds for m, _ in items]); b = np.array([b.min(0), b.max(0)])
        for c, (el, az) in enumerate([(15, -120), (0, -90), (25, 200)]):
            ax = fig.add_subplot(2, 3, r * 3 + c + 1, projection="3d")
            for m, col in items:
                sh = .3 + .7 * np.clip(m.face_normals @ L, 0, 1); pc = Poly3DCollection(m.triangles)
                pc.set_facecolor(np.c_[sh[:, None] * np.array(col), np.ones(len(sh))]); pc.set_edgecolor("none"); ax.add_collection3d(pc)
            cc, rr = b.mean(0), (b[1] - b[0]).max() / 2
            ax.set_xlim(cc[0] - rr, cc[0] + rr); ax.set_ylim(cc[1] - rr, cc[1] + rr); ax.set_zlim(cc[2] - rr, cc[2] + rr)
            ax.set_box_aspect((1, 1, 1)); ax.view_init(el, az); ax.set_title(f"jaws {'closed' if closed else 'open'} ({el},{az})", fontsize=9)
    fig.suptitle("DRAFT: Norma gripper + D405 adapter (blue) + D405 (magenta) + USB-C plug envelopes (orange). CAD review only.", fontsize=11)
    plt.tight_layout(); plt.savefig(os.path.join(out, "d405_adapter_draft.png"), dpi=60); print("written")

if __name__ == "__main__":
    main()
