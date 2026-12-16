"""Export the SO-101 wrist link meshes (body 'wrist': motor 5 STS3215 + wrist_roll_pitch part) expressed in the
MuJoCo 'gripper' body frame (mm), at the recorded folded-rest pose. Run with the so101-suite venv.

The wrist-roll horn sits on motor 5; the Norma tool replaces everything in the 'gripper' body
(stock fixed jaw + motor 6), so only the 'wrist' body is a fixed neighbour of the tool stack.
Usage: python export_wrist.py <rest_pose.json> <out.npz> [<out_meta.json>]  (no trimesh in the suite venv)
"""
import json, sys, pathlib
import numpy as np, mujoco
from so101 import JOINT_NAMES
from so101.simulation.units import suite_to_mjcf
from so101.simulation import mjcf as M

xml = pathlib.Path(M.__file__).parent / "assets/robotstudio_so101/so101.xml"
model = mujoco.MjModel.from_xml_path(str(xml)); data = mujoco.MjData(model)
pose = json.load(open(sys.argv[1])); pose = pose.get("joints", pose)
q = suite_to_mjcf({j: float(pose[j]) for j in JOINT_NAMES})
for j, v in q.items():
    data.qpos[model.jnt_qposadr[model.joint(j).id]] = v
mujoco.mj_kinematics(model, data)
wid, gid = model.body("wrist").id, model.body("gripper").id
Rg, pg = data.xmat[gid].reshape(3, 3), data.xpos[gid]
meshes = []
for g in range(model.ngeom):
    if model.geom_bodyid[g] != wid or model.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH:
        continue
    mid = model.geom_dataid[g]
    va, vn = model.mesh_vertadr[mid], model.mesh_vertnum[mid]
    fa, fn = model.mesh_faceadr[mid], model.mesh_facenum[mid]
    v = model.mesh_vert[va:va + vn]
    w = (data.geom_xmat[g].reshape(3, 3) @ v.T).T + data.geom_xpos[g]
    local = (Rg.T @ (w - pg).T).T * 1000.0
    meshes.append((model.mesh(mid).name, local, model.mesh_face[fa:fa + fn].copy()))
np.savez(sys.argv[2], **{f"{n}__V": V for n, V, F in meshes}, **{f"{n}__F": F for n, V, F in meshes})
meta = {"pose_source": sys.argv[1], "wrist_roll_mjcf_rad": float(q["wrist_roll"]),
        "frame": "MuJoCo 'gripper' body, mm", "meshes": {n: {"faces": int(len(F))} for n, V, F in meshes}}
if len(sys.argv) > 3:
    json.dump(meta, open(sys.argv[3], "w"), indent=2)
print(json.dumps(meta, indent=1))
