"""Stock gripper scene in the R3 frame (mm).

R3 frame, anchored on the native TheRobotStudio wrist CAD
(Wrist_Roll_Follower_SO101.stl, sha256 3f47a4b8…a302, the operator's vendor copy):
  origin  midpoint of the two stock wrist screw holes, on the mounting face
  X       across the two holes (native +x); screws at X = ±PITCH/2
  Y       toward the fingertips (native +z)
  Z       out of the mounting face (native -y); the mount lives at Z > 0
native -> R3:  X = x - HOLE_MID_X,  Y = z - HOLE_Z,  Z = FACE_Y - y
Measured on the native mesh: holes Ø3.2 at x = -5.00 / 3.12, z = 24.33 (pitch 8.12),
face y = -24.2, hex-nut pockets 3.7–6.7 mm below the face,
motor-6 screw counterbores Ø4.0 at (x, z) = (-9.0, 14.1) and (-9.0, 34.6).
Sim meshes (decimated) are registered to the native wrist by ICP (scene/sim_to_native.npy,
mean residual 0.009 mm) to carry the moving jaw sweep into this frame.
"""
from pathlib import Path
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
NATIVE_WRIST = Path("/home/adnan/Documents/3d-prints/so101_tilt_cam_mount/vendor/Wrist_Roll_Follower_SO101.stl")
NATIVE_SHA = "3f47a4b889b95a4c71046bda9ddfc9399d96d80a57ad7fc079700e240323a302"
HOLE_MID_X = (-5.00 + 3.12) / 2
HOLE_Z = 24.33
FACE_Y = -24.2
NATIVE_PITCH = 8.12
MOTOR6_CB = [(-9.0 - HOLE_MID_X, 14.1 - HOLE_Z), (-9.0 - HOLE_MID_X, 34.6 - HOLE_Z)]
JAW_DEG = (-10, 0, 20, 40, 60, 80, 100)

N2R = np.array([[1, 0, 0, -HOLE_MID_X], [0, 0, 1, -HOLE_Z], [0, -1, 0, FACE_Y], [0, 0, 0, 1.0]])


def native_to_r3(mesh):
    m = mesh.copy(); m.apply_transform(N2R); return m


def load():
    s2n = np.load(HERE / "scene" / "sim_to_native.npy")
    out = {"wrist": native_to_r3(trimesh.load(NATIVE_WRIST))}
    for name in ["servo", "stock_cam_mount"] + [f"jaw_{d:+d}" for d in JAW_DEG]:
        m = trimesh.load(HERE / "scene" / f"{name}.stl"); m.merge_vertices()
        m.apply_transform(s2n); m.apply_transform(N2R); out[name] = m
    return out


if __name__ == "__main__":
    for k, v in load().items():
        print(k, np.round(v.bounds, 1).tolist())
