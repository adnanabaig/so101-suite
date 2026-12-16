"""Build the swappable D405 wedge and a photo-adjusted wrist base."""

from pathlib import Path
from runpy import run_path

import manifold3d as m
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
R4 = run_path(str(HERE.parent / "stock-wrist-d405-r4" / "build_bracket.py"))
CENTER_X, CENTER_Y = R4["BRACKET_SCREW_MIDPOINT"]
PIN_OFFSET = -5.0
ANGLE = 35
REAR_SEAT = 16.2
RAIL_OUTSIDE = 19.4
RAIL_INSIDE = 16.0
WALL_OUTSIDE = 15.7
WALL_INSIDE = 11.55
SIDE_BOLT_Z = 3.5


def bore_y(x, z, first_y, end_y, radius, segments=64):
    cutter = m.Manifold.cylinder(end_y - first_y, radius, circular_segments=segments)
    return cutter.rotate((-90, 0, 0)).translate((x, first_y, z))


def wrist_plate(thickness):
    plate = m.Manifold.cube((30, 27, thickness)).translate((-15, -17, -thickness))
    for y in (-4.05, 4.05):
        bore = m.Manifold.cylinder(thickness + 2, 1.65, circular_segments=64)
        plate -= bore.translate((0, y, -thickness - 1))
    for x, y, diameter, height in R4["pins"]():
        pin = R4["locator"](height, diameter).rotate((180, 0, 0))
        plate += pin.translate((x - CENTER_X, y - CENTER_Y + PIN_OFFSET, -thickness + 0.75))
    return plate


def wrist_base():
    base = wrist_plate(4.4)
    base += m.Manifold.cube((12, 2 * RAIL_OUTSIDE, 4.4)).translate((-6, -RAIL_OUTSIDE, -4.4))
    for start in (-RAIL_OUTSIDE, RAIL_INSIDE):
        rail = m.Manifold.cube((12, RAIL_OUTSIDE - RAIL_INSIDE, 7)).translate((-6, start, -0.35))
        base += rail
    for y in (-4.05, 4.05):
        base -= m.Manifold.cylinder(6.4, 1.65, circular_segments=64).translate((0, y, -5.4))
        recess = m.Manifold.cylinder(2.5, 3.1, circular_segments=64)
        base -= recess.translate((0, y, -1.4))
    return base - bore_y(0, SIDE_BOLT_Z, -20, 20, 1.65)


def camera_wedge():
    face = m.Manifold.cube((32, 34, 4)).translate((-16, -17, 0))
    face -= m.Manifold.cylinder(6, 3.35, circular_segments=96).translate((0, 0, -1))
    result = face.rotate((0, -ANGLE, 0)).translate((0, 0, REAR_SEAT))

    slope = np.tan(np.deg2rad(ANGLE))
    wall = (
        m.CrossSection(
            [
                [
                    (-12.8, 0),
                    (12.8, 0),
                    (12.8, REAR_SEAT + 12.8 * slope + 0.7),
                    (-12.8, REAR_SEAT - 12.8 * slope + 0.7),
                ]
            ]
        )
        .extrude(WALL_OUTSIDE - WALL_INSIDE)
        .rotate((90, 0, 0))
    )
    result += wall.translate((0, WALL_OUTSIDE, 0))
    result += wall.translate((0, -WALL_INSIDE, 0))

    # The nuts enter from the open underside before the camera is attached.
    for start, end in ((-14.3, -11.4), (11.4, 14.3)):
        result -= bore_y(0, SIDE_BOLT_Z, start, end, 3.4, segments=6)
    return result - bore_y(0, SIDE_BOLT_Z, -20, 20, 1.65)


def verify(base, wedge):
    if (base ^ wedge).volume() > 0.01:
        raise ValueError("The wedge shoe overlaps the wrist base")
    screw_file = R4["R1"]["SOURCE"].parent / "D405_printed_thumb_screw_4mm.stl"
    screw = trimesh.load_mesh(screw_file)
    stem = m.Manifold(
        m.Mesh(
            np.asarray(screw.vertices, dtype=np.float32),
            np.asarray(screw.faces, dtype=np.uint32),
        )
    )
    fitted = stem.translate((0, 0, -6)).rotate((0, -ANGLE, 0)).translate((0, 0, REAR_SEAT))
    if stem.is_empty() or ((base + wedge) ^ fitted).volume() > 0.05:
        raise ValueError("The existing printed tripod screw does not clear the mount")
    for y in (-4.05, 4.05):
        if base.ray_cast((0, y, -6), (0, y, 10)):
            raise ValueError("An original wrist fastener bore moved or closed")


def main():
    base = wrist_base()
    wedge = camera_wedge()
    verify(base, wedge)
    R4["export"](wrist_plate(2.8).rotate((180, 0, 0)), "D405_pin_fit_gauge_W1", HERE)
    R4["export"](base.rotate((180, 0, 0)), "D405_wrist_base_W1", HERE)
    R4["export"](wedge, "D405_wedge_35deg_W1", HERE)


if __name__ == "__main__":
    main()
