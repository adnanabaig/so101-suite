"""CV lab: live OpenCV pipelines over the camera relays, read only and bounded."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from so101.services import cv_lab  # noqa: E402
from so101.services.app import create_app  # noqa: E402
from so101.services.cv_lab import (  # noqa: E402
    MAX_STREAMS,
    CvLab,
    process,
    synthetic_frame,
    validate,
)


def test_every_pipeline_runs_on_its_frame_kinds_and_reports_metrics():
    color = synthetic_frame("color", now=1.0).image
    depth = synthetic_frame("depth", now=1.0).image
    assert depth.dtype == np.uint16
    for pipeline, spec in cv_lab.PIPELINES.items():
        for kind in spec["kinds"]:
            image, metrics = process(color if kind == "color" else depth, kind, pipeline)
            assert image.ndim == 3 and image.dtype == np.uint8, (pipeline, kind)
            assert isinstance(metrics, dict)


def test_cloth_mask_finds_the_yellow_patch_and_its_centroid():
    image = np.full((200, 300, 3), 200, np.uint8)
    cv2.circle(image, (220, 80), 30, (40, 200, 235), -1)  # BGR yellow
    _, metrics = process(image, "color", "cloth")
    assert metrics["cloth_pct"] > 4
    assert metrics["cloth_centroid"] == pytest.approx([220, 80], abs=2)


def test_depth_reports_range_and_marks_the_near_field_without_counting_holes():
    depth = np.full((100, 100), 800, np.uint16)
    depth[:10] = 0  # holes are not measurements
    depth[50:60, 50:60] = 200
    _, metrics = process(depth, "depth", "depth_near")
    assert metrics["valid_pct"] == 90.0
    assert metrics["min_mm"] == 200
    assert metrics["near_pct"] == 1.0


def test_motor_tags_pipeline_reports_detected_ids():
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    image = np.full((300, 400, 3), 255, np.uint8)
    image[70:230, 120:280] = cv2.cvtColor(
        cv2.aruco.generateImageMarker(dictionary, 3, 160), cv2.COLOR_GRAY2BGR
    )
    _, metrics = process(image, "color", "aruco")
    assert metrics["tags"] == [3]


def test_unknown_or_mismatched_requests_are_refused():
    with pytest.raises(ValueError):
        validate("camera_1", "color", "raw", allow_synthetic=True)  # retired icSpring
    with pytest.raises(ValueError):
        validate("realsense", "depth", "aruco", allow_synthetic=False)
    with pytest.raises(ValueError):
        validate("synthetic", "color", "raw", allow_synthetic=False)
    validate("d405", "depth", "depth_map", allow_synthetic=False)


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_active_views_are_capped_and_an_idle_view_frees_its_slot():
    clock = FakeClock()
    lab = CvLab(clock)
    for index in range(MAX_STREAMS):
        lab.admit(f"s{index}")
    with pytest.raises(RuntimeError):
        lab.admit("one-too-many")
    lab.admit("s0")  # an active view keeps asking
    clock.now += cv_lab.ACTIVE_WINDOW_S + 0.1  # every view goes quiet
    lab.admit("one-too-many")


def test_a_view_cannot_make_the_server_work_faster_than_the_cap():
    clock = FakeClock()
    lab = CvLab(clock)
    assert lab.admit("k") is None
    lab.record("k", jpeg=b"frame-1")
    assert lab.admit("k") == b"frame-1"  # asked again at once: the cached frame
    clock.now += 1.0 / cv_lab.MAX_FPS + 0.001
    assert lab.admit("k") is None  # due for a fresh frame


def test_stats_report_rate_latency_and_errors_per_stream():
    lab = CvLab()
    lab.admit("realsense:color:edges")
    lab.record(
        "realsense:color:edges",
        process_ms=4.2,
        fetch_ms=12.0,
        age_ms=40.0,
        metrics={"edge_pct": 1.5},
    )
    lab.record(
        "realsense:color:edges",
        process_ms=4.0,
        fetch_ms=11.0,
        age_ms=38.0,
        metrics={"edge_pct": 1.4},
    )
    snapshot = lab.snapshot()["realsense:color:edges"]
    assert snapshot["fps"] == 1.0  # two frames in the 2 s window
    assert snapshot["process_ms"] == 4.0
    assert snapshot["metrics"] == {"edge_pct": 1.4}
    lab.record("realsense:color:edges", error="No frame: timed out")
    assert lab.snapshot()["realsense:color:edges"]["error"] == "No frame: timed out"


def test_routes_list_sources_and_refuse_bad_streams(monkeypatch):
    monkeypatch.setattr(
        "so101.services.routers.cv.relay_status", lambda source: {"live": False, "error": "offline"}
    )
    client = TestClient(create_app())  # no lifespan: nothing connects or moves
    body = client.get("/api/cv/sources").json()
    ids = [source["id"] for source in body["sources"]]
    assert ids[:3] == ["realsense", "d405", "obsbot"]
    assert "camera_1" not in ids and "camera_2" not in ids
    assert "synthetic" in ids  # rehearsal backend
    assert client.get("/api/cv/frame.jpg?source=nope").status_code == 422
    assert client.get("/api/cv/frame.jpg?source=d405&kind=depth&pipeline=cloth").status_code == 422
    frame = client.get("/api/cv/frame.jpg?source=synthetic&kind=depth&pipeline=depth_map")
    assert frame.status_code == 200 and frame.content.startswith(b"\xff\xd8")
    stats = client.get("/api/cv/stats").json()["streams"]["synthetic:depth:depth_map"]
    assert stats["metrics"]["valid_pct"] == 100.0
    assert isinstance(client.get("/api/cv/stats").json()["streams"], dict)


def test_synthetic_scene_is_never_offered_on_a_real_rig(monkeypatch):
    from so101.services.routers import cv as cv_router

    monkeypatch.setattr(cv_router, "relay_status", lambda source: {"live": False})
    monkeypatch.setattr(cv_router, "_synthetic_allowed", lambda: False)
    client = TestClient(create_app())
    ids = [source["id"] for source in client.get("/api/cv/sources").json()["sources"]]
    assert "synthetic" not in ids
    assert client.get("/api/cv/frame.jpg?source=synthetic").status_code == 422


def test_cv_routes_are_get_only_and_write_nothing():
    client = TestClient(create_app())
    for path in ("/api/cv/sources", "/api/cv/stats", "/api/cv/frame.jpg"):
        assert client.post(path).status_code in (403, 405)


class FakeRelayResponse:
    def __init__(self, body: bytes, headers: dict[str, str] | None = None) -> None:
        self._body = body
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None


def _fake_relay(monkeypatch, routes):
    calls = []

    def urlopen(url, timeout):
        calls.append((url, timeout))
        for suffix, answer in routes.items():
            if url.endswith(suffix):
                if isinstance(answer, Exception):
                    raise answer
                return answer
        raise OSError("connection refused")

    monkeypatch.setattr(cv_lab.urllib.request, "urlopen", urlopen)
    return calls


def test_relay_frames_decode_colour_and_16_bit_depth_with_capture_time(monkeypatch):
    _, jpeg = cv2.imencode(".jpg", np.full((48, 64, 3), 120, np.uint8))
    depth = np.full((48, 64), 650, np.uint16)
    _, png = cv2.imencode(".png", depth)
    calls = _fake_relay(
        monkeypatch,
        {
            "8770/snapshot.jpg": FakeRelayResponse(
                jpeg.tobytes(), {"X-SO101-Captured-At-Ns": "123"}
            ),
            "8770/depth.png": FakeRelayResponse(png.tobytes()),
        },
    )
    colour = cv_lab.fetch_relay("realsense", "color")
    assert colour.image.shape == (48, 64, 3) and colour.captured_at_ns == 123
    aligned = cv_lab.fetch_relay("realsense", "depth")
    assert aligned.image.dtype == np.uint16 and int(aligned.image[0, 0]) == 650
    assert aligned.captured_at_ns is None
    assert [url for url, _ in calls] == [
        "http://127.0.0.1:8770/snapshot.jpg",
        "http://127.0.0.1:8770/depth.png",
    ]


def test_an_undecodable_relay_frame_is_an_error_not_a_blank_view(monkeypatch):
    _fake_relay(monkeypatch, {"snapshot.jpg": FakeRelayResponse(b"not an image")})
    with pytest.raises(RuntimeError):
        cv_lab.fetch_relay("obsbot", "color")


def test_relay_status_reports_live_rate_and_depth_or_the_error(monkeypatch):
    import json

    body = json.dumps(
        {
            "live": True,
            "actual_preview_fps": 29.8,
            "width": 1280,
            "height": 720,
            "depth_enabled": True,
            "error": None,
        }
    ).encode()
    _fake_relay(monkeypatch, {"8771/status.json": FakeRelayResponse(body)})
    assert cv_lab.relay_status("d405") == {
        "live": True,
        "fps": 29.8,
        "width": 1280,
        "height": 720,
        "depth_enabled": True,
        "error": None,
    }
    offline = cv_lab.relay_status("obsbot")
    assert offline["live"] is False and "refused" in offline["error"]


def test_a_missing_frame_is_reported_on_the_view_and_answers_503(monkeypatch):
    from so101.services.routers import cv as cv_router

    monkeypatch.setattr(cv_router, "lab", CvLab())
    monkeypatch.setattr(
        cv_router, "fetch_relay", lambda source, kind: (_ for _ in ()).throw(OSError("timed out"))
    )
    client = TestClient(create_app())
    assert client.get("/api/cv/frame.jpg?source=d405").status_code == 503
    assert (
        client.get("/api/cv/stats").json()["streams"]["d405:color:raw"]["error"]
        == "No frame: timed out"
    )


def test_a_failing_pipeline_is_reported_and_does_not_crash_the_server(monkeypatch):
    from so101.services.routers import cv as cv_router

    monkeypatch.setattr(cv_router, "lab", CvLab())
    monkeypatch.setattr(cv_router, "process", lambda image, kind, pipeline: 1 / 0)
    client = TestClient(create_app())
    assert client.get("/api/cv/frame.jpg?source=synthetic&pipeline=edges").status_code == 500
    stats = client.get("/api/cv/stats").json()["streams"]["synthetic:color:edges"]
    assert stats["error"].startswith("Edges (Canny) failed")


def test_requests_faster_than_the_cap_get_the_cached_frame(monkeypatch):
    from so101.services.routers import cv as cv_router

    clock = FakeClock()
    monkeypatch.setattr(cv_router, "lab", CvLab(clock))
    produced = []
    real = cv_router.synthetic_frame
    monkeypatch.setattr(
        cv_router, "synthetic_frame", lambda kind: produced.append(kind) or real(kind)
    )
    client = TestClient(create_app())
    first = client.get("/api/cv/frame.jpg?source=synthetic")
    second = client.get("/api/cv/frame.jpg?source=synthetic")
    assert first.content == second.content and len(produced) == 1
    clock.now += 1.0
    client.get("/api/cv/frame.jpg?source=synthetic")
    assert len(produced) == 2


def test_views_beyond_the_cap_answer_429_and_a_busy_lab_answers_503(monkeypatch):
    from so101.services.routers import cv as cv_router

    lab = CvLab()
    for index in range(MAX_STREAMS):
        lab.admit(f"other{index}")
    monkeypatch.setattr(cv_router, "lab", lab)
    client = TestClient(create_app())
    assert client.get("/api/cv/frame.jpg?source=synthetic").status_code == 429

    class Busy:
        def acquire(self, timeout=None):
            return False

        def release(self):
            raise AssertionError("a refused request must not release a worker it never took")

    busy = CvLab()
    monkeypatch.setattr(busy, "worker", lambda: Busy())
    monkeypatch.setattr(cv_router, "lab", busy)
    assert client.get("/api/cv/frame.jpg?source=synthetic").status_code == 503
