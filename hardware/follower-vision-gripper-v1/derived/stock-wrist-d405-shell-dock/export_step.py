"""Convert the dock draft meshes to verified faceted STEP solids in FreeCAD."""

from math import isclose
from pathlib import Path

import FreeCAD
import Mesh
import Part

HERE = Path(__file__).resolve().parent
for stl in sorted(HERE.glob("D405_Dock_*_Draft.stl")):
    mesh = Mesh.Mesh(str(stl))
    if not mesh.isSolid():
        raise ValueError(f"{stl.name} is open")
    shape = Part.Shape()
    shape.makeShapeFromMesh(mesh.Topology, 0.00001)
    solid = Part.makeSolid(shape).removeSplitter()
    if not solid.isValid() or len(solid.Solids) != 1:
        raise ValueError(f"{stl.name} cannot be converted to a single STEP solid")
    step = stl.with_suffix(".step")
    solid.exportStep(str(step))
    loaded = Part.read(str(step))
    if not loaded.isValid() or len(loaded.Solids) != 1:
        raise ValueError(f"{step.name} did not reopen as a single valid solid")
    if not isclose(loaded.Volume, mesh.Volume, rel_tol=1e-5, abs_tol=0.02):
        raise ValueError(f"{step.name} changed volume during export")
    print(f"{step.name}: one valid solid, {loaded.Volume:.2f} mm³")
