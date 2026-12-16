"""Export and reopen the watertight rear-plate draft as a faceted STEP solid."""

from math import isclose
from pathlib import Path

import FreeCAD
import Mesh
import Part

HERE = Path(__file__).resolve().parent
stl = HERE / "D405_Rear_Screw_Plate_Draft.stl"
mesh = Mesh.Mesh(str(stl))
if not mesh.isSolid():
    raise ValueError("Rear plate mesh is open")
shape = Part.Shape()
shape.makeShapeFromMesh(mesh.Topology, 0.00001)
solid = Part.makeSolid(shape)
if not solid.isValid() or len(solid.Solids) != 1:
    raise ValueError("Rear plate is not a single valid solid")
step = stl.with_suffix(".step")
solid.exportStep(str(step))
loaded = Part.read(str(step))
if not loaded.isValid() or len(loaded.Solids) != 1:
    raise ValueError("STEP did not reopen as one valid solid")
if not isclose(loaded.Volume, mesh.Volume, rel_tol=1e-5, abs_tol=0.02):
    raise ValueError("STEP volume changed from STL")
print(f"{step.name}: one valid solid, {loaded.Volume:.2f} mm³")
