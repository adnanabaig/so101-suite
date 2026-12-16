"""R1b slice prep for the Bambu X2D (headless CLI slice; nothing is sent to the printer).

Plate A: carrier (seat face down) + gear-side face (print-up +Y), supports from the build plate only, brim.
Plate B: D405 bracket (foot down), support off: its only overhang is the key-groove roof (3.3 mm bridge),
so this is a whole-part support blocker over the groove.
Profiles: the GUI's updated BBL system profiles (not the stale flatpak copy), with the X2D G-code
templates (start/end/layer/filament/timelapse) merged in, so the start G-code is X2D-specific.
Then the support toolpaths are read back from the G-code and mapped into each part's Norma frame to
check that no support touches a fit/datum surface. Writes print/ and slice_r1b.txt.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "norma-d405" / "scripts"))
import bambu_profiles  # noqa: E402

CAD = HERE / "cad"
OUT = Path(os.environ["SLICE_OUT"]) if os.environ.get("SLICE_OUT") else HERE / "print"
WORK = OUT / ".slicework" if os.environ.get("SLICE_OUT") else HERE / ".slicework"
BED = 256.0
MACHINE_PRESET = "Bambu Lab X2D 0.4 nozzle"
FILAMENT_PRESET = "Generic PETG @BBL X2D 0.4 nozzle"
SYS = Path.home() / ".var/app/com.bambulab.BambuStudio/config/BambuStudio/system/BBL"
PROCESS = dict(name="SO101 Norma R1b 0.20 4w", inherits="0.20mm Standard @BBL X2D",
               layer_height="0.2", initial_layer_print_height="0.2", wall_loops="4",
               sparse_infill_density="30%", sparse_infill_pattern="gyroid",
               top_shell_layers="5", bottom_shell_layers="4",
               enable_support="1", support_type="tree(auto)", support_style="tree_strong",
               support_threshold_angle="30", support_on_build_plate_only="1",
               support_object_xy_distance="0.6", brim_type="outer_only", brim_width="6", curr_bed_type="Textured PEI Plate", enable_prime_tower="0", print_sequence="by layer")
# name: (file, print-up in Norma coordinates)
PARTS = {"carrier": ("NormaR1b_base_carrier_L1pad.stl", (0, 0, -1)),
         "face": ("NormaR1b_base_gearside_face.stl", (0, 1, 0)),
         "bracket": ("NormaR1b_D405_bracket.stl", (-1, 0, 0))}
LOG = []


def say(s):
    print(s); LOG.append(s)


PLATES = {"A_carrier": (["carrier"], {}),
          # grid support drops straight down inside the pocket (no tree trunk routed past the split face)
          "B_face": (["face"], {"support_type": "normal(auto)", "support_style": "grid", "support_on_build_plate_only": "0",
                              "bridge_no_support": "1"}),   # Ø2.2/2.3 hole tops bridge; no support in pin/screw holes
          "C_bracket": (["bracket"], {"enable_support": "0"})}


def posed(names):
    """Parts rotated to print orientation, dropped on z = 0, laid out in a row; keeps the transform."""
    out, x = {}, 20.0
    for name in names:
        f, up = PARTS[name]
        m = trimesh.load(CAD / f)
        R = trimesh.geometry.align_vectors(np.asarray(up, float), [0, 0, 1.0])
        m2 = m.copy().apply_transform(R)
        t = np.array([x - m2.bounds[0, 0], BED / 2 - m2.bounds[:, 1].mean(), -m2.bounds[0, 2]])
        out[name] = (m, trimesh.transformations.translation_matrix(t) @ R)
        x += m2.extents[0] + 18.0
    return out


def write_3mf(plate, parts):
    scene = trimesh.Scene()
    for name, (m, T) in parts.items():
        mb = m.copy().apply_transform(T)
        c = mb.bounds.mean(axis=0); c[2] = mb.bounds[0, 2]
        mb.apply_translation(-c)
        scene.add_geometry(mb, node_name=name, geom_name=name, transform=trimesh.transformations.translation_matrix(c))
    OUT.mkdir(exist_ok=True)
    path = OUT / f"R1b_{plate}.3mf"
    scene.export(path)
    return path


def resolve(kind, name):
    d = json.load(open(SYS / kind / f"{name}.json"))
    base = resolve(kind, d["inherits"]) if d.get("inherits") else {}
    base.update({k: v for k, v in d.items() if k != "inherits"})
    return base


def write_profile(kind, name, out, overrides=None, rename=None):
    d = resolve(kind, name)
    if kind == "machine":
        for t in SYS.glob(f"machine/{name} template *_gcode.json"):
            g = json.load(open(t)); key = [k for k in g if k.endswith("_gcode")][0]
            d[key] = g[key]
    d.update(overrides or {})
    d["name"] = rename or name; d["from"] = "User" if overrides else "system"
    d.pop("inherits", None); d["instantiation"] = "true"
    json.dump(d, open(out, "w"), indent=1)
    return d


def slice_plate(plate, path, extra):
    WORK.mkdir(exist_ok=True)
    odir = WORK / plate; odir.mkdir(exist_ok=True)
    over = dict(PROCESS); over.update(extra); preset = over.pop("inherits"); name = over.pop("name")
    proc, mach, fil = WORK / f"process_{plate}.json", WORK / "machine.json", WORK / "filament.json"
    write_profile("process", preset, proc, overrides=over, rename=name)
    md = write_profile("machine", MACHINE_PRESET, mach)
    write_profile("filament", FILAMENT_PRESET, fil)
    assert "X2D start gcode" in md["machine_start_gcode"], "X2D start G-code template not merged"
    ready = f"R1b_{plate}.gcode.3mf"
    with open(WORK / f"slice_{plate}.log", "w") as lg:
        subprocess.run(["flatpak", "run", f"--filesystem={HERE}", f"--filesystem={OUT}", f"--filesystem={SYS}", "com.bambulab.BambuStudio",
                        "--slice", "0", "--load-settings", f"{mach};{proc}", "--load-filaments", str(fil),
                        "--outputdir", str(odir), "--export-3mf", ready, str(path)],
                       cwd=WORK, stdout=lg, stderr=lg, timeout=900)
    r = json.load(open(odir / "result.json"))
    return r, odir, ready


def gcode_samples(text, step=0.4):
    """Extrusion sample points by feature, with the Bambu object label (M624) when present."""
    x = y = z = 0.0; feat = ""; rel = True; pts = {}; lab = None
    for line in text.splitlines():
        if line.startswith("; FEATURE:"):
            feat = line[10:].strip(); continue
        if line.startswith("; start printing object, unique label id:"):
            lab = int(line.rsplit(":", 1)[1]); continue
        if line.startswith("; stop printing object"):
            lab = None; continue
        if line.startswith("M83"): rel = True
        elif line.startswith("M82"): rel = False
        c = line.split(";", 1)[0].strip()
        if not c: continue
        w = c.split()
        if w[0] not in ("G0", "G1", "G2", "G3"): continue
        a = {t[0]: float(t[1:]) for t in w[1:] if t[0] in "XYZEIJ" and len(t) > 1}
        nx, ny, nz = a.get("X", x), a.get("Y", y), a.get("Z", z)
        e = a.get("E", 0.0)
        if w[0] in ("G2", "G3") and e > 0 and rel:
            # true arc: centre (x+I, y+J); G2 clockwise, G3 counter-clockwise (a full circle if start == end)
            cx, cy = x + a.get("I", 0.0), y + a.get("J", 0.0)
            r0 = np.hypot(x - cx, y - cy)
            a0, a1 = np.arctan2(y - cy, x - cx), np.arctan2(ny - cy, nx - cx)
            if w[0] == "G3":
                sweep = (a1 - a0) % (2 * np.pi) or 2 * np.pi
            else:
                sweep = -((a0 - a1) % (2 * np.pi) or 2 * np.pi)
            n = max(1, int(abs(sweep) * r0 / step))
            t = a0 + sweep * np.linspace(0, 1, n + 1)[1:]
            pts.setdefault((lab, feat), []).append(np.c_[cx + r0 * np.cos(t), cy + r0 * np.sin(t), np.full(n, nz)])
        elif w[0] == "G1" and e > 0 and rel:
            L = np.hypot(nx - x, ny - y)
            n = max(1, int(L / step))
            s = np.linspace(0, 1, n + 1)[1:]
            pts.setdefault((lab, feat), []).append(np.c_[x + (nx - x) * s, y + (ny - y) * s, np.full(n, nz)])
        x, y, z = nx, ny, nz
    return {k: np.vstack(v) for k, v in pts.items()}


INFO_SURF = {"face": {"screw counterbore mouth rims z 18 / 17.53 (info)": lambda c, n: (n[:, 2] < -0.99) & (c[:, 2] < 18.05) & np.any(
                          [np.hypot(c[:, 0] - x, c[:, 1] - y) < 3.2 for x, y in ((11.8, 8.8), (11.8, -13.9), (52.5, 12.85), (52.0, -17.95))], 0),
                      "HX lateral wall y -15.11 (0.2 clearance, info)": lambda c, n: (n[:, 1] > 0.99) & (np.abs(c[:, 1] + 15.11) < 0.05),
                      "HX lateral wall y 10.03 (0.2 clearance, info)": lambda c, n: (n[:, 1] < -0.99) & (np.abs(c[:, 1] - 10.03) < 0.05)}}


# fit / datum surfaces that must stay support-free (Norma frame): (part, label, face selector)
def protected(name, m):
    c, n = m.triangles_center, m.face_normals
    if name == "face":
        sel = (np.abs(n[:, 2]) > 0.99) & (((c[:, 2] > 20.4) & (c[:, 2] < 20.7)) | ((c[:, 2] > 21.6) & (c[:, 2] < 21.9)))
        return {"motor-contact floor": sel, "split face z 25": (n[:, 2] > 0.99) & (np.abs(c[:, 2] - 25) < 0.05),
                **{f"pin bore ({x}, {y})": (np.hypot(c[:, 0] - x, c[:, 1] - y) < 1.2) & (c[:, 2] > 20.15)
                   for x, y in ((6.7, 11.7), (56.3, -17.95))},
                **{f"screw bore + head seat ({x}, {y})": ((np.hypot(c[:, 0] - x, c[:, 1] - y) < 2.2)
                                                          | ((c[:, 1] - y > 0) & (c[:, 1] - y < 3.0) & (np.abs(c[:, 0] - x) < 1.0)))
                   & (c[:, 2] > 18.02) & (c[:, 2] < 24.98)
                   for x, y in ((11.8, 8.8), (11.8, -13.9), (52.5, 12.85), (52.0, -17.95))}}

    if name == "carrier":
        return {"HX clamp pads z 53.57": (n[:, 2] < -0.99) & (np.abs(c[:, 2] - 53.57) < 0.05),
                "split face z 25": (n[:, 2] < -0.99) & (np.abs(c[:, 2] - 25) < 0.05),
                "L1 pad face": (n[:, 0] < -0.99) & (np.abs(c[:, 0] - 3.0) < 0.1) & (c[:, 1] > -14) & (c[:, 1] < 9),
                "L1 key": (c[:, 0] < 3.0) & (c[:, 1] > -6.6) & (c[:, 1] < 1.6) & (c[:, 2] > 25),
                "seat face z 62.78": (n[:, 2] > 0.99) & (np.abs(c[:, 2] - 62.78) < 0.05)}
    if name == "bracket":
        # key groove: faces within the groove envelope near the foot (pad face plane x = 3 in Norma)
        return {"key groove": (c[:, 0] > 0.0) & (c[:, 0] < 3.05) & (np.abs(c[:, 1] + 2.5) < 4.5) & (n[:, 0] < 0.9)}
    return {}


def near_dist(m, q, chunk=3000):
    """|distance| from q to the mesh surface, only for points within 1 mm of the bbox (others: inf)."""
    d = np.full(len(q), np.inf)
    inb = np.all((q > m.bounds[0] - 1.0) & (q < m.bounds[1] + 1.0), axis=1)
    idx = np.where(inb)[0]
    tri = np.full(len(q), -1)
    for i in range(0, len(idx), chunk):
        j = idx[i:i + chunk]
        _, dd, tt = trimesh.proximity.closest_point(m, q[j])
        d[j] = dd; tri[j] = tt
    return d, tri


def sliced_meshes(gcode3mf):
    """Object meshes as placed by the slicer (item ∘ component transforms), in bed coordinates."""
    import re
    import zipfile
    z = zipfile.ZipFile(gcode3mf)
    top = z.read("3D/3dmodel.model").decode()
    num = lambda t: np.array([float(v) for v in t.split()])
    def mat(t):
        a = num(t); M = np.eye(4); M[:3, :3] = a[:9].reshape(3, 3).T; M[:3, 3] = a[9:12]; return M
    objs = {}
    for name in z.namelist():
        if name.startswith("3D/Objects/") and name.endswith(".model"):
            x = z.read(name).decode()
            for m in re.finditer(r'<object id="(\d+)"[^>]*>(.*?)</object>', x, re.S):
                V = np.array([[float(a) for a in v] for v in re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', m.group(2))])
                F = np.array([[int(a) for a in t] for t in re.findall(r'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)"', m.group(2))])
                if len(V):
                    objs[(name, m.group(1))] = (V, F)
    out = []
    for m in re.finditer(r'<object id="(\d+)"[^>]*>(.*?)</object>', top, re.S):
        comps = re.findall(r'<component [^>]*p:path="([^"]+)"[^>]*objectid="(\d+)"[^>]*transform="([^"]+)"', m.group(2))
        meshes = []
        for path, oid, tr in comps[:1]:          # the normal part only (later components: blockers/modifiers)
            V, F = objs[(path.lstrip("/"), oid)]
            meshes.append(trimesh.Trimesh(V, F, process=False).apply_transform(mat(tr)))
        if meshes:
            item = re.search(rf'<item [^>]*objectid="{m.group(1)}"[^>]*transform="([^"]+)"', top)
            if item is None:
                item = re.search(rf'<item [^>]*transform="([^"]+)"[^>]*objectid="{m.group(1)}"', top)
            mm = trimesh.util.concatenate(meshes).apply_transform(mat(item.group(1)))
            out.append(mm)
    return out


def register(m, T, placed):
    """Norma -> bed transform for part m (posed by T), matched to one of the slicer-placed meshes."""
    mb = m.copy().apply_transform(T)
    cand = min(placed, key=lambda q: abs(abs(q.volume) - mb.volume))
    pts = cand.sample(3000, seed=1) if hasattr(cand, "sample") else cand.vertices
    best = None
    for k in range(4):
        Rz = trimesh.transformations.rotation_matrix(np.pi / 2 * k, [0, 0, 1])
        M = Rz @ T
        mm = m.copy().apply_transform(M)
        sh = np.r_[(cand.bounds[0, :2] + cand.bounds[1, :2]) / 2 - (mm.bounds[0, :2] + mm.bounds[1, :2]) / 2,
                   cand.bounds[0, 2] - mm.bounds[0, 2]]
        M = trimesh.transformations.translation_matrix(sh) @ M
        mm.apply_translation(sh)
        err = np.abs(trimesh.proximity.closest_point(mm, pts[::10])[1]).mean()
        if best is None or err < best[0]:
            best = (err, M, 90 * k)
    return best


# support blockers (Norma frame): (x, y, radius, z0, z1) — the face's pin and screw holes, horizontal in print
FACE_BLOCKERS = [(6.7, 11.7, 1.6, 19.5, 26.0), (56.3, -17.95, 1.6, 19.5, 26.0),
                 (11.8, 8.8, 2.6, 10.0, 26.0), (11.8, -13.9, 2.6, 10.0, 26.0),
                 (52.5, 12.85, 2.6, 10.0, 26.0), (52.0, -17.95, 2.6, 10.0, 26.0)]


def add_blockers(src, out, M, cyls):
    """Copy a sliced Bambu project and add support_blocker parts (cylinders given in the Norma frame;
    M maps Norma -> bed). Drops the stale G-code so the CLI re-slices."""
    import re
    import uuid
    import zipfile
    zin = zipfile.ZipFile(src); files = {n: zin.read(n) for n in zin.namelist()}
    top = files["3D/3dmodel.model"].decode()
    a = [float(v) for v in re.search(r'<item [^>]*transform="([^"]+)"', top).group(1).split()]
    I = np.eye(4); I[:3, :3] = np.array(a[:9]).reshape(3, 3).T; I[:3, 3] = a[9:12]
    L = np.linalg.inv(I) @ M                                    # Norma -> object-local
    obj = files["3D/Objects/object_1.model"].decode(); cfg = files["Metadata/model_settings.config"].decode()
    oid0 = max(int(i) for i in re.findall(r'<object id="(\d+)"', obj)) + 1
    pid0 = max(int(i) for i in re.findall(r'<part id="(\d+)"', cfg)) + 1
    add_obj = add_comp = add_part = ""
    for k, (x, y, r, z0, z1) in enumerate(cyls):
        c = trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=32).apply_translation((x, y, (z0 + z1) / 2))
        c.apply_transform(L)
        oid = oid0 + k
        vs = "".join(f'     <vertex x="{v[0]:.5f}" y="{v[1]:.5f}" z="{v[2]:.5f}"/>\n' for v in c.vertices)
        ts = "".join(f'     <triangle v1="{f[0]}" v2="{f[1]}" v3="{f[2]}"/>\n' for f in c.faces)
        add_obj += (f'  <object id="{oid}" p:UUID="{uuid.uuid4()}" type="model">\n   <mesh>\n    <vertices>\n{vs}    </vertices>\n'
                    f'    <triangles>\n{ts}    </triangles>\n   </mesh>\n  </object>\n')
        add_comp += (f'    <component p:path="/3D/Objects/object_1.model" objectid="{oid}" p:UUID="{uuid.uuid4()}" '
                     f'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n')
        add_part += (f'    <part id="{pid0 + k}" subtype="support_blocker">\n      <metadata key="name" value="blocker_hole_{x}_{y}"/>\n'
                     f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                     f'      <mesh_stat face_count="{len(c.faces)}" edges_fixed="0" degenerate_facets="0" facets_removed="0" '
                     f'facets_reversed="0" backwards_edges="0"/>\n    </part>\n')
    obj = obj.replace(" </resources>", add_obj + " </resources>", 1)
    top = top.replace("   </components>", add_comp + "   </components>", 1)
    cfg = cfg.replace("    </part>\n  </object>", "    </part>\n" + add_part + "  </object>", 1)
    files["3D/Objects/object_1.model"] = obj.encode(); files["3D/3dmodel.model"] = top.encode()
    files["Metadata/model_settings.config"] = cfg.encode()
    for n in list(files):
        if n.startswith("Metadata/plate_1.gcode") or n == "Metadata/slice_info.config":
            files.pop(n)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)


def check_plate(plate, parts, odir):
    g = (odir / "plate_1.gcode").read_text()
    head = g[:400000]
    vol = float(g.split("; total filament volume [cm^3] : ")[1].split()[0])
    x2d = "X2D start gcode" in g
    S = gcode_samples(g)
    issup = lambda k: "upport" in k[1]
    allsup = sum(len(v) for k, v in S.items() if issup(k))
    say(f"   X2D start G-code present: {x2d}; filament: {head.split('; filament_settings_id = ')[1].splitlines()[0] if '; filament_settings_id = ' in head else '?'}; "
        f"support samples {allsup}")
    placed = sliced_meshes(odir / f"R1b_{plate}.gcode.3mf")
    fails = 0
    for name, (m, T) in parts.items():
        err, M, rot = register(m, T, placed)
        Ti = np.linalg.inv(M)
        # every support sample on the plate (not only this label's) is tested against this part
        sup = np.vstack([v for k, v in S.items() if issup(k)]) if allsup else np.zeros((0, 3))
        q = trimesh.transform_points(sup, Ti) if len(sup) else np.zeros((0, 3))
        d, tri = near_dist(m, q) if len(q) else (np.zeros(0), np.zeros(0, int))
        touch = (d < 0.3) & (sup[:, 2] > 0.45) if len(q) else np.zeros(0, bool)
        say(f"   {name}: registered to the as-sliced mesh (z-rotation {rot}°, mean surface error {err:.3f} mm); "
            f"support samples within 0.3 mm of the part {int(touch.sum())}")
        # contact = support closer than the slicer's own gaps (top/bottom z gap 0.2, xy gap 0.35): < 0.3 mm
        for lbl, sel in protected(name, m).items():
            onsel = sel[tri] if len(tri) else np.zeros(0, bool)
            onsel &= (tri >= 0) & (sup[:, 2] > 0.45) if len(tri) else onsel
            dmin = d[onsel].min() if onsel.any() else np.inf
            hit = onsel & (d < 0.3)
            fails += int(hit.any())
            say(f"      {'FAIL' if hit.any() else 'PASS'}  support contact (< 0.3 mm) on {lbl}: {int(hit.sum())} samples; "
                f"nearest support {dmin:.2f} mm" + (f" near {np.round(q[hit].mean(0), 1).tolist()}" if hit.any() else ""))
        for lbl, f_ in INFO_SURF.get(name, {}).items():
            sel = f_(m.triangles_center, m.face_normals)
            onsel = sel[tri] & (tri >= 0) & (sup[:, 2] > 0.45) & (d < 0.3) if len(tri) else np.zeros(0, bool)
            say(f"      INFO  support contact on {lbl}: {int(onsel.sum())} samples (scar on a clearance wall, not a datum)")
        if touch.any():
            uniq, cnt = np.unique(np.round(q[touch] / 2) * 2, axis=0, return_counts=True)
            say(f"      support contact cells (Norma, 2 mm, most first): {uniq[np.argsort(-cnt)[:6]].tolist()}")
    return fails


# released by the lead (14:3x): never rewrite these archives
FROZEN = {"A_carrier", "B_face", "C_bracket"}   # all pinned 2026-12-09; re-slice only with SLICE_OUT=<scratch>


def main():
    fails = 0
    only = sys.argv[1:] or [k for k in PLATES if k not in FROZEN]
    for plate in only:
        names, extra = PLATES[plate]
        if plate in FROZEN and os.environ.get("SLICE_OUT"):
            pass
        elif plate in FROZEN:
            raise SystemExit(f"{plate} is frozen; set SLICE_OUT=<scratch dir> to re-slice it elsewhere")
        parts = posed(names)
        path = write_3mf(plate, parts)
        r, odir, ready = slice_plate(plate, path, extra)
        say(f"\n== plate {plate}: {', '.join(names)}; return_code {r['return_code']} {r.get('error_string', '').strip()}")
        if r["return_code"] != 0:
            fails += 1; continue
        p = r["sliced_plates"][0]
        g = (odir / "plate_1.gcode").read_text()
        vol = float(g.split("; total filament volume [cm^3] : ")[1].split()[0])
        say(f"   {round(p['total_predication'] / 60)} min (support {round(p['feature_type_times'].get('Support', 0) / 60)} min), "
            f"{vol / 1000 * 1.27:.0f} g PETG at 1.27 g/cm³ (slicer volume {vol / 1000:.1f} cm³), warning: {p.get('warning_message') or 'none'}")
        if plate == "B_face":
            # second pass: the same project with support blockers along the pin/screw holes
            os.replace(odir / ready, OUT / ready)
            placed = sliced_meshes(OUT / ready)
            _, M, _ = register(*parts["face"], placed)
            src = OUT / f"R1b_{plate}_blockers_input.3mf"
            add_blockers(OUT / ready, src, M, FACE_BLOCKERS)
            r, odir, ready = slice_plate(plate, src, extra)
            say(f"   + {len(FACE_BLOCKERS)} support blockers on the face holes, re-sliced: return_code {r['return_code']} "
                f"{r.get('error_string', '').strip()}")
            if r["return_code"] != 0:
                fails += 1; continue
            p = r["sliced_plates"][0]
            g = (odir / "plate_1.gcode").read_text()
            vol = float(g.split("; total filament volume [cm^3] : ")[1].split()[0])
            say(f"   {round(p['total_predication'] / 60)} min (support {round(p['feature_type_times'].get('Support', 0) / 60)} min), "
                f"{vol / 1000 * 1.27:.0f} g PETG (slicer volume {vol / 1000:.1f} cm³), warning: {p.get('warning_message') or 'none'}")
        fails += check_plate(plate, parts, odir)
        os.replace(odir / ready, OUT / ready)
    (OUT / "slice_r1b.txt" if os.environ.get("SLICE_OUT") else HERE / f"slice_r1b_{'_'.join(only)}.txt").write_text("\n".join(LOG) + "\n")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
