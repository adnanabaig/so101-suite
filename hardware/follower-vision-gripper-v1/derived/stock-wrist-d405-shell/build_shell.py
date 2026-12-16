"""Draft a D405 rear shell and front snap bezel for the stock wrist."""

import json
from pathlib import Path
from runpy import run_path

import mujoco
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
S1 = run_path(str(HERE.parent / "stock-wrist-d405-snap-r1" / "build_mount.py"))
m = S1["m"]
box = S1["block"]
camera_frame = S1["camera_frame"]

CAMERA_BACK = 11.575
CAMERA_HALF_WIDTH = 21.075
WALL_IN = 21.30
WALL_OUT = 24.70
LATCH_LEVEL = 35
LATCH_TOP = 40
LATCH_SPREAD = 1.05


def pair(positive_side):
    return positive_side + positive_side.mirror((0, 1, 0))


def prism_xy(points, bottom, top):
    return m.CrossSection([points]).extrude(top - bottom).translate((0, 0, bottom))


def pocket():
    floor = box(-13.9, 15.2, -WALL_OUT, WALL_OUT, -4.4, 0)
    rear_wall = box(CAMERA_BACK + 0.23, 15.2, -WALL_OUT, WALL_OUT, -1, 43)
    side = box(-11.3, 14.7, WALL_IN, WALL_OUT, -1, 43)
    usb = box(0.9, 18, 20.85, 36, 11.5, 29.5)
    latch_window = box(0.55, 3.95, 23.70, 25.0, LATCH_LEVEL - 0.3, LATCH_TOP + 0.3)
    side = side - usb - latch_window
    stiffener = S1["side_profile"](
        [(24.3, -2.3), (27.1, -2.3), (27.1, 3), (24.3, 10)],
        7, 13.5,
    )
    return floor + (rear_wall - pair(usb)) + pair(side + stiffener)


def mounted_shell():
    source = S1["I2"]["bracket"](m.Manifold())
    wrist = source - camera_frame(box(-45, 45, -40, 40, -0.2, 62))
    underside = box(-9, 9, -14, 14, -6, -2)
    shell = wrist + camera_frame(pocket() + underside)
    for y in S1["I1"]["WRIST_SCREW_Y"]:
        driver = m.Manifold.cylinder(110, 3.1, circular_segments=96).translate((0, y, 0))
        shell -= driver
    return shell


def bezel_frame():
    outline = box(-14.6, -11.81, -27.35, 27.35, 0.38, 43.15)
    opening = box(-15, -11.7, -20.45, 20.45, 3.15, 39.70)
    top_pad = box(-12.15, -5.9, 12.3, 18.3, 42.35, 44.65)
    top_rim = box(-14.6, -11.85, -21.0, 21.0, 42.4, 44.65)
    return (outline - opening) + pair(top_pad) + top_rim


def latch_finger():
    beam = box(-12.4, 3.8, 24.95, 27.35, LATCH_LEVEL, LATCH_TOP)
    hook = prism_xy([(0.8, 23.95), (1.65, 23.95), (3.8, 25.25), (0.8, 25.25)],
                    LATCH_LEVEL, LATCH_TOP)
    thumb = box(-0.8, 3.8, 26.8, 28.1, LATCH_LEVEL, LATCH_TOP)
    return beam + hook + thumb


def verify(shell, bezel):
    camera = box(-CAMERA_BACK, CAMERA_BACK, -CAMERA_HALF_WIDTH, CAMERA_HALF_WIDTH, 0.03, 42.18)
    front = camera_frame(bezel)
    for name, solid in (("rear shell", shell), ("front bezel", front)):
        mesh = as_mesh(solid)
        assert solid.status() == m.Error.NoError and len(solid.decompose()) == 1, name
        assert mesh.is_watertight and mesh.is_volume, name
    old = S1["cradle"]()
    below_seat = box(-100, 100, -100, 100, -20, -0.05)
    assert ((shell - old) ^ below_seat).volume() < 0.01, "extra material at wrist seat"
    assert ((old - shell) ^ below_seat).volume() < 0.01, "missing wrist material"

    for height in np.linspace(0, 50, 101):
        shifted_camera = camera_frame(camera.translate((0, 0, float(height))))
        assert (shifted_camera ^ shell).volume() < 0.02, f"camera insertion at {height}"
    assert (front ^ camera_frame(camera)).volume() < 0.02, "bezel and camera overlap"
    assert (front ^ shell).volume() < 0.02, "seated bezel and shell overlap"
    envelope = shell + front
    usb = box(1.25, 17, 21, 36, 12, 29)
    optics = box(-20, -11.575, -19.9, 19.9, 5, 38)
    assert (envelope ^ camera_frame(pair(usb))).volume() < 0.02, "USB keepout"
    assert (envelope ^ camera_frame(optics)).volume() < 0.02, "lens keepout"

    for y in S1["I1"]["WRIST_SCREW_Y"]:
        full_driver = m.Manifold.cylinder(110, 3.06, circular_segments=96).translate((0, y, 0.02))
        assert (shell ^ full_driver).volume() < 0.02, "driver access"
    for finger in (latch_finger(), latch_finger().mirror((0, 1, 0))):
        pulled = finger.translate((-0.65, 0, 0))
        assert (shell ^ camera_frame(pulled)).volume() > 1, "latch fails to retain"
    spread_bezel = bezel_frame() + pair(latch_finger().translate((0, LATCH_SPREAD, 0)))
    for offset in np.linspace(0, 28, 113):
        moving = camera_frame(spread_bezel.translate((-float(offset), 0, 0)))
        assert (moving ^ shell).volume() < 0.02, f"bezel insertion at {offset}"
    print("Connected watertight meshes; wrist, screw and driver access, camera and bezel insertion, USB and lens keepouts, and both latch catches checked.")


def as_mesh(solid):
    mesh = solid.to_mesh64()
    return trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts)


def export_view(shell, bezel):
    source = ROOT / ".artifacts/d405-snap/browser/assets"
    target = ROOT / ".artifacts/d405-shell-view/assets"
    target.mkdir(parents=True, exist_ok=True)
    model = mujoco.MjModel.from_xml_path(
        str(ROOT / "src/so101/simulation/assets/robotstudio_so101/so101.xml")
    )
    data = mujoco.MjData(model)
    pose = {"shoulder_pan": -12, "shoulder_lift": -20, "elbow_flex": 45,
            "wrist_flex": -23, "wrist_roll": 0, "gripper": 23}
    for joint, degrees in pose.items():
        data.qpos[model.joint(joint).qposadr[0]] = np.deg2rad(degrees)
    mujoco.mj_forward(model, data)
    gripper = model.body("gripper").id
    rotation = data.xmat[gripper].reshape(3, 3).T
    origin = data.xpos[gripper] * 1000
    probe = box(0, 0.1, 0, 0.1, 0, 0.1)
    local_origin = np.asarray(camera_frame(probe).bounding_box())[:3]

    def world_direction(direction):
        offset = np.asarray(camera_frame(probe.translate(direction)).bounding_box())[:3]
        return (offset - local_origin)[[1, 2, 0]] @ rotation

    camera_forward = world_direction((-1, 0, 0))
    camera_up = world_direction((0, 0, 1))
    scene = json.loads((source / "manifest.json").read_text())
    for index, (label, solid, color, distance) in enumerate((
        ("Rear shell and wrist plate", shell, [0.21, 0.64, 0.70], 0),
        ("Front snap bezel", camera_frame(bezel), [0.94, 0.55, 0.24], 72),
    )):
        mesh = as_mesh(solid)
        mesh.vertices = (mesh.vertices[:, [1, 2, 0]] + [4.051, 28.4, -23.4085]) @ rotation + origin
        path = target / f"shell_{index}.stl"
        mesh.export(path)
        part = next(item for item in scene if item["id"] == f"D405Part{index}")
        part.update(label=label, color=color, path=f"./assets/{path.name}",
                    explode=(camera_forward * distance).tolist())
    for part in scene:
        if part["id"] in ("D405Part2", "D405Part3", "D405Part4"):
            part["explode"] = (camera_up * 47).tolist()
    (target / "manifest.json").write_text(json.dumps(scene, indent=2) + "\n")


if __name__ == "__main__":
    rear = mounted_shell()
    front_bezel = bezel_frame() + pair(latch_finger())
    verify(rear, front_bezel)
    as_mesh(rear.rotate((0, S1["PITCH"], 0))).export(HERE / "D405_Shell_Rear_Draft.stl")
    face_down = front_bezel.rotate((0, -90, 0))
    face_down = face_down.translate((0, 0, -face_down.bounding_box()[2]))
    as_mesh(face_down).export(HERE / "D405_Shell_Bezel_Draft.stl")
    export_view(rear, front_bezel)
