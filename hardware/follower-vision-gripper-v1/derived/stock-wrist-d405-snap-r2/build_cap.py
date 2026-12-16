"""Build and check the S2 retainer against the existing S1 cradle."""

from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree
from zipfile import ZipFile

import manifold3d as manifold
import numpy as np

HERE = Path(__file__).resolve().parent
S1 = run_path(str(HERE.parent / "stock-wrist-d405-snap-r1" / "build_mount.py"))
INWARD_PER_ARM = 0.50
NAME = "D405_snap_cap_S2_inward_0p50"


def fingers(inward):
    side_profile = S1["side_profile"]
    # Keep the lid junction where S1 put it. Below 27 mm, shift the two
    # faces together to preserve the lower arm's thickness.
    outside = S1["CAP_OUT"]
    inside = S1["CAP_IN"]
    return side_profile(
        [
            (24.5 - inward, 20.5),
            (outside - inward, 20.5),
            (outside - inward, 27),
            (outside, 45),
            (inside, 45),
            (inside - inward, 27),
            (inside - inward, 23.7),
            (24.05 - inward, 23.7),
            (24.05 - inward, 22.2),
        ],
        *S1["LATCH_X"],
    )


def cap():
    lid_and_rear_grip = S1["cap"]() - (fingers(0) + fingers(0).mirror((0, 1, 0)))
    finger = fingers(INWARD_PER_ARM)
    return lid_and_rear_grip + finger + finger.mirror((0, 1, 0))


def bench_cradle():
    plate = HERE.parent / "stock-wrist-d405-snap-r1" / "D405_S1_Fit_Test.3mf"
    with ZipFile(plate) as project:
        model = ElementTree.fromstring(project.read("3D/Objects/object_2.model"))
    vertices = np.array([[float(vertex.attrib[axis]) for axis in "xyz"]
                         for vertex in model.findall(".//{*}vertex")])
    faces = np.array([[int(face.attrib[axis]) for axis in ("v1", "v2", "v3")]
                      for face in model.findall(".//{*}triangle")], dtype=np.uint64)
    if len(faces) != 996 or not np.allclose(np.ptp(vertices, axis=0), [29.25, 50.2, 33.8], atol=0.001):
        raise ValueError("Expected the original S1 bench cradle on the fit-test plate")
    vertices -= [0.075, 0, vertices.min(axis=0)[2] + 1.8]
    return manifold.Manifold(manifold.Mesh64(vertices, faces))


def verify(retainer):
    original = S1["cap"]()
    cradle = bench_cradle()
    if cradle.is_empty():
        raise ValueError("Could not reconstruct the S1 fit-test cradle")
    room = S1["block"]
    nominal_camera = room(-11.5, 11.5, -21, 21, 0, 42)
    overhead = room(-30, 30, -40, 40, 45, 60)
    if (retainer ^ nominal_camera).volume() > 0.001:
        raise ValueError("The revised cap interferes with the camera")
    if ((retainer ^ overhead) - (original ^ overhead)).volume() > 0.001:
        raise ValueError("The lid was modified")

    # The arm faces press in by 0.05 mm at the crest and the hook tips
    # flex out by 0.15 mm against the stem below the catch.
    contact = room(-10.51, -3.49, 25.049, 25.101, 23.99, 25.52)
    contact += room(-10.51, -3.49, 23.549, 23.701, 21.63, 23.71)
    contact += contact.mirror((0, 1, 0))
    overlap = retainer ^ cradle
    if (overlap - contact).volume() > 0.015 or overlap.volume() < 0.35:
        raise ValueError(f"Contact extends outside the intended catch surfaces: {overlap.volume():.3f} mm³")
    camera_frame = S1["camera_frame"]
    full_overlap = camera_frame(retainer) ^ S1["cradle"]()
    if (full_overlap - camera_frame(contact)).volume() > 0.015:
        raise ValueError("The retainer clashes with the full S1 cradle outside the catch surfaces")

    retained_before = (original.translate((0, 0, 0.9)) ^ cradle).volume()
    retained_after = (retainer.translate((0, 0, 0.9)) ^ cradle).volume()
    if retained_after <= retained_before:
        raise ValueError("The revised hooks do not catch more of the lip")
    print(f"Bench catch overlap after 0.9 mm lift: {retained_before:.2f} → {retained_after:.2f} mm³")
    print(f"Seated elastic contact: {overlap.volume():.2f} mm³ over two catch faces")

    # With the fingers flexed outward, verify an unobstructed insertion path.
    finger = fingers(INWARD_PER_ARM)
    crown = retainer - (finger + finger.mirror((0, 1, 0)))
    spread = finger.translate((0, 1.65, 0))
    spread = crown + spread + spread.mirror((0, 1, 0))
    for height in np.linspace(0, 27, 55):
        if (spread.translate((0, 0, float(height))) ^ cradle).volume() > 0.015:
            raise ValueError(f"The spread cap catches during insertion at {height:.1f} mm")


if __name__ == "__main__":
    retainer = cap()
    verify(retainer)
    S1["I1"]["R4"]["export"](retainer.rotate((0, -90, 0)), NAME, HERE)
