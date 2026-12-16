"""Master CAD assembly, follower tool stack, revision A (assembles existing geometry; no new design).

Frame: the pinned upstream Norma `Gripper.stp` frame (mm). Roll / horn axis is the line x = 24.8, y = -2.5;
the wrist-roll horn face is the plane z = 62.78 (the base's top face); the tool points -z; jaws slide along y.

Contents (labels in the STEP tree):
  NORMA_printed/      upstream printed parts, unmodified, jaws at the upstream (open) position
  NORMA_hardware/     upstream servo, servo horn, idler horn and screws (camera-board screws omitted)
  D405_ADAPTER_DRAFT  report 008 draft, unchanged (derived/norma-d405/cad/D405_adapter_norma_DRAFT.step)
  REF_D405_envelope   42 x 42 x 23 mm datasheet box at the draft pose
  REF_USBC_plug_-y/+y ASSUMED generic plug envelopes (32 x 9 x 14 mm), from build_d405_norma.usb_plug
  REF_horn_face_datum 0.2 mm datum disc on the horn face (diameter is NOT a horn dimension)
  REF_wrist_link      MuJoCo visual meshes of the 'wrist' body (motor 5 + wrist_roll_pitch), faceted,
                      at the recorded rest wrist_roll and NOMINAL horn indexing PHI_NOM (unset on the rig)
Omitted from upstream: CameraMount_square32mm, UVC_Camera and its 4 tapping screws (replaced by the adapter).

Outputs: cad/tool_stack_master_revA.step, exports/<part>.stl and .3mf (from the re-imported master),
master-build-report.json.  Usage (3d-prints venv): python build_master.py
"""
import hashlib, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REV = os.path.dirname(HERE)
PKG = os.path.abspath(os.path.join(REV, "..", "..", "norma-d405"))
sys.path.insert(0, os.path.join(PKG, "scripts"))
import build_d405_norma as N  # noqa: E402
import check_norma as C       # noqa: E402
from build123d import Compound, Cylinder, Location, Color, Solid, import_step, export_step, export_stl  # noqa: E402

PHI_NOM = 0.0   # nominal horn indexing for the reference wrist placement; NOT a chosen value
OMIT = {"CameraMount_square32mm", "UVC_Camera"}
PRINTED = {"Gripper_Base", "Gripper_Gear", "Gripper_Jaw", "Gripper_Base_Shield", "Wiring_bracket"}
COL = {"printed": Color(0.93, 0.93, 0.9), "hw": Color(0.35, 0.35, 0.38), "adapter": Color(0.95, 0.55, 0.1),
       "d405": Color(0.15, 0.15, 0.15), "plug": Color(0.2, 0.45, 0.9), "datum": Color(0.9, 0.1, 0.1),
       "wrist": Color(0.55, 0.7, 0.55)}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def tag(shape, label, col):
    shape.label, shape.color = label, COL[col]
    return shape


def faceted_solid(V, F):
    """Triangle mesh -> sewn OCCT shell/solid (reference geometry only)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
    from OCP.gp import gp_Pnt
    from OCP.TopoDS import TopoDS
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer
    sew = BRepBuilderAPI_Sewing(1e-3)
    for a, b, c in F:
        P = [V[a], V[b], V[c]]
        if np.linalg.norm(np.cross(P[1] - P[0], P[2] - P[0])) < 1e-9:
            continue
        poly = BRepBuilderAPI_MakePolygon(*[gp_Pnt(*map(float, p)) for p in P], True)
        sew.Add(BRepBuilderAPI_MakeFace(poly.Wire(), True).Face())
    sew.Perform()
    shp = sew.SewedShape()
    ex = TopExp_Explorer(shp, TopAbs_SHELL)
    shells = []
    while ex.More():
        shells.append(TopoDS.Shell(ex.Current())); ex.Next()
    solids = []
    for sh in shells:
        mk = BRepBuilderAPI_MakeSolid(sh)
        solids.append(Solid(mk.Solid()))
    return solids


def wrist_reference():
    d = np.load(os.path.join(REV, "refs", "wrist_link_gripperframe_rest.npz"))
    T = np.linalg.inv(C.to_gripper(PHI_NOM))            # MuJoCo gripper body (mm) -> Norma STEP frame
    parts = []
    for key in sorted(k[:-3] for k in d.files if k.endswith("__V")):
        V = d[key + "__V"] @ T[:3, :3].T + T[:3, 3]
        sol = faceted_solid(V, d[key + "__F"])
        parts.append(tag(Compound(children=sol), f"REF_wrist_{key}", "wrist"))
    return parts


def main():
    up = import_step(os.path.join(PKG, "upstream-norma", "STEP", "Gripper.stp"))
    printed, hw, omitted, counts = [], [], [], {}
    for ch in up.children:
        name = ch.label
        # camera-board tapping screws sit with the UVC camera (x < -25)
        if name in OMIT or (name.startswith("Type_I") and ch.bounding_box().max.X < -25):
            omitted.append(name); continue
        counts[name] = counts.get(name, 0) + 1
        lab = f"{name}_{counts[name]}" if name in PRINTED and name in ("Gripper_Jaw", "Gripper_Base_Shield") else name
        if name in PRINTED:
            printed.append(tag(ch, lab, "printed"))
        else:
            for s in ([ch] if isinstance(ch, Solid) else ch.solids()):
                hw.append(tag(s, s.label or name, "hw"))
    adapter = import_step(os.path.join(PKG, "cad", "D405_adapter_norma_DRAFT.step"))
    adapter = tag(Solid(adapter.solids()[0].wrapped) if len(adapter.solids()) == 1 else adapter, "D405_ADAPTER_DRAFT", "adapter")
    d405 = tag(Solid(N.camera_body().wrapped), "REF_D405_envelope", "d405")
    plugs = [tag(Solid(N.usb_plug(s).wrapped), f"REF_USBC_plug_{'+' if s > 0 else '-'}y", "plug") for s in (-1, 1)]
    datum = tag(Cylinder(10.0, 0.2).moved(Location((C.AXIS[0], C.AXIS[1], C.HORN_Z + 0.1))), "REF_horn_face_datum", "datum")
    wrist = wrist_reference()

    master = Compound(label="TOOL_STACK_MASTER_revA", children=[
        Compound(label="NORMA_printed", children=printed),
        Compound(label="NORMA_hardware", children=hw),
        adapter,
        Compound(label="REFERENCE", children=[d405, *plugs, datum, Compound(label="REF_wrist_link", children=wrist)]),
    ])
    out = os.path.join(REV, "cad", "tool_stack_master_revA.step")
    export_step(master, out)

    # Per-part exports derived from the re-imported master (proves the master is the source)
    re = import_step(out)
    rep = {"master": os.path.relpath(out, REV), "sha256": sha(out), "frame": "upstream Gripper.stp (mm)",
           "phi_nom_deg": PHI_NOM, "omitted_upstream": omitted, "parts": {}}
    by_label = {}
    def walk(s):
        for ch in s.children:
            by_label[ch.label] = ch; walk(ch)
    walk(re)
    want = ["Gripper_Base", "Gripper_Gear", "Gripper_Jaw_1", "Gripper_Jaw_2", "Gripper_Base_Shield_1",
            "Gripper_Base_Shield_2", "Wiring_bracket", "D405_ADAPTER_DRAFT"]
    import trimesh
    ref_stl = {"Gripper_Base": "Gripper_Base.stl", "Gripper_Gear": "Gripper_Gear.stl", "Gripper_Jaw_1": "Gripper_Jaw.stl",
               "Gripper_Jaw_2": "Gripper_Jaw.stl", "Gripper_Base_Shield_1": "Gripper_Base_Shield.stl",
               "Gripper_Base_Shield_2": "Gripper_Base_Shield.stl", "Wiring_bracket": "Wiring_bracket.stl"}
    for lab in want:
        s = by_label[lab]
        stl = os.path.join(REV, "exports", f"{lab}.stl"); mf3 = stl[:-4] + ".3mf"
        export_stl(s, stl, tolerance=0.01, angular_tolerance=0.1)
        m = trimesh.load(stl); m.export(mf3)
        r = {"volume_brep_mm3": round(s.volume, 1), "volume_stl_mm3": round(float(m.volume), 1),
             "watertight": bool(m.is_watertight), "stl_sha256": sha(stl), "3mf_sha256": sha(mf3)}
        if lab in ref_stl:
            u = trimesh.load(os.path.join(PKG, "upstream-norma", "STL", "individual", ref_stl[lab]))
            r["upstream_individual_stl_volume_mm3"] = round(float(u.volume), 1)
            r["volume_delta_pct"] = round(100 * (s.volume - u.volume) / u.volume, 2)
        rep["parts"][lab] = r
        print(f"{lab:24s} brep {s.volume:9.1f}  stl {m.volume:9.1f}  wt {m.is_watertight}  d% {r.get('volume_delta_pct')}")
    rep["tree"] = {k: [c.label for c in v.children] for k, v in by_label.items() if v.children and k in
                   ("NORMA_printed", "NORMA_hardware", "REFERENCE", "REF_wrist_link")}
    rep["inputs"] = {os.path.relpath(p, os.path.join(REV, "..", "..")): sha(p) for p in [
        os.path.join(PKG, "upstream-norma", "STEP", "Gripper.stp"), os.path.join(PKG, "cad", "D405_adapter_norma_DRAFT.step"),
        os.path.join(REV, "refs", "wrist_link_gripperframe_rest.npz")]}
    json.dump(rep, open(os.path.join(REV, "master-build-report.json"), "w"), indent=2)
    print("wrote", out)


if __name__ == "__main__":
    main()
