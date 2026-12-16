"""CV lab routes: live OpenCV pipelines over the camera relays (read only)."""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from ..cv_lab import (
    KINDS,
    MAX_FPS,
    MAX_STREAMS,
    PIPELINES,
    SOURCES,
    SYNTHETIC,
    encode,
    fetch_relay,
    lab,
    process,
    relay_status,
    stream_key,
    synthetic_frame,
    validate,
)
from ..robot_manager import get_manager

router = APIRouter(prefix="/api/cv", tags=["CV lab"])


def _synthetic_allowed() -> bool:
    """The generated scene is for rehearsal backends only, never a real rig."""
    return get_manager().status().get("backend") != "real"


@router.get("/sources")
def sources() -> dict[str, Any]:
    entries = [
        {"id": source, "label": label, **relay_status(source)} for source, label in SOURCES.items()
    ]
    if _synthetic_allowed():
        entries.append(
            {
                "id": SYNTHETIC,
                "label": "Synthetic scene (rehearsal)",
                "live": True,
                "fps": None,
                "width": 640,
                "height": 360,
                "depth_enabled": True,
                "error": None,
            }
        )
    return {
        "sources": entries,
        "kinds": list(KINDS),
        "pipelines": [{"id": key, **spec} for key, spec in PIPELINES.items()],
        "max_streams": MAX_STREAMS,
        "max_fps": MAX_FPS,
    }


@router.get("/stats")
def stats() -> dict[str, Any]:
    return {"streams": lab.snapshot()}


@router.get("/frame.jpg")
def frame(source: str, kind: str = "color", pipeline: str = "raw") -> Response:
    """One processed frame. The page asks again after each one loads.

    A sync route: FastAPI runs it on its worker threads, and at most three
    frames are fetched and processed at once.
    """
    try:
        validate(source, kind, pipeline, allow_synthetic=_synthetic_allowed())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    key = stream_key(source, kind, pipeline)
    try:
        cached = lab.admit(key)
    except RuntimeError as exc:
        raise HTTPException(429, str(exc)) from exc
    if cached is not None:
        return _jpeg(cached)
    worker = lab.worker()
    if not worker.acquire(timeout=2.0):
        raise HTTPException(503, "The CV lab is busy; the next request will retry")
    try:
        try:
            got = synthetic_frame(kind) if source == SYNTHETIC else fetch_relay(source, kind)
        except Exception as exc:  # noqa: BLE001 - reported on the tile
            lab.record(key, error=f"No frame: {exc}")
            raise HTTPException(503, f"No frame: {exc}") from exc
        started = time.perf_counter()
        try:
            image, metrics = process(got.image, kind, pipeline)
        except Exception as exc:  # noqa: BLE001 - a pipeline error is reported, not raised
            lab.record(key, error=f"{PIPELINES[pipeline]['label']} failed: {exc}")
            raise HTTPException(500, f"{PIPELINES[pipeline]['label']} failed: {exc}") from exc
        process_ms = (time.perf_counter() - started) * 1000
        age_ms = None
        if got.captured_at_ns is not None:
            age_ms = max(0.0, (time.time_ns() - got.captured_at_ns) / 1e6)
        caption = f"{PIPELINES[pipeline]['label']}  {lab.fps(key):.1f} fps  {process_ms:.0f} ms"
        jpeg = encode(image, caption)
        lab.record(
            key,
            jpeg=jpeg,
            process_ms=process_ms,
            fetch_ms=got.fetch_ms,
            age_ms=age_ms,
            metrics=metrics,
        )
        return _jpeg(jpeg)
    finally:
        worker.release()


def _jpeg(body: bytes) -> Response:
    return Response(body, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
