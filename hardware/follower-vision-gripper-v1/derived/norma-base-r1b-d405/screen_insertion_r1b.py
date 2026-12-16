"""Fast ray screen (after Codex's screen_norma_insertion.py) at the documented insertion height, then
the vertical lift onto the pads, and the seated/up-clamped headroom. Seconds to run."""
import sys
from pathlib import Path
from runpy import run_path
import numpy as np, trimesh
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from hx_ref import parts_norma
NR = run_path(str(HERE / "norma_r1b.py"))
parts, _ = parts_norma()
top = NR["HX_DRIVE_HORN_Z"] + NR["HX_REAR_SPAN"]
for name, lo, hi in (("rear screw envelope", 54.0, top), ("front screw envelope", NR["HX_DRIVE_HORN_Z"] - 2.0, NR["HX_DRIVE_HORN_Z"])):
    parts[name] = trimesh.creation.cylinder(radius=2.75, height=hi - lo, sections=64).apply_translation((24.781, -2.539, (lo + hi) / 2))
carrier = trimesh.load_mesh(next((HERE / "cad").glob("*carrier*.stl")))
face = trimesh.load_mesh(next((HERE / "cad").glob("*gearside_face*.stl")))
drop = NR["HX_INSERT_DROP"]
fails = 0
def rays(pts, d, mesh, maxdist):
    hits, idx, _ = mesh.ray.intersects_location(pts, np.tile(d, (len(pts), 1)), multiple_hits=False)
    if not len(hits):
        return None
    dist = np.einsum("ij,j->i", hits - pts[idx], np.asarray(d, float))
    k = np.argmin(dist)
    return (dist[k], hits[k]) if dist[k] < maxdist else None
for name, shape in parts.items():
    pts = np.concatenate((trimesh.sample.sample_surface(shape, 900, seed=926)[0], shape.vertices[:: max(1, len(shape.vertices) // 300)]))
    for lift, label in ((-drop, "insertion height"), (-drop + 0.4, "insertion, physical lip +0.4")):
        r = rays(pts + (0, 0, lift), (1.0, 0, 0), carrier, 80.0)
        if r: fails += 1; print(f"FAIL {name}: {label} (z {lift:+.1f}): contact after {r[0]:.3f} mm at {r[1].round(2)}")
    for lift, label in ((-drop, "lift onto pads"),):
        r = rays(pts + (0, 0, lift), (0, 0, 1.0), carrier, drop + 0.4 - 0.02)   # lips meet the pads at drop + 0.4
        if r and name not in ():
            # contact within the final lift is only allowed at the clamp pads (lip bosses meet the pads at +drop)
            fails += 1; print(f"FAIL {name}: {label}: contact after {r[0]:.3f} mm of the {drop} mm lift at {r[1].round(2)}")
    for lift, label in ((0.0, "seated nominal"), (0.4, "seated up-clamped")):
        r = rays(pts + (0, 0, lift), (0, 0, 1.0), carrier, 0.05 if lift == 0.0 else 0.0001)
        if r: fails += 1; print(f"FAIL {name}: {label}: headroom {r[0]:.3f} mm at {r[1].round(2)}")
        r = rays(pts + (0, 0, lift), (0, 0, -1.0), face, 0.05)
        if r and "front screw" not in name: fails += 1; print(f"FAIL {name}: {label}: face contact within 0.05 at {r[1].round(2)}")
    # vertical insertion (face off): straight up from 40 mm below to seated; first contact must be the pads
    r = rays(pts + (0, 0, -40.0), (0, 0, 1.0), carrier, 40.0 + 0.4 - 0.02)
    if r: fails += 1; print(f"FAIL {name}: vertical insertion: contact after {r[0]:.3f} of 40.4 mm at {r[1].round(2)}")
print("screen:", "PASS" if not fails else f"{fails} FAIL lines")
sys.exit(1 if fails else 0)
