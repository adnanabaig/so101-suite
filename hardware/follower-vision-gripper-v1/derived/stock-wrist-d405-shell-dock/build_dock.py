"""Draft a keyed wrist adapter, slide-on D405 case, and snap bezel."""

from pathlib import Path
from runpy import run_path

import numpy as np

HERE = Path(__file__).resolve().parent
SHELL = run_path(str(HERE.parent / "stock-wrist-d405-shell" / "build_shell.py"))
S1 = SHELL["S1"]
m = SHELL["m"]
box = SHELL["box"]
pair = SHELL["pair"]
camera_frame = SHELL["camera_frame"]
as_mesh = SHELL["as_mesh"]

RAIL_Y = 14.8
RAIL_FRONT = -10.8
RAIL_REAR = 11.8
DECK_FRONT = -14.2
DECK_REAR = 15.8
DECK_TOP = -4.65
DECK_BOTTOM = -10.35
LATCH_SPREAD = 1.15


def rail_profile(points, start, end):
    return S1["side_profile"]([(RAIL_Y + y, z) for y, z in points], start, end)


def rail():
    return rail_profile([(-3.85, -7.65), (3.85, -7.65), (2.48, -4.4), (2.48, -3.7),
                         (-2.48, -3.7), (-2.48, -4.4)], RAIL_FRONT, RAIL_REAR)


def track():
    return rail_profile([(-4.18, -7.93), (4.18, -7.93), (2.77, -4.4), (2.77, -4.35),
                         (-2.77, -4.35), (-2.77, -4.4)],
                        RAIL_FRONT - 0.27, DECK_REAR + 1)


def dock_latch():
    beam = box(-9.8, 13.8, 21.96, 24.38, -7.64, -5.04)
    hook = SHELL["prism_xy"]([(-9.8, 22.25), (-7.60, 20.62), (-5.50, 20.62),
                             (-5.50, 22.25)], -7.5, -5.14)
    thumb = box(-8.0, -3.0, 23.95, 27.4, -7.64, -5.04)
    return beam + hook + thumb


def latch_root():
    return box(7.5, 14.8, 22.0, 24.3, -7.10, -3.5)


def rear_case():
    return SHELL["pocket"]() + pair(rail()) + latch_root() + dock_latch()


def front_bezel():
    return SHELL["bezel_frame"]() + pair(SHELL["latch_finger"]())


def angled_adapter():
    original = S1["I2"]["bracket"](m.Manifold())
    base = original - camera_frame(box(-45, 45, -40, 40, DECK_TOP, 62))
    upper = box(DECK_FRONT, DECK_REAR, -21.72, 21.72, DECK_BOTTOM, DECK_TOP)
    notch = box(-9.3, -5.18, 20.36, 22.2, -7.83, -4.9)
    adapter = (base + camera_frame(upper)) - camera_frame(pair(track()) + notch)
    for y in S1["I1"]["WRIST_SCREW_Y"]:
        driver = m.Manifold.cylinder(110, 3.1, circular_segments=96).translate((0, y, 0))
        adapter -= driver
    return adapter


def verify(adapter, case, bezel):
    for name, solid in (("adapter", adapter), ("case", case), ("bezel", bezel)):
        mesh = as_mesh(solid)
        assert solid.status() == m.Error.NoError and len(solid.decompose()) == 1, name
        assert mesh.is_watertight and mesh.is_volume, name
    old = S1["cradle"]()
    below_seat = box(-100, 100, -100, 100, -20, -0.05)
    assert ((adapter - old) ^ below_seat).volume() < 0.01, "extra material at wrist seat"
    assert ((old - adapter) ^ below_seat).volume() < 0.01, "missing wrist material"
    for y in S1["I1"]["WRIST_SCREW_Y"]:
        driver = m.Manifold.cylinder(110, 3.06, circular_segments=96).translate((0, y, 0.02))
        assert (adapter ^ driver).volume() < 0.02, "driver access"

    installed = camera_frame(case)
    assert (adapter ^ installed).volume() < 0.02, "adapter and case interfere when seated"
    spread = SHELL["pocket"]() + pair(rail()) + latch_root()
    spread += dock_latch().translate((0, LATCH_SPREAD, 0))
    for x in np.linspace(0, 33, 133):
        moving = camera_frame(spread.translate((float(x), 0, 0)))
        assert (adapter ^ moving).volume() < 0.02, f"case insertion at {x:g} mm"
    withdraw = camera_frame(dock_latch().translate((0.7, 0, 0)))
    assert (adapter ^ withdraw).volume() > 0.3, "dock latch misses the withdrawal stop"
    for y_sign in (-1, 1):
        one_rail = rail() if y_sign == 1 else rail().mirror((0, 1, 0))
        lift = camera_frame(one_rail.translate((0, 0, 0.65)))
        stop = camera_frame(one_rail.translate((-0.65, 0, 0)))
        assert (adapter ^ lift).volume() > 0.4, "rail misses its vertical capture"
        assert (adapter ^ stop).volume() > 0.4, "rail misses its forward hard stop"

    camera = box(-11.575, 11.575, -21.075, 21.075, 0.03, 42.18)
    for height in np.linspace(0, 50, 101):
        moving = camera.translate((0, 0, float(height)))
        assert (moving ^ case).volume() < 0.02, f"camera insertion at {height:g} mm"
    assert (bezel ^ camera).volume() < 0.02, "bezel pinches camera"
    assert (case ^ bezel).volume() < 0.02, "bezel over the camera case"
    bezel_spread = SHELL["bezel_frame"]() + pair(SHELL["latch_finger"]().translate(
        (0, SHELL["LATCH_SPREAD"], 0)
    ))
    for x in np.linspace(0, 28, 113):
        assert (case ^ bezel_spread.translate((-float(x), 0, 0))).volume() < 0.02, "bezel insertion"
    usb = box(1.25, 17, 21, 36, 12, 29)
    optics = box(-20, -11.575, -19.9, 19.9, 5, 38)
    assert ((case + bezel) ^ (pair(usb) + optics)).volume() < 0.02, "camera keepouts"
    print("One watertight solid per part; stock wrist and driver, both rail captures and stops, "
          "latch withdrawal, camera and bezel insertion, and optical and USB keepouts checked.")


def export(part, name):
    grounded = part.translate((0, 0, -part.bounding_box()[2]))
    as_mesh(grounded).export(HERE / f"D405_Dock_{name}_Draft.stl")


if __name__ == "__main__":
    adapter, case, bezel = angled_adapter(), rear_case(), front_bezel()
    verify(adapter, case, bezel)
    export(adapter.rotate((0, S1["PITCH"], 0)), "Wrist_Adapter")
    export(case, "Rear_Case")
    export(bezel.rotate((0, -90, 0)), "Front_Bezel")
