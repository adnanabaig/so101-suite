"""Export the WO-015 bracket and D405 envelope in the simulation gripper frame."""
from pathlib import Path
from runpy import run_path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REGISTRATION = HERE.parent / "stock-wrist-d405-r3-two-part/export_arm_sweep.py"
OUTPUT = ROOT / "frontend/public/assets/rig-models/model-02"


def main() -> None:
    # The existing CAD registration maps the model gripper frame in metres
    # onto the physical bracket frame in millimetres. Invert it for the viewer.
    gripper_to_cad = run_path(str(REGISTRATION))["G2R"]
    cad_to_gripper = np.linalg.inv(gripper_to_cad)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for original, filename in (
        ("D405_StockWrist_Minimal.stl", "wrist-bracket.stl"),
        ("D405_body_envelope.stl", "d405-housing.stl"),
    ):
        source = trimesh.load_mesh(HERE / "cad" / original)
        source.apply_transform(cad_to_gripper)
        source.export(OUTPUT / filename)


if __name__ == "__main__":
    main()
