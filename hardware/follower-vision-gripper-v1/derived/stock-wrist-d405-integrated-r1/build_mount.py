"""Build the one-piece D405 bracket with unobstructed wrist screw access."""

from pathlib import Path
from runpy import run_path

import manifold3d as m
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
W1 = run_path(str(HERE.parent / "stock-wrist-d405-wedge-r1" / "build_mount.py"))
R4 = W1["R4"]
NAME = "D405_one_piece_35deg_I1"
ANGLE = 35
CAMERA_SEAT = (-17.7, -3.5, 19.7)
WRIST_DEPTH = 4.4
WRIST_SCREW_Y = (-4.05, 4.05)
DRIVER_RADIUS = 5.1
NORMAL = np.array([-np.sin(np.deg2rad(ANGLE)), 0, np.cos(np.deg2rad(ANGLE))])


def camera_frame(solid):
    return solid.rotate((0, -ANGLE, 0)).translate(CAMERA_SEAT)


def bracket():
    wrist = W1["wrist_plate"](WRIST_DEPTH)
    for y in WRIST_SCREW_Y:
        wrist -= m.Manifold.cylinder(2.8, 3.1, circular_segments=64).translate((0, y, -1.6))

    # Two cheeks form an open-ended pocket for the existing thumb screw.
    slope = np.tan(np.deg2rad(ANGLE))
    front, rear = -10.5, 10
    wall = (
        m.CrossSection(
            [
                [
                    (front + CAMERA_SEAT[0], 1),
                    (-15, -2.8),
                    (-6, -2.8),
                    (rear + CAMERA_SEAT[0], CAMERA_SEAT[2] + rear * slope + 0.8),
                    (front + CAMERA_SEAT[0], CAMERA_SEAT[2] + front * slope + 0.8),
                ]
            ]
        )
        .extrude(4)
        .rotate((90, 0, 0))
    )
    mount = wrist
    for outside_y in (CAMERA_SEAT[1] - 11.7, CAMERA_SEAT[1] + 15.7):
        mount += wall.translate((0, outside_y, 0))
    pad = m.Manifold.cube((28, 33, 4)).translate((-14, -16.5, 0))
    mount += camera_frame(pad)
    slot = m.Manifold.cylinder(6, 3.35, circular_segments=96).translate((0, 0, -1))
    mount -= camera_frame(slot)

    for y in WRIST_SCREW_Y:
        access = m.Manifold.cylinder(40, DRIVER_RADIUS, circular_segments=96)
        mount -= access.translate((0, y, 0))
    return mount


def verify(mount):
    lower = m.Manifold.cube((100, 100, 15.599)).translate((-50, -50, -20))
    wrist = W1["wrist_plate"](WRIST_DEPTH)
    if abs(((mount - wrist) ^ lower).volume()) > 0.005:
        raise ValueError("Something other than the locating pins extends beneath the wrist face")
    for y in WRIST_SCREW_Y:
        for radius in (0, 4.9):
            for angle in np.linspace(0, 2 * np.pi, 48, endpoint=False):
                x = radius * np.cos(angle)
                z = y + radius * np.sin(angle)
                if mount.ray_cast((x, z, 0.02), (x, z, 40)):
                    raise ValueError("The wrist screw driver path is blocked")
        if mount.ray_cast((0, y, -5), (0, y, 40)):
            raise ValueError("An original wrist screw bore is blocked")

    screw_file = R4["R1"]["SOURCE"].parent / "D405_printed_thumb_screw_4mm.stl"
    screw = trimesh.load_mesh(screw_file)
    solid = m.Manifold(
        m.Mesh(
            np.asarray(screw.vertices, dtype=np.float32),
            np.asarray(screw.faces, dtype=np.uint32),
        )
    )
    if solid.is_empty():
        raise ValueError("Could not validate the existing tripod thumb screw")
    installed = camera_frame(solid.translate((0, 0, -6)))
    for travel in np.linspace(0, 8.4, 15):
        if (mount ^ installed.translate(tuple(-travel * NORMAL))).volume() > 0.05:
            raise ValueError(f"The tripod thumb screw is obstructed at {travel:.1f} mm")
    loose = installed.translate(tuple(-8.4 * NORMAL))
    for travel in np.linspace(0, 35, 18):
        if (mount ^ loose.translate((travel, 0, 0))).volume() > 0.05:
            raise ValueError("The thumb screw cannot enter the pocket from the wrist end")


def main():
    mount = bracket()
    verify(mount)
    # Put the broad angled camera face on the build plate.
    R4["export"](mount.rotate((0, ANGLE + 180, 0)), NAME, HERE)


if __name__ == "__main__":
    main()
