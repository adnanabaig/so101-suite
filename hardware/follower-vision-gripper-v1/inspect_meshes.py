"""Inspect staged source meshes without modifying them or contacting hardware."""

import hashlib
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent


def read_mesh(path):
    payload = path.read_bytes()
    count = struct.unpack_from('<I', payload, 80)[0]
    if len(payload) != 84 + count * 50:
        raise ValueError(f'Not a supported binary STL: {path}')
    layout = np.dtype([('normal', '<f4', 3), ('vertices', '<f4', (3, 3)), ('attribute', '<u2')])
    return np.ndarray((count,), dtype=layout, buffer=payload, offset=84)['vertices'].astype(float)


def inspect(path):
    faces = read_mesh(path)
    points = faces.reshape(-1, 3)
    vertices, indexes = np.unique(points, axis=0, return_inverse=True)
    indexes = indexes.reshape(-1, 3)
    edges = np.concatenate([indexes[:, [0, 1]], indexes[:, [1, 2]], indexes[:, [2, 0]]])
    _, incidences = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    cross = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    return {
        'path': str(path.relative_to(ROOT)),
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'triangles': len(faces),
        'finite_coordinates': bool(np.all(np.isfinite(points))),
        'bounds_source_units': [points.min(axis=0).tolist(), points.max(axis=0).tolist()],
        'extents_source_units': np.ptp(points, axis=0).tolist(),
        'source_units_interpretation': 'millimetres from upstream mechanical conventions; STL has no embedded units',
        'edges_with_incidence_not_two': int(np.count_nonzero(incidences != 2)),
        'degenerate_triangles': int(np.count_nonzero(np.linalg.norm(cross, axis=1) < 1e-12)),
        'absolute_signed_mesh_volume_source_units_cubed': float(abs(np.sum(np.einsum('ij,ij->i', faces[:, 0], np.cross(faces[:, 1], faces[:, 2]))) / 6)),
        'limitation': 'Edge incidence and finite-coordinate checks do not establish no self-intersections, fit, strength, printability or assembly compatibility.',
    }


def preview():
    image = Image.new('RGB', (1560, 780), '#101922')
    draw = ImageDraw.Draw(image)
    font_path = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    title = ImageFont.truetype(font_path, 29)
    regular = ImageFont.truetype(font_path, 19)
    small = ImageFont.truetype(font_path, 16)
    draw.text((34, 28), 'Follower camera + gripper: source CAD review', fill='#edf5fc', font=title)
    draw.text((34, 74), 'Separate upstream parts shown in arbitrary review orientation; assembled fit remains unverified.', fill='#afc2d0', font=regular)
    candidates = [
        ('Stock-wrist D405 holder', 'upstream/stock-wrist-d405/Optional/Wrist_Cam_Mount_RealSense_D405/Wrist_Roll_D405_Holder.stl'),
        ('Parallel gripper main frame', 'upstream/parallel-gripper/models/parts/RB9.01.062.010 Main frame.STL'),
        ('Parallel gripper D405 holder', 'upstream/parallel-gripper/models/parts/RB9.01.060.110 D405 holder.STL'),
    ]
    yaw = np.deg2rad(35)
    pitch = np.deg2rad(-55)
    rotate_z = np.array([[np.cos(yaw), -np.sin(yaw), 0], [np.sin(yaw), np.cos(yaw), 0], [0, 0, 1]])
    rotate_x = np.array([[1, 0, 0], [0, np.cos(pitch), -np.sin(pitch)], [0, np.sin(pitch), np.cos(pitch)]])
    for panel, (label, filename) in enumerate(candidates):
        offset = panel * 510 + 24
        draw.rounded_rectangle((offset, 125, offset + 490, 690), radius=14, fill='#182631')
        draw.text((offset + 18, 147), label, fill='#edf5fc', font=regular)
        original = read_mesh(ROOT / filename)
        faces = original @ rotate_z.T @ rotate_x.T
        points = faces.reshape(-1, 3)
        center = (points.min(axis=0) + points.max(axis=0)) / 2
        faces -= center
        extent = np.ptp(points, axis=0)
        scale = min(430 / extent[0], 380 / extent[1])
        normals = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
        magnitudes = np.linalg.norm(normals, axis=1)
        normals /= np.maximum(magnitudes[:, None], 1e-12)
        brightness = .35 + .65 * np.abs(normals @ np.array([.3, -.4, .866]))
        for index in np.argsort(faces[:, :, 2].mean(axis=1)):
            polygon = [(offset + 245 + point[0] * scale, 420 - point[1] * scale) for point in faces[index]]
            color = tuple(int(channel * brightness[index]) for channel in (78, 187, 205))
            draw.polygon(polygon, fill=color)
        extents = np.ptp(original.reshape(-1, 3), axis=0)
        draw.text((offset + 18, 645), 'Source XYZ extents: ' + ' x '.join(f'{value:.1f}' for value in extents) + ' mm', fill='#afc2d0', font=small)
    draw.text((34, 726), 'REVIEW ONLY  |  No custom geometry, installation approval or powered-motion qualification claimed.', fill='#f7c06a', font=regular)
    image.save(ROOT / 'cad-review.png')


if __name__ == '__main__':
    report = {'method': 'exact shared-vertex edge incidence; binary STL; no mesh repair',
              'meshes': [inspect(path) for path in sorted(ROOT.rglob('*')) if path.suffix.lower() == '.stl']}
    (ROOT / 'mesh-inspection.json').write_text(json.dumps(report, indent=2) + '\n')
    preview()
    print(json.dumps({'meshes': len(report['meshes']), 'meshes_with_open_or_nonmanifold_edges': [record['path'] for record in report['meshes'] if record['edges_with_incidence_not_two']], 'degenerate_triangle_meshes': [record['path'] for record in report['meshes'] if record['degenerate_triangles']]}))
