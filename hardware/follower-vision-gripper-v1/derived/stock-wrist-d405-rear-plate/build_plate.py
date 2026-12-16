"""Build the single-piece D405 rear screw plate and angled stock wrist mount."""

from pathlib import Path
from runpy import run_path

import numpy as np

HERE = Path(__file__).resolve().parent
SHELL = run_path(str(HERE.parent / "stock-wrist-d405-shell" / "build_shell.py"))
S1 = SHELL["S1"]
m = SHELL["m"]
box = SHELL["box"]
as_mesh = SHELL["as_mesh"]
camera_frame = SHELL["camera_frame"]

CAMERA_REAR = 11.5
PLATE_THICKNESS = 5.0
PLATE_BACK = CAMERA_REAR + PLATE_THICKNESS
SCREW_Y = (-10.0, 10.0)
SCREW_ROW_Z = 21.0
VERTICAL_ALLOWANCE = 0.7
SLOT_WIDTH = 3.4
SCREW_LENGTH = 8.0


def axial_cylinder(y, z, radius, start, end):
    return m.Manifold.cylinder(end - start, radius, circular_segments=96).rotate(
        (0, 90, 0)
    ).translate((start, y, z))


def screw_slot(y):
    radius = SLOT_WIDTH / 2
    lo = SCREW_ROW_Z - VERTICAL_ALLOWANCE
    hi = SCREW_ROW_Z + VERTICAL_ALLOWANCE
    front, back = CAMERA_REAR - 0.15, PLATE_BACK + 0.15
    return (
        axial_cylinder(y, lo, radius, front, back)
        + axial_cylinder(y, hi, radius, front, back)
        + box(front, back, y - radius, y + radius, lo, hi)
    )


def rear_plate():
    return S1["side_profile"](
        [(-17, 1), (17, 1), (20, 4), (20, 38),
         (17, 41), (-17, 41), (-20, 38), (-20, 4)],
        CAMERA_REAR, PLATE_BACK,
    )


def gusset(y_center):
    points = [(-15, -8.0), (-11, -13), (4, -13), (16.4, -4.0),
              (16.4, 12.5), (11.7, 12.5), (10.7, -3.4), (-8, -3.4)]
    return m.CrossSection([points]).extrude(5).transform(
        [[1, 0, 0, 0], [0, 0, -1, y_center + 2.5], [0, 1, 0, 0]]
    )


def mount():
    source = S1["I2"]["bracket"](m.Manifold())
    wrist = source - camera_frame(box(-45, 45, -40, 40, -0.2, 62))
    ledge = box(3.8, 16.4, -15.5, 15.5, -3.8, 0)
    neck = box(11.56, 16.4, -15.5, 15.5, -2.0, 4.0)
    lower = gusset(-9.7) + gusset(9.7) - box(-16, CAMERA_REAR, -18, 18, 0, 45)
    plate = rear_plate() + ledge + neck + lower
    for y in SCREW_Y:
        plate -= screw_slot(y)
    installed = wrist + camera_frame(plate)
    for y in S1["I1"]["WRIST_SCREW_Y"]:
        driver = m.Manifold.cylinder(110, 3.1, circular_segments=96).translate((0, y, 0))
        installed -= driver
    return installed


def verify(installed):
    mesh = as_mesh(installed)
    assert len(installed.decompose()) == 1 and mesh.is_watertight and mesh.is_volume, "part integrity"
    old = S1["cradle"]()
    below_seat = box(-100, 100, -100, 100, -20, -0.05)
    assert ((installed - old) ^ below_seat).volume() < 0.01, "new material at wrist seat"
    assert ((old - installed) ^ below_seat).volume() < 0.01, "missing wrist material"
    for y in S1["I1"]["WRIST_SCREW_Y"]:
        driver = m.Manifold.cylinder(110, 3.06, circular_segments=96).translate((0, y, 0.02))
        assert (installed ^ driver).volume() < 0.02, "wrist driver shaft access"
    for y in SCREW_Y:
        for z in np.linspace(SCREW_ROW_Z - VERTICAL_ALLOWANCE, SCREW_ROW_Z + VERTICAL_ALLOWANCE, 5):
            shank = axial_cylinder(y, float(z), 1.55, CAMERA_REAR - 0.1, PLATE_BACK)
            driver = axial_cylinder(y, float(z), 3.3, PLATE_BACK + 0.02, 60)
            assert ((installed ^ camera_frame(shank + driver)).volume() < 0.02), "camera screw/driver access"

    maximum_body = box(CAMERA_REAR - 23.15, CAMERA_REAR - 0.01, -21.075, 21.075, 0.01, 42.18)
    usb = box(1.25, 17, 21, 36, 12, 29)
    optics = box(-24, -11.65, -20.3, 20.3, 3.0, 39)
    assert (installed ^ camera_frame(SHELL["pair"](usb) + optics)).volume() < 0.02, "optical/USB keepout"
    for x in np.linspace(-20, 0, 81):
        assert (installed ^ camera_frame(maximum_body.translate((float(x), 0, 0)))).volume() < 0.02, "camera seating"
    ledge_contact = box(4.0, 11.1, -14, 14, -0.4, -0.1)
    assert (installed ^ camera_frame(ledge_contact)).volume() > 39, "camera seating ledge"
    assert 0 < SCREW_LENGTH - PLATE_THICKNESS < 4, "camera screw insertion"
    print("Watertight one-piece mount; stock wrist, driver passages, screw slots, "
          "camera seating, USB and optics verified. Nominal screw insertion: 3.0 mm.")


if __name__ == "__main__":
    part = mount()
    verify(part)
    orient = part.rotate((0, S1["PITCH"], 0))
    grounded = orient.translate((0, 0, -orient.bounding_box()[2]))
    as_mesh(grounded).export(HERE / "D405_Rear_Screw_Plate_Draft.stl")
