"""Review-only revision of WO-015 with tapered seats on the wrist tab."""

from pathlib import Path
from runpy import run_path

import numpy as np
import trimesh
from build123d import Align, Cone, Location, Vector, export_step, export_stl, import_step


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "stock-wrist-d405-minimal"
DESIGN = run_path(str(BASE / "build_minimal.py"))
SEAT_DIAMETER = 5.4  # Approximate 5.0 mm stock head plus diametral clearance.
SEAT_DEPTH = (SEAT_DIAMETER - DESIGN["WRIST_HOLE_D"]) / 2  # 90 degree taper.


def build():
    original, _ = DESIGN["bracket"]()
    bracket = original
    tab_top = DESIGN["T_TAB"]
    bore_radius = DESIGN["WRIST_HOLE_D"] / 2
    overshoot = 0.1
    for x, y, _ in DESIGN["wrist_screws"]():
        seat = Cone(
            bottom_radius=bore_radius,
            top_radius=SEAT_DIAMETER / 2 + overshoot,
            height=SEAT_DEPTH + overshoot,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        ).moved(Location((x, y, tab_top - SEAT_DEPTH)))
        bracket = bracket - seat

    assert bracket.is_valid and len(bracket.solids()) == 1
    assert 0 < original.volume - bracket.volume < 80
    assert tab_top - SEAT_DEPTH >= 2.5
    for x, y, _ in DESIGN["wrist_screws"]():
        # Probe across Y, perpendicular to the teardrop apex.
        assert not bracket.is_inside(Vector(x, y + 2.25, tab_top - 0.2))
        assert bracket.is_inside(Vector(x, y + 2.8, tab_top - 0.2))
        assert bracket.is_inside(Vector(x, y + 2.25, tab_top - SEAT_DEPTH - 0.1))
        assert not bracket.is_inside(Vector(x, y, 0.2))

    output = HERE / "D405_StockWrist_Recess_Review"
    export_step(bracket, str(output.with_suffix(".step")))
    roundtrip = import_step(str(output.with_suffix(".step")))
    assert roundtrip.is_valid and len(roundtrip.solids()) == 1
    assert abs(roundtrip.volume - bracket.volume) / bracket.volume < 0.001
    export_stl(bracket, str(output.with_suffix(".stl")), tolerance=0.01, angular_tolerance=0.1)
    mesh = trimesh.load(output.with_suffix(".stl"))
    assert mesh.is_watertight and mesh.is_volume
    assert abs(mesh.volume - bracket.volume) / bracket.volume < 0.005
    return mesh


def render(mesh):
    views = run_path(str(BASE / "render_views.py"))
    plt = views["plt"]
    fig = plt.figure(figsize=(12, 6))
    ax = fig.add_subplot(121, projection="3d")
    views["draw"](ax, mesh, "tab:orange")
    views["scene_axes"](ax, 50, 65, tuple(zip(*mesh.bounds)))
    ax.set_axis_off()

    ax = fig.add_subplot(122)
    z = DESIGN["T_TAB"]
    radii = np.array([DESIGN["WRIST_HOLE_D"] / 2] * 2 + [SEAT_DIAMETER / 2])
    levels = [0, z - SEAT_DEPTH, z]
    for sign in (-1, 1):
        ax.fill_betweenx(levels, sign * radii, sign * 4.06, color="tab:orange")
    ax.axvline(0, color="0.75", linestyle=":")
    ax.annotate(f"Ø{SEAT_DIAMETER:.1f} mm", (0, z), (0, 5.2), ha="center",
                arrowprops={"arrowstyle": "->"})
    ax.annotate(f"{SEAT_DEPTH:.1f} mm seat depth",
                (radii.mean() + SEAT_DEPTH / 6, z - SEAT_DEPTH / 2), (4.55, 3.2),
                va="center", arrowprops={"arrowstyle": "->"})
    ax.annotate("Ø3.4 mm through", (0, z / 3), (0, -0.9), ha="center",
                arrowprops={"arrowstyle": "->"})
    ax.set(xlim=(-4.6, 8.3), ylim=(-1.4, 5.8), aspect="equal",
           title="One wrist hole, section through screw axis")
    ax.set_axis_off()
    fig.suptitle("D405 stock wrist mount | recessed screw seat review")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(HERE / "Wrist_Seat_Review.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    render(build())
    print("Two open tapered wrist seats verified. STEP round-trip and watertight STL passed.")
