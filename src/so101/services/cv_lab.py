"""CV lab: live OpenCV pipelines over the camera relays, for observation only.

Each stream pulls the latest relay frame over HTTP (colour JPEG or aligned
16-bit depth PNG), runs one pipeline and returns an annotated JPEG. Nothing
here touches the motor bus, the recorder or any setting: it is the same read
the camera snapshot proxy already makes, with a processing step. Concurrent
streams and their frame rate are capped so an open page cannot load Thor.
"""

from __future__ import annotations

import threading
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..hardware.camanalyze import CAMERA_PORTS

#: Relays the CV lab offers. The icSpring USB cameras are retired from the rig.
SOURCES: dict[str, str] = {
    "realsense": "D435i · table",
    "d405": "D405 · wrist",
    "obsbot": "OBSBOT · observation",
}
#: A generated scene for development without cameras (mock and sim backends).
SYNTHETIC = "synthetic"

KINDS = ("color", "depth")
PIPELINES: dict[str, dict[str, Any]] = {
    "raw": {"label": "Raw", "kinds": ["color", "depth"]},
    "edges": {"label": "Edges (Canny)", "kinds": ["color", "depth"]},
    "aruco": {"label": "Motor tags (ArUco)", "kinds": ["color"]},
    "cloth": {"label": "Yellow cloth mask", "kinds": ["color"]},
    "depth_map": {"label": "Depth colour map", "kinds": ["depth"]},
    "depth_near": {"label": "Near-field (< 30 cm)", "kinds": ["depth"]},
}

MAX_STREAMS = 6
#: Frames per second one view can make the server produce.
MAX_FPS = 15.0
NEAR_MM = 300
FETCH_TIMEOUT_S = 1.5


def stream_key(source: str, kind: str, pipeline: str) -> str:
    return f"{source}:{kind}:{pipeline}"


def validate(source: str, kind: str, pipeline: str, *, allow_synthetic: bool) -> None:
    if source not in SOURCES and not (allow_synthetic and source == SYNTHETIC):
        raise ValueError(f"Unknown CV source: {source}")
    if kind not in KINDS:
        raise ValueError(f"Unknown frame kind: {kind}")
    spec = PIPELINES.get(pipeline)
    if spec is None:
        raise ValueError(f"Unknown pipeline: {pipeline}")
    if kind not in spec["kinds"]:
        raise ValueError(f"{spec['label']} does not apply to {kind} frames")


# ---------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------


@dataclass
class Frame:
    image: np.ndarray
    #: Wall-clock capture time from the relay, when it reports one.
    captured_at_ns: int | None
    fetch_ms: float


def fetch_relay(source: str, kind: str) -> Frame:
    import cv2

    path = "snapshot.jpg" if kind == "color" else "depth.png"
    started = time.perf_counter()
    with urllib.request.urlopen(
        f"http://127.0.0.1:{CAMERA_PORTS[source]}/{path}", timeout=FETCH_TIMEOUT_S
    ) as response:
        body = response.read()
        captured = response.headers.get("X-SO101-Captured-At-Ns")
    flags = cv2.IMREAD_COLOR if kind == "color" else cv2.IMREAD_UNCHANGED
    image = cv2.imdecode(np.frombuffer(body, np.uint8), flags)
    if image is None:
        raise RuntimeError(f"Could not decode the {source} {kind} frame")
    return Frame(
        image,
        int(captured) if captured and captured.isdigit() else None,
        (time.perf_counter() - started) * 1000,
    )


def synthetic_frame(kind: str, now: float | None = None) -> Frame:
    """A moving yellow patch on a table, with a matching depth ramp."""
    import cv2

    t = time.time() if now is None else now
    height, width = 360, 640
    image: np.ndarray
    cx = int(width / 2 + 180 * np.sin(t * 0.8))
    cy = int(height / 2 + 60 * np.cos(t * 0.6))
    if kind == "color":
        image = np.full((height, width, 3), (210, 210, 205), np.uint8)
        cv2.rectangle(image, (0, height - 70), (width, height), (60, 60, 60), -1)
        cv2.ellipse(image, (cx, cy), (70, 45), float(t * 20 % 180), 0, 360, (40, 200, 235), -1)
        cv2.line(image, (40, 300), (cx, cy), (90, 90, 90), 6)
    else:
        rows = np.linspace(900, 450, height, dtype=np.float32)[:, None]
        ramp = np.repeat(rows, width, axis=1)
        mask = np.zeros((height, width), np.uint8)
        cv2.ellipse(mask, (cx, cy), (70, 45), 0, 0, 360, 255, -1)
        ramp[mask > 0] = 250
        image = ramp.astype(np.uint16)
    return Frame(image, time.time_ns(), 0.0)


# ---------------------------------------------------------------------------
# Pipelines (pure: image in, annotated BGR image and metrics out)
# ---------------------------------------------------------------------------


def _depth_to_bgr(depth: np.ndarray, near_mm: float | None = None, far_mm: float | None = None):
    import cv2

    valid = depth[depth > 0]
    if valid.size == 0:
        return np.zeros((*depth.shape, 3), np.uint8), {"valid_pct": 0.0}
    lo = float(near_mm if near_mm is not None else np.percentile(valid, 2))
    hi = float(far_mm if far_mm is not None else np.percentile(valid, 98))
    span = max(hi - lo, 1.0)
    scaled = np.clip((depth.astype(np.float32) - lo) / span, 0, 1)
    gray = (255 - scaled * 255).astype(np.uint8)
    colored = cv2.applyColorMap(gray, cv2.COLORMAP_TURBO)
    colored[depth == 0] = 0
    return colored, {
        "valid_pct": round(100.0 * valid.size / depth.size, 1),
        "min_mm": int(valid.min()),
        "median_mm": int(np.median(valid)),
        "range_mm": [int(lo), int(hi)],
    }


def process(image: np.ndarray, kind: str, pipeline: str) -> tuple[np.ndarray, dict[str, Any]]:
    import cv2

    from .motor_vision import detect_motors

    metrics: dict[str, Any] = {}
    if kind == "depth":
        base, depth_metrics = _depth_to_bgr(image)
        metrics.update(depth_metrics)
    else:
        base = image

    if pipeline in ("raw", "depth_map"):
        out = base.copy()
    elif pipeline == "edges":
        gray = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 60, 160)
        out = cv2.addWeighted(base, 0.45, cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR), 0.9, 0)
        metrics["edge_pct"] = round(100.0 * float(np.count_nonzero(edges)) / edges.size, 2)
    elif pipeline == "aruco":
        out = base.copy()
        points = detect_motors(base)
        for point in points:
            center = tuple(round(value) for value in point["pixel"])
            cv2.circle(out, center, 8, (80, 220, 90), 2)
            cv2.putText(
                out,
                str(point["id"]),
                (center[0] + 10, center[1] - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (80, 220, 90),
                2,
            )
        metrics["tags"] = [point["id"] for point in points]
    elif pipeline == "cloth":
        hsv = cv2.cvtColor(base, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(
            hsv, np.array([18, 80, 80], np.uint8), np.array([38, 255, 255], np.uint8)
        )
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        out = base.copy()
        out[mask > 0] = (0.5 * out[mask > 0] + 0.5 * np.array([255, 0, 255])).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        metrics["cloth_pct"] = round(100.0 * float(np.count_nonzero(mask)) / mask.size, 2)
        if contours:
            largest = max(contours, key=cv2.contourArea)
            x, y, w, h = cv2.boundingRect(largest)
            cv2.rectangle(out, (x, y), (x + w, y + h), (255, 0, 255), 2)
            moments = cv2.moments(largest)
            if moments["m00"]:
                cx, cy = moments["m10"] / moments["m00"], moments["m01"] / moments["m00"]
                cv2.drawMarker(
                    out, (round(cx), round(cy)), (255, 255, 255), cv2.MARKER_CROSS, 18, 2
                )
                metrics["cloth_centroid"] = [round(cx), round(cy)]
    elif pipeline == "depth_near":
        out = base.copy()
        near = (image > 0) & (image < NEAR_MM)
        out[near] = (0.4 * out[near] + 0.6 * np.array([0, 0, 255])).astype(np.uint8)
        metrics["near_pct"] = round(100.0 * float(np.count_nonzero(near)) / image.size, 2)
    else:  # validate() rejects unknown pipelines before this point
        raise ValueError(f"Unknown pipeline: {pipeline}")
    return out, metrics


def encode(image: np.ndarray, caption: str) -> bytes:
    import cv2

    out = image
    if caption:
        out = image.copy()
        cv2.rectangle(out, (0, 0), (out.shape[1], 22), (0, 0, 0), -1)
        cv2.putText(out, caption, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (235, 235, 235), 1)
    ok, jpeg = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise RuntimeError("Could not encode the CV frame")
    return jpeg.tobytes()


# ---------------------------------------------------------------------------
# Live tile bookkeeping
#
# Tiles fetch one processed frame per request rather than holding a stream
# open: a browser allows only six connections per host, and long-lived MJPEG
# streams would queue the page's own requests, Halt and E-stop included.
# ---------------------------------------------------------------------------

#: A tile that has not asked for a frame for this long no longer counts.
ACTIVE_WINDOW_S = 3.0


@dataclass
class StreamStats:
    frames: list[float] = field(default_factory=list)
    process_ms: float = 0.0
    fetch_ms: float = 0.0
    age_ms: float | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    updated: float = 0.0
    requested: float = 0.0
    jpeg: bytes | None = None
    produced: float = 0.0


class CvLab:
    def __init__(self, clock: Any = time.monotonic) -> None:
        self._lock = threading.Lock()
        self._clock = clock
        self._streams: dict[str, StreamStats] = {}
        # At most this many frames are fetched and processed at the same time.
        self._workers = threading.BoundedSemaphore(3)

    def admit(self, key: str) -> bytes | None:
        """Count a request for ``key``; return a cached frame if one is recent.

        Raises RuntimeError when ``MAX_STREAMS`` other tiles are active.
        Returns the last frame when the previous one is younger than
        ``1 / MAX_FPS``, so no tile can make the server work faster than that.
        """
        now = self._clock()
        with self._lock:
            active = {
                other
                for other, stats in self._streams.items()
                if now - stats.requested < ACTIVE_WINDOW_S
            }
            if key not in active and len(active) >= MAX_STREAMS:
                raise RuntimeError(f"At most {MAX_STREAMS} CV views can run at once")
            stats = self._streams.setdefault(key, StreamStats())
            stats.requested = now
            if stats.jpeg is not None and now - stats.produced < 1.0 / MAX_FPS:
                return stats.jpeg
            return None

    def worker(self) -> threading.BoundedSemaphore:
        return self._workers

    def record(
        self,
        key: str,
        *,
        jpeg: bytes | None = None,
        process_ms: float = 0.0,
        fetch_ms: float = 0.0,
        age_ms: float | None = None,
        metrics: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        now = self._clock()
        with self._lock:
            stats = self._streams.setdefault(key, StreamStats())
            stats.updated = now
            stats.error = error
            if error is None:
                stats.frames = [t for t in stats.frames if now - t < 2.0] + [now]
                stats.process_ms = process_ms
                stats.fetch_ms = fetch_ms
                stats.age_ms = age_ms
                stats.metrics = metrics or {}
                stats.jpeg = jpeg
                stats.produced = now

    def fps(self, key: str) -> float:
        now = self._clock()
        with self._lock:
            stats = self._streams.get(key)
            if stats is None:
                return 0.0
            return round(len([t for t in stats.frames if now - t < 2.0]) / 2.0, 1)

    def snapshot(self) -> dict[str, Any]:
        now = self._clock()
        with self._lock:
            out = {}
            for key, stats in self._streams.items():
                if now - stats.requested > ACTIVE_WINDOW_S:
                    continue
                recent = [t for t in stats.frames if now - t < 2.0]
                out[key] = {
                    "fps": round(len(recent) / 2.0, 1),
                    "process_ms": round(stats.process_ms, 1),
                    "fetch_ms": round(stats.fetch_ms, 1),
                    "age_ms": None if stats.age_ms is None else round(stats.age_ms, 1),
                    "metrics": stats.metrics,
                    "error": stats.error,
                }
            return out


lab = CvLab()


def relay_status(source: str) -> dict[str, Any]:
    import json

    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{CAMERA_PORTS[source]}/status.json", timeout=0.5
        ) as response:
            status = json.loads(response.read())
    except (OSError, ValueError) as exc:
        return {"live": False, "error": str(exc)}
    return {
        "live": bool(status.get("live")),
        "fps": status.get("actual_preview_fps"),
        "width": status.get("width"),
        "height": status.get("height"),
        "depth_enabled": bool(status.get("depth_enabled")),
        "error": status.get("error"),
    }
