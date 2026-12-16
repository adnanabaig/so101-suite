"""Optional single X2D plate with all seven Norma gripper parts, per-object overrides kept.

1. pack all parts on one plate and slice once with the body profile (resolved X2D preset)
2. add per-object overrides to the Bambu project (jaws: 6 walls; gear: 0.12 mm,
   100% infill, 3 walls) and slice that project again
3. verify the overrides reached the G-code (per-object layer heights / walls)
"""
import json, os, re, shutil, subprocess, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import slice_gripper as S          # noqa: E402

NAME = "N0_single_plate"
OVERRIDES = {"jaw_1": {"wall_loops": "6"}, "jaw_2": {"wall_loops": "6"},
             "gear": {"layer_height": "0.12", "sparse_infill_density": "100%", "sparse_infill_pattern": "zig-zag", "wall_loops": "3"}}


def add_overrides(src, dst):
    zin = zipfile.ZipFile(src); zout = zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == "Metadata/model_settings.config":
            s = data.decode()
            for obj in re.findall(r'<object id="\d+">.*?</object>', s, re.S):
                name = re.search(r'key="name" value="([^"]+)"', obj).group(1)
                if name in OVERRIDES:
                    head, rest = obj.split("\n", 1)
                    extra = "".join(f'\n    <metadata key="{k}" value="{v}"/>' for k, v in OVERRIDES[name].items())
                    s = s.replace(obj, head + extra + "\n" + rest)
            data = s.encode()
        zout.writestr(item, data)
    zout.close()


def run(project, odir, export, settings=True):
    os.makedirs(odir, exist_ok=True)
    cmd = ["flatpak", "run", f"--filesystem={S.PKG}", "com.bambulab.BambuStudio", "--slice", "0", "--outputdir", odir, "--export-3mf", export, project]
    subprocess.run(cmd, cwd=S.WORK, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1200)
    return json.load(open(os.path.join(odir, "result.json")))


def main():
    parts = S.designer_parts()
    path = S.write_plate(NAME, parts, gap=12.0, width=236.0)
    first = S.slice_plate(NAME, path, "body")                 # writes print/N0_single_plate_READY.3mf
    print("pass 1 (uniform body profile):", {k: first.get(k) for k in ("return_code", "minutes", "filament_g", "warning", "objects")})
    if first["return_code"] != 0:
        return
    base = os.path.join(S.OUT, f"{NAME}_READY.3mf")
    edited = os.path.join(S.WORK, f"{NAME}_overrides.3mf")
    add_overrides(base, edited)
    odir = os.path.join(S.WORK, NAME + "_pass2")
    r = run(edited, odir, f"{NAME}_overrides_READY.3mf")
    out = {"pass1": first, "pass2_return_code": r["return_code"], "pass2_error": r["error_string"].strip()}
    if r["return_code"] == 0:
        p = r["sliced_plates"][0]
        g = open(os.path.join(odir, "plate_1.gcode")).read()
        vol = float(g.split("; total filament volume [cm^3] : ")[1].split()[0])
        zs = sorted({round(float(z), 2) for z in re.findall(r"^; Z_HEIGHT: ([\d.]+)", g, re.M)})
        steps = sorted({round(b - a, 2) for a, b in zip(zs, zs[1:])})
        out.update(minutes=round(p["total_predication"] / 60), support_minutes=round(p["feature_type_times"].get("Support", 0) / 60),
                   filament_g=round(vol / 1000 * S.PLA_DENSITY, 1), warning=p.get("warning_message") or "none",
                   layer_count=len(zs), layer_steps_mm=steps[:8], top_z=zs[-1] if zs else None)
        shutil.move(os.path.join(odir, f"{NAME}_overrides_READY.3mf"), os.path.join(S.OUT, f"{NAME}_overrides_READY.3mf"))
    json.dump(out, open(os.path.join(S.OUT, "single-plate-report.json"), "w"), indent=2)
    print("pass 2 (per-object overrides):", {k: out.get(k) for k in ("pass2_return_code", "pass2_error", "minutes", "support_minutes", "filament_g", "warning", "layer_count", "layer_steps_mm")})


if __name__ == "__main__":
    main()
