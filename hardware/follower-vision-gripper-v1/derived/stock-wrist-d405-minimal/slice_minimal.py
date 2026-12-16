"""Slice the minimal stock-wrist D405 bracket for the Bambu X2D (headless CLI; nothing is sent to the printer).

Recipe as WO-014 R1b (derived/norma-base-r1b-d405/slice_r1b.py, read-only reuse of its profile and
G-code helpers): the GUI's updated BBL system profiles with the X2D start/end G-code templates merged
in, Generic PETG @BBL X2D 0.4 nozzle, Textured PEI, 0.20 mm, 4 walls, 30 % gyroid, support OFF, no brim.
Orientation as designed: on its side, the X-min profile face on the bed (+X up).
After slicing: X2D start G-code present, zero support extrusion in the G-code, the part registered back
to the CAD, and the wrist/camera hole walls and seat faces checked against the toolpath.
Writes print/<name>.gcode.3mf (refuses to overwrite) and slice_minimal.txt.
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from runpy import run_path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
R1B = run_path(str(HERE.parent / "norma-base-r1b-d405" / "slice_r1b.py"))    # helpers only; main() not run
CAD = HERE / "cad" / "D405_StockWrist_Minimal.stl"
OUT = Path(os.environ.get("SLICE_OUT", HERE / "print"))
WORK = HERE / ".slicework"
NAME = "D405_StockWrist_Minimal_X2D_PETG"
BED = 256.0
SYS = R1B["SYS"]
MACHINE_PRESET = "Bambu Lab X2D 0.4 nozzle"
FILAMENT_PRESET = "Generic PETG @BBL X2D 0.4 nozzle"
PROCESS = dict(layer_height="0.2", initial_layer_print_height="0.2", wall_loops="4",
               sparse_infill_density="30%", sparse_infill_pattern="gyroid",
               top_shell_layers="5", bottom_shell_layers="4",
               enable_support="0", brim_type="no_brim", curr_bed_type="Textured PEI Plate",
               enable_prime_tower="0", print_sequence="by layer")
UP = (1.0, 0.0, 0.0)     # print-up in the R3 frame
LOG = []


def say(s):
    print(s); LOG.append(s)


def register_any(m, T, placed):
    """CAD -> bed transform: the CLI may rotate the object about z by any angle. Sweep the angle,
    keep the best bounding-box matches, refine with ICP; returns (mean surface error, M, angle)."""
    cand = min(placed, key=lambda q: abs(abs(q.volume) - m.volume))
    pts = cand.sample(4000, seed=1)
    best = []
    for a in np.arange(0, 360, 0.5):
        Rz = trimesh.transformations.rotation_matrix(np.radians(a), [0, 0, 1])
        b = trimesh.transform_points(m.vertices, Rz @ T)
        ext = b.max(0) - b.min(0)
        best.append((np.abs(ext - cand.extents).sum(), a))
    out = None
    for _, a in sorted(best)[:6]:
        Rz = trimesh.transformations.rotation_matrix(np.radians(a), [0, 0, 1])
        M = Rz @ T
        mm = m.copy().apply_transform(M)
        M = trimesh.transformations.translation_matrix(cand.bounds.mean(0) - mm.bounds.mean(0)) @ M
        M2, _, _ = trimesh.registration.icp(pts, m.copy().apply_transform(M), max_iterations=60, reflection=False,
                                            scale=False)
        Mf = np.linalg.inv(M2) @ M
        err = np.abs(trimesh.proximity.closest_point(m.copy().apply_transform(Mf), pts[::4])[1]).mean()
        if out is None or err < out[0]:
            out = (err, Mf, a)
    return out


def main():
    out = OUT / f"{NAME}.gcode.3mf"
    if out.exists():
        raise SystemExit(f"{out} exists (pinned); set SLICE_OUT=<scratch dir> to re-slice elsewhere")
    m = trimesh.load(CAD)
    R = trimesh.geometry.align_vectors(np.asarray(UP), [0, 0, 1.0])
    m2 = m.copy().apply_transform(R)
    T = trimesh.transformations.translation_matrix(
        [BED / 2 - m2.bounds[:, 0].mean(), BED / 2 - m2.bounds[:, 1].mean(), -m2.bounds[0, 2]]) @ R
    WORK.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
    mb = m.copy().apply_transform(T)
    c = mb.bounds.mean(axis=0); c[2] = mb.bounds[0, 2]
    mb.apply_translation(-c)
    scene = trimesh.Scene()
    scene.add_geometry(mb, node_name="bracket", geom_name="bracket", transform=trimesh.transformations.translation_matrix(c))
    src = WORK / f"{NAME}_input.3mf"
    scene.export(src)
    proc, mach, fil = WORK / "process.json", WORK / "machine.json", WORK / "filament.json"
    R1B["write_profile"]("process", "0.20mm Standard @BBL X2D", proc, overrides=PROCESS, rename="SO101 D405 minimal 0.20 4w")
    md = R1B["write_profile"]("machine", MACHINE_PRESET, mach)
    R1B["write_profile"]("filament", FILAMENT_PRESET, fil)
    assert "X2D start gcode" in md["machine_start_gcode"], "X2D start G-code template not merged"
    odir = WORK / "out"; odir.mkdir(exist_ok=True)
    with open(WORK / "slice.log", "w") as lg:
        subprocess.run(["flatpak", "run", f"--filesystem={HERE}", f"--filesystem={SYS}", "com.bambulab.BambuStudio",
                        "--slice", "0", "--load-settings", f"{mach};{proc}", "--load-filaments", str(fil),
                        "--outputdir", str(odir), "--export-3mf", f"{NAME}.gcode.3mf", str(src)],
                       cwd=WORK, stdout=lg, stderr=lg, timeout=900)
    r = json.load(open(odir / "result.json"))
    say(f"slice: return_code {r['return_code']} {r.get('error_string', '').strip()}")
    if r["return_code"] != 0:
        sys.exit(1)
    p = r["sliced_plates"][0]
    g = (odir / "plate_1.gcode").read_text()
    vol = float(g.split("; total filament volume [cm^3] : ")[1].split()[0])
    head = g[:400000]
    fid = head.split("; filament_settings_id = ")[1].splitlines()[0] if "; filament_settings_id = " in head else "?"
    bed = head.split("; curr_bed_type = ")[1].splitlines()[0] if "; curr_bed_type = " in head else "?"
    fails = 0
    say(f"time {p['total_predication'] / 60:.0f} min; filament {vol / 1000:.2f} cm³ = {vol / 1000 * 1.27:.1f} g PETG at "
        f"1.27 g/cm³; slicer warning: {p.get('warning_message') or 'none'}")
    say(f"settings read back from the G-code: filament {fid}; bed {bed}; layer "
        f"{head.split('; layer_height = ')[1].splitlines()[0]}; walls {head.split('; wall_loops = ')[1].splitlines()[0]}; "
        f"infill {head.split('; sparse_infill_density = ')[1].splitlines()[0]} "
        f"{head.split('; sparse_infill_pattern = ')[1].splitlines()[0]}; support {head.split('; enable_support = ')[1].splitlines()[0]}; "
        f"brim {head.split('; brim_type = ')[1].splitlines()[0]}")
    x2d = "X2D start gcode" in g
    fails += not x2d
    say(f"{'PASS' if x2d else 'FAIL'}  G-code contains 'X2D start gcode'")
    S = R1B["gcode_samples"](g)
    feats = {}
    for (lab, f), v in S.items():
        feats[f] = feats.get(f, 0) + len(v)
    sup = sum(v for f, v in feats.items() if "upport" in f)
    fails += sup > 0
    say(f"{'PASS' if sup == 0 else 'FAIL'}  support extrusion samples in the G-code: {sup} "
        f"(features: {', '.join(sorted(feats))})")
    # registration: the slicer may re-place/rotate the object
    placed = R1B["sliced_meshes"](odir / f"{NAME}.gcode.3mf")
    err, M, rot = register_any(m, T, placed)
    say(f"{'PASS' if err < 0.02 else 'FAIL'}  part registered to the as-sliced mesh: z-rotation {rot}°, mean surface "
        f"error {err:.3f} mm; print-up = +X (the X = {m.bounds[0][0]:.2f} profile face on the bed)")
    fails += err >= 0.02
    # every extrusion sample back in the R3 frame: nothing inside the wrist holes or camera slots
    allp = np.vstack(list(S.values()))
    q = trimesh.transform_points(allp, np.linalg.inv(M))
    BM = run_path(str(HERE / "build_minimal.py"))
    d = BM["frame"]()[0]
    for nm, pts, ax, rad in [("wrist hole", BM["wrist_screws"](), np.array([0, 0, 1.0]), BM["WRIST_HOLE_D"] / 2)] + \
                            [("camera slot", BM["camera_screws"](), d, BM["CAM_SCREW_D"] / 2)]:
        for c0 in pts:
            v = q - c0
            along = v @ ax
            radial = np.linalg.norm(v - np.outer(along, ax), axis=1)
            inside = (radial < rad - 0.25) & (np.abs(along) < 6)
            fails += inside.any()
            say(f"{'PASS' if not inside.any() else 'FAIL'}  {nm} at X={c0[0]:+.1f}: {int(inside.sum())} extrusion samples "
                f"inside Ø{2 * rad - 0.5:.1f} (bore clear)")
    if fails:
        say(f"NOT RELEASED: {fails} failing checks; the archive stays in {odir.relative_to(HERE)}")
    else:
        out.parent.mkdir(exist_ok=True)
        os.replace(odir / f"{NAME}.gcode.3mf", out)
        os.chmod(out, 0o444)
        say(f"archive {out.relative_to(HERE)} (read-only)")
    (HERE / "slice_minimal.txt").write_text("\n".join(LOG) + f"\n\n{'FAIL' if fails else 'PASS'}: {fails} failing checks\n")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
