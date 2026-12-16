"""Export the wrist-flex link ("wrist") and lower arm meshes plus the R3->body
transforms over a wrist_flex x wrist_roll grid, for mount clearance checks.
Run with the suite venv:  ../../../../.venv/bin/python export_arm_sweep.py
"""
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
XML = ROOT / "src/so101/simulation/assets/robotstudio_so101/so101.xml"
OUT = HERE / "scene"
S2N = np.load(OUT / "sim_to_native.npy")
HOLE_MID_X, HOLE_Z, FACE_Y = (-5.00 + 3.12) / 2, 24.33, -24.2
N2R = np.array([[1, 0, 0, -HOLE_MID_X], [0, 0, 1, -HOLE_Z], [0, -1, 0, FACE_Y], [0, 0, 0, 1.0]])
# gripper body (m) -> "installed" (mm) used by export_scene.py
G2I = np.array([[0, 0, 1000, 23.4085], [1000, 0, 0, -4.051], [0, 1000, 0, -28.4], [0, 0, 0, 1.0]])
G2R = N2R @ S2N @ G2I          # gripper body (m) -> R3 (mm)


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
    import mujoco

    model = mujoco.MjModel.from_xml_path(str(XML))
    data = mujoco.MjData(model)
    bodies = ["wrist", "lower_arm"]
    # meshes in body frames (mm)
    for b in bodies:
        bid = model.body(b).id
        tris = []
        mujoco.mj_forward(model, data)
        Rb = data.xmat[bid].reshape(3, 3); pb = data.xpos[bid]
        for g in range(model.ngeom):
            if model.geom_bodyid[g] != bid or model.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH or model.geom_group[g] > 2:
                continue
            mid = model.geom_dataid[g]
            V = model.mesh_vert[model.mesh_vertadr[mid]:model.mesh_vertadr[mid] + model.mesh_vertnum[mid]]
            F = model.mesh_face[model.mesh_faceadr[mid]:model.mesh_faceadr[mid] + model.mesh_facenum[mid]]
            Rw = data.geom_xmat[g].reshape(3, 3); pw = data.geom_xpos[g]
            local = ((V @ Rw.T + pw) - pb) @ Rb * 1000.0
            tris.append(local[F])
        write_stl(OUT / f"link_{b}.stl", np.concatenate(tris))
    flex = np.radians(np.linspace(-95, 95, 20))
    roll = np.radians(np.arange(-150, 151, 15))
    T = {b: [] for b in bodies}
    poses = []
    gid = model.body("gripper").id
    for fl in flex:
        for ro in roll:
            data.qpos[:] = 0
            data.qpos[model.joint("wrist_flex").qposadr[0]] = fl
            data.qpos[model.joint("wrist_roll").qposadr[0]] = ro
            mujoco.mj_forward(model, data)
            Wg = np.eye(4); Wg[:3, :3] = data.xmat[gid].reshape(3, 3); Wg[:3, 3] = data.xpos[gid]
            for b in bodies:
                bid = model.body(b).id
                Wb = np.eye(4); Wb[:3, :3] = data.xmat[bid].reshape(3, 3); Wb[:3, 3] = data.xpos[bid]
                # R3 (mm) -> body (mm)
                Bmm = np.diag([1000, 1000, 1000, 1.0])
                T[b].append(Bmm @ np.linalg.inv(Wb) @ Wg @ np.linalg.inv(G2R))
            poses.append((np.degrees(fl), np.degrees(ro)))
    np.savez(OUT / "arm_sweep.npz", poses=np.array(poses), **{b: np.array(T[b]) for b in bodies})
    print(len(poses), "poses")


if __name__ == "__main__":
    main()
