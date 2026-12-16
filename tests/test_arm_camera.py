"""Local relay refuses stale images and exposes one shared frame to clients."""

import importlib.util
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location(
    "arm_camera", Path(__file__).resolve().parents[1] / "scripts/arm_camera.py"
)
assert spec and spec.loader
camera = importlib.util.module_from_spec(spec)
spec.loader.exec_module(camera)


@pytest.mark.parametrize(("preview_fps", "minimum_frames"), [(15, 30), (30, 59)])
def test_frame_schedule_does_not_drop_half_the_nominal_frames(
    monkeypatch, preview_fps, minimum_frames
):
    import numpy as np

    stop = threading.Event()
    clock = SimpleNamespace(value=0.0)

    class Capture:
        def isOpened(self):
            return True

        def set(self, *args):
            return True

        def get(self, *args):
            return 30.0

        def read(self):
            clock.value += 1 / 30
            if clock.value >= 2:
                stop.set()
            return True, np.zeros((8, 8, 3), dtype=np.uint8)

        def release(self):
            pass

    monkeypatch.setattr(camera.cv2, "VideoCapture", lambda *args: Capture())
    monkeypatch.setattr(
        camera,
        "time",
        SimpleNamespace(monotonic=lambda: clock.value, time_ns=lambda: round(clock.value * 10**9)),
    )
    frames = camera.Frames()
    camera.producer(frames, stop, "fake", fps=30, preview_fps=preview_fps)
    assert frames.sequence >= minimum_frames


def test_requested_fps_cannot_hide_slow_camera_or_stale_stream():
    frames = camera.Frames()
    now = time.monotonic()
    frames.jpeg = b"jpeg"
    frames.updated = now
    frames.requested_capture_fps = frames.requested_preview_fps = 30
    frames.device_reported_fps = 30
    frames.frame_times.extend([now - 0.4, now - 0.2, now])
    frames.capture_times.extend(frames.frame_times)
    status = frames.status()
    assert status["actual_capture_fps"] == pytest.approx(5)
    assert status["actual_preview_fps"] == pytest.approx(5)
    assert status["device_reported_fps"] == 30
    assert not status["fps_target_met"]
    frames.updated = now - 3
    assert frames.status()["actual_preview_fps"] == 0


def test_disconnect_cleanup_failure_does_not_kill_reconnect_loop(monkeypatch):
    import numpy as np

    stop = threading.Event()
    attempts = []
    monkeypatch.setattr(stop, "wait", lambda timeout: None)

    class Capture:
        def __init__(self):
            attempts.append(self)
            self.disconnected = len(attempts) == 1

        def isOpened(self):
            return True

        def set(self, *args):
            return False

        def get(self, *args):
            return 30

        def read(self):
            if self.disconnected:
                raise RuntimeError("Device disconnected")
            stop.set()
            return True, np.zeros((8, 8, 3), dtype=np.uint8)

        def release(self):
            if self.disconnected:
                raise RuntimeError("stop() cannot be called before start()")

    sizes = []

    def open_camera(width, height, fps, serial):
        sizes.append((width, height))
        return Capture()

    monkeypatch.setattr(camera, "RealSenseColorCapture", open_camera)
    frames = camera.Frames()
    camera.producer(frames, stop, "realsense", preview_fps=30, fallback_sizes=((640, 480),))
    assert len(attempts) == 2
    assert sizes == [(1280, 720), (640, 480)]
    assert frames.sequence == 1
    assert frames.error is None


@pytest.mark.parametrize(
    ("serials", "selected", "expected"),
    [
        (["device-a"], None, "device-a"),
        (["device-b", "device-a"], "device-a", "device-a"),
        (["device-a", "device-b"], "device-b", "device-b"),
    ],
)
def test_realsense_relay_selects_one_device_color_only_and_bounds_frame_wait(
    monkeypatch, serials, selected, expected
):
    import sys

    import numpy as np

    calls = []
    image = np.zeros((4, 6, 3), dtype=np.uint8)
    pipeline = SimpleNamespace(
        start=lambda config: calls.append(("start",)),
        wait_for_frames=lambda timeout: (
            calls.append(("wait", timeout))
            or SimpleNamespace(get_color_frame=lambda: SimpleNamespace(get_data=lambda: image))
        ),
        stop=lambda: calls.append(("stop",)),
    )
    config = SimpleNamespace(
        enable_device=lambda serial: calls.append(("device", serial)),
        enable_stream=lambda *args: calls.append(("stream", *args)),
    )
    monkeypatch.setitem(
        sys.modules,
        "pyrealsense2",
        SimpleNamespace(
            context=lambda: SimpleNamespace(
                query_devices=lambda: [
                    SimpleNamespace(get_info=lambda key, serial=serial: serial)
                    for serial in serials
                ]
            ),
            pipeline=lambda context: pipeline,
            config=lambda: config,
            camera_info=SimpleNamespace(serial_number="serial"),
            stream=SimpleNamespace(color="color"),
            format=SimpleNamespace(bgr8="bgr8"),
        ),
    )
    capture = camera.RealSenseColorCapture(640, 480, 30, selected)
    assert capture.read()[1] is image
    assert capture.read()[0]
    capture.release()
    assert ("device", expected) in calls
    assert ("stream", "color", 640, 480, "bgr8", 30) in calls
    assert [("wait", 10000), ("wait", 2000)] == [item for item in calls if item[0] == "wait"]
    assert calls[-1] == ("stop",)


@pytest.mark.parametrize("selected", [None, "missing", ""])
def test_realsense_selection_never_falls_back_to_another_camera(monkeypatch, selected):
    import sys

    def forbidden_pipeline(*args):
        raise AssertionError("Ambiguous/missing selection must not start a pipeline")

    monkeypatch.setitem(
        sys.modules,
        "pyrealsense2",
        SimpleNamespace(
            context=lambda: SimpleNamespace(
                query_devices=lambda: [
                    SimpleNamespace(get_info=lambda key: "device-a"),
                    SimpleNamespace(get_info=lambda key: "device-b"),
                ]
            ),
            pipeline=forbidden_pipeline,
            camera_info=SimpleNamespace(serial_number="serial"),
        ),
    )
    with pytest.raises((ValueError, RuntimeError), match="serial|selection"):
        camera.RealSenseColorCapture(640, 480, 30, selected)


@pytest.fixture
def relay():
    frames = camera.Frames()
    stop = threading.Event()
    server = ThreadingHTTPServer(("127.0.0.1", 0), camera.handler_for(frames, stop))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield frames, f"http://127.0.0.1:{server.server_port}"
    finally:
        stop.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_initial_and_stale_frames_return_unavailable(relay):
    frames, base = relay
    for stale in (False, True):
        if stale:
            frames.jpeg = b"old frame"
            frames.updated = time.monotonic() - 3
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + "/snapshot.jpg", timeout=2)
        assert exc.value.code == 503
        assert not json.load(urllib.request.urlopen(base + "/status.json", timeout=2))["live"]


def test_fresh_frame_shared_between_snapshot_and_stream(relay):
    frames, base = relay
    frames.jpeg = b"test-jpeg-data"
    frames.updated = time.monotonic()
    frames.sequence = 1
    frames.captured_at_ns = 123456789
    response = urllib.request.urlopen(base + "/snapshot.jpg", timeout=2)
    assert response.read() == frames.jpeg
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Cross-Origin-Resource-Policy"] == "same-site"
    assert response.headers["X-SO101-Sequence"] == "1"
    assert response.headers["X-SO101-Captured-At-Ns"] == "123456789"
    response = urllib.request.urlopen(base + "/stream.mjpg", timeout=2)
    try:
        assert response.readline() == b"--frame\r\n"
        assert response.readline() == b"Content-Type: image/jpeg\r\n"
        assert response.readline() == b"Content-Length: 14\r\n"
        assert response.readline() == b"\r\n"
        assert response.read(14) == frames.jpeg
    finally:
        response.close()


def test_preview_and_unknown_paths(relay):
    _, base = relay
    page = urllib.request.urlopen(base, timeout=2).read()
    assert b"/status.json" in page and b"/stream.mjpg" in page
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(base + "/missing", timeout=2)
    assert exc.value.code == 404


def test_lossless_stream_preserves_pixels_and_capture_timestamp(relay):
    from http.client import parse_headers

    import numpy as np

    frames, base = relay
    pixels = np.arange(4 * 6 * 3, dtype=np.uint8).reshape(4, 6, 3)
    _, png = camera.cv2.imencode(".png", pixels)
    with frames.condition:
        frames.lossless_recording = True
        frames.png = png.tobytes()
        frames.jpeg = b"preview"
        frames.updated = time.monotonic()
        frames.sequence = 7
        frames.captured_at_ns = 123456789
    with urllib.request.urlopen(base + "/recording.mpng", timeout=2) as response:
        assert response.readline() == b"--frame\r\n"
        headers = parse_headers(response)
        assert headers.get_content_type() == "image/png"
        assert headers["X-SO101-Sequence"] == "7"
        assert headers["X-SO101-Captured-At-Ns"] == "123456789"
        encoded = np.frombuffer(response.read(int(headers["Content-Length"])), dtype=np.uint8)
        decoded = camera.cv2.imdecode(encoded, camera.cv2.IMREAD_COLOR)
        np.testing.assert_array_equal(decoded, pixels)


def _depth_realsense(monkeypatch, calls, color, raw_depth, *, d405=False, translation=0):
    import sys

    intrinsics = SimpleNamespace(
        width=6,
        height=4,
        fx=400.0,
        fy=401.0,
        ppx=3.0,
        ppy=2.0,
        model="distortion.brown_conrady",
        coeffs=[0.1, 0.0, 0.0, 0.0, 0.0],
    )
    profile = SimpleNamespace(
        get_device=lambda: SimpleNamespace(
            first_depth_sensor=lambda: SimpleNamespace(get_depth_scale=lambda: 0.0001)
        ),
        get_stream=lambda stream: SimpleNamespace(
            as_video_stream_profile=lambda: SimpleNamespace(get_intrinsics=lambda: intrinsics),
            get_extrinsics_to=lambda other: SimpleNamespace(
                rotation=[1, 0, 0, 0, 1, 0, 0, 0, 1], translation=[translation, 0, 0]
            ),
        ),
    )
    unaligned = SimpleNamespace(get_color_frame=lambda: SimpleNamespace(get_data=lambda: color))
    aligned = SimpleNamespace(
        get_color_frame=lambda: SimpleNamespace(get_data=lambda: color),
        get_depth_frame=lambda: SimpleNamespace(get_data=lambda: raw_depth),
    )
    pipeline = SimpleNamespace(
        start=lambda config: calls.append(("start",)) or profile,
        wait_for_frames=lambda timeout: aligned if d405 and not translation else unaligned,
        stop=lambda: calls.append(("stop",)),
    )
    config = SimpleNamespace(
        enable_device=lambda serial: calls.append(("device", serial)),
        enable_stream=lambda *args: calls.append(("stream", *args)),
    )

    def align(target):
        calls.append(("align", target))
        return SimpleNamespace(process=lambda frames: aligned if frames is unaligned else None)

    monkeypatch.setitem(
        sys.modules,
        "pyrealsense2",
        SimpleNamespace(
            context=lambda: SimpleNamespace(
                query_devices=lambda: [
                    SimpleNamespace(
                        get_info=lambda key: (
                            ("Intel RealSense D405" if d405 else "D435i")
                            if key == "name"
                            else "d405-serial"
                        )
                    )
                ]
            ),
            pipeline=lambda context: pipeline,
            config=lambda: config,
            align=align,
            camera_info=SimpleNamespace(serial_number="serial", name="name"),
            stream=SimpleNamespace(color="color", depth="depth"),
            format=SimpleNamespace(bgr8="bgr8", z16="z16"),
        ),
    )


@pytest.mark.parametrize("translation", [0, 0.01])
def test_d405_only_bypasses_alignment_for_identity_geometry(monkeypatch, translation):
    import numpy as np

    calls = []
    color = np.zeros((4, 6, 3), np.uint8)
    raw = np.full((4, 6), 1500, np.uint16)
    _depth_realsense(monkeypatch, calls, color, raw, d405=True, translation=translation)
    capture = camera.RealSenseColorCapture(6, 4, 30, depth_size=(6, 4))
    assert capture.read()[0]
    assert (("align", "color") in calls) == bool(translation)
    np.testing.assert_array_equal(capture.last_depth, np.full((4, 6), 150, np.uint16))


def test_realsense_depth_is_aligned_to_color_in_mm_with_the_device_scale(monkeypatch):
    import numpy as np

    calls = []
    color = np.zeros((4, 6, 3), dtype=np.uint8)
    raw = np.full((4, 6), 1500, dtype=np.uint16)  # 1500 units x 0.1 mm
    raw[0, 0] = 0
    _depth_realsense(monkeypatch, calls, color, raw)
    capture = camera.RealSenseColorCapture(6, 4, 30, depth_size=(640, 480))
    ok, frame = capture.read()
    assert ok and frame is color
    assert ("stream", "depth", 640, 480, "z16", 30) in calls
    assert ("align", "color") in calls
    assert capture.last_depth.dtype == np.uint16 and capture.last_depth.shape == (4, 6)
    assert capture.last_depth[0, 0] == 0 and capture.last_depth[1, 1] == 150
    info = capture.camera_info
    assert info["K"] == [400.0, 0.0, 3.0, 0.0, 401.0, 2.0, 0.0, 0.0, 1.0]
    assert info["distortion_model"] == "plumb_bob" and info["D"][0] == 0.1
    assert info["depth_scale_m"] == 0.0001 and info["depth_aligned_to"] == "color"
    assert info["serial"] == "d405-serial" and (info["width"], info["height"]) == (6, 4)


def test_color_only_relay_still_reports_intrinsics_without_depth(monkeypatch):
    import numpy as np

    calls = []
    _depth_realsense(monkeypatch, calls, np.zeros((4, 6, 3), np.uint8), np.zeros((4, 6), np.uint16))
    capture = camera.RealSenseColorCapture(6, 4, 30)
    assert not any(item[0] == "align" for item in calls)
    assert not any(item[:2] == ("stream", "depth") for item in calls)
    assert capture.read()[0] and capture.last_depth is None
    assert capture.camera_info["depth_enabled"] is False
    assert capture.camera_info["depth_scale_m"] is None


def test_unknown_distortion_model_is_not_relabelled_plumb_bob():
    info = camera.camera_info_from_intrinsics(
        SimpleNamespace(
            width=2, height=2, fx=1, fy=1, ppx=1, ppy=1, model="ftheta", coeffs=[0.3, 0, 0, 0, 0]
        ),
        serial="s",
    )
    assert info["distortion_model"] == "ftheta"


def _fresh_depth(frames, depth, sequence=3, captured=987654321):
    with frames.condition:
        frames.depth_enabled = True
        frames.jpeg = b"preview"
        frames.updated = time.monotonic()
        frames.sequence = sequence
        frames.captured_at_ns = captured
        frames.depth = depth
        frames.depth_sequence = sequence
        frames.camera_info = {"width": 6, "height": 4, "K": [1.0] * 9}


def test_depth_endpoints_are_off_until_the_relay_serves_depth(relay):
    frames, base = relay
    for path in ("/depth.png", "/depth_recording", "/camera_info"):
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + path, timeout=2)
        assert exc.value.code == 404
    status = json.load(urllib.request.urlopen(base + "/status.json", timeout=2))
    assert status["depth_enabled"] is False and status["camera_info_available"] is False


def test_depth_png_is_lossless_mm_and_shares_the_color_frame_stamp(relay):
    import numpy as np

    frames, base = relay
    depth = np.arange(24, dtype=np.uint16).reshape(4, 6) * 1000
    _fresh_depth(frames, depth)
    response = urllib.request.urlopen(base + "/depth.png", timeout=2)
    assert response.headers["Content-Type"] == "image/png"
    assert response.headers["X-SO101-Sequence"] == "3"
    assert response.headers["X-SO101-Captured-At-Ns"] == "987654321"
    assert response.headers["X-SO101-Depth-Units"] == "mm"
    decoded = camera.cv2.imdecode(
        np.frombuffer(response.read(), np.uint8), camera.cv2.IMREAD_UNCHANGED
    )
    assert decoded.dtype == np.uint16
    np.testing.assert_array_equal(decoded, depth)
    info = json.load(urllib.request.urlopen(base + "/camera_info", timeout=2))
    assert info["width"] == 6
    status = json.load(urllib.request.urlopen(base + "/status.json", timeout=2))
    assert status["depth_enabled"] and status["depth_format"] == "png_uint16_mm"


def test_native_depth_preserves_submillimeter_units_and_color_stamp(relay):
    import numpy as np

    frames, base = relay
    _fresh_depth(frames, np.full((4, 6), 150, np.uint16))
    native = np.full((4, 6), 1503, np.uint16)
    with frames.condition:
        frames.depth_native = native
        frames.camera_info = {"depth_scale_m": 0.0001}
    with urllib.request.urlopen(base + "/depth-native.png", timeout=2) as reply:
        assert reply.headers["X-SO101-Sequence"] == "3"
        assert reply.headers["X-SO101-Depth-Units"] == "z16"
        assert float(reply.headers["X-SO101-Depth-Scale-M"]) == 0.0001
        decoded = camera.cv2.imdecode(
            np.frombuffer(reply.read(), np.uint8), camera.cv2.IMREAD_UNCHANGED
        )
    np.testing.assert_array_equal(decoded, native)


def test_depth_from_an_older_color_frame_is_never_served(relay):
    import numpy as np

    frames, base = relay
    _fresh_depth(frames, np.ones((4, 6), np.uint16))
    with frames.condition:
        frames.depth_sequence = 2  # the newest color frame (3) came without depth
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(base + "/depth.png", timeout=2)
    assert exc.value.code == 503


def test_depth_recording_stream_carries_capture_stamps(relay):
    from http.client import parse_headers

    import numpy as np

    frames, base = relay
    depth = np.full((4, 6), 321, dtype=np.uint16)
    _fresh_depth(frames, depth, sequence=9, captured=111)
    with urllib.request.urlopen(base + "/depth_recording", timeout=2) as response:
        assert response.readline() == b"--frame\r\n"
        headers = parse_headers(response)
        assert headers.get_content_type() == "image/png"
        assert headers["X-SO101-Sequence"] == "9"
        assert headers["X-SO101-Captured-At-Ns"] == "111"
        body = response.read(int(headers["Content-Length"]))
    decoded = camera.cv2.imdecode(np.frombuffer(body, np.uint8), camera.cv2.IMREAD_UNCHANGED)
    np.testing.assert_array_equal(decoded, depth)


def test_producer_pairs_each_depth_map_with_its_color_frame(monkeypatch):
    import numpy as np

    frames, stop = camera.Frames(), threading.Event()

    class FakeCapture:
        camera_info = {"width": 6, "height": 4}

        def __init__(self, width, height, fps, serial=None, depth_size=None):
            assert depth_size == (640, 480)
            self.reads = 0
            self.last_depth = None

        def isOpened(self):
            return True

        def set(self, *args):
            return False

        def get(self, *args):
            return 30

        def read(self):
            self.reads += 1
            if self.reads >= 3:
                stop.set()
            self.last_depth = np.full((4, 6), self.reads, np.uint16) if self.reads == 1 else None
            return True, np.zeros((4, 6, 3), np.uint8)

        def release(self):
            pass

    monkeypatch.setattr(camera, "RealSenseColorCapture", FakeCapture)
    monkeypatch.setattr(camera, "realsense_usb_facts", lambda serial: {})
    camera.producer(frames, stop, "realsense:x", 6, 4, 30, 30, depth_size=(640, 480))
    assert frames.depth_enabled and frames.camera_info == {"width": 6, "height": 4}
    # The newest color frame came without depth, so no stale depth is attached to it.
    assert frames.depth_sequence == -1 and frames.depth_packet() == (None, {})
