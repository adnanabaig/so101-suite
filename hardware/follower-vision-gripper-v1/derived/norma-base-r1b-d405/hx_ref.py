"""Vendor HX-30HM reference posed in the Norma STEP frame (drive-horn outer face at z 18.827,
shaft at (24.781, -2.539)); mapping (x, y, z)_v -> (y + sx, x + sy, fz + front_face - z)."""
from pathlib import Path
import numpy as np, trimesh
OBJ = Path("/home/adnan/so101-suite/.artifacts/cad-reference/hiwonder/HX-30HM-reference.obj")
SX, SY, FZ = 24.781, -2.539, 18.827

def parts_vendor():
    V, F, names, cur, off = [], {}, {}, None, 0
    verts = []
    out = {}
    for line in OBJ.open():
        if line.startswith("o "):
            cur = line.split()[1]; out[cur] = []
        elif line.startswith("v "):
            verts.append(tuple(map(float, line.split()[1:4])))
        elif line.startswith("f "):
            out[cur].append([int(t.split("/")[0]) - 1 for t in line.split()[1:]])
    V = np.array(verts)
    meshes = {}
    for k, fs in out.items():
        tris = []
        for f in fs:
            for i in range(1, len(f) - 1):
                tris.append((f[0], f[i], f[i + 1]))
        tris = np.array(tris)
        used = np.unique(tris)
        remap = -np.ones(len(V), int); remap[used] = np.arange(len(used))
        meshes[k] = trimesh.Trimesh(V[used], remap[tris], process=True)
    return meshes

FRONT_FACE = None
def pose_matrix(front_face):
    T = np.eye(4)
    T[:3, :3] = [[0, 1, 0], [1, 0, 0], [0, 0, -1]]
    T[:3, 3] = (SX, SY, FZ + front_face)
    return T

def parts_norma():
    m = parts_vendor()
    ff = m["front_drive_horn"].bounds[1, 2]
    T = pose_matrix(ff)
    return {k: v.copy().apply_transform(T) for k, v in m.items()}, T
