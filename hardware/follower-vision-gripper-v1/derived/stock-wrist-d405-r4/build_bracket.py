"""Register two solid D405 bracket locators to the stock follower wrist."""

from pathlib import Path
from runpy import run_path

import manifold3d as manifold
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
R3 = run_path(str(HERE.parent / "stock-wrist-d405-r3" / "build_bracket.py"))
R2, R1 = R3["R2"], R3["R1"]
WRIST_STL = (
    HERE.parents[3]
    / "src/so101/simulation/assets/robotstudio_so101/assets/wrist_roll_follower_so101_v1.stl"
)
FACE_Y = 139.2989
WRIST_FACE_Y = -24.218
WRIST_SCREW_MIDPOINT = (-0.949, 24.3585)
BRACKET_SCREW_MIDPOINT = (R1["SCREW_X"], np.mean(R1["SCREW_HEIGHTS"]))
WRIST_RECESSES = ((-8.55, 14.10), (-8.55, 34.70))
PIN_DIAMETERS = (3.3, 3.15)
PIN_HEIGHTS = (2.25, 2.85)
PIN_CHAMFER = 0.45


def bracket_center(wrist_x, wrist_z):
    return (
        BRACKET_SCREW_MIDPOINT[0] - (wrist_z - WRIST_SCREW_MIDPOINT[1]),
        BRACKET_SCREW_MIDPOINT[1] + (wrist_x - WRIST_SCREW_MIDPOINT[0]),
    )


def pins():
    for recess, diameter, height in zip(WRIST_RECESSES, PIN_DIAMETERS, PIN_HEIGHTS, strict=True):
        yield *bracket_center(*recess), diameter, height


def locator(height, diameter, embed=0.75):
    radius = diameter / 2
    stem = manifold.Manifold.cylinder(height - PIN_CHAMFER + embed, radius, circular_segments=64)
    tip = manifold.Manifold.cylinder(
        PIN_CHAMFER, radius, radius - PIN_CHAMFER, circular_segments=64
    ).translate((0, 0, height - PIN_CHAMFER + embed))
    return stem + tip


def add_locators(bracket):
    cylinder = R1["cylinder_along_y"]
    bracket -= cylinder(R1["LOCATOR_X"], R1["LOCATOR_Z"], FACE_Y + 0.001, 144, 4.4)
    bracket -= cylinder(78.9295, 28.7, FACE_Y + 0.001, 144, 3.8)
    for index, (x, z, diameter, height) in enumerate(pins()):
        embed = 4.6 if index == 0 else 0.75
        bracket += (
            locator(height, diameter, embed).rotate((-90, 0, 0)).translate((x, FACE_Y - embed, z))
        )
    return bracket


def fit_gauge():
    plate = manifold.Manifold.cube((30, 21, 2.8)).translate((74.2, 8.6, 0))
    for z in R1["SCREW_HEIGHTS"]:
        plate -= manifold.Manifold.cylinder(4.8, 1.65, circular_segments=64).translate(
            (R1["SCREW_X"], z, -1)
        )
    for x, z, diameter, height in pins():
        plate += locator(height, diameter).translate((x, z, 2.8 - 0.75))
    return plate


def verify_pin_clearance():
    wrist = trimesh.load_mesh(WRIST_STL)
    triangles = wrist.triangles * 1000
    origin = triangles[:, 0]
    first = triangles[:, 1] - origin
    second = triangles[:, 2] - origin
    determinant = first[:, 0] * second[:, 2] - first[:, 2] * second[:, 0]
    for (x, z), diameter, height in zip(WRIST_RECESSES, PIN_DIAMETERS, PIN_HEIGHTS, strict=True):
        for fraction in (0, 0.25, 0.5, 0.75, 1.0):
            for angle in np.linspace(0, 2 * np.pi, 64, endpoint=False):
                radius = diameter / 2 * fraction
                offset = np.array([x + radius * np.cos(angle), 0, z + radius * np.sin(angle)])
                projected = offset - origin
                with np.errstate(divide="ignore", invalid="ignore"):
                    u = (
                        projected[:, 0] * second[:, 2] - projected[:, 2] * second[:, 0]
                    ) / determinant
                    v = (
                        first[:, 0] * projected[:, 2] - first[:, 2] * projected[:, 0]
                    ) / determinant
                    hits = (determinant != 0) & (u >= 0) & (v >= 0) & (u + v <= 1)
                    depth = origin[hits, 1] + first[hits, 1] * u[hits] + second[hits, 1] * v[hits]
                tip_height = min(height, height - PIN_CHAMFER + diameter / 2 - radius)
                if any(
                    WRIST_FACE_Y - 0.01 <= point <= WRIST_FACE_Y + tip_height for point in depth
                ):
                    raise ValueError(
                        f"Locator at wrist ({x}, {z}) crosses the nominal mesh "
                        f"at radial distance {radius:.2f} mm"
                    )


def export(solid, name, output_directory=HERE):
    mesh = solid.set_tolerance(0.0001).to_mesh64()
    model = trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts)
    if not model.is_volume or len(solid.decompose()) != 1:
        raise ValueError(f"{name} must be one watertight solid")
    model.apply_translation(-model.bounds[0])
    model.apply_translation((-model.extents[0] / 2, -model.extents[1] / 2, 0))
    path = output_directory / f"{name}.stl"
    model.export(path)
    if not trimesh.load_mesh(path).is_volume:
        raise ValueError(f"{name} STL failed readback")
    print(name, model.extents.round(2), round(model.volume / 1000, 2), "cm³")


def main():
    source = R1["load_bracket"]()
    r3 = R2["clear_tool_paths_and_locator"](
        R3["revise_plate"](source.set_tolerance(0.0001)), relieve_locator=False
    )
    bracket = add_locators(r3)
    R2["verify"](source, bracket)
    R3["verify_tripod"](bracket)
    verify_pin_clearance()
    export(bracket, "D405_stock_wrist_35deg_R4")
    export(fit_gauge(), "D405_two_locator_fit_gauge_R4")


if __name__ == "__main__":
    main()
