"""Evaluate the captive-horn Norma split without creating print geometry."""

import argparse
from pathlib import Path
from runpy import run_path

import numpy as np
from manifold3d import Manifold

SOURCE = Path(__file__).resolve().parent.parent / "norma-d405/scripts/check_norma.py"
NORMA = run_path(str(SOURCE))
HORN_CENTER = (24.78, -2.54)
CASE_REFERENCE_Z = 20.527
FACE_SPLIT_Z = 25.0


def cylinder(radius, bottom, top):
    return Manifold.cylinder(top - bottom, radius, circular_segments=96).translate(
        (*HORN_CENTER, bottom)
    )


def maximum_overlap(fixed, moving, axis, low, high):
    return max(
        (fixed ^ moving.translate(tuple(offset if index == axis else 0 for index in range(3)))).volume()
        for offset in np.linspace(low, high, round((high - low) * 4) + 1)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    units = parser.add_mutually_exclusive_group(required=True)
    units.add_argument("--nominal-step", action="store_true", help="Use the Norma reference horn and screw.")
    units.add_argument("--horn-od", type=float, help="Measured maximum metal disk diameter in mm.")
    parser.add_argument("--projection", type=float, help="Case datum to outer disk face, in mm.")
    parser.add_argument("--center-screw-projection", type=float, help="Case datum to screw tip, in mm.")
    parser.add_argument("--case-datum-z", type=float, default=CASE_REFERENCE_Z)
    args = parser.parse_args()
    base = NORMA["mf"](NORMA["load"](0))
    gear = NORMA["mf"](NORMA["load"](1))
    face = base ^ Manifold.cube((74, 90, FACE_SPLIT_Z)).translate((-5, -45, 0))
    carrier = base - face
    if args.nominal_step:
        horn = NORMA["mf"](NORMA["load"](32)) + NORMA["mf"](NORMA["load"](33))
    else:
        if args.horn_od <= 0 or args.projection is None or args.projection <= 0:
            parser.error("Provide a positive measured --horn-od and --projection.")
        if args.center_screw_projection is not None and args.center_screw_projection <= 0:
            parser.error("Center screw projection must be positive.")
        outer_z = args.case_datum_z - args.projection
        horn = cylinder(args.horn_od / 2 + 0.25, outer_z - 0.15, args.case_datum_z)
        screw_z = args.case_datum_z - (args.center_screw_projection or args.projection)
        if screw_z < outer_z:
            horn += cylinder(3.0, screw_z - 0.15, outer_z + 0.05)
    print(f"Face and carrier components: {len(face.decompose())}, {len(carrier.decompose())}")
    print(f"Original base / incoming horn maximum: {maximum_overlap(base, horn, 0, 0, 47):.2f} mm³")
    print(f"Split carrier / incoming horn maximum: {maximum_overlap(carrier, horn, 0, 0, 47):.2f} mm³")
    print(f"Incoming face / seated horn maximum: {maximum_overlap(horn, face, 2, -20, 0):.2f} mm³")
    print(f"Horn envelope / existing gear at seat: {(horn ^ gear).volume():.2f} mm³")


if __name__ == "__main__":
    main()
