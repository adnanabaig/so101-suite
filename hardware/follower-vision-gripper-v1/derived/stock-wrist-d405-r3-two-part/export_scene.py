"""Export stock gripper meshes into the installed wrist frame (mm).

Installed frame (shared with I1/I2/snap/rear-plate builders): wrist mounting
face at z=0, the two stock wrist screw axes along +z at x=0, y=±4.05.
Gripper body -> installed mapping is the inverse of build_shell.export_view:
installed = (g_z + 23.4085, g_x - 4.051, g_y - 28.4) with g in mm.
Run with the suite venv (mujoco):  ../../../../.venv/bin/python export_scene.py
"""
from pathlib import Path
import numpy as np
import mujoco

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
XML = ROOT / "src/so101/simulation/assets/robotstudio_so101/so101.xml"
OUT = HERE / "scene"
JAW_DEG = (-10, 0, 20, 40, 60, 80, 100)  # gripper joint range is -10..100 deg


def write_stl(path, tris):
    with open(path, "w") as f:
        f.write("solid s\n")
        for t in tris:
            f.write(" facet normal 0 0 0\n  outer loop\n")
            for v in t:
                f.write(f"   vertex {v[0]:.5f} {v[1]:.5f} {v[2]:.5f}\n")
            f.write("  endloop\n endfacet\n")
        f.write("endsolid s\n")


def main():
    model = mujoco.MjModel.from_xml_path(str(XML))
    data = mujoco.MjData(model)
    grip = model.body("gripper").id
    jaw_body = model.body("moving_jaw_so101_v1").id
    cam_body = model.body("camera_mount").id
    names = {"wrist_roll_follower_so101_v1": "wrist", "sts3215_03a_v1": "servo",
             "moving_jaw_so101_v1": "jaw",
             "wrist_roll_follower_so101_camera_mount": "stock_cam_mount"}
    for deg in JAW_DEG:
        data.qpos[:] = 0
        data.qpos[model.joint("gripper").qposadr[0]] = np.deg2rad(deg)
        mujoco.mj_forward(model, data)
        Rg = data.xmat[grip].reshape(3, 3); pg = data.xpos[grip]
        for g in range(model.ngeom):
            if model.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH or model.geom_group[g] > 2:
                continue
            mesh = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_MESH, model.geom_dataid[g])
            if mesh not in names or (names[mesh] != "jaw" and deg != 0):
                continue
            body = model.geom_bodyid[g]
            if body not in (grip, jaw_body, cam_body):
                continue
            mid = model.geom_dataid[g]
            v0, nv = model.mesh_vertadr[mid], model.mesh_vertnum[mid]
            f0, nf = model.mesh_faceadr[mid], model.mesh_facenum[mid]
            V = model.mesh_vert[v0:v0 + nv]
            F = model.mesh_face[f0:f0 + nf]
            Rw = data.geom_xmat[g].reshape(3, 3); pw = data.geom_xpos[g]
            world = V @ Rw.T + pw
            local = (world - pg) @ Rg * 1000.0  # gripper body frame, mm
            inst = np.c_[local[:, 2] + 23.4085, local[:, 0] - 4.051, local[:, 1] - 28.4]
            tag = names[mesh] + (f"_{deg:+d}" if names[mesh] == "jaw" else "")
            write_stl(OUT / f"{tag}.stl", inst[F])
            print(tag, np.round(inst.min(0), 1), np.round(inst.max(0), 1))


if __name__ == "__main__":
    main()
