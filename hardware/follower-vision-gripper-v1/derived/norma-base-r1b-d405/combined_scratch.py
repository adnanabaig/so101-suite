"""Scratch candidate: all three frozen R1b parts on one X2D bed (operator request). Never writes print/.

Per-object settings in the Bambu project: carrier = plate default (tree_strong, from the build plate only);
face = grid, supports on the part allowed, bridges unsupported + the 6 hole blockers (as frozen plate B);
bracket = support off (as frozen plate C). Then the frozen G-code checks plus cross-part checks.
Writes print-combined-scratch/ and print-combined-scratch/combined_check.txt.
"""
import os
import re
import sys
import uuid
import zipfile
from pathlib import Path
from runpy import run_path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
SCR = HERE / "print-combined-scratch"
SCR.mkdir(exist_ok=True)
os.environ["SLICE_OUT"] = str(SCR)
S = run_path(str(HERE / "slice_r1b.py"), run_name="combined")
assert Path(S["OUT"]).resolve() == SCR.resolve()
LOG = S["LOG"]; say = S["say"]
PLATE = "combined"
OBJ_SETTINGS = {"face": {"support_type": "normal(auto)", "support_style": "grid", "support_on_build_plate_only": "0",
                         "bridge_no_support": "1"},
                "bracket": {"enable_support": "0"}}


def project_edit(src, out, regs):
    """Per-object settings + face blockers into a sliced Bambu project. regs: name -> Norma->bed matrix."""
    z = zipfile.ZipFile(src); files = {n: z.read(n) for n in z.namelist()}
    top = files["3D/3dmodel.model"].decode(); cfg = files["Metadata/model_settings.config"].decode()
    num = lambda t: np.array([float(v) for v in t.split()])
    def mat(t):
        a = num(t); M = np.eye(4); M[:3, :3] = a[:9].reshape(3, 3).T; M[:3, 3] = a[9:12]; return M
    names = dict(re.findall(r'<object id="(\d+)">\s*<metadata key="name" value="([^"]+)"/>', cfg))
    oid_of = {v: k for k, v in names.items()}
    pid = max(int(i) for i in re.findall(r'<part id="(\d+)"', cfg)) + 1
    for name, keys in OBJ_SETTINGS.items():
        oid = oid_of[name]
        md = "".join(f'    <metadata key="{k}" value="{v}"/>\n' for k, v in keys.items())
        cfg = re.sub(rf'(<object id="{oid}">\s*<metadata key="name" value="{name}"/>\n)', rf'\g<1>{md}', cfg, count=1)
    # face blockers
    oid = oid_of["face"]
    objblk = re.search(rf'<object id="{oid}"[^>]*>(.*?)</object>', top, re.S).group(1)
    path, cid, ctr = re.search(r'<component [^>]*p:path="([^"]+)"[^>]*objectid="(\d+)"[^>]*transform="([^"]+)"', objblk).groups()
    item = re.search(rf'<item [^>]*objectid="{oid}"[^>]*transform="([^"]+)"', top).group(1)
    L = np.linalg.inv(mat(item)) @ regs["face"]          # Norma -> object frame (component frames are identity)
    fpath = path.lstrip("/"); obj = files[fpath].decode()
    nid = max(int(i) for i in re.findall(r'<object id="(\d+)"', obj) + re.findall(r'<object id="(\d+)"', top)) + 1
    add_obj = add_comp = add_part = ""
    for k, (x, y, r, z0, z1) in enumerate(S["FACE_BLOCKERS"]):
        c = trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=32).apply_translation((x, y, (z0 + z1) / 2))
        c.apply_transform(L)
        vs = "".join(f'     <vertex x="{v[0]:.5f}" y="{v[1]:.5f}" z="{v[2]:.5f}"/>\n' for v in c.vertices)
        ts = "".join(f'     <triangle v1="{f[0]}" v2="{f[1]}" v3="{f[2]}"/>\n' for f in c.faces)
        add_obj += (f'  <object id="{nid + k}" p:UUID="{uuid.uuid4()}" type="model">\n   <mesh>\n    <vertices>\n{vs}    </vertices>\n'
                    f'    <triangles>\n{ts}    </triangles>\n   </mesh>\n  </object>\n')
        add_comp += (f'    <component p:path="{path}" objectid="{nid + k}" p:UUID="{uuid.uuid4()}" '
                     f'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n')
        add_part += (f'    <part id="{pid + k}" subtype="support_blocker">\n      <metadata key="name" value="blocker_hole_{x}_{y}"/>\n'
                     f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                     f'      <mesh_stat face_count="{len(c.faces)}" edges_fixed="0" degenerate_facets="0" facets_removed="0" '
                     f'facets_reversed="0" backwards_edges="0"/>\n    </part>\n')
    assert np.allclose(num(ctr), num("1 0 0 0 1 0 0 0 1 0 0 0")), "face component transform not identity"
    files[fpath] = obj.replace(" </resources>", add_obj + " </resources>", 1).encode()
    top = re.sub(rf'(<object id="{oid}"[^>]*>\s*<components>\n(?:.*\n)*?)(   </components>)',
                 lambda m: m.group(1) + add_comp + m.group(2), top, count=1)
    cfg = re.sub(rf'(<object id="{oid}">(?:.*\n)*?)(  </object>)', lambda m: m.group(1) + add_part + m.group(2), cfg, count=1)
    files["3D/3dmodel.model"] = top.encode(); files["Metadata/model_settings.config"] = cfg.encode()
    for n in list(files):
        if n.startswith("Metadata/plate_1.gcode") or n == "Metadata/slice_info.config":
            files.pop(n)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zz:
        for n, b in files.items():
            zz.writestr(n, b)
    return cfg


def header(g, key):
    m = re.search(rf"^; {re.escape(key)} = (.*)$", g, re.M)
    return m.group(1).strip() if m else None


def main():
    names = ["carrier", "face", "bracket"]
    parts = S["posed"](names)
    path = S["write_3mf"](PLATE, parts)
    r, odir, ready = S["slice_plate"](PLATE, path, {})
    assert r["return_code"] == 0, r
    first = SCR / f"R1b_{PLATE}_pass1.gcode.3mf"; os.replace(odir / ready, first)
    placed = S["sliced_meshes"](first)
    regs = {n: S["register"](*parts[n], placed)[1] for n in names}
    src = SCR / f"R1b_{PLATE}_objsettings_blockers_input.3mf"
    cfg = project_edit(first, src, regs)
    say(f"per-object settings written: {OBJ_SETTINGS}; face blockers {len(S['FACE_BLOCKERS'])}")
    r, odir, ready = S["slice_plate"](PLATE, src, {})
    say(f"\n== combined plate: return_code {r['return_code']} {r.get('error_string', '').strip()}")
    if r["return_code"] != 0:
        (SCR / "combined_check.txt").write_text("\n".join(LOG) + "\n"); sys.exit(1)
    p = r["sliced_plates"][0]
    g = (odir / "plate_1.gcode").read_text()
    vol = float(g.split("; total filament volume [cm^3] : ")[1].split()[0])
    say(f"   {round(p['total_predication'] / 60)} min (support {round(p['feature_type_times'].get('Support', 0) / 60)} min), "
        f"{vol / 1000 * 1.27:.0f} g PETG (slicer volume {vol / 1000:.1f} cm³), warning: {p.get('warning_message') or 'none'}")
    for k in ("printer_settings_id", "filament_settings_id", "print_settings_id", "curr_bed_type", "layer_height", "wall_loops",
              "sparse_infill_density", "support_style", "support_on_build_plate_only", "brim_type", "brim_width"):
        say(f"   preset {k} = {header(g, k)}")
    say(f"   X2D start G-code: {'X2D start gcode' in g}")
    fails = S["check_plate"](PLATE, parts, odir)
    os.replace(odir / ready, SCR / ready)
    # --- cross-part checks ---------------------------------------------------------------------------------
    placed = S["sliced_meshes"](SCR / ready)
    regs = {}
    for n in names:
        err, M, rot = S["register"](*parts[n], placed)
        regs[n] = M
    bed = {n: parts[n][0].copy().apply_transform(regs[n]) for n in names}
    smp = S["gcode_samples"](g)
    sup = np.vstack([v for k, v in smp.items() if "upport" in k[1]])
    brim = np.vstack([v for k, v in smp.items() if k[1] == "Brim"]) if any(k[1] == "Brim" for k in smp) else np.zeros((0, 3))
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            pa = bed[a].section([0, 0, 1], [0, 0, 0.1]); pb = bed[b].section([0, 0, 1], [0, 0, 0.1])
            from shapely.geometry import Polygon
            from shapely.ops import unary_union
            ga = unary_union([Polygon(e[:, :2]).buffer(0) for e in pa.discrete])
            gb = unary_union([Polygon(e[:, :2]).buffer(0) for e in pb.discrete])
            dfoot = ga.distance(gb)
            dhull = Polygon(bed[a].vertices[:, :2]).convex_hull.distance(Polygon(bed[b].vertices[:, :2]).convex_hull)
            fails += int(dhull <= 1.0)
            say(f"   {'PASS' if dhull > 1.0 else 'FAIL'}  spacing {a}/{b}: first-layer footprints {dfoot:.1f} mm apart, "
                f"plan-view hulls {dhull:.1f} mm apart (brims {'separate' if dfoot >= 13 else 'may merge'})")
    for n in names:
        q = trimesh.transform_points(sup, np.linalg.inv(regs[n]))
        d, tri = S["near_dist"](parts[n][0], q)
        # support samples inside this part's plan hull that touch it come from its own overhangs; count samples
        # touching it that are farther than 2 mm from its hull? simpler: any support penetrating the part body
        inside = parts[n][0].contains(q[np.isfinite(d) & (d < 2.0)]) if np.isfinite(d).any() else np.zeros(0, bool)
        fails += int(inside.sum() > 0)
        say(f"   {'PASS' if inside.sum() == 0 else 'FAIL'}  no support extruded inside {n}: {int(inside.sum())} samples")
    # per-object settings honoured: bracket has no support within 1 mm, face has grid support in its pocket
    db, _ = S["near_dist"](parts["bracket"][0], trimesh.transform_points(sup, np.linalg.inv(regs["bracket"])))
    fails += int((db < 1.0).sum() > 0)
    say(f"   {'PASS' if (db < 1.0).sum() == 0 else 'FAIL'}  bracket support off honoured: {int((db < 1.0).sum())} support samples within 1 mm")
    qf = trimesh.transform_points(sup, np.linalg.inv(regs["face"]))
    inpocket = (qf[:, 0] > 27) & (qf[:, 0] < 42) & (qf[:, 1] > -15.2) & (qf[:, 1] < 10.1) & (qf[:, 2] > 20.6) & (qf[:, 2] < 25)
    say(f"   INFO  face pocket support samples {int(inpocket.sum())} (the ceiling at y 10.03 needs support, as in frozen B)")
    (SCR / "combined_check.txt").write_text("\n".join(LOG) + "\n")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
