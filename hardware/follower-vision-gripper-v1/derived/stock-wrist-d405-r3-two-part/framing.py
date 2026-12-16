"""D405 framing of the stock jaws in the R3 frame.

Camera pose: optical axis d = (0, cos t, -sin t) (t = tilt below the wrist face plane,
toward the fingertips); image up u = (0, sin t, cos t); image right = d x u -> -X? we use
X directly. The lens centre is the front-face centre (assumed; D405 stereo pair is centred).
Reported v = fraction down the image (0 top, 1 bottom) for the vertical 58 deg FOV,
h = horizontal position (-1 left edge, +1 right edge) for the 87 deg FOV.
"""
from runpy import run_path
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
FOV_H, FOV_V = 87.0, 58.0
CAM_W, CAM_D = 42.0, 23.0


def axes(tilt):
    t = np.radians(tilt)
    return np.array([0, np.cos(t), -np.sin(t)]), np.array([0, np.sin(t), np.cos(t)])


def project(p, lens, tilt):
    d, u = axes(tilt)
    r = np.asarray(p, float) - lens
    z = r @ d
    v = 0.5 - 0.5 * (r @ u) / z / np.tan(np.radians(FOV_V / 2))
    h = (r[..., 0] if r.ndim > 1 else r[0]) / z / np.tan(np.radians(FOV_H / 2))
    return v, h, z


def tips(scene):
    out = {"fixed": scene["wrist"].vertices[scene["wrist"].vertices[:, 1].argmax()]}
    for k in scene:
        if k.startswith("jaw_"):
            v = scene[k].vertices
            # tip = jaw vertex farthest from the jaw hinge region (max distance from wrist origin in XY)
            out[k] = v[np.argmax(v[:, 1] + 0.0 * v[:, 0] + np.hypot(v[:, 0], v[:, 1]) * 0)]
    return out


def occluded(scene, lens, p, skip=()):
    ray = np.asarray(p) - lens; L = np.linalg.norm(ray); ray /= L
    for k, m in scene.items():
        if k.startswith("jaw_") and k not in skip:
            continue
        if k in ("stock_cam_mount", "servo"):
            continue
        loc, _, _ = m.ray.intersects_location([lens], [ray])
        if len(loc) and (np.linalg.norm(loc - lens, axis=1) < L - 1.5).any():
            return k
    return None


def report(scene, lens, tilt, jaws=(-10, 0, 20, 40, 60)):
    rows = []
    T = tips(scene)
    for name in ["fixed"] + [f"jaw_{a:+d}" for a in jaws]:
        p = T[name]
        v, h, z = project(p, lens, tilt)
        occ = occluded(scene, lens, p, skip=(name,) if name != "fixed" else ("jaw_+0",))
        rows.append((name, round(float(v), 3), round(float(h), 3), round(float(z), 1), occ))
    return rows


if __name__ == "__main__":
    S = run_path(str(HERE / "scene_frame.py")); sc = S["load"]()
    for tilt in (30, 35, 40, 45, 50):
        for lens_y, lens_z in ((10, 30), (5, 35), (14, 26)):
            print(tilt, (lens_y, lens_z), report(sc, np.array([0, lens_y, lens_z]), tilt))
