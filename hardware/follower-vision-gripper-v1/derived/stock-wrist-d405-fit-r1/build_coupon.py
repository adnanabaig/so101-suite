"""Make a stock-wrist D405 interface fit coupon from the printed 3MF."""

from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import manifold3d
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "stock-wrist-d405" / "D405_35deg_bracket_screw_and_bed_scraper.3mf"
NAME = "D405_stock_wrist_fit_R1"
SCREW_X = 89.1795
SCREW_HEIGHTS = (16.9, 25.0)
SCREW_SEAT_Y = 137.2989
LOCATOR_X = 99.4295
LOCATOR_Z = 13.32


def cylinder_along_y(x, z, start, end, diameter):
    return (
        manifold3d.Manifold.cylinder(end - start, diameter / 2, circular_segments=96)
        .rotate((-90, 0, 0))
        .translate((x, start, z))
    )


def load_bracket():
    with ZipFile(SOURCE) as archive:
        model = ElementTree.fromstring(archive.read("3D/3dmodel.model"))
    bracket = model.find(".//{*}object[@id='1']")
    if bracket is None or bracket.get("name") != "35 degree stock wrist bracket":
        raise ValueError("Expected the stock-wrist bracket as object 1")
    vertices = np.array(
        [
            [float(vertex.get(axis)) for axis in "xyz"]
            for vertex in bracket.iterfind(".//{*}vertex")
        ],
        dtype=np.float32,
    )
    faces = np.array(
        [
            [int(face.get(f"v{index}")) for index in (1, 2, 3)]
            for face in bracket.iterfind(".//{*}triangle")
        ],
        dtype=np.uint32,
    )
    mesh = manifold3d.Mesh(vertices, faces)
    mesh.merge()
    solid = manifold3d.Manifold(mesh)
    if solid.status() != manifold3d.Error.NoError or solid.is_empty():
        raise ValueError(f"Invalid source bracket mesh: {solid.status()}")
    return solid


def main():
    source = load_bracket()
    crop = manifold3d.Manifold.cube((35, 52, 25.5)).translate((70, 91, 8))
    coupon = source ^ crop
    for z in SCREW_HEIGHTS:
        coupon -= cylinder_along_y(SCREW_X, z, 90, SCREW_SEAT_Y - 0.35, 7.2)
    coupon -= cylinder_along_y(LOCATOR_X, LOCATOR_Z, 136.1, 144, 5.6)
    if coupon.status() != manifold3d.Error.NoError or len(coupon.decompose()) != 1:
        raise ValueError(f"Invalid coupon solid: {coupon.status()}")

    mesh = coupon.to_mesh()
    printable = trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts)
    if not printable.is_watertight or not printable.is_volume:
        raise ValueError("Coupon must be a watertight printable solid")
    printable.apply_translation(-printable.bounds[0])
    printable.apply_translation((-printable.extents[0] / 2, -printable.extents[1] / 2, 0))
    printable.export(HERE / f"{NAME}.stl")
    print(f"Bounds (mm): {printable.extents.round(2)}")
    print(f"Volume (cm³): {printable.volume / 1000:.2f}")


if __name__ == "__main__":
    main()
