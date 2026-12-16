"""Export faceted solid STEP copies of the draft meshes using FreeCAD Python."""

from math import isclose
from pathlib import Path

import FreeCAD
import Mesh
import Part

HERE = Path(__file__).resolve().parent
for part in ("D405_Shell_Rear_Draft", "D405_Shell_Bezel_Draft"):
    source = Mesh.Mesh(str(HERE / f"{part}.stl"))
    if not source.isSolid():
        raise ValueError(f"{part} has an open mesh")
    shape = Part.Shape()
    shape.makeShapeFromMesh(source.Topology, 0.00001)
    solid = Part.makeSolid(shape).removeSplitter()
    if not solid.isValid() or len(solid.Solids) != 1:
        raise ValueError(f"{part} did not convert to one valid solid")
    path = HERE / f"{part}.step"
    solid.exportStep(str(path))
    imported = Part.read(str(path))
    if not imported.isValid() or len(imported.Solids) != 1:
        raise ValueError(f"{part} could not be reopened as a valid STEP solid")
    if not isclose(imported.Volume, source.Volume, rel_tol=1e-5, abs_tol=0.02):
        raise ValueError(f"{part} volume changed during STEP export: {source.Volume} to {imported.Volume}")
    print(f"{part}: one valid STEP solid, {imported.Volume:.2f} mm³")
