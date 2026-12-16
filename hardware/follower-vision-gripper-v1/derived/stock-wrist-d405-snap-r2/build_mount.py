"""S2 camera cradle. The S1 wrist mounting pattern and camera aim are retained."""

from pathlib import Path

import numpy as np

from build_cap import S1, cap

HERE = Path(__file__).resolve().parent
BLOCK = S1["block"]
CAMERA_FRAME = S1["camera_frame"]
ACCESS_DIAMETER = 6.2


def cylinder(y, radius, bottom, top):
    return S1["m"].Manifold.cylinder(top - bottom, radius, circular_segments=96).translate((0, y, bottom))


def camera_pocket(floor_thickness):
    front, back = S1["FRONT"], S1["BACK"]
    frame = BLOCK(front - 2.6, back + 2.6, -23.9, 23.9, -floor_thickness, 0)
    frame += BLOCK(front - 2.4, front + 0.25, -23.6, 23.6, -0.8, 5)
    for y0, y1 in ((-23.8, -21.12), (21.12, 23.8)):
        frame += BLOCK(front - 2, back + 1.9, y0, y1, -1.2, 6)
    for y0, y1 in ((-19.5, -13), (16, 20.5)):
        frame += BLOCK(back - 0.25, back + 2.5, y0, y1, -1, 23)

    side = S1["SIDE"]
    rail = S1["RAIL_OUT"]
    catch = S1["LATCH_OUT"]
    latch = S1["side_profile"](
        [(side, -1), (rail, -1), (rail, 24), (catch, 24),
         (catch, 25.4), (rail, 28.4), (rail, 32), (side, 32)],
        *S1["LATCH_X"],
    )
    return frame + latch + latch.mirror((0, 1, 0))


def cradle():
    frame = camera_pocket(4) + BLOCK(-9, 9, -14, 14, -6, -2)
    base = S1["I2"]["bracket"](S1["m"].Manifold())
    base -= CAMERA_FRAME(BLOCK(-35, 35, -35, 35, -0.2, 60))
    mount = base + CAMERA_FRAME(frame)
    for y in S1["I1"]["WRIST_SCREW_Y"]:
        mount -= cylinder(y, ACCESS_DIAMETER / 2, 0, 110)
    return mount


def camera_envelope():
    return BLOCK(-11.575, 11.575, -21.075, 21.075, 0.03, 42.18)


def latch_contact():
    contact = BLOCK(-10.51, -3.49, 25.049, 25.101, 23.99, 25.52)
    contact += BLOCK(-10.51, -3.49, 23.549, 23.701, 21.63, 23.71)
    return contact + contact.mirror((0, 1, 0))


def verify_fit_test(pocket, retainer):
    camera = camera_envelope()
    for height in np.linspace(0, 44, 45):
        if (camera.translate((0, 0, float(height))) ^ pocket).volume() > 0.01:
            raise ValueError(f"The fit-test pocket binds at {height:.1f} mm")
    contact = pocket ^ retainer
    if contact.volume() < 0.35 or (contact - latch_contact()).volume() > 0.015:
        raise ValueError("The fit-test pocket does not capture the intended spring contact")
    if (pocket ^ retainer.translate((0, 0, 0.9))).volume() < 10:
        raise ValueError("The fit-test cap does not engage the catch on lift")


def verify(mount, retainer):
    original = S1["cradle"]()
    below = BLOCK(-100, 100, -20, 20, -20, -0.05)
    if ((mount - original) ^ below).volume() > 0.01 or ((original - mount) ^ below).volume() > 0.01:
        raise ValueError("The S1 wrist seating face, pins or screw seats changed")

    # Manufacturer maximum envelope, with a 0.03 mm gap at the floor.
    camera = camera_envelope()
    for height in np.linspace(0, 44, 45):
        if (CAMERA_FRAME(camera.translate((0, 0, float(height)))) ^ mount).volume() > 0.01:
            raise ValueError(f"The camera envelope binds at {height:.1f} mm into the insertion path")
    if (camera ^ retainer).volume() > 0.01:
        raise ValueError("The new cap intrudes into the camera's maximum envelope")
    floor = CAMERA_FRAME(BLOCK(-11.5, 11.5, -21, 21, -0.55, -0.05))
    if (floor ^ mount).volume() < 280:
        raise ValueError("Camera loses too much floor contact")

    for y in S1["I1"]["WRIST_SCREW_Y"]:
        if (mount ^ cylinder(y, 2.95, 0.02, 100)).volume() > 0.01:
            raise ValueError("The screw head or driver path is obstructed")
        if (mount ^ cylinder(y, 1.55, -5.4, 0.2)).volume() > 0.01:
            raise ValueError("The M3 screw shank path is obstructed")

    assembled = mount + CAMERA_FRAME(retainer)
    for sign in (-1, 1):
        usb = BLOCK(1.25, 17, 21, 36, 12, 29)
        if sign < 0:
            usb = usb.mirror((0, 1, 0))
        if (assembled ^ CAMERA_FRAME(usb)).volume() > 0.02:
            raise ValueError("The USB plug keepout is obstructed")
    lenses = CAMERA_FRAME(BLOCK(-20, -11.575, -17, 17, 10, 33))
    if (assembled ^ lenses).volume() > 0.02:
        raise ValueError("The lens keepout is obstructed")
    if ((mount ^ CAMERA_FRAME(retainer)) - CAMERA_FRAME(latch_contact())).volume() > 0.015:
        raise ValueError("The cap and cradle meet outside the intended spring-contact surfaces")
    print("Maximum camera envelope, seat, original wrist face, M3 screw/driver access and USB keepouts verified.")


if __name__ == "__main__":
    retainer = cap()
    mount = cradle()
    verify(mount, retainer)
    fit_test = camera_pocket(1.8)
    verify_fit_test(fit_test, retainer)
    export = S1["I1"]["R4"]["export"]
    export(mount.rotate((0, S1["PITCH"], 0)), "D405_snap_cradle_S2_snug", HERE)
    export(fit_test, "D405_S2_Camera_Base_Fit_Test", HERE)
