"""Read-only re-check of sliced archives with arc-correct (G2/G3) G-code sampling.
Usage: recheck_archives.py PLATE=ARCHIVE[:parts,comma] ...  (archives are copied to scratch; never written)."""
import os, shutil, sys, zipfile
from pathlib import Path
from runpy import run_path
import numpy as np, trimesh
HERE = Path(__file__).resolve().parent
SCR = HERE / "recheck-scratch"; SCR.mkdir(exist_ok=True)
os.environ["SLICE_OUT"] = str(SCR)
S = run_path(str(HERE / "slice_r1b.py"), run_name="recheck")
fails = 0
for arg in sys.argv[1:]:
    plate, rest = arg.split("=", 1)
    arch, names = rest.split(":")
    names = names.split(",")
    odir = SCR / plate; odir.mkdir(exist_ok=True)
    shutil.copyfile(arch, odir / f"R1b_{plate}.gcode.3mf")
    (odir / "plate_1.gcode").write_bytes(zipfile.ZipFile(arch).read("Metadata/plate_1.gcode"))
    S["say"](f"\n== {plate}: {arch} (read-only copy), arc-correct sampling")
    parts = S["posed"](names)
    fails += S["check_plate"](plate, parts, odir)
    g = (odir / "plate_1.gcode").read_text()
    smp = S["gcode_samples"](g)
    sup = np.vstack([v for k, v in smp.items() if "upport" in k[1]]) if any("upport" in k[1] for k in smp) else np.zeros((0, 3))
    placed = S["sliced_meshes"](odir / f"R1b_{plate}.gcode.3mf")
    for n in names:
        _, M, _ = S["register"](*parts[n], placed)
        m = parts[n][0]
        q = trimesh.transform_points(sup, np.linalg.inv(M)) if len(sup) else sup
        inb = np.all((q > m.bounds[0]) & (q < m.bounds[1]), axis=1) if len(q) else np.zeros(0, bool)
        ins = np.zeros(len(q), bool)
        if inb.any(): ins[inb] = m.contains(q[inb])
        depth = trimesh.proximity.closest_point(m, q[ins])[1].max() if ins.any() else 0.0
        bad = ins.sum() and depth > 0.25
        fails += int(bool(bad))
        S["say"](f"   {'FAIL' if bad else 'PASS'}  support samples inside {n}: {int(ins.sum())} (max depth {depth:.2f} mm; <= 0.25 = line-width rounding)")
(HERE / "recheck_archives.txt").write_text("\n".join(S["LOG"]) + "\n")
sys.exit(1 if fails else 0)
