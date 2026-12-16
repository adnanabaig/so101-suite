"""Gripper-only Norma pgripper plates for the Bambu X2D (headless slice, nothing sent to the printer).

Part orientations are the designer's, taken from upstream STL/print/basic.3mf
(an A1 project). The designer's A1 process settings are NOT reused: X2D
profiles below. The designer's per-object override of 6 walls on the jaws is kept.

  N1_body: base, 2x base shield, wiring bracket (4 walls, as the upstream README advises)
  N2_jaws: 2x jaw (6 walls: the designer's per-object override)
  N3_gear: gear (solid; it is the only drive part)

Usage: python slice_gripper.py
"""
import json
import os
import subprocess
import sys
import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bambu_profiles  # noqa: E402

PKG = os.path.dirname(HERE)
UP = os.path.join(PKG, "upstream-norma")
OUT = os.path.join(PKG, "print")
WORK = os.path.join(PKG, ".slicework")
BED, PLA_DENSITY = 256.0, 1.24
MACHINE_PRESET = "Bambu Lab X2D 0.4 nozzle"
FILAMENT_PRESET = "Generic PLA @BBL X2D 0.4 nozzle"

# node ids in upstream basic.3mf (checked by volume/extents against STEP/individual)
DESIGNER_NODES = {"base": "17", "jaw_1": "1", "jaw_2": "3", "shield_1": "15", "shield_2": "13",
                  "wiring_bracket": "19", "gear": "11"}
# Overrides applied on top of the fully resolved X2D system preset named in "inherits"
BASE = {"enable_support": "1", "support_type": "tree(auto)", "support_threshold_angle": "30",
        "brim_type": "auto_brim", "enable_prime_tower": "0", "print_sequence": "by layer"}
PROCESS = {
    "body": dict(BASE, name="SO101 Norma body 0.20 4w", inherits="0.20mm Standard @BBL X2D",
                 layer_height="0.2", initial_layer_print_height="0.2", wall_loops="4",
                 sparse_infill_density="30%", sparse_infill_pattern="gyroid",
                 top_shell_layers="5", bottom_shell_layers="4"),
    "jaws": dict(BASE, name="SO101 Norma jaws 0.20 6w", inherits="0.20mm Standard @BBL X2D",
                 layer_height="0.2", initial_layer_print_height="0.2", wall_loops="6",
                 sparse_infill_density="30%", sparse_infill_pattern="gyroid",
                 top_shell_layers="5", bottom_shell_layers="4"),
    "gear": dict(BASE, name="SO101 Norma gear 0.12 solid", inherits="0.12mm High Quality @BBL X2D",
                 layer_height="0.12", initial_layer_print_height="0.2", wall_loops="3",
                 sparse_infill_density="100%", sparse_infill_pattern="zig-zag"),
}
PLATES = {"N1_body": ("body", ["base", "shield_1", "shield_2", "wiring_bracket"]),
          "N2_jaws": ("jaws", ["jaw_1", "jaw_2"]),
          "N3_gear": ("gear", ["gear"])}


def designer_parts():
    s = trimesh.load(os.path.join(UP, "STL", "print", "basic.3mf"))
    out = {}
    for name, node in DESIGNER_NODES.items():
        T, g = s.graph[node]
        m = s.geometry[g].copy(); m.apply_transform(T)
        m.apply_translation(-m.bounds[0])
        assert m.is_watertight, name
        out[name] = m
    return out


def write_plate(plate, parts, gap=15.0, width=230.0):
    items = sorted(parts.items(), key=lambda p: -p[1].extents[1])
    x = y = row = 0.0
    for _, t in items:
        if x > 0 and x + t.extents[0] > width:
            x, y, row = 0.0, y + row + gap, 0.0
        t.apply_translation([x, y, 0]); x += t.extents[0] + gap; row = max(row, t.extents[1])
    lo = np.min([t.bounds[0] for _, t in items], axis=0); hi = np.max([t.bounds[1] for _, t in items], axis=0)
    shift = [BED / 2 - (lo[0] + hi[0]) / 2, BED / 2 - (lo[1] + hi[1]) / 2, 0]
    scene = trimesh.Scene()
    os.makedirs(os.path.join(OUT, "stl"), exist_ok=True)
    for name, t in items:
        t.apply_translation(shift)
        t.export(os.path.join(OUT, "stl", f"{name}.stl"))
        c = t.bounds.mean(axis=0); c[2] = t.bounds[0][2]
        t.apply_translation(-c)
        scene.add_geometry(t, node_name=name, geom_name=name, transform=trimesh.transformations.translation_matrix(c))
    path = os.path.join(OUT, f"{plate}.3mf"); scene.export(path)
    return path


def slice_plate(plate, path, profile):
    odir = os.path.join(WORK, plate); os.makedirs(odir, exist_ok=True)
    over = dict(PROCESS[profile]); preset = over.pop("inherits"); name = over.pop("name")
    proc = os.path.join(WORK, f"process_{profile}.json")
    bambu_profiles.write_resolved("process", preset, proc, overrides=over, rename=name)
    machine = os.path.join(WORK, "machine_resolved.json")
    bambu_profiles.write_resolved("machine", MACHINE_PRESET, machine)
    filament = os.path.join(WORK, "filament_resolved.json")
    bambu_profiles.write_resolved("filament", FILAMENT_PRESET, filament)
    ready = f"{plate}_READY.3mf"
    subprocess.run(["flatpak", "run", f"--filesystem={PKG}", "com.bambulab.BambuStudio", "--arrange", "1",
                    "--slice", "0", "--load-settings", f"{machine};{proc}", "--load-filaments", filament,
                    "--outputdir", odir, "--export-3mf", ready, path],
                   cwd=WORK, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=900)
    r = json.load(open(os.path.join(odir, "result.json")))
    res = {"return_code": r["return_code"], "error": r["error_string"].strip(), "profile": PROCESS[profile]["name"]}
    if r["return_code"] == 0:
        p = r["sliced_plates"][0]
        g = open(os.path.join(odir, "plate_1.gcode")).read(200000)
        vol_mm3 = float(g.split("; total filament volume [cm^3] : ")[1].split()[0])
        res.update(minutes=round(p["total_predication"] / 60), support_minutes=round(p["feature_type_times"].get("Support", 0) / 60),
                   warning=p.get("warning_message") or "none", filament_g=round(vol_mm3 / 1000 * PLA_DENSITY, 1),
                   objects=[o["name"] for o in p.get("objects", [])])
        os.replace(os.path.join(odir, ready), os.path.join(OUT, ready))
    return res


def main():
    os.makedirs(WORK, exist_ok=True)
    parts = designer_parts()
    report = {}
    for plate, (profile, names) in PLATES.items():
        res = slice_plate(plate, write_plate(plate, {n: parts[n] for n in names}), profile)
        res["part_solid_cm3"] = {n: round(parts[n].volume / 1000, 2) for n in names}
        report[plate] = res
        print(f"{plate:8s} rc={res['return_code']} {res.get('minutes', '-')} min, support {res.get('support_minutes', '-')} min, "
              f"filament {res.get('filament_g', '-')} g (slicer est.), objects {res.get('objects')}, warn: {str(res.get('warning', res['error']))[:80]}")
    json.dump({"printer": "Bambu Lab X2D, 0.4 mm nozzle profile", "filament": "Generic PLA @BBL X2D 0.4 nozzle",
               "orientation_source": "upstream STL/print/basic.3mf (designer)", "profiles": PROCESS, "plates": report},
              open(os.path.join(OUT, "slice-report.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
