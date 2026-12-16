"""Build the D405 drop-in wrist cradle and reusable snap cap in millimeters."""

from pathlib import Path
from runpy import run_path

import manifold3d as m
import numpy as np

HERE = Path(__file__).resolve().parent
I2 = run_path(str(HERE.parent / "stock-wrist-d405-integrated-r2" / "build_mount.py"))
I1 = I2["I1"]
SEAT = I2["SEAT"]
PITCH = 41
YAW = -20
BODY_DEPTH = 23
BODY_WIDTH = BODY_HEIGHT = 42
TRIPOD_TO_BODY_CENTER = 3.15
SIDE = BODY_WIDTH / 2 + 0.4
FRONT = -BODY_DEPTH / 2 - 0.45
BACK = BODY_DEPTH / 2 + 0.45
RAIL_OUT = 23.7
LATCH_OUT = 25.1
CAP_IN = 25.55
CAP_OUT = 27.8
LATCH_X = (-10.5, -3.5)


def block(x0, x1, y0, y1, z0, z1):
    return m.Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def side_profile(points, x0, x1):
    return (
        m.CrossSection([points])
        .extrude(x1 - x0)
        .transform([[0, 0, 1, x0], [1, 0, 0, 0], [0, 1, 0, 0]])
    )


def camera_frame(solid):
    return (
        solid.translate((TRIPOD_TO_BODY_CENTER, 0, 0))
        .rotate((0, 0, YAW))
        .rotate((0, -PITCH, 0))
        .translate(SEAT)
    )


def driver_tool(y):
    return m.Manifold.cylinder(110, I1["DRIVER_RADIUS"], circular_segments=96).translate((0, y, 0))


def cradle():
    # The bottom rails register the camera. Rear posts and the low front rail
    # constrain fore/aft travel while leaving the optical face and USB sides open.
    frame = block(FRONT - 2.6, BACK + 2.6, -23.9, 23.9, -4, 0)
    frame += block(FRONT - 2.4, FRONT, -23.6, 23.6, -0.8, 5)
    for y0, y1 in ((-23.8, -21.32), (21.32, 23.8)):
        frame += block(FRONT - 2, BACK + 1.9, y0, y1, -1.2, 6)
    for y0, y1 in ((-19.5, -13), (16, 20.5)):
        frame += block(BACK, BACK + 2.5, y0, y1, -1, 23)

    latch = side_profile(
        [
            (SIDE, -1),
            (RAIL_OUT, -1),
            (RAIL_OUT, 24),
            (LATCH_OUT, 24),
            (LATCH_OUT, 25.4),
            (RAIL_OUT, 28.4),
            (RAIL_OUT, 32),
            (SIDE, 32),
        ],
        *LATCH_X,
    )
    frame += latch + latch.mirror((0, 1, 0))
    support = block(-9, 9, -14, 14, -6, -2)
    # Reuse the I2 arm interface and reach the underside of the new camera floor.
    base = I2["bracket"](m.Manifold()) - camera_frame(block(-35, 35, -35, 35, -0.2, 60))
    mount = base + camera_frame(frame + support)
    for y in I1["WRIST_SCREW_Y"]:
        mount -= driver_tool(y)
    return mount


def cap():
    lid = block(-11, 13, -28, 28, 42.45, 45.45)
    rear_grip = (
        m.CrossSection([[(12.05, 37), (14.6, 39.5), (14.6, 45.1), (12.05, 45.1)]])
        .extrude(18)
        .rotate((90, 0, 0))
        .translate((0, 9, 0))
    )
    finger = side_profile(
        [
            (24.5, 20.5),
            (CAP_OUT, 20.5),
            (CAP_OUT, 45),
            (CAP_IN, 45),
            (CAP_IN, 23.7),
            (24.05, 23.7),
            (24.05, 22.2),
        ],
        *LATCH_X,
    )
    return lid + rear_grip + finger + finger.mirror((0, 1, 0))


def verify(mount, retainer):
    nominal = block(-BODY_DEPTH / 2, BODY_DEPTH / 2, -BODY_WIDTH / 2, BODY_WIDTH / 2, 0.03, 42)
    for height in np.linspace(0, 44, 24):
        drop = camera_frame(nominal.translate((0, 0, height)))
        if (drop ^ mount).volume() > 0.02:
            raise ValueError(f"Camera insertion is obstructed {height:.1f} mm above the seat")
    if (retainer ^ nominal).volume() > 0.02 or (camera_frame(retainer) ^ mount).volume() > 0.02:
        raise ValueError("Latched cap interferes with the camera or cradle")
    floor_patch = camera_frame(block(-11.5, 11.5, -21, 21, -0.55, -0.05))
    if (floor_patch ^ mount).volume() < 280:
        raise ValueError("Camera floor loses too much seating area")
    for y in I1["WRIST_SCREW_Y"]:
        if (mount ^ driver_tool(y)).volume() > 0.02 or mount.ray_cast((0, y, -8), (0, y, 100)):
            raise ValueError("Wrist screw or driver path is blocked")
    below = block(-100, 100, -100, 100, -20, -4.401)
    wrist = I1["W1"]["wrist_plate"](I1["WRIST_DEPTH"])
    if ((mount - wrist) ^ below).volume() > 0.01:
        raise ValueError("Only the existing locators may extend past the wrist seat")
    # Verify retention against upward movement of the seated cap.
    if (camera_frame(retainer.translate((0, 0, 0.9))) ^ mount).volume() < 2:
        raise ValueError("The snap hooks miss the cradle catches")
    for direction in (-1, 1):
        usb = block(1.25, 17, 21, 36, 12, 29)
        if direction < 0:
            usb = usb.mirror((0, 1, 0))
        if ((mount + camera_frame(retainer)) ^ camera_frame(usb)).volume() > 0.02:
            raise ValueError("Camera-side USB connector space is obstructed")
    sight = camera_frame(block(-20, -11.51, -17, 17, 10, 33))
    if ((mount + camera_frame(retainer)) ^ sight).volume() > 0.02:
        raise ValueError("Mount intrudes in front of the lenses")


def main():
    mount, retainer = cradle(), cap()
    verify(mount, retainer)
    export = I1["R4"]["export"]
    export(mount.rotate((0, PITCH, 0)), "D405_snap_cradle_S1", HERE)
    export(retainer.rotate((0, -90, 0)), "D405_snap_cap_S1", HERE)


if __name__ == "__main__":
    main()
