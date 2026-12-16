"""Train/rollout parity for policy camera inputs.

A dataset made by ``so101 mcap export-lerobot`` records, per policy image key,
the crop and resize applied to the recorded RGB frame
(``so101_export.json`` ``image_preprocessing``). A rollout must apply exactly
the same transform to the live frame, and must refuse to run when it cannot.
It refuses when:

* the policy declares an image key the live cameras do not provide;
* the live frame's size differs from the recorded source size the crop was
  defined on;
* the final frame shape differs from the shape the checkpoint was trained on.

The preprocessing travels with the checkpoint. The so101 trainer copies it
into ``so101_run.json``. For a checkpoint trained with plain ``lerobot-train``
it is read from the export beside the dataset named in the checkpoint's
``train_config.json``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from ..atomic_io import atomic_write_json

IMAGE_PREFIX = "observation.images."
EXPORT_REPORT_NAME = "so101_export.json"
# Written beside the weights by ``so101 mcap stamp-checkpoint`` so the transform
# survives copying the checkpoint away from its dataset and run directory.
CHECKPOINT_SIDECAR = "so101_image_preprocessing.json"


class ImageInputError(ValueError):
    """Live camera frames cannot be made to match what the policy was trained on."""


def export_preprocessing(dataset_root: str | Path | None) -> dict[str, Any] | None:
    """``image_preprocessing`` from a dataset's export report, if it has one."""
    if not dataset_root:
        return None
    path = Path(dataset_root) / EXPORT_REPORT_NAME
    if not path.is_file():
        return None
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ImageInputError(f"unreadable export report {path}: {exc}") from exc
    value = report.get("image_preprocessing") if isinstance(report, dict) else None
    if value is not None and not isinstance(value, dict):
        raise ImageInputError(f"{path} image_preprocessing is not an object")
    return value


def checkpoint_preprocessing(model_path: str | Path) -> dict[str, Any] | None:
    """The image preprocessing a checkpoint was trained with, or None if none is recorded.

    Lookup order: the sidecar beside the weights, ``so101_run.json``, then the
    export beside the dataset named in LeRobot's ``train_config.json``. A
    ``train_config.json`` that names a dataset directory which no longer exists
    is refused: the crop could exist there and would silently disappear.
    """
    from ..training.run_manifest import read_run_manifest

    sidecar = Path(model_path) / CHECKPOINT_SIDECAR
    if sidecar.is_file():
        try:
            stamped = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ImageInputError(f"unreadable {sidecar}: {exc}") from exc
        value = stamped.get("image_preprocessing") if isinstance(stamped, dict) else None
        if value is not None and not isinstance(value, dict):
            raise ImageInputError(f"{sidecar} image_preprocessing is not an object")
        return value
    manifest = read_run_manifest(model_path)
    if manifest is not None and "image_preprocessing" in manifest:
        value = manifest["image_preprocessing"]
        if value is not None and not isinstance(value, dict):
            raise ImageInputError("so101_run.json image_preprocessing is not an object")
        return value
    train_config = Path(model_path) / "train_config.json"
    if train_config.is_file():
        try:
            config = json.loads(train_config.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ImageInputError(f"unreadable {train_config}: {exc}") from exc
        dataset = config.get("dataset") if isinstance(config, dict) else None
        if isinstance(dataset, dict):
            root = dataset.get("root")
            if root and not Path(root).is_dir():
                raise ImageInputError(
                    f"checkpoint was trained on {root}, which is not available here, so its "
                    "camera crop/resize cannot be verified; run `so101 mcap stamp-checkpoint "
                    f"{model_path} --dataset <export>` where the dataset exists"
                )
            return export_preprocessing(root)
    return None


def declared_image_shapes(input_features: Any) -> dict[str, tuple[int, int, int]]:
    """``{key: (H, W, C)}`` for the image inputs a LeRobot config declares (CHW stored)."""
    shapes: dict[str, tuple[int, int, int]] = {}
    if not input_features:
        return shapes
    for key, feature in dict(input_features).items():
        if not str(key).startswith(IMAGE_PREFIX):
            continue
        shape = getattr(feature, "shape", None)
        if shape is None and isinstance(feature, Mapping):
            shape = feature.get("shape")
        if shape is None or len(shape) != 3:
            continue
        channels, height, width = (int(value) for value in shape)
        shapes[str(key)] = (height, width, channels)
    return shapes


def _transform(frame: Any, spec: Mapping[str, Any], key: str) -> np.ndarray:
    import cv2

    image = np.asarray(frame)
    if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
        raise ImageInputError(f"{key} must be an HxWx3 uint8 RGB frame, got {image.shape}")
    source = spec.get("source_hw")
    if source is not None and tuple(image.shape[:2]) != tuple(source):
        raise ImageInputError(
            f"{key} live frame is {image.shape[1]}x{image.shape[0]}, but the policy's "
            f"crop was defined on {source[1]}x{source[0]}; set the camera to the "
            "recorded resolution"
        )
    box = spec.get("roi_pixels")
    if box is not None:
        x0, y0, x1, y1 = (int(value) for value in box)
        height, width = image.shape[:2]
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            raise ImageInputError(
                f"{key} crop {[x0, y0, x1, y1]} does not fit the {width}x{height} frame"
            )
        image = image[y0:y1, x0:x1]
    size = spec.get("resize_wh")
    if size is not None:
        width, height = (int(value) for value in size)
        if (image.shape[1], image.shape[0]) != (width, height):
            image = cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
    return np.ascontiguousarray(image)


def prepare_policy_images(
    observation: Mapping[str, Any],
    *,
    declared: frozenset[str] | None,
    preprocessing: Mapping[str, Any] | None,
    expected_shapes: Mapping[str, tuple[int, int, int]] | None,
) -> dict[str, Any]:
    """Apply the trained crop/resize and fail closed on any camera mismatch."""
    depth = sorted(
        {
            key
            for key, spec in (preprocessing or {}).items()
            if isinstance(spec, Mapping) and spec.get("kind") == "depth"
        }
        | {
            key
            for key in set(declared or ()) | set(expected_shapes or ())
            if key.startswith(IMAGE_PREFIX) and key.endswith("_depth") and key not in observation
        }
    )
    if depth:
        raise ImageInputError(
            f"policy takes aligned depth inputs {depth}, but live rollout does not supply "
            "depth yet; run an RGB-only checkpoint"
        )
    result = dict(observation)
    for key, spec in (preprocessing or {}).items():
        if key not in result:
            continue
        if not isinstance(spec, Mapping):
            raise ImageInputError(f"preprocessing for {key} is not an object")
        result[key] = _transform(result[key], spec, key)
    required = set(declared or ()) | set(expected_shapes or ())
    if required:
        missing = sorted(
            key for key in required if key.startswith(IMAGE_PREFIX) and key not in result
        )
        if missing:
            available = sorted(key for key in result if key.startswith(IMAGE_PREFIX))
            raise ImageInputError(
                f"policy needs camera inputs {missing}, but the live cameras provide "
                f"{available or 'none'}; configure SO101_CAMERAS with matching names"
            )
    for key, shape in (expected_shapes or {}).items():
        if key in result:
            actual = tuple(np.asarray(result[key]).shape)
            if actual != tuple(shape):
                raise ImageInputError(
                    f"{key} is {actual} after preprocessing, but the policy was trained on "
                    f"{tuple(shape)}"
                )
    return result


def stamp_checkpoint(model_path: str | Path, dataset_root: str | Path) -> Path:
    """Copy a dataset export's image preprocessing beside the checkpoint weights."""
    model = Path(model_path)
    if not (model / "config.json").is_file():
        raise ImageInputError(f"{model} is not a LeRobot checkpoint (no config.json)")
    if not (Path(dataset_root) / EXPORT_REPORT_NAME).is_file():
        raise ImageInputError(f"{dataset_root} has no {EXPORT_REPORT_NAME}; not an so101 export")
    payload = {
        "schema_version": 1,
        "dataset_root": str(Path(dataset_root).resolve()),
        "image_preprocessing": export_preprocessing(dataset_root),
    }
    target = model / CHECKPOINT_SIDECAR
    if target.exists():
        existing = json.loads(target.read_text(encoding="utf-8"))
        if existing.get("image_preprocessing") != payload["image_preprocessing"]:
            raise ImageInputError(f"{target} already records different preprocessing")
        return target
    atomic_write_json(target, payload)
    return target
