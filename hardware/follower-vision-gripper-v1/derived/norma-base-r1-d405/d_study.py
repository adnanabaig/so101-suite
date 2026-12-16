"""Throat/seated-cavity study for operator value D (clear inside width across the motor, along the
horn axis z). Carrier ceiling = datum (untouched); any extra clearance is taken from the removable
gear-side face only. Analysis only: it changes no CAD."""
import sys
from pathlib import Path
from runpy import run_path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
NR = run_path(str(HERE / "norma_r1.py"))
ASM = HERE.parent / "norma-d405/.work/asm"
D_VALUES = [float(a) for a in sys.argv[1:]] or [NR["PARAMS"]["D_throat_inside_width"] or 37.5, 40.5]

carrier = trimesh.load(HERE / "cad/NormaR1_base_carrier_L1pad.stl")
face = trimesh.load(HERE / "cad/NormaR1_base_gearside_face.stl")
servo = trimesh.load(ASM / "s31.stl")
gear = trimesh.load(ASM / "s01.stl")
jaw_top = max(trimesh.load(ASM / "s02.stl").bounds[1, 2], trimesh.load(ASM / "s03.stl").bounds[1, 2])

xs, ys = np.arange(15.5, 59.5, 1.0), np.arange(-14.3, 9.3, 1.0)
P = np.array([(x, y) for x in xs for y in ys])


def first_hit(mesh, pts, z0, direction):
    o = np.column_stack([pts, np.full(len(pts), z0)])
    loc, idx, _ = mesh.ray.intersects_location(o, np.tile([0, 0, direction], (len(pts), 1)))
    out = np.full(len(pts), np.nan)
    for i in range(len(pts)):
        z = loc[idx == i, 2]
        if len(z):
            out[i] = z.min() if direction > 0 else z.max()
    return out


ceil_ = first_hit(carrier, P, 37.0, +1)            # carrier surface above the servo (datum)
floor_ = first_hit(face, P, 37.0, -1)              # face surface below the servo
under = first_hit(face, P, -20.0, +1)              # face underside (above the jaws)
s_top = first_hit(servo, P, 80.0, -1)
s_bot = first_hit(servo, P, -20.0, +1)
ok = ~np.isnan(ceil_) & ~np.isnan(floor_)
gap = ceil_ - floor_
i = np.nanargmin(np.where(ok, gap, np.inf))
print(f"servo (CAD) z {servo.bounds[0, 2]:.2f}..{servo.bounds[1, 2]:.2f} = {np.ptp(servo.bounds[:, 2]):.2f} mm; "
      f"jaw tops z {jaw_top:.2f}; gear z {gear.bounds[0, 2]:.2f}..{gear.bounds[1, 2]:.2f}")
print(f"seated cavity ceiling->face floor over the servo footprint: min {gap[i]:.2f} mm at {P[i]} "
      f"(ceiling {ceil_[i]:.2f}, floor {floor_[i]:.2f}); points with face floor under the servo: {ok.sum()}/{len(P)}")
c_datum = np.nanmin(ceil_)
print(f"carrier datum (lowest ceiling over the servo footprint) z {c_datum:.2f}")
seat = ok & ~np.isnan(s_top) & ~np.isnan(s_bot)
ears = seat & (P[:, 0] >= 44.5)
body = seat & (P[:, 0] < 44.5)
cl = gap - (s_top - s_bot)
for nm, sel in (("body (x < 44.5)", body), ("ears (x >= 44.5)", ears)):
    k = np.where(sel)[0][np.nanargmin(cl[sel])]
    print(f"CAD STS3215 seated, {nm}: span {s_top[k] - s_bot[k]:.2f} in a {gap[k]:.2f} cavity at {P[k]} "
          f"-> min total clearance {cl[k]:.2f} mm (top {ceil_[k] - s_top[k]:.2f}, bottom {s_bot[k] - floor_[k]:.2f})")
print("the 36.30 overall CAD span includes the horn, which sits in the open gear region (no face floor under it)")
SKIN = 1.2
z_floor_min = np.nanmax(under[ok]) + SKIN
extra = np.nanmin(floor_[ok]) - z_floor_min
print(f"face-only limit: floor can drop to z {z_floor_min:.2f} (face underside {np.nanmax(under[ok]):.2f} + {SKIN} skin) "
      f"-> at most {max(extra, 0):.2f} mm more seated clearance; ear cavity could grow to "
      f"{np.nanmin(gap[ears]) + max(extra, 0):.2f} mm")

import manifold3d as m3
def man(t):
    t = t.copy(); t.merge_vertices()
    return m3.Manifold(m3.Mesh(vert_properties=np.asarray(t.vertices, np.float32), tri_verts=np.asarray(t.faces, np.uint32)))
C = man(carrier); F = man(face)
for D in D_VALUES:
    env = trimesh.creation.box(extents=(45.0, 24.5, D)).apply_translation((37.3, -2.55, c_datum - 0.1 - D / 2))
    E_ = man(env)
    worst = max((C ^ E_.translate((dx, 0, 0))).volume() for dx in np.linspace(0, 47, 95))
    seated = (F ^ E_).volume()
    zf = c_datum - D
    print(f"\nD = {D:.1f} mm (envelope 45 x 24.5 x {D:.1f} from the carrier datum down to z {zf:.2f}):")
    print(f"  insertion along +x with the face removed: max carrier overlap {worst:.2f} mm³ -> "
          f"{'PASSES (split opens the throat)' if worst < 0.5 else 'blocked'}")
    print(f"  same envelope seated against the installed face: {seated:.0f} mm³ overlap -> a {D:.1f} mm span seated "
          f"needs the face floor at z {zf:.2f}: below the jaw tops ({jaw_top:.2f}) and gear top "
          f"({gear.bounds[1, 2]:.2f}); not possible on the face alone")
    cut = ok & (floor_ > zf)
    print(f"  (would cut {cut.sum()} footprint points, incl. {(cut & (P[:, 0] >= 43) & (P[:, 0] <= 49)).sum()} on the "
          f"x 43-49 rack-rail band and {(cut & (P[:, 0] >= 49.5)).sum()} in the +X ear/boss zone)")
print("\nreading: if 36.66 / 37.5 include the horn, the split already passes it (horn and center screw sit in the open "
      "gear region; check_split with A/B/C confirms). If the motor BODY or EARS without the horn exceed the cavity above, "
      "the seated fit fails on any face-only change: measure the body/ear span along the horn axis without the horn.")
