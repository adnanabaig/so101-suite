"""D405 S3 window latches for the unchanged S2 stock-wrist cradle."""

from pathlib import Path

import numpy as np

from build_cap import S1, cap as s2_cap, fingers as s2_fingers, INWARD_PER_ARM
from build_mount import camera_envelope, camera_pocket, cradle, verify as verify_cradle

HERE = Path(__file__).resolve().parent
BLOCK = S1["block"]
FRAME = S1["camera_frame"]


def spring_arm():
    arm = S1["side_profile"](
        [
            (25.30, 19.6), (27.80, 19.6), (27.80, 45.0),
            (25.55, 45.0), (24.10, 29.7), (24.10, 22.45),
        ],
        -13.0,
        -1.0,
    )
    # The catch is exposed through the window when seated. The angled
    # entrance below the window spreads the arm over the catch crest.
    return arm - BLOCK(-11.0, -3.0, 23.85, 28.0, 23.55, 29.25)


def lid():
    old_arm = s2_fingers(INWARD_PER_ARM)
    cap_shell = s2_cap() - (old_arm + old_arm.mirror((0, 1, 0)))
    pad = BLOCK(-7, 8, 10, 16, 42.25, 42.55)
    return cap_shell + pad + pad.mirror((0, 1, 0))


def retainer():
    arm = spring_arm()
    return lid() + arm + arm.mirror((0, 1, 0))


def verify(cap):
    pocket = camera_pocket(1.8)
    assembled = cradle()
    verify_cradle(assembled, cap)
    if (pocket ^ cap).volume() > 0.01:
        raise ValueError("The seated cap binds on the cradle before the catches enter the windows")
    if (camera_envelope() ^ cap).volume() > 0.01:
        raise ValueError("The cap binds on the maximum camera housing")
    for side in (1, -1):
        arm = spring_arm()
        if side < 0:
            arm = arm.mirror((0, 1, 0))
        if (arm.translate((0, 0, 1.1)) ^ pocket).volume() < 4:
            raise ValueError("A hook fails to engage its catch during upward pull")
    arm = spring_arm().translate((0, 1.10, 0))
    spread = lid() + arm + arm.mirror((0, 1, 0))
    for height in np.linspace(0, 30, 61):
        shifted = spread.translate((0, 0, float(height)))
        if (shifted ^ pocket).volume() > 0.02 or (FRAME(shifted) ^ assembled).volume() > 0.02:
            raise ValueError(f"The cap interrupts the insertion path at {height:.1f} mm")
    print("Both catch windows seat and engage on lift. Flexed insertion and maximum camera size verified.")


if __name__ == "__main__":
    cap = retainer()
    verify(cap)
    S1["I1"]["R4"]["export"](cap.rotate((0, -90, 0)), "D405_S3_Window_Snap_Cap", HERE)
