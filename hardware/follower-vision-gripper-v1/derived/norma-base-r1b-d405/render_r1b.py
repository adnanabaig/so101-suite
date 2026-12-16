"""Previews for WO-013: assembled views (install order, USB route, swept envelopes) and the three
parts in print orientation. Reads cad/*.stl. Writes renders/*.png."""

from math import radians, tan
from pathlib import Path
from runpy import run_path

import matplotlib
import numpy as np
import trimesh

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
TS = run_path(str(HERE / "trade_study.py"))
NR = run_path(str(HERE / "norma_r1b.py"))
SIL = run_path(str(HERE / "silhouette.py"))
silhouette, draw = SIL["silhouette"], SIL["draw"]
CN = TS["CN"]
OUT = HERE / "renders"
OUT.mkdir(exist_ok=True)


def load(n):
    return trimesh.load(HERE / "cad" / f"{n}.stl")


carrier, face = load("NormaR1b_base_carrier_L1pad"), load("NormaR1b_base_gearside_face")
bracket, camera = load("NormaR1b_D405_bracket"), load("D405_body_envelope_on_bracket")
servo, gear = CN["load"](31), CN["load"](1)
shields = [CN["load"](4), CN["load"](5)]
lens, d, u = NR["lens_pose"]()
r = np.cross(d, u)
cam_c = lens - d * 11.5
L_PLUG = NR["PARAMS"]["M6_usb_overmold"]


def obox(c, ext):
    T = np.eye(4); T[:3, :3] = np.column_stack((r, d, u)); T[:3, 3] = c
    return trimesh.creation.box(extents=ext, transform=T)


plugs = [obox(cam_c + s * r * (21 + L_PLUG / 2), (L_PLUG, 7.5, 12.5)) for s in (-1, 1)]
jaw_env = []
for frac in np.linspace(0, 1, 7):
    a, b = CN["load"](2), CN["load"](3)
    a.apply_translation((0, TS["STROKE"] * frac, 0)); b.apply_translation((0, -TS["STROKE"] * frac, 0))
    jaw_env += [a, b]
jaws_open = jaw_env[:2]
gear_sweep = trimesh.creation.cylinder(radius=14.5, height=7.0).apply_translation((24.8, -2.5, 14.3))
tipset = TS["tips"](dict(open=tuple(jaws_open), closed=tuple(jaw_env[-2:])))

# suggested USB route from the +r plug (both sides kept clear; real side unknown)
p0 = cam_c + r * (21 + L_PLUG)
route = np.array([p0, p0 + (0, np.sign(p0[1] + 2.5) * 6, 0) + (8, 0, 8),
                  (-8, p0[1] + np.sign(p0[1] + 2.5) * 6, 40), (2, p0[1] + np.sign(p0[1] + 2.5) * 4, 60),
                  (10, -2.5 + np.sign(p0[1] + 2.5) * 30, 75)])

PARTS = [("carrier (fixed)", carrier, "0.6"), ("gear-side face (removable)", face, "tab:orange"),
         ("servo (motor 6)", servo, "tab:purple"), ("gear", gear, "tab:brown"),
         ("shields", trimesh.util.concatenate(shields), "0.85"), ("bracket", bracket, "tab:blue"),
         ("D405", camera, "0.15")]


def scene(ax, axes, title, envelopes=True):
    if envelopes:
        for j in jaw_env:
            draw(ax, silhouette(j, axes), fc="tab:green", alpha=0.06, ec="none")
        draw(ax, silhouette(gear_sweep, axes), fc="none", ec="tab:brown", lw=0.8, ls="--")
        for p in plugs:
            draw(ax, silhouette(p, axes), fc="tab:red", alpha=0.25, ec="tab:red", lw=0.6, ls=":")
    for j in jaws_open:
        draw(ax, silhouette(j, axes), fc="tab:green", alpha=0.35, ec="k", lw=0.3)
    for nm, m, c in PARTS:
        draw(ax, silhouette(m, axes), fc=c, alpha=0.55 if nm != "D405" else 0.35, ec="k", lw=0.3)
    i, j = axes
    ax.plot(route[:, i], route[:, j], color="tab:red", lw=1.6)
    ax.plot(*lens[[i, j]], "o", color="gold", ms=5, mec="k")
    ax.set_aspect("equal"); ax.grid(alpha=0.25); ax.set_title(title, fontsize=10)


fig, axs = plt.subplots(2, 2, figsize=(17, 14))
scene(axs[0, 0], (0, 2), "side (x right, z up): FOV to the tips, jaw stroke, gear sweep")
# vertical FOV edges and rays to the tips (both imagers lie on y; the side view shows the d-u plane)
for s in (-1, 1):
    e = d * np.cos(radians(29)) + s * u * np.sin(radians(29))
    seg = np.array([lens, lens + e * 110])
    axs[0, 0].plot(seg[:, 0], seg[:, 2], color="gold", lw=0.9)
for k, (pa, pb) in tipset.items():
    for p in (pa, pb):
        axs[0, 0].plot([lens[0], p[0]], [lens[2], p[2]], color="goldenrod", lw=0.6, ls="--")
scene(axs[0, 1], (1, 2), "front (y right, z up): 54 mm stroke envelope, USB keep-outs both sides")
scene(axs[1, 0], (0, 1), "top (x right, y up): suggested USB route (red) to the wrist")
for a in axs.ravel()[:3]:
    a.autoscale()

# install order panel
ax = axs[1, 1]
ax.axis("off")
steps = [
    "INSTALL ORDER R1b, HX-30HM (nominal; physical fit pending)",
    "1  Jaws, racks, gear off; 4 split M2 out; face off (pins stay in carrier).",
    "2  Wrist-horn screws first: base onto the wrist-roll horn (heads z 59.5",
    "   inside the carrier are covered once the motor is in).",
    "3  Motor straight up (+z) from below, connectors to +x under the deck",
    "   window, lips onto the 4 clamp pads. (Alt: slide -x >= 0.8 low, lift.)",
    "4  4 x M2x5 pan-head self-tap from the carrier top into the OEM holes,",
    "   no washer, hand-tight until seated. Plug cables through the window.",
    "5  Face up onto 2 steel pins (Ø2x8, press 5 in carrier / slip 3 in face);",
    "   4 x M2 split screws from below. Gear onto the drive horn, racks, jaws.",
    "6  D405 onto the bracket plate: 2 x M3x8 into the rear threads (3.0 mm in).",
    "7  Bracket onto the -x pad: groove over the key until the 45° end stops,",
    "   2 x M3x10 from -x. Remove = 7 -> 6 reversed; the base stays put.",
    "",
    "LEGEND  green: jaws open + stroke envelope · brown dashed: gear sweep",
    "red dotted: USB plug keep-outs (both sides) · red line: suggested route",
    "gold: lens, vertical FOV edges, rays to the tips (open / closed)",
    f"pose: tilt {NR['TILT']:.0f}° from -z, lens {np.round(lens, 1).tolist()}, tips "
    f"{NR['PARAMS']['M12_tips_v']:.2f} down the image, range 79.5 mm",
]
ax.text(0.0, 1.0, "\n".join(steps), va="top", family="monospace", fontsize=10.5)
plt.tight_layout()
plt.savefig(OUT / "r1b_assembly.png", dpi=110)

# parts in print orientation (print-up shown as +vertical)
fig, axs = plt.subplots(1, 3, figsize=(20, 7))
flip = np.diag([1, 1, -1, 1.0]); flip[1, 1] = -1         # carrier: seat side down (z -> -z)
FACE_UP = np.eye(4); FACE_UP[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]   # face: +Y -> print-up
for ax, (nm, m, T, axes, note) in zip(axs, [
        ("carrier + L1' pad", carrier, flip, (0, 2), "seat face on the bed"),
        ("gear-side face", face, FACE_UP, (0, 2), "-Y side on the bed (print-up +Y; brim)"),
        ("D405 bracket", bracket, None, (0, 1), "foot on the bed (print-up = -x)")]):
    mm = m.copy()
    if T is not None:
        mm.apply_transform(T)
    if nm == "D405 bracket":
        R = np.eye(4); R[:3, :3] = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]   # -x -> +z (print-up)
        mm.apply_transform(R)
        axes = (0, 2)          # profile plane: original local y (Norma z) across, print-up vertical
    mm.apply_translation((0, 0, -mm.bounds[0, 2]))
    draw(ax, silhouette(mm, axes), fc="0.6", ec="k", lw=0.4)
    ax.axhline(0, color="k", lw=2)
    ax.set_aspect("equal"); ax.grid(alpha=0.25)
    ax.set_title(f"{nm}: {m.volume / 1000:.1f} cm³, {note}", fontsize=10)
plt.tight_layout()
plt.savefig(OUT / "r1b_parts_print_orientation.png", dpi=110)
print("wrote", OUT / "r1b_assembly.png", OUT / "r1b_parts_print_orientation.png")
