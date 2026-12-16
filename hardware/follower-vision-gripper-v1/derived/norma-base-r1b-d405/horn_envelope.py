"""Front/rear horn-stack envelope allowance on the R1 halves (motor 6, horn axis z at the roll axis).
Body/ear datums from the CAD STS3215 seated position (ears 20.54..52.53). For each side, finds the largest
axial protrusion beyond the body face that clears, for disc radii R: (a) seated, (b) swept along the +x
insertion path 0..47 mm with the face removed, (c) the face reinstalled axially (front only).
Analysis only; changes no CAD."""
from pathlib import Path
import numpy as np, trimesh, manifold3d as m3

HERE = Path(__file__).resolve().parent
ASM = HERE.parent / "norma-d405/.work/asm"
AX = (24.78, -2.54)
EAR_BOT, EAR_TOP = 20.54, 52.53        # CAD body/ear datums (seated)

def man(t):
    t = t.copy(); t.merge_vertices()
    return m3.Manifold(m3.Mesh(vert_properties=np.asarray(t.vertices, np.float32), tri_verts=np.asarray(t.faces, np.uint32)))

C = man(trimesh.load(HERE / "cad/NormaR1_base_carrier_L1pad.stl"))
F = man(trimesh.load(HERE / "cad/NormaR1_base_gearside_face.stl"))
G = man(trimesh.load(ASM / "s01.stl"))
sv = trimesh.load(ASM / "s31.stl")

def disc(R, z0, z1):
    return m3.Manifold.cylinder(z1 - z0, R, circular_segments=96).translate((*AX, z0))

def ok(solid, R, z0, z1, sweep):
    d = disc(R, z0, z1)
    offs = np.linspace(0, 47, 95) if sweep else [0.0]
    return max((solid ^ d.translate((dx, 0, 0))).volume() for dx in offs) < 0.05

def max_h(test, hmax=15.0):
    if not test(0.05): return 0.0
    lo, hi = 0.05, hmax
    if test(hi): return hi
    for _ in range(14):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if test(mid) else (lo, mid)
    return lo

print(f"CAD STS3215: body/ears z {EAR_BOT}..{EAR_TOP} (32.0); CAD overall {sv.bounds[0,2]:.2f}..{sv.bounds[1,2]:.2f} = "
      f"{np.ptp(sv.bounds[:,2]):.2f} -> CAD front stack {EAR_BOT - sv.bounds[0,2]:.2f}, rear stack {sv.bounds[1,2] - EAR_TOP:.2f}")
for R in (6.0, 9.6, 10.5, 12.0):
    rs = max_h(lambda h: ok(C, R, EAR_TOP, EAR_TOP + h, False))
    rp = max_h(lambda h: ok(C, R, EAR_TOP, EAR_TOP + h, True))
    fs = max_h(lambda h: ok(F, R, EAR_BOT - h, EAR_BOT, False))
    fp = max_h(lambda h: ok(C, R, EAR_BOT - h, EAR_BOT, True))
    print(f"R {R:4.1f} (Ø{2*R:.1f}): rear allowance seated {rs:.2f}, along insertion {rp:.2f} | "
          f"front allowance seated in face {fs:.2f}, along insertion (face off) {fp:.2f}")
# front stack vs gear: the real horn face moves the gear only if the drive horn face (B) differs
print("front stack beyond the CAD horn face lands in the gear bore/center screw zone: gear z "
      f"{G.bounding_box()[2]:.2f}..{G.bounding_box()[5]:.2f}; a longer B moves the gear down -> rack mesh shift")
