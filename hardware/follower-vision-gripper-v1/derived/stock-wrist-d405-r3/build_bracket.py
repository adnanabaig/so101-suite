"""Restore a solid web between the D405 tripod slot and the R2 tool window."""

from pathlib import Path
from runpy import run_path

import manifold3d
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
R2 = run_path(str(HERE.parent / "stock-wrist-d405-r2" / "build_bracket.py"))
R1 = R2["R1"]
NAME = "D405_stock_wrist_35deg_R3"
ANGLE = np.deg2rad(35)
COS, SIN = np.cos(ANGLE), np.sin(ANGLE)
TO_PLATE = np.array([[COS, -SIN, 0], [0, 0, 1], [-SIN, -COS, 0]])
PLATE_BACK = -144.8436
PLATE_FRONT = -140.8436
SLOT_WIDTH = 6.7
SLOT_HEIGHT = 21.9
NEAR_EDGE = 19.0
FAR_EDGE = 32.96
ORIGINAL_CENTER = 22.61


def in_frame(solid, basis):
    return solid.transform(np.column_stack((basis, np.zeros(3))))


def revise_plate(source):
    plate_frame = in_frame(source, TO_PLATE)
    patch = manifold3d.Manifold.cube((22.6, 8, 4)).translate((11.3, 17.9, PLATE_BACK))
    radius = SLOT_WIDTH / 2
    ends = [
        manifold3d.Manifold.cylinder(6, radius, circular_segments=96).translate(
            (center, SLOT_HEIGHT, PLATE_BACK - 1)
        )
        for center in (NEAR_EDGE + radius, FAR_EDGE - radius)
    ]
    revised = (plate_frame + patch) - manifold3d.Manifold.batch_hull(ends)
    return in_frame(revised, TO_PLATE.T)


def verify_tripod(bracket):
    plate = in_frame(bracket, TO_PLATE)
    tool_edge = (R1["SCREW_X"] + R2["DRIVER_DIAMETER"] / 2 + SIN * PLATE_FRONT) / COS
    if NEAR_EDGE - tool_edge < 2.4:
        raise ValueError("Tripod slot and the driver window need a solid web")
    web_probe = (NEAR_EDGE + tool_edge) / 2
    for height in (SLOT_HEIGHT - 1.5, SLOT_HEIGHT, SLOT_HEIGHT + 1.5):
        hits = plate.ray_cast(
            (web_probe, height, PLATE_BACK - 0.2),
            (web_probe, height, PLATE_FRONT + 0.2),
        )
        if len(hits) != 2 or abs(hits[1].position[2] - hits[0].position[2] - 4) > 0.01:
            raise ValueError("The tripod web does not span the full plate")

    screw_path = R1["SOURCE"].parent / "D405_printed_thumb_screw_4mm.stl"
    screw_mesh = trimesh.load_mesh(screw_path)
    screw = manifold3d.Manifold(
        manifold3d.Mesh(
            np.asarray(screw_mesh.vertices, dtype=np.float32),
            np.asarray(screw_mesh.faces, dtype=np.uint32),
        )
    )
    if screw.status() != manifold3d.Error.NoError or screw.is_empty():
        raise ValueError("Could not validate the existing printed tripod screw")
    for position in (ORIGINAL_CENTER, FAR_EDGE - SLOT_WIDTH / 2):
        fitted = screw.translate((position, SLOT_HEIGHT, PLATE_BACK - 6))
        if (plate ^ fitted).volume() > 0.05:
            raise ValueError("The existing tripod screw intersects the bracket")
    return NEAR_EDGE - tool_edge


def main():
    source = R1["load_bracket"]()
    bracket = R2["clear_tool_paths_and_locator"](revise_plate(source.set_tolerance(0.0001)))
    R2["verify"](source, bracket)
    web = verify_tripod(bracket)
    mesh = bracket.to_mesh64()
    printable = trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts)
    if not printable.is_watertight or not printable.is_volume:
        raise ValueError("Bracket must be a watertight printable solid")
    printable.apply_translation(-printable.bounds[0])
    printable.apply_translation((-printable.extents[0] / 2, -printable.extents[1] / 2, 0))
    path = HERE / f"{NAME}.stl"
    printable.export(path)
    if not trimesh.load_mesh(path).is_watertight:
        raise ValueError("The STL lost watertightness after export")
    print(f"Verified tripod slot web: {web:.2f} mm minimum across the 4 mm plate")
    print(f"Bounds (mm): {printable.extents.round(2)}")


if __name__ == "__main__":
    main()
