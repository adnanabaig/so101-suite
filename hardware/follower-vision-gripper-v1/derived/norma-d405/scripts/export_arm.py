"""Export SO-101 arm visual meshes (world frame, metres) at a pose, minus the stock gripper parts."""
import json, sys
import numpy as np
import mujoco
from so101.simulation.units import suite_to_mjcf
from so101 import JOINT_NAMES
from so101.simulation import mjcf as M
import pathlib
xml = pathlib.Path(M.__file__).parent / "assets/robotstudio_so101/so101.xml"
model = mujoco.MjModel.from_xml_path(str(xml)); data = mujoco.MjData(model)
pose = json.loads(sys.argv[1]); out = sys.argv[2]
q = suite_to_mjcf({j: float(pose[j]) for j in JOINT_NAMES})
for j, v in q.items():
    data.qpos[model.jnt_qposadr[model.joint(j).id]] = v
mujoco.mj_kinematics(model, data)
drop = {model.body(n).id for n in ["gripper", "camera_mount", "moving_jaw_so101_v1"]}
V, F, off = [], [], 0
for g in range(model.ngeom):
    if model.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH or model.geom_group[g] not in (0, 1, 2):
        continue
    if model.geom_contype[g] != 0 and model.geom_group[g] == 3:
        continue
    b = model.geom_bodyid[g]
    if b in drop:
        continue
    mid = model.geom_dataid[g]
    va, vn = model.mesh_vertadr[mid], model.mesh_vertnum[mid]
    fa, fn = model.mesh_faceadr[mid], model.mesh_facenum[mid]
    v = model.mesh_vert[va:va + vn]
    w = (data.geom_xmat[g].reshape(3, 3) @ v.T).T + data.geom_xpos[g]
    V.append(w); F.append(model.mesh_face[fa:fa + fn] + off); off += vn
gid = model.body("gripper").id
np.savez(out, V=np.vstack(V), F=np.vstack(F), gpos=data.xpos[gid], gmat=data.xmat[gid].reshape(3, 3),
         qpos=np.array([q[j] for j in JOINT_NAMES]))
print("exported", sum(len(v) for v in V), "verts; gripper body at", np.round(data.xpos[gid], 4))
