"""Local OBSBOT preview relay. Single camera reader; no robot, audio or cloud access."""

from __future__ import annotations

import argparse
import json
import queue
import signal
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2

from so101.hardware.camanalyze import realsense_usb_facts, video_device_facts

DEVICE = "/dev/v4l/by-id/usb-Remo_Tech_Co.__Ltd._OBSBOT_Tiny_2_Lite-video-index0"
PAGE = b"""<!doctype html><html><head><meta name="viewport" content="width=device-width">
<title>SO101 arm camera</title><style>body{margin:0;background:#10141c;color:#eee;
font:18px sans-serif}img{width:100%;height:90vh;object-fit:contain}p{margin:12px}</style>
</head><body><img id="feed" alt="Waiting for OBSBOT camera"><p id="status">Connecting...</p>
<script>
const feed=document.getElementById('feed'),label=document.getElementById('status');
let connected=false;
async function update(){try{const r=await fetch('/status.json',{cache:'no-store'});
const s=await r.json();label.textContent=s.live?'Camera | live | '+s.width+'x'+s.height+
' | '+s.actual_preview_fps.toFixed(1)+' fps measured / '+s.requested_preview_fps+' requested':
'Camera unavailable / reconnecting';
if(s.live&&!connected){feed.src='/stream.mjpg?t='+Date.now();connected=true;}
if(!s.live){connected=false;feed.removeAttribute('src');}}
catch(e){connected=false;feed.removeAttribute('src');
label.textContent='Camera service unavailable';}}
feed.onerror=()=>{connected=false;};setInterval(update,1000);update();
</script></body></html>"""


class Frames:
    def __init__(self):
        self.condition = threading.Condition()
        self.jpeg: bytes | None = None
        self.png: bytes | None = None
        self.recording_clients = 0
        self.lossless_recording = False
        self.updated = 0.0
        self.sequence = 0
        self.captured_at_ns = 0
        self.width = self.height = 0
        self.error: str | None = "Camera starting"
        self.frame_times: deque[float] = deque(maxlen=120)
        self.capture_times: deque[float] = deque(maxlen=240)
        self.read_attempt_times: deque[float] = deque(maxlen=240)
        self.requested_capture_fps = 0
        self.requested_preview_fps = 0
        self.device_reported_fps = 0.0
        self.controls = {"controls": {}, "profile_error": "Camera controls starting"}
        self.control_requests = queue.Queue()
        self.image_quality = {}
        self.device_facts: dict = {}
        # Depth aligned to the color frame of the same sequence (uint16 mm, 0 = no data).
        self.depth_enabled = False
        self.depth = None
        self.depth_native = None
        self.depth_sequence = -1
        self.camera_info: dict | None = None
        self._depth_png: tuple[int, bytes] | None = None
        self._depth_native_png: tuple[int, bytes] | None = None
        self._depth_png_lock = threading.Lock()

    @staticmethod
    def measured_rate(timestamps, live):
        elapsed = timestamps[-1] - timestamps[0] if len(timestamps) > 1 else 0
        return (len(timestamps) - 1) / elapsed if elapsed and live else 0.0

    def snapshot(self):
        with self.condition:
            return self.jpeg if time.monotonic() - self.updated < 2.0 else None

    def packet(self):
        with self.condition:
            if self.jpeg is None or time.monotonic() - self.updated >= 2:
                return None, {}
            return self.jpeg, {
                "X-SO101-Sequence": str(self.sequence),
                "X-SO101-Captured-At-Ns": str(self.captured_at_ns),
            }

    def depth_packet(self, *, native=False):
        """Latest aligned depth as a 16-bit PNG with its color frame's headers.

        Encoded on the calling (HTTP) thread, never the camera reader, and once
        per sequence however many clients ask.
        """
        with self.condition:
            depth = self.depth_native if native else self.depth
            scale = (self.camera_info or {}).get("depth_scale_m")
            if (
                depth is None
                or (native and scale is None)
                or self.depth_sequence != self.sequence
                or time.monotonic() - self.updated >= 2
            ):
                return None, {}
            sequence = self.sequence
            headers = {
                "X-SO101-Sequence": str(sequence),
                "X-SO101-Captured-At-Ns": str(self.captured_at_ns),
                "X-SO101-Depth-Units": "z16" if native else "mm",
            }
            if native:
                headers["X-SO101-Depth-Scale-M"] = str(scale)
        with self._depth_png_lock:
            cached = self._depth_native_png if native else self._depth_png
            if cached is None or cached[0] != sequence:
                ok, encoded = cv2.imencode(".png", depth, [cv2.IMWRITE_PNG_COMPRESSION, 1])
                if not ok:
                    raise RuntimeError("Depth PNG encode failed")
                cached = (sequence, encoded.tobytes())
                if native:
                    self._depth_native_png = cached
                else:
                    self._depth_png = cached
            return cached[1], headers

    def status(self):
        with self.condition:
            age = time.monotonic() - self.updated if self.updated else None
            live = self.jpeg is not None and age is not None and age < 2.0
            measured = self.measured_rate(self.frame_times, live)
            return {
                "live": live,
                "age_seconds": age,
                "sequence": self.sequence,
                "width": self.width,
                "height": self.height,
                "error": self.error,
                "requested_capture_fps": self.requested_capture_fps,
                "requested_preview_fps": self.requested_preview_fps,
                "device_reported_fps": self.device_reported_fps,
                "actual_capture_fps": self.measured_rate(self.capture_times, live),
                "capture_poll_hz": self.measured_rate(
                    self.read_attempt_times,
                    bool(
                        self.read_attempt_times
                        and time.monotonic() - self.read_attempt_times[-1] < 2
                    ),
                ),
                "actual_preview_fps": measured,
                "fps_target_met": live and measured >= self.requested_preview_fps * 0.95,
                "recording_format": "png" if self.lossless_recording else "jpeg",
                "depth_enabled": self.depth_enabled,
                "depth_format": "png_uint16_mm" if self.depth_enabled else None,
                "camera_info_available": self.camera_info is not None,
                "camera_profile": self.controls,
                **self.device_facts,
                "image_quality": self.image_quality,
            }


# RealSense distortion models whose coefficients are OpenCV/ROS plumb_bob as given.
PLUMB_BOB_MODELS = {"brown_conrady", "modified_brown_conrady"}


def camera_info_from_intrinsics(intrinsics, *, serial, depth_scale_m=None):
    """Color intrinsics as JSON; K, R, P are row-major like ROS/Foxglove CameraInfo."""
    model = str(getattr(intrinsics, "model", "none")).rsplit(".", 1)[-1]
    coeffs = [float(value) for value in intrinsics.coeffs]
    fx, fy = float(intrinsics.fx), float(intrinsics.fy)
    cx, cy = float(intrinsics.ppx), float(intrinsics.ppy)
    if model in PLUMB_BOB_MODELS or not any(coeffs):
        distortion = "plumb_bob"
    else:
        distortion = model
    return {
        "width": int(intrinsics.width),
        "height": int(intrinsics.height),
        "fx": fx,
        "fy": fy,
        "cx": cx,
        "cy": cy,
        "K": [fx, 0.0, cx, 0.0, fy, cy, 0.0, 0.0, 1.0],
        "D": coeffs,
        "R": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0],
        "P": [fx, 0.0, cx, 0.0, 0.0, fy, cy, 0.0, 0.0, 0.0, 1.0, 0.0],
        "distortion_model": distortion,
        "realsense_model": model,
        "serial": serial,
        "stream": "color",
        "depth_enabled": depth_scale_m is not None,
        "depth_aligned_to": "color" if depth_scale_m is not None else None,
        "depth_scale_m": depth_scale_m,
        "depth_units": "mm" if depth_scale_m is not None else None,
    }


def same_pixel_geometry(depth_profile, color_profile, color_intrinsics):
    """Only bypass resampling when a depth pixel already denotes the same ray."""
    depth_intrinsics = depth_profile.as_video_stream_profile().get_intrinsics()
    fields = ("width", "height", "fx", "fy", "ppx", "ppy", "model", "coeffs")
    if any(
        getattr(depth_intrinsics, field) != getattr(color_intrinsics, field) for field in fields
    ):
        return False
    transform = depth_profile.get_extrinsics_to(color_profile)
    return tuple(transform.rotation) == (1, 0, 0, 0, 1, 0, 0, 0, 1) and tuple(
        transform.translation
    ) == (0, 0, 0)


class RealSenseColorCapture:
    def __init__(self, width, height, fps, serial=None, depth_size=None):
        import pyrealsense2 as rs

        context = rs.context()
        devices = list(context.query_devices())
        if serial is not None:
            if not serial:
                raise ValueError("RealSense serial selector must not be empty")
            devices = [
                device
                for device in devices
                if device.get_info(rs.camera_info.serial_number) == serial
            ]
        if len(devices) != 1:
            raise RuntimeError(
                "RealSense selection must match exactly one connected camera; "
                "use --device realsense:SERIAL when multiple cameras are connected"
            )
        sensor = devices[0]
        serial_number = sensor.get_info(rs.camera_info.serial_number)
        self.device_facts = {
            "detected": True,
            "driver": "librealsense",
            **realsense_usb_facts(serial_number),
        }
        for field, key in (
            ("firmware_version", "firmware"),
            ("recommended_firmware_version", "recommended_firmware"),
            ("usb_type_descriptor", "usb_link"),
        ):
            option = getattr(rs.camera_info, field, None)
            if option is not None and sensor.supports(option):
                self.device_facts[key] = sensor.get_info(option)
        self.pipeline = rs.pipeline(context)
        config = rs.config()
        config.enable_device(serial_number)
        config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        if depth_size is not None:
            config.enable_stream(rs.stream.depth, *depth_size, rs.format.z16, fps)
        profile = self.pipeline.start(config)
        self.fps = fps
        self.first = True
        self.align = None
        self.depth_scale = None
        self.last_depth = None
        self.last_depth_native = None
        self.camera_info = None
        if depth_size is not None:
            # Never a hard-coded scale; one frameset carries color and depth.
            self.depth_scale = float(profile.get_device().first_depth_sensor().get_depth_scale())
        try:
            active = profile if profile is not None else self.pipeline.get_active_profile()
            color_profile = active.get_stream(rs.stream.color)
            intrinsics = color_profile.as_video_stream_profile().get_intrinsics()
            if depth_size is not None:
                model_field = getattr(rs.camera_info, "name", None)
                d405 = model_field is not None and "D405" in sensor.get_info(model_field).upper()
                if not d405 or not same_pixel_geometry(
                    active.get_stream(rs.stream.depth), color_profile, intrinsics
                ):
                    self.align = rs.align(rs.stream.color)
            self.camera_info = camera_info_from_intrinsics(
                intrinsics, serial=serial_number, depth_scale_m=self.depth_scale
            )
        except Exception as exc:
            if depth_size is not None:
                self.pipeline.stop()
                raise RuntimeError(f"Color intrinsics unavailable for depth: {exc}") from exc
            print(f"Color intrinsics unavailable: {exc}", flush=True)

    def isOpened(self):
        return True

    def set(self, *args):
        return False

    def get(self, property_id):
        return self.fps if property_id == cv2.CAP_PROP_FPS else 0

    def read(self):
        import numpy as np

        frames = self.pipeline.wait_for_frames(10000 if self.first else 2000)
        self.first = False
        if self.depth_scale is not None:
            from so101.hardware.realsense import depth_to_mm

            if self.align is not None:
                frames = self.align.process(frames)
            depth = frames.get_depth_frame()
            self.last_depth_native = np.array(depth.get_data(), copy=True) if depth else None
            self.last_depth = (
                depth_to_mm(self.last_depth_native, self.depth_scale)[:, :, 0]
                if self.last_depth_native is not None
                else None
            )
        color = frames.get_color_frame()
        return (True, np.asanyarray(color.get_data())) if color else (False, None)

    def release(self):
        self.pipeline.stop()


def producer(
    frames: Frames,
    stop: threading.Event,
    device: str,
    width: int = 1280,
    height: int = 720,
    fps: int = 30,
    preview_fps: int = 15,
    profile_directory: Path | None = None,
    lossless_recording: bool = False,
    jpeg_quality: int = 85,
    fallback_sizes: tuple[tuple[int, int], ...] = (),
    depth_size: tuple[int, int] | None = None,
):
    png_params = [cv2.IMWRITE_PNG_COMPRESSION, 1]
    if hasattr(cv2, "IMWRITE_PNG_FILTER"):
        png_params.extend([cv2.IMWRITE_PNG_FILTER, cv2.IMWRITE_PNG_FILTER_SUB])
    jpeg_params = [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality]
    if jpeg_quality >= 95 and hasattr(cv2, "IMWRITE_JPEG_SAMPLING_FACTOR_444"):
        jpeg_params.extend([cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
    sizes = ((width, height), *fallback_sizes)
    size_index = 0
    while not stop.is_set():
        width, height = sizes[size_index]
        camera = None
        driver = None
        try:
            is_realsense = device == "realsense" or device.startswith("realsense:")
            if not is_realsense:
                with frames.condition:
                    frames.device_facts = {
                        "driver": f"OpenCV {cv2.__version__} / V4L2",
                        **video_device_facts(device),
                    }
            if depth_size is not None and not is_realsense:
                raise RuntimeError("Depth needs a RealSense device")
            camera = (
                RealSenseColorCapture(
                    width,
                    height,
                    fps,
                    device.partition(":")[2] if ":" in device else None,
                    # Only a depth relay passes depth_size; color-only opens unchanged.
                    **({"depth_size": depth_size} if depth_size is not None else {}),
                )
                if is_realsense
                else cv2.VideoCapture(device, cv2.CAP_V4L2)
            )
            if not camera.isOpened():
                raise RuntimeError("Camera not connected or camera already in use")
            if is_realsense:
                with frames.condition:
                    frames.device_facts = getattr(camera, "device_facts", {"detected": True})
            else:
                with frames.condition:
                    frames.device_facts["detected"] = True
            camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter.fourcc(*"MJPG"))
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            camera.set(cv2.CAP_PROP_FPS, fps)
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            from so101.hardware.camera_controls import (
                CameraProfile,
                RealSenseControls,
                V4L2Controls,
            )

            try:
                driver = RealSenseControls(camera) if is_realsense else V4L2Controls(device)
                profile = CameraProfile(
                    driver,
                    profile_directory
                    or Path(__file__).resolve().parents[1] / "data/real/camera-profiles",
                )
                frames.controls = profile.snapshot()
            except Exception as exc:
                profile = None
                frames.controls = {"controls": {}, "profile_error": str(exc)}
            with frames.condition:
                frames.requested_capture_fps = fps
                frames.requested_preview_fps = preview_fps
                frames.device_reported_fps = camera.get(cv2.CAP_PROP_FPS)
                frames.lossless_recording = lossless_recording
                frames.depth_enabled = depth_size is not None
                frames.camera_info = getattr(camera, "camera_info", None)
                frames.frame_times.clear()
                frames.capture_times.clear()
                frames.read_attempt_times.clear()
            next_encoded = 0.0
            while not stop.is_set():
                while not frames.control_requests.empty():
                    request = frames.control_requests.get_nowait()
                    if request["cancelled"].is_set():
                        request["done"].set()
                        continue
                    try:
                        if profile is None:
                            raise ValueError("Camera controls are unavailable")
                        frames.controls = profile.apply(request["changes"])
                        request["result"] = frames.controls
                    except Exception as exc:
                        request["error"] = str(exc)
                    finally:
                        request["done"].set()
                with frames.condition:
                    poll_started = time.monotonic()
                    frames.read_attempt_times.append(poll_started)
                    while poll_started - frames.read_attempt_times[0] > 4:
                        frames.read_attempt_times.popleft()
                ok, frame = camera.read()
                if not ok:
                    raise RuntimeError("Camera frame read failed; reconnecting")
                now = time.monotonic()
                captured_at_ns = time.time_ns()
                with frames.condition:
                    frames.capture_times.append(now)
                    while frames.capture_times and now - frames.capture_times[0] > 4:
                        frames.capture_times.popleft()
                if preview_fps < fps and now + 0.001 < next_encoded:
                    continue
                with frames.condition:
                    record = lossless_recording and frames.recording_clients > 0
                png = None
                if record:
                    ok, encoded = cv2.imencode(".png", frame, png_params)
                    if not ok:
                        raise RuntimeError("Camera PNG encode failed")
                    png = encoded.tobytes()
                ok, data = cv2.imencode(".jpg", frame, jpeg_params)
                if not ok:
                    raise RuntimeError("Camera JPEG encode failed")
                with frames.condition:
                    frames.jpeg = data.tobytes()
                    frames.png = png
                    depth = getattr(camera, "last_depth", None)
                    frames.depth = depth
                    frames.depth_native = getattr(camera, "last_depth_native", None)
                    frames.depth_sequence = frames.sequence + 1 if depth is not None else -1
                    frames.height, frames.width = frame.shape[:2]
                    frames.updated = now
                    frames.captured_at_ns = captured_at_ns
                    frames.sequence += 1
                    frames.frame_times.append(now)
                    while frames.frame_times and now - frames.frame_times[0] > 4:
                        frames.frame_times.popleft()
                    frames.error = None
                    if frames.sequence % 30 == 0:
                        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                        frames.image_quality = {
                            "mean_luma": float(gray.mean()),
                            "dark_fraction": float((gray < 8).mean()),
                            "clipped_fraction": float((gray > 247).mean()),
                        }
                        if profile is not None:
                            frames.controls = profile.snapshot()
                    frames.condition.notify_all()
                next_encoded = max(next_encoded + 1 / preview_fps, now)
        except Exception as exc:
            with frames.condition:
                frames.jpeg = None
                frames.depth = None
                frames.depth_native = None
                frames.error = str(exc)
                frames.condition.notify_all()
            print(str(exc), flush=True)
            size_index = (size_index + 1) % len(sizes)
        finally:
            if driver is not None:
                driver.close()
            if camera is not None:
                try:
                    camera.release()
                except Exception as exc:
                    with frames.condition:
                        frames.jpeg = None
                        frames.error = f"Camera cleanup failed; reconnecting: {exc}"
                        frames.condition.notify_all()
                    print(str(exc), flush=True)
        stop.wait(1)


def handler_for(frames: Frames, stop: threading.Event):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, content_type, body, headers=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-site")
            self.send_header("Content-Length", str(len(body)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            try:
                if path == "/":
                    self.send(200, "text/html; charset=utf-8", PAGE)
                elif path == "/status.json":
                    self.send(200, "application/json", json.dumps(frames.status()).encode())
                elif path == "/snapshot.jpg":
                    frame, headers = frames.packet()
                    self.send(
                        200 if frame else 503,
                        "image/jpeg" if frame else "text/plain",
                        frame or b"No fresh camera frame",
                        headers,
                    )
                elif path == "/camera_info":
                    with frames.condition:
                        info = frames.camera_info
                    if info is None:
                        self.send(404, "text/plain", b"Camera intrinsics unavailable")
                    else:
                        self.send(200, "application/json", json.dumps(info).encode())
                elif path in ("/depth.png", "/depth-native.png"):
                    if not frames.depth_enabled:
                        self.send(404, "text/plain", b"Depth is disabled")
                        return
                    depth, headers = frames.depth_packet(native=path == "/depth-native.png")
                    self.send(
                        200 if depth else 503,
                        "image/png" if depth else "text/plain",
                        depth or b"No fresh depth frame",
                        headers,
                    )
                elif path == "/depth_recording":
                    if not frames.depth_enabled:
                        self.send(404, "text/plain", b"Depth is disabled")
                        return
                    if frames.snapshot() is None:
                        self.send(503, "text/plain", b"No fresh camera frame")
                        return
                    self.connection.settimeout(5)
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Cross-Origin-Resource-Policy", "same-site")
                    self.end_headers()
                    try:
                        self.stream_frames(True, False, depth=True)
                    finally:
                        self.close_connection = True
                elif path in ("/stream.mjpg", "/recording.mjpg", "/recording.mpng"):
                    recording = path.startswith("/recording.")
                    lossless = path == "/recording.mpng"
                    if lossless and not frames.lossless_recording:
                        self.send(404, "text/plain", b"Lossless capture is disabled")
                        return
                    if frames.snapshot() is None:
                        self.send(503, "text/plain", b"No fresh camera frame")
                        return
                    self.connection.settimeout(5)
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Cross-Origin-Resource-Policy", "same-site")
                    self.end_headers()
                    if lossless:
                        with frames.condition:
                            frames.recording_clients += 1
                    try:
                        self.stream_frames(recording, lossless)
                    finally:
                        if lossless:
                            with frames.condition:
                                frames.recording_clients -= 1
                        self.close_connection = True
                else:
                    self.send(404, "text/plain", b"Not found")
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                self.close_connection = True

        def stream_frames(self, recording, lossless, depth=False):
            seen = -1
            content_type = b"image/png" if lossless or depth else b"image/jpeg"
            while not stop.is_set():
                with frames.condition:
                    frames.condition.wait_for(
                        lambda previous=seen: frames.sequence != previous or stop.is_set(),
                        timeout=1,
                    )
                    jpeg, headers = frames.packet()
                    frame = frames.png if lossless else jpeg
                    sequence = frames.sequence
                if jpeg is None:
                    return
                if depth:
                    # Encoded here, off the camera reader; a slow encode skips
                    # sequences rather than delaying capture.
                    frame, depth_headers = frames.depth_packet()
                    if frame is not None:
                        headers = depth_headers
                        sequence = int(depth_headers["X-SO101-Sequence"])
                if frame is None or sequence == seen:
                    seen = sequence
                    continue
                self.wfile.write(
                    b"--frame\r\nContent-Type: "
                    + content_type
                    + b"\r\nContent-Length: "
                    + str(len(frame)).encode()
                    + b"\r\n"
                    + (
                        b"".join(f"{key}: {value}\r\n".encode() for key, value in headers.items())
                        if recording
                        else b""
                    )
                    + b"\r\n"
                )
                self.wfile.write(frame)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
                seen = sequence

        def do_POST(self):
            if (
                self.path != "/controls"
                or self.headers.get("X-SO101-Control") != "camera-settings"
                or self.headers.get("Origin")
            ):
                self.send(
                    403, "application/json", b'{"error":"Use the workstation camera settings"}'
                )
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("Invalid camera request length")
                changes = json.loads(self.rfile.read(length))
                request = {
                    "changes": changes,
                    "done": threading.Event(),
                    "cancelled": threading.Event(),
                }
                frames.control_requests.put(request)
                if not request["done"].wait(3):
                    request["cancelled"].set()
                    raise ValueError(
                        "Camera did not acknowledge controls; verify readback before retrying"
                    )
                if request.get("error"):
                    raise ValueError(request["error"])
                self.send(200, "application/json", json.dumps(request["result"]).encode())
            except (ValueError, TypeError) as exc:
                self.send(422, "application/json", json.dumps({"error": str(exc)}).encode())

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default=DEVICE)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--preview-fps", type=int, choices=(5, 15, 30), default=15)
    parser.add_argument("--lossless-recording", action="store_true")
    parser.add_argument("--jpeg-quality", type=int, default=85)
    parser.add_argument("--fallback-size", action="append", nargs=2, type=int, default=[])
    parser.add_argument(
        "--enable-depth",
        action="store_true",
        help="RealSense only: also stream z16 depth aligned to color (/depth.png)",
    )
    parser.add_argument("--depth-width", type=int, default=640)
    parser.add_argument("--depth-height", type=int, default=480)
    args = parser.parse_args()
    if not 1 <= args.jpeg_quality <= 100:
        parser.error("JPEG quality must be between 1 and 100")
    if any(width <= 0 or height <= 0 for width, height in args.fallback_size):
        parser.error("Fallback dimensions must be positive")
    if args.enable_depth and not args.device.startswith("realsense"):
        parser.error("--enable-depth needs a realsense device")
    if args.depth_width <= 0 or args.depth_height <= 0:
        parser.error("Depth dimensions must be positive")
    frames, stop = Frames(), threading.Event()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(frames, stop))
    thread = threading.Thread(
        target=producer,
        args=(frames, stop, args.device, args.width, args.height, args.fps, args.preview_fps),
        kwargs={
            "lossless_recording": args.lossless_recording,
            "jpeg_quality": args.jpeg_quality,
            "fallback_sizes": tuple(tuple(size) for size in args.fallback_size),
            "depth_size": ((args.depth_width, args.depth_height) if args.enable_depth else None),
        },
        daemon=True,
    )
    thread.start()

    def terminate(*args):
        stop.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, terminate)
    print(f"Arm camera: http://127.0.0.1:{args.port} (local only; audio disabled)", flush=True)
    try:
        server.serve_forever()
    finally:
        stop.set()
        with frames.condition:
            frames.condition.notify_all()
        server.server_close()
        thread.join(timeout=3)


if __name__ == "__main__":
    main()
