"""HX-30HM fit checks for R1b (WO-014). Vendor reference posed with the drive-horn face at z 18.827.
Physical spans: rear screw head = drive-horn face + 38.5 (default); front screw head 2.0 proud of the
drive-horn face (40.5 - 38.5). Exit 1 on FAIL."""
import sys
from pathlib import Path
from runpy import run_path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
NR = run_path(str(HERE / "norma_r1b.py"))
from hx_ref import parts_norma  # noqa: E402

RES = []


def check(ok, msg):
    RES.append("PASS" if ok else "FAIL"); print(("PASS  " if ok else "FAIL  ") + msg); return ok


def info(msg):
    print("INFO  " + msg)


carrier = trimesh.load(HERE / "cad/NormaR1b_base_carrier_L1pad.stl")
face = trimesh.load(HERE / "cad/NormaR1b_base_gearside_face.stl")
ASM = HERE.parent / "norma-d405/.work/asm"
gear = trimesh.load(ASM / "s01.stl")
P, T = parts_norma()
AX = (24.781, -2.539)
ztop_rear = NR["HX_DRIVE_HORN_Z"] + NR["HX_REAR_SPAN"]
rear_head = trimesh.creation.cylinder(radius=2.75, height=ztop_rear - 54.0).apply_translation((*AX, (ztop_rear + 54.0) / 2))
front_head = trimesh.creation.cylinder(radius=2.75, height=2.0).apply_translation((*AX, NR["HX_DRIVE_HORN_Z"] - 1.0))
motor = dict(P); motor["rear_screw_head"] = rear_head; motor["front_screw_head"] = front_head


def samples(m, n=4000):
    pts, _ = trimesh.sample.sample_surface_even(m, n, seed=0) if len(m.faces) > 50 else (m.vertices, None)
    return np.vstack([pts, m.vertices[:: max(1, len(m.vertices) // 1500)]])


S = {k: samples(v) for k, v in motor.items()}


def clearance(mesh, pts):
    """Min distance from the points to the solid (negative = inside)."""
    d = trimesh.proximity.signed_distance(mesh, pts)   # + inside
    return -d.max(), pts[np.argmax(d)]


print(f"motor: vendor HX-30HM posed; rear screw head top z {ztop_rear:.2f}; front screw head bottom "
      f"z {NR['HX_DRIVE_HORN_Z'] - 2.0:.2f}")
import os
FAST = os.environ.get("FAST") == "1"   # fit/insertion covered by screen_insertion_r1b.py
if not FAST:
    # 1 seated, two clamp cases
    for dz, label in ((0.0, "nominal (physical lip = vendor + 0.4, clamped on the pads)"),
                      (0.4, "motor pulled 0.4 up (physical lip = vendor)")):
        worst = []
        for k, pts in S.items():
            if k == "front_screw_head":
                continue          # sits in the gear bore (gear bolted to the horn)
            q = pts + (0, 0, dz)
            for nm, mesh in (("carrier", carrier), ("face", face)):
                c, p = clearance(mesh, q)
                worst.append((c, k, nm, p))
        c, k, nm, p = min(worst, key=lambda t: t[0])
        check(c >= 0.05 if dz == 0 else c >= -0.05, f"seated, {label}: min clearance {c:.2f} mm ({k} to {nm} at "
                                                    f"{np.round(p, 1).tolist()})")
        if dz:
            g = gear.copy().apply_translation((0, 0, dz))
            cg, pg = clearance(face, samples(g))
            check(cg >= 0.05, f"gear lifted {dz} mm with the motor: clearance to the face {cg:.2f} mm")
# pad contact: lips touch the pads at the nominal pose (motor clamped)
pad_z = NR["hx_pocket"].__globals__["HX_LIP_EXCESS"] + 53.17
info(f"clamp pads at z {pad_z:.2f} = vendor lip 53.17 + measured excess {NR['HX_LIP_EXCESS']}; drive-horn face "
     f"datum z {NR['HX_DRIVE_HORN_Z']} when the physical lip span is 33.5")
if not FAST:
    # 2 insertion with the face off: everything incl. both screw heads along +x
    ALL = np.vstack(list(S.values()))
    inside_worst = 0
    for dx in np.arange(0, 50.01, 0.5):
        inside_worst = max(inside_worst, int(carrier.contains(ALL + (dx, 0, 0)).sum()))
    sub = ALL[::4]
    worst = (9, None)
    for dx in np.arange(0, 50.01, 2.5):
        c = -trimesh.proximity.signed_distance(carrier, sub + (dx, 0, 0)).max()
        if c < worst[0]:
            worst = (c, dx)
    check(inside_worst == 0 and worst[0] >= 0.05,
          f"insertion along -x (face off), horns + both screw heads (40.5 span): 0.5 mm steps, max points inside "
          f"{inside_worst}; min clearance {worst[0]:.2f} mm (subsample, offset {worst[1]})")
# 3 seat plate left above the rear pockets (boss top 62.78; deck top 57.78 outside the boss)
xs = np.arange(AX[0] - 10, AX[0] + 10.01, 0.5)
pts = np.array([(x, y) for x in xs for y in np.arange(AX[1] - 10, AX[1] + 10.01, 0.5)
                if (x - AX[0]) ** 2 + (y - AX[1]) ** 2 <= 10.3 ** 2])
lo = []
for x, y in pts:
    hit, _, _ = carrier.ray.intersects_location([[x, y, 50.0]], [[0, 0, 1]])
    up, _, _ = carrier.ray.intersects_location([[x, y, 80.0]], [[0, 0, -1]])
    if len(hit) and len(up):
        lo.append((up[:, 2].max() - hit[:, 2].min(), x, y, hit[:, 2].min()))
th = min(lo)
check(th[0] >= 3.0 - 1e-6 or th[3] > 57.0, f"seat plate over the rear horn/screw pocket: min {th[0]:.2f} mm at "
                                            f"({th[1]:.1f}, {th[2]:.1f}) (pocket ceiling z {th[3]:.2f})")
on_boss = [t for t in lo if (t[1] - AX[0]) ** 2 + (t[2] - AX[1]) ** 2 <= 10.0 ** 2]
info(f"seat plate under the horn-seat boss: min {min(on_boss)[0]:.2f} mm; through-holes of the wrist-horn "
     f"pattern excluded (no ceiling)")
# 4 thin walls near the HX cuts: inward ray thickness of carrier faces in the pocket zone
cen, nrm = carrier.triangles_center, carrier.face_normals
zone = (cen[:, 2] > 50) & (cen[:, 0] > 14) & (cen[:, 0] < 61) & (cen[:, 1] > -17) & (cen[:, 1] < 12.5)
idx = np.where(zone)[0]
o = cen[idx] - nrm[idx] * 1e-3
loc, ri, _ = carrier.ray.intersects_location(o, -nrm[idx], multiple_hits=False)
thick = np.full(len(idx), np.inf)
for (p_, i_) in zip(loc, ri):
    thick[i_] = min(thick[i_], np.linalg.norm(p_ - o[i_]))
order = np.argsort(thick)
for j in order[:6]:
    info(f"thin wall {thick[j]:.2f} mm at {np.round(cen[idx[j]], 1).tolist()}")
# a thin spot is new only if the frozen R1 carrier is not equally thin at the same place (upstream Norma
# webs, e.g. 0.5 mm between the wrist-horn centre bore and its four counterbores, are pre-existing)
r1 = trimesh.load(HERE.parent / "norma-base-r1-d405/cad/NormaR1_base_carrier_L1pad.stl")
thin = [j for j in order if thick[j] < 0.8]
new = []
for j in thin:
    q = cen[idx[j]]
    d_r1 = trimesh.proximity.ProximityQuery(r1).signed_distance([q])[0]
    if abs(d_r1) > 0.05:                     # this R1b face does not exist in R1 -> geometry made by R1b
        new.append((thick[j], q, carrier.area_faces[idx[j]], idx[j]))
info(f"{len(thin)} faces under 0.8 mm in the HX zone; {len(thin) - len(new)} coincide with R1 (upstream) faces")
# a sliver has area; an edge strip of a >= 60° wedge only shows as thin along a narrow band. Also measure
# the wedge: dihedral angle between each new thin face and its neighbours
adj = carrier.face_adjacency; ang = carrier.face_adjacency_angles
wedge = []
for t, q, a_, f in new:
    m = (adj == f).any(1)
    wedge.append(180 - np.degrees(ang[m].max()) if m.any() else 180)
area_new = sum(a_ for _, _, a_, _ in new)
info(f"new thin faces: {len(new)}, total area {area_new:.2f} mm², sharpest material wedge "
     f"{min(wedge) if wedge else 180:.0f}°: {[(round(t, 2), np.round(q, 1).tolist()) for t, q, _, _ in new[:4]]}")
check(area_new < 2.0 and (min(wedge) if wedge else 180) >= 45,
      "no new carrier slivers in the HX zone (new thin faces < 2 mm² total and every wedge >= 45°)")
# 5 OEM-hole M2x5 retention
Sx = NR["HX_SCREW"]
for hx, hy in NR["hx_reference"]()[2]:
    seat = pad_z + Sx["under_head"]
    engage = Sx["length"] - Sx["under_head"]
    up, _, _ = carrier.ray.intersects_location([[hx + 1.6, hy, seat + 0.02]], [[0, 0, 1]])
    hit_axis, _, _ = carrier.ray.intersects_location([[hx, hy, pad_z + 0.05]], [[0, 0, 1]])
    pad_ok = carrier.contains([[hx + (1.8 if True else 0), hy + (1.8 if hy > AX[1] else -1.8), pad_z + 0.3]])[0]
    check(not len(up) and engage <= Sx["hole_depth"] - 0.5 and pad_ok,
          f"M2x5 at ({hx:.2f}, {hy:.2f}): head seat z {seat:.2f} ({Sx['under_head']} mm under the head), "
          f"{engage:.1f} mm into the {Sx['hole_depth']} mm OEM hole, driver line up clear, pad material present")
# 6 wrist-horn screw heads above the rear horn
for x, y in ((AX[0] + 7.0, AX[1]), (AX[0] - 7.0, AX[1]), (AX[0], AX[1] + 7.0), (AX[0], AX[1] - 7.0)):
    hit, _, _ = carrier.ray.intersects_location([[x + 2.4, y, 50.0]], [[0, 0, 1]])
    info(f"wrist-horn screw pocket near ({x:.1f}, {y:.1f}): first carrier ceiling at z "
         f"{hit[:, 2].min() if len(hit) else float('nan'):.2f}; rear horn top + slack {NR['hx_pocket']()[3]['horn_top']:.2f}"
         if False else f"wrist-horn screw zone near ({x:.1f}, {y:.1f}): ceiling z "
         f"{(hit[:, 2].min() if len(hit) else float('nan')):.2f} vs rear-horn pocket top 55.63")
print(f"\n{RES.count('PASS')} PASS, {RES.count('FAIL')} FAIL")
sys.exit(1 if "FAIL" in RES else 0)
