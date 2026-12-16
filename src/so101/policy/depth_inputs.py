"""Aligned depth as a 3-channel image a stock RGB backbone can take.

The MCAP keeps raw uint16 millimetres (0 = no stereo return). A LeRobot 0.6.1
ACT or Diffusion backbone takes (3, H, W) images, so an export with depth adds
``observation.images.<role>_depth`` in the ``norm_rgb3`` encoding:

* channel 0: depth clipped to ``FAR_MM`` and scaled to 0..255 (scene layout);
* channel 1: depth clipped to ``NEAR_MM`` and scaled to 0..255 (pinch range);
* channel 2: 255 where the camera returned depth, 0 where it did not.

Invalid pixels are 0 in every channel, so the mask tells them apart from depth
at the near clip. Crop and resize run on the millimetres before encoding, and
a resize is always nearest-neighbour: interpolation would invent depths
between the cloth and the table. The export stores the key as a lossless
image, never a lossy video, and records this spec for rollout parity.
"""

from __future__ import annotations

from typing import Any

import numpy as np

ENCODING = "norm_rgb3"
FAR_MM = (50, 450)
NEAR_MM = (50, 200)
INTERPOLATION = "INTER_NEAREST"


def depth_key(role: str) -> str:
    return f"observation.images.{role}_depth"


def spec() -> dict[str, Any]:
    """The encoding parameters recorded with every exported depth key."""
    return {
        "kind": "depth",
        "source": "uint16 millimetres aligned to color; 0 = no data",
        "encoding": ENCODING,
        "channels": ["far_clip", "near_clip", "valid_mask"],
        "far_mm": list(FAR_MM),
        "near_mm": list(NEAR_MM),
        "interpolation": INTERPOLATION,
    }


def _scaled(mm: np.ndarray, valid: np.ndarray, bounds: tuple[int, int]) -> np.ndarray:
    low, high = bounds
    clipped = np.clip(mm.astype(np.float32), low, high)
    scaled = np.rint((clipped - low) * (255.0 / (high - low))).astype(np.uint8)
    scaled[~valid] = 0
    return scaled


def encode_depth_rgb3(mm: Any) -> np.ndarray:
    """HxW (or HxWx1) uint16 millimetres to HxWx3 uint8 ``norm_rgb3``."""
    depth = np.asarray(mm)
    if depth.ndim == 3 and depth.shape[2] == 1:
        depth = depth[:, :, 0]
    if depth.ndim != 2 or depth.dtype != np.uint16:
        raise ValueError(f"depth must be HxW uint16 millimetres, got {depth.dtype} {depth.shape}")
    valid = depth > 0
    mask = np.where(valid, 255, 0).astype(np.uint8)
    return np.ascontiguousarray(
        np.stack((_scaled(depth, valid, FAR_MM), _scaled(depth, valid, NEAR_MM), mask), axis=2)
    )
