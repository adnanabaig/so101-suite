"""Filled orthographic silhouettes of meshes (matplotlib + shapely), for previews."""
import numpy as np
import shapely
import shapely.geometry as sg
from shapely.ops import unary_union


def silhouette(mesh, axes):
    a, b = axes
    T = mesh.triangles[:, :, [a, b]]
    e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    area = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    T = T[area > 1e-6]
    polys = shapely.polygons(T)
    return unary_union(polys).buffer(0.01).buffer(-0.01)


def draw(ax, geom, **kw):
    gs = [geom] if geom.geom_type == "Polygon" else list(getattr(geom, "geoms", []))
    for g in gs:
        if g.geom_type != "Polygon" or g.is_empty:
            continue
        x, y = g.exterior.xy
        ax.fill(x, y, **kw)
        for r in g.interiors:
            x, y = r.xy
            ax.fill(x, y, color="white", lw=0)
