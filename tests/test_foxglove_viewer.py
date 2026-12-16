"""Saved calibration evidence stays distinct from live camera observations."""

import importlib.util
import json
import sys
from io import BytesIO
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location(
    "viewer", Path(__file__).resolve().parents[1] / "scripts/foxglove_viewer.py"
)
assert spec and spec.loader
viewer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(viewer)


def test_obsbot_native_stream_mirrors_status_on_frame_and_disconnect(monkeypatch):
    stop = Event()
    published = []
    frames = []

    def log(topic, status):
        published.append((topic, status.copy()))
        if topic == "/camera/status" and not status["live"]:
            stop.set()

    monkeypatch.setitem(sys.modules, "foxglove", SimpleNamespace(log=log))
    monkeypatch.setitem(
        sys.modules,
        "foxglove.messages",
        SimpleNamespace(CompressedImage=SimpleNamespace, Timestamp=lambda *args: args),
    )
    monkeypatch.setattr(viewer, "fetch", lambda url: b'{"live":true}')
    multipart = BytesIO(
        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: 4\r\n"
        b"X-SO101-Captured-At-Ns: 123456789\r\nX-SO101-Sequence: 5\r\n\r\njpeg\r\n"
    )

    def open_stream(url, **kwargs):
        assert url.endswith("/recording.mjpg")
        return multipart

    monkeypatch.setattr(viewer.urllib.request, "urlopen", open_stream)
    channel = SimpleNamespace(log=lambda image, **kwargs: frames.append((image, kwargs)))
    viewer.native_camera_publisher("obsbot", viewer.CAMERA, stop, channel)

    assert frames[0][0].data == b"jpeg"
    assert frames[0][1]["log_time"] == 123456789
    assert [topic for topic, _ in published] == ["/camera/obsbot/status", "/camera/status"] * 2
    assert published[0][1] == published[1][1]
    assert published[0][1]["sequence"] == 5
    assert published[2][1] == published[3][1]
    assert not published[2][1]["live"]


def test_saved_evidence_is_labeled_and_missing_files_visible(tmp_path):
    saved = {"joints": {"shoulder_lift": {"min": -107, "max": 107}}}
    (tmp_path / "calibration_follower.json").write_text(json.dumps(saved))
    records = viewer.saved_records(tmp_path)
    assert records["/calibration/installed"]["data"] == saved
    for record in records.values():
        assert record["source_kind"] == "saved_evidence"
        assert record["live_joint_telemetry"] is False
    assert not records["/calibration/rest_pose"]["available"]


def test_corrupt_evidence_is_not_published_as_valid(tmp_path):
    (tmp_path / "rest_pose.json").write_text("{")
    record = viewer.saved_records(tmp_path)["/calibration/rest_pose"]
    assert not record["available"] and "error" in record


def test_image_sequence_and_timestamp_are_bound_to_the_jpeg_response(monkeypatch):
    monkeypatch.setattr(
        viewer, "fetch", lambda url: b'{"live":true,"age_seconds":0.01,"sequence":4}'
    )

    class Response:
        headers = {"X-SO101-Sequence": "5", "X-SO101-Captured-At-Ns": "123456789"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return b"frame-five"

    monkeypatch.setattr(viewer.urllib.request, "urlopen", lambda *a, **kw: Response())
    jpeg, status = viewer.timestamped_image(viewer.CAMERA)
    assert jpeg == b"frame-five" and status["sequence"] == 5
    assert status["capture_timestamp_ns"] == 123456789
    assert status["timestamp_source"] == "host_camera_read_completed"


@pytest.mark.parametrize("live", [True, False])
def test_stale_camera_does_not_emit_a_frame(live):
    def fetch(url):
        assert url.endswith("status.json")
        return json.dumps({"live": live, "age_seconds": 3}).encode()

    with pytest.raises(RuntimeError, match="no fresh frame"):
        viewer.fresh_image(fetch)


def test_fresh_camera_uses_relay_not_device():
    requested = []

    def fetch(url):
        requested.append(url)
        return b'{"live":true,"age_seconds":0.01}' if url.endswith("json") else b"jpeg"

    frame, status = viewer.fresh_image(fetch)
    assert frame == b"jpeg" and status["live"]
    assert requested == [viewer.CAMERA + "/status.json", viewer.CAMERA + "/snapshot.jpg"]


def test_operational_dashboard_only_reads_cached_get_endpoints(monkeypatch):
    requested = []

    def fetch(url):
        requested.append(url)
        if url.endswith("/api/preflight/latest"):
            raise RuntimeError("No saved preflight")
        return b'{"mode":"idle"}'

    monkeypatch.setattr(viewer, "fetch", fetch)
    result = viewer.operational_snapshot()
    assert result["/robot/status"]["bridge"]["available"]
    assert not result["/diagnostics/preflight"]["bridge"]["available"]
    assert set(requested) == {
        "http://127.0.0.1:8000" + path for path in viewer.OPERATIONAL_TOPICS.values()
    }
    assert not any("/start" in url or "/pose/" in url for url in requested)


def _fake_foxglove(monkeypatch, logged):
    class Channel:
        def __init__(self, topic):
            self.topic = topic

        def log(self, message, **kwargs):
            logged.append((self.topic, message, kwargs))

    def log(topic, message, **kwargs):
        logged.append((topic, message, kwargs))

    monkeypatch.setitem(sys.modules, "foxglove", SimpleNamespace(log=log))
    monkeypatch.setitem(
        sys.modules,
        "foxglove.channels",
        SimpleNamespace(CompressedImageChannel=Channel, CameraCalibrationChannel=Channel),
    )
    monkeypatch.setitem(
        sys.modules,
        "foxglove.messages",
        SimpleNamespace(
            CompressedImage=SimpleNamespace,
            CameraCalibration=SimpleNamespace,
            Timestamp=lambda *args: args,
        ),
    )


CAMERA_INFO = {
    "width": 6,
    "height": 4,
    "distortion_model": "plumb_bob",
    "D": [0.0] * 5,
    "K": [400.0, 0.0, 3.0, 0.0, 401.0, 2.0, 0.0, 0.0, 1.0],
    "R": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0],
    "P": [400.0, 0.0, 3.0, 0.0, 0.0, 401.0, 2.0, 0.0, 0.0, 0.0, 1.0, 0.0],
    "depth_scale_m": 0.0001,
}


def test_depth_publisher_records_depth_and_calibration_on_the_color_clock(monkeypatch):
    stop = Event()
    logged = []
    _fake_foxglove(monkeypatch, logged)
    replies = {
        "/status.json": b'{"live":true,"depth_enabled":true}',
        "/camera_info": json.dumps(CAMERA_INFO).encode(),
    }
    monkeypatch.setattr(viewer, "fetch", lambda url: replies[url.removeprefix(viewer.CAMERA)])
    multipart = BytesIO(
        b"--frame\r\nContent-Type: image/png\r\nContent-Length: 3\r\n"
        b"X-SO101-Sequence: 8\r\nX-SO101-Captured-At-Ns: 2000000007\r\n"
        b"X-SO101-Depth-Units: mm\r\n\r\npng\r\n"
    )

    def open_stream(url, **kwargs):
        assert url.endswith("/depth_recording")
        return multipart

    def stop_on_disconnect(topic, message, **kwargs):
        logged.append((topic, message, kwargs))
        if topic.endswith("/depth_status"):
            stop.set()

    monkeypatch.setattr(viewer.urllib.request, "urlopen", open_stream)
    sys.modules["foxglove"].log = stop_on_disconnect
    viewer.depth_camera_publisher("d405", viewer.CAMERA, stop)

    topics = [topic for topic, _, _ in logged]
    assert topics == [
        "/camera/d405/camera_info",
        "/camera/d405/depth_info",
        "/camera/d405/depth",
        "/camera/d405/depth_status",
    ]
    calibration = logged[0][1]
    assert calibration.K == CAMERA_INFO["K"] and calibration.frame_id == "d405_optical"
    assert (calibration.width, calibration.height) == (6, 4)
    assert logged[1][1]["depth_scale_m"] == 0.0001
    depth = logged[2][1]
    assert depth.format == "png" and depth.data == b"png"
    assert depth.timestamp == (2, 7) and logged[2][2]["log_time"] == 2000000007
    assert logged[0][2]["log_time"] == 2000000007
    assert not logged[3][1]["live"]


def test_depth_publisher_idles_silently_while_the_relay_has_depth_off(monkeypatch):
    stop = Event()
    logged = []
    _fake_foxglove(monkeypatch, logged)
    polls = []

    def fetch(url):
        polls.append(url)
        stop.set()
        return b'{"live":true,"depth_enabled":false}'

    def no_stream(url, **kwargs):
        raise AssertionError("depth stream opened while depth is off")

    monkeypatch.setattr(viewer, "fetch", fetch)
    monkeypatch.setattr(viewer.urllib.request, "urlopen", no_stream)
    viewer.depth_camera_publisher("realsense", viewer.CAMERA, stop)
    assert polls and logged == []


def test_depth_publisher_refuses_frames_without_millimetre_units(monkeypatch):
    stop = Event()
    logged = []
    _fake_foxglove(monkeypatch, logged)
    replies = {
        "/status.json": b'{"depth_enabled":true}',
        "/camera_info": json.dumps(CAMERA_INFO).encode(),
    }
    monkeypatch.setattr(viewer, "fetch", lambda url: replies[url.removeprefix(viewer.CAMERA)])
    monkeypatch.setattr(
        viewer.urllib.request,
        "urlopen",
        lambda url, **kwargs: BytesIO(
            b"--frame\r\nContent-Type: image/png\r\nContent-Length: 3\r\n"
            b"X-SO101-Sequence: 1\r\nX-SO101-Captured-At-Ns: 5\r\n\r\npng\r\n"
        ),
    )

    def log(topic, message, **kwargs):
        logged.append((topic, message))
        stop.set()

    sys.modules["foxglove"].log = log
    viewer.depth_camera_publisher("d405", viewer.CAMERA, stop)
    assert logged == [
        ("/camera/d405/depth_status", {"live": False, "error": "Depth frame is not in millimetres"})
    ]
