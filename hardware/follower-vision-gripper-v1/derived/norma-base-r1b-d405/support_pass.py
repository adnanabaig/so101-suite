"""Independent overhang / support-landing pass in the true print orientations (geometry only; the slicer
is the authority). Down-facing area steeper than 45° from vertical, off the bed, grouped into regions;
each region's support landing found by casting rays down (-print-up) to the bed or the part itself.
Runs in seconds. Writes support_pass.txt."""
from pathlib import Path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
CAD = HERE / "cad"
PARTS = {   # name: (file, print-up vector in Norma coordinates, note)
    "carrier": ("NormaR1b_base_carrier_L1pad.stl", (0, 0, -1), "seat face (z 62.78) on the bed"),
    "face_+Y": ("NormaR1b_base_gearside_face.stl", (0, 1, 0), "-Y side on the bed (WO-014 P1-2 candidate)"),
    "face_-Y": ("NormaR1b_base_gearside_face.stl", (0, -1, 0), "+Y side on the bed"),
    "face_split_down": ("NormaR1b_base_gearside_face.stl", (0, 0, -1), "R1 orientation, split face on the bed"),
    "bracket": ("NormaR1b_D405_bracket.stl", (-1, 0, 0), "foot down (print-up = -x Norma)"),
}
# motor-contact surfaces of the face (z bands of the HX drive-side seat), for the P1-2 metric
CONTACT_Z = ((20.4, 20.7), (21.6, 21.9))
OUT = []


def say(s):
    print(s); OUT.append(s)


def rot_to_up(up):
    return trimesh.geometry.align_vectors(np.asarray(up, float), [0, 0, 1.0])


for name, (f, up, note) in PARTS.items():
    m0 = trimesh.load(CAD / f)
    R = rot_to_up(up)
    m = m0.copy().apply_transform(R)
    m.apply_translation((0, 0, -m.bounds[0, 2]))
    n, c, a = m.face_normals, m.triangles_center, m.area_faces
    bed = (c[:, 2] < 0.05) & (n[:, 2] < -0.99)
    over = (n[:, 2] < -np.cos(np.radians(45))) & ~bed
    idx = np.where(over)[0]
    # landing: ray from just below each overhang face straight down
    o = c[idx] + np.array([0, 0, -1e-3])
    loc, ri, _ = m.ray.intersects_location(o, np.tile([0, 0, -1.0], (len(o), 1)), multiple_hits=False)
    on_part = np.zeros(len(idx), bool); on_part[ri] = True
    # regions by face adjacency
    g = trimesh.graph.connected_components(m.face_adjacency[np.isin(m.face_adjacency, idx).all(1)],
                                           nodes=idx, min_len=1)
    regions = sorted(([a[r].sum(), r] for r in g), key=lambda t: -t[0])
    pos = {k: i for i, k in enumerate(idx)}
    say(f"\n== {name}: {note}; bed contact {a[bed].sum():.0f} mm²; overhang (>45° off vertical, off-bed) "
        f"{a[idx].sum():.0f} mm², of which support lands on the part {a[idx][on_part].sum():.0f} mm², "
        f"height {m.bounds[1, 2]:.1f} mm")
    if name.startswith("face"):
        cz = c0z = m0.triangles_center[:, 2]
        cont = (np.abs(m0.face_normals[:, 2]) > 0.99) & np.any([(cz > lo) & (cz < hi) for lo, hi in CONTACT_Z], 0)
        cont_over = cont[idx]
        say(f"   motor-contact floor faces (z 20.4-20.7 / 21.6-21.9, horizontal in Norma): total "
            f"{m0.area_faces[cont].sum():.0f} mm², printed over support {a[idx][cont_over].sum():.0f} mm²")
    for ar, r in regions[:6]:
        if ar < 3:
            break
        bb0 = m0.triangles_center[r]
        lands = on_part[[pos[k] for k in r]].mean()
        say(f"   region {ar:7.1f} mm²  Norma bbox x {bb0[:, 0].min():.1f}..{bb0[:, 0].max():.1f} "
            f"y {bb0[:, 1].min():.1f}..{bb0[:, 1].max():.1f} z {bb0[:, 2].min():.1f}..{bb0[:, 2].max():.1f}  "
            f"lands on part {100 * lands:.0f}%")
(HERE / "support_pass.txt").write_text("\n".join(OUT) + "\n")
