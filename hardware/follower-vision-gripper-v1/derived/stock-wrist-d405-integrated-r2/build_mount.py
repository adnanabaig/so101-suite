"""Build the stock-wrist D405 mount with an integral tripod thread."""

from pathlib import Path
from runpy import run_path

import manifold3d as m
import numpy as np

HERE = Path(__file__).resolve().parent
I1 = run_path(str(HERE.parent / "stock-wrist-d405-integrated-r1" / "build_mount.py"))
NAME = "D405_rearward_integral_stud_I2"
ANGLE = I1["ANGLE"]
SEAT = (-9.5, -3.5, 23.7)
PITCH = 25.4 / 20
STUD_HEIGHT = 4.1
STUD_EMBED = 1.4
THREAD_PHASE = 0.0
ROOT_RADIUS = 2.42
MAJOR_RADIUS = 3.08


def camera_frame(solid):
    return solid.rotate((0, -ANGLE, 0)).translate(SEAT)


def threaded_stud():
    # A continuous single-start helix. The lead-in tapers over the final 0.7 mm.
    columns = 120
    turns = np.linspace(0, 1, columns, endpoint=False)
    angles = turns * 2 * np.pi
    heights = np.linspace(-STUD_EMBED, STUD_HEIGHT, 191)
    vertices = []
    for height in heights:
        phase = np.abs((height / PITCH - turns + THREAD_PHASE + 0.5) % 1 - 0.5)
        ridge = np.clip((0.43 - phase) / 0.31, 0, 1)
        lead_in = np.clip((STUD_HEIGHT - height) / 0.7, 0, 1)
        radius = ROOT_RADIUS + ((MAJOR_RADIUS - ROOT_RADIUS) * ridge + 0.2) * lead_in - 0.2
        vertices.extend(
            zip(
                radius * np.cos(angles),
                radius * np.sin(angles),
                np.full(columns, height),
                strict=True,
            )
        )
    bottom = len(vertices)
    top = bottom + 1
    vertices.extend([(0, 0, heights[0]), (0, 0, heights[-1])])
    triangles = []
    for column in range(columns):
        next_column = (column + 1) % columns
        for ring in range(len(heights) - 1):
            low = ring * columns
            high = low + columns
            triangles.extend(
                [
                    (low + column, low + next_column, high + column),
                    (low + next_column, high + next_column, high + column),
                ]
            )
        last = top - 1 - columns
        triangles.extend([(bottom, next_column, column), (top, last + column, last + next_column)])
    return m.Manifold(m.Mesh(np.asarray(vertices, np.float32), np.asarray(triangles, np.uint32)))


def bracket(stud):
    wrist = I1["W1"]["wrist_plate"](I1["WRIST_DEPTH"])
    pad = m.Manifold.cylinder(5, 10.5, 11.5, circular_segments=128).translate((0, 0, -5))
    # Two tapered webs connect to the plate and support the tilted camera seat.
    slope = np.tan(np.deg2rad(ANGLE))
    profile = [
        [-20, SEAT[2] + (-20 - SEAT[0]) * slope - 2],
        [-14.5, -3.0],
        [4.5, -3.0],
        [0, SEAT[2] + (0 - SEAT[0]) * slope - 2],
    ]
    web = m.CrossSection([profile]).extrude(4).rotate((90, 0, 0))
    mount = wrist + camera_frame(pad + stud)
    for y in (SEAT[1] - 6.5, SEAT[1] + 10.5):
        mount += web.translate((0, y, 0))
    # Trim all web material to the seating plane. The stud is the only exception.
    above_seat = camera_frame(m.Manifold.cube((120, 120, 70)).translate((-60, -60, 0)))
    mount = (mount - above_seat) + camera_frame(stud)
    for y in I1["WRIST_SCREW_Y"]:
        mount -= m.Manifold.cylinder(8, 1.65, circular_segments=64).translate((0, y, -6))
        mount -= m.Manifold.cylinder(2.8, 3.1, circular_segments=64).translate((0, y, -1.6))
        mount -= m.Manifold.cylinder(55, I1["DRIVER_RADIUS"], circular_segments=96).translate(
            (0, y, 0)
        )
    return mount


def verify(mount, stud):
    below = m.Manifold.cube((100, 100, 15.599)).translate((-50, -50, -20))
    wrist = I1["W1"]["wrist_plate"](I1["WRIST_DEPTH"])
    if abs(((mount - wrist) ^ below).volume()) > 0.005:
        raise ValueError("Only the original pins may project below the wrist face")
    if (camera_frame(stud) - mount).volume() > 0.01:
        raise ValueError("Driver opening intersects the tripod stud")
    for y in I1["WRIST_SCREW_Y"]:
        for angle in np.linspace(0, 2 * np.pi, 72, endpoint=False):
            x, offset = 4.95 * np.array([np.cos(angle), np.sin(angle)])
            if mount.ray_cast((x, y + offset, 0.02), (x, y + offset, 55)):
                raise ValueError("Wrist driver clearance is blocked")
        if mount.ray_cast((0, y, -8), (0, y, 55)):
            raise ValueError("Wrist screw axis is blocked")
    # Representative seating-plane footprint of the D405 through the installation turn.
    # Its tripod hole sits 8.38 mm behind the nearest face of the 23 mm body.
    camera = m.Manifold.cube((23, 42, 42)).translate((-8.38, -21, 0.05))
    printed_body = mount - camera_frame(stud)
    for angle in range(0, 360, 5):
        if (printed_body ^ camera_frame(camera.rotate((0, 0, angle)))).volume() > 0.02:
            raise ValueError(f"Mount obstructs a camera installation turn at {angle}°")


def main():
    stud = threaded_stud()
    mount = bracket(stud)
    verify(mount, stud)
    # Orient the stud vertically for FDM thread fidelity.
    I1["R4"]["export"](mount.rotate((0, ANGLE, 0)), NAME, HERE)
    coupon = m.Manifold.cylinder(4, 9, circular_segments=96).translate((0, 0, -4)) + stud
    I1["R4"]["export"](coupon, "D405_thread_fit_coupon_I2", HERE)


if __name__ == "__main__":
    main()
