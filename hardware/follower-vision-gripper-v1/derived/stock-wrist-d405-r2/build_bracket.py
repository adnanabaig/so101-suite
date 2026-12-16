"""Revise the 35° stock-wrist D405 bracket from the original print mesh."""

from pathlib import Path
from runpy import run_path

import manifold3d
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
R1 = run_path(str(HERE.parent / "stock-wrist-d405-fit-r1" / "build_coupon.py"))
SOURCE = R1["SOURCE"]
NAME = "D405_stock_wrist_35deg_R2"
DRIVER_DIAMETER = 10.2
DRIVER_END = R1["SCREW_SEAT_Y"] - 1.2
LOCATOR_DIAMETER = 6.6


def clear_tool_paths_and_locator(source, *, relieve_locator=True):
    bracket = source
    for height in R1["SCREW_HEIGHTS"]:
        bracket -= R1["cylinder_along_y"](R1["SCREW_X"], height, 90, DRIVER_END, DRIVER_DIAMETER)
    if relieve_locator:
        bracket -= R1["cylinder_along_y"](
            R1["LOCATOR_X"], R1["LOCATOR_Z"], 136.1, 144, LOCATOR_DIAMETER
        )
    # The overlapping tool cuts detach a small fragment between the channels.
    components = sorted(bracket.decompose(), key=lambda solid: solid.volume(), reverse=True)
    if not components or any(solid.volume() > 5 for solid in components[1:]):
        raise ValueError("Tool cuts separated a structural component")
    return components[0]


def verify(source, bracket):
    if bracket.status() != manifold3d.Error.NoError or len(bracket.decompose()) != 1:
        raise ValueError(f"Invalid bracket solid: {bracket.status()}")
    for height in R1["SCREW_HEIGHTS"]:
        x = R1["SCREW_X"]
        if bracket.ray_cast((x, 90, height), (x, 144, height)):
            raise ValueError("A mounting screw bore is obstructed")
        for angle in np.linspace(0, 2 * np.pi, 96, endpoint=False):
            probe_x = x + 5 * np.cos(angle)
            probe_z = height + 5 * np.sin(angle)
            if bracket.ray_cast((probe_x, 90, probe_z), (probe_x, DRIVER_END - 0.1, probe_z)):
                raise ValueError("The 10 mm tool envelope is obstructed")

    # Everything from the original head seats through the mating face in the
    # screw area must remain identical, including the fastener bores.
    seats = manifold3d.Manifold.cube((12, 8, 20)).translate(
        (R1["SCREW_X"] - 6, R1["SCREW_SEAT_Y"] - 0.05, 11)
    )
    if abs(((source - bracket) ^ seats).volume()) > 1e-4:
        raise ValueError("The original screw head seats or mounting bores changed")


def main():
    source = R1["load_bracket"]()
    bracket = clear_tool_paths_and_locator(source)
    verify(source, bracket)
    mesh = bracket.to_mesh()
    printable = trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts)
    if not printable.is_watertight or not printable.is_volume:
        raise ValueError("Bracket must be a watertight printable solid")
    printable.apply_translation(-printable.bounds[0])
    printable.apply_translation((-printable.extents[0] / 2, -printable.extents[1] / 2, 0))
    printable.export(HERE / f"{NAME}.stl")
    print(f"Bounds (mm): {printable.extents.round(2)}")
    print(f"Volume: {printable.volume / 1000:.2f} cm³")
    print(f"Material retained: {100 * bracket.volume() / source.volume():.1f}%")


if __name__ == "__main__":
    main()
