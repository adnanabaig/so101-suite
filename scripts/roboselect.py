"""Select an installed Thor rig model and start its camera and dashboard services."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from stat import S_IMODE
from urllib.error import URLError
from urllib.request import urlopen

from so101 import __version__
from so101.atomic_io import atomic_write_bytes
from so101.config import get_settings
from so101.hardware.camanalyze import CAMERA_PORTS
from so101.hardware.realsense import list_realsense_devices
from so101.hardware.rig_models import BASE_MODELS, CameraSlot

ROOT = Path(__file__).resolve().parents[1]
MOTOR = "so101-thor.service"
RECORDER = "so101-thor-recording.service"
UNITS = (MOTOR, RECORDER, "so101-thor-table.service", "so101-thor-wrist.service")
THOR_HTTP = "http://127.0.0.1:8000"
G15_TUNNEL_HTTP = "http://127.0.0.1:18000"
CAMERA_UNITS = dict(zip(("table", "wrist"), UNITS[2:], strict=True))


@contextmanager
def startup_stage(stage):
    try:
        yield
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError(f"{stage}: {error}") from error


def select_camera(slot: CameraSlot, preferred, *, by_id=None, realsense=None) -> str:
    if slot.device == "icSpring":
        base = by_id or Path("/dev/v4l/by-id")
        choices = [
            str(path)
            for path in sorted(base.glob("usb-icSpring_icspring_camera*-video-index0"))
            if path.exists()
        ]
    else:
        with startup_stage(
            "Shared RealSense USB discovery (any connected RealSense can fail the scan). "
            "Check camera cables and `journalctl -k -b` for the USB device path"
        ):
            devices = list_realsense_devices() if realsense is None else realsense
        model = slot.device.removeprefix("D").casefold()
        pattern = rf"(?<![a-z0-9])d?{model}(?![a-z0-9])"
        choices = [
            f"realsense:{device.serial}"
            for device in devices
            if device.serial and re.search(pattern, (device.name or "").casefold())
        ]
    if preferred in choices:
        return preferred
    if len(choices) != 1:
        raise ValueError(f"Expected one {slot.device} camera, found {len(choices)}.")
    return choices[0]


def camera_source(role, slot, settings):
    spec = next((spec for spec in settings.camera_specs if spec.name == role), None)
    preferred = None
    if spec:
        preferred = f"realsense:{spec.serial}" if spec.kind == "realsense" else spec.source
    print(f"Discovering {role} camera ({slot.device})", flush=True)
    with startup_stage(f"{role.capitalize()} camera discovery ({slot.device})"):
        source = select_camera(slot, preferred)
    print(f"Found {role} camera ({slot.device}) at {source}", flush=True)
    return source


def run_relay(role, settings):
    model_id = settings.robot_model
    if not model_id:
        usb_wrist = any(
            spec.name == "wrist" and spec.kind == "opencv" for spec in settings.camera_specs
        )
        model_id = "01" if usb_wrist else "02"
    model = BASE_MODELS[model_id]
    slot = getattr(model, role)
    source = camera_source(role, slot, settings)
    command = [
        os.fspath(ROOT / "scripts/arm_camera.py"),
        "--device",
        source,
        "--port",
        str(CAMERA_PORTS[slot.relay]),
        "--width",
        str(slot.width),
        "--height",
        str(slot.height),
        "--fps",
        "30",
        "--preview-fps",
        "30",
        "--jpeg-quality",
        "100" if slot.device == "D405" and model_id != "02" else "95",
    ]
    # Model 02 prioritizes 30 Hz capture. PNG encoding runs on the camera reader.
    if slot.device == "D405" and model_id != "02":
        command.append("--lossless-recording")
    if slot.relay in getattr(settings, "relay_depth_names", frozenset()):
        if not source.startswith("realsense"):
            raise ValueError(f"SO101_RELAY_DEPTH names {slot.relay}, which is not a RealSense.")
        command.append("--enable-depth")
        if slot.device == "D405":
            command.extend(["--depth-width", str(slot.width), "--depth-height", str(slot.height)])
    print(f"Model {model_id} {role}: {slot.device}, relay {slot.relay}", flush=True)
    with startup_stage(f"Launch {role} camera relay ({slot.device}, {source})"):
        os.execv(sys.executable, [sys.executable, *command])


def api(path):
    with urlopen(f"{THOR_HTTP}{path}", timeout=3) as response:
        return json.load(response)


def unit_state(unit):
    return subprocess.check_output(
        ["systemctl", "--user", "show", "-p", "ActiveState", "--value", unit],
        text=True,
    ).strip()


def require_idle():
    try:
        robot = api("/api/robot/status")
    except URLError as error:
        if not isinstance(error.reason, ConnectionRefusedError) or any(
            unit_state(unit) not in {"inactive", "failed"} for unit in (MOTOR, RECORDER)
        ):
            raise RuntimeError("Cannot confirm that the robot and recorder are idle.") from error
        return
    with startup_stage("Read recorder status"):
        capture = api("/api/mcap/status")
    with startup_stage("Read robot control state"):
        control = api("/api/control/state")
    blockers = [
        message
        for blocked, message in (
            (robot["mode"] != "idle", f"robot mode is {robot['mode']}"),
            (robot["torque_state"] != "off", f"torque state is {robot['torque_state']}"),
            (robot["torque_unconfirmed"], "torque off is unconfirmed"),
            (robot["estopped"], "E-stop is latched"),
            (robot["fault"], f"robot fault: {robot['fault']}"),
            (control.get("armed"), "robot is armed"),
            (control.get("lease"), "control lease is active"),
            (capture["active"] or capture["recorder"].get("active"), "recording is active"),
        )
        if blocked
    ]
    if blockers:
        raise RuntimeError("Select a model from an idle, disarmed rig. " + "; ".join(blockers))


def env_with_values(contents: bytes, values: dict[str, str]) -> bytes:
    lines = [
        line for line in contents.decode().splitlines() if line.partition("=")[0] not in values
    ]
    lines.extend(f"{name}={value}" for name, value in values.items())
    return ("\n".join(lines) + "\n").encode()


def select_model(model_id, runtime, settings):
    model = BASE_MODELS[model_id]
    print(f"Selecting Model {model_id} ({model.gripper})", flush=True)
    if __version__ != model.software:
        raise ValueError(f"Model {model_id} requires SO-101 {model.software}; found {__version__}.")
    print("Checking robot and recorder are idle", flush=True)
    with startup_stage("Confirm idle robot and recorder"):
        require_idle()
    sources = {
        role: camera_source(role, getattr(model, role), settings) for role in ("table", "wrist")
    }
    config = runtime / "suite.env"
    recorder = runtime / "mcap-storage.json"
    with startup_stage("Load installed model and recorder configuration"):
        previous = {path: path.read_bytes() for path in (config, recorder)}
        modes = {path: S_IMODE(path.stat().st_mode) for path in previous}
    # Keep the original Norma storage and calibration identity after renumbering.
    norma = model.gripper == "Norma"
    follower_id = settings.follower_id.removesuffix("-m02")
    data = runtime / ("data-model-02" if norma else "data")
    table = f"{sources['table']}:1920x1080@30"
    wrist = sources["wrist"]
    if wrist.startswith("realsense:"):
        wrist += ":1280x720@30"
    profile = env_with_values(
        previous[config],
        {
            "SO101_ROBOT_MODEL": model_id,
            "SO101_FOLLOWER_ID": f"{follower_id}-m02" if norma else follower_id,
            "SO101_DATA_DIR": str(data),
            "SO101_CAMERAS": f"table={table},wrist={wrist}",
        },
    )
    with startup_stage(f"Parse {recorder}"):
        record = json.loads(previous[recorder])
        if not isinstance(record, dict):
            raise ValueError("expected a JSON object")
    record["state_dir"] = str(data / "mcap")
    pending = {config: profile, recorder: (json.dumps(record, indent=2) + "\n").encode()}
    backup = runtime / datetime.now().strftime("before-roboselect-%Y%m%d-%H%M%S-%f")

    def service(action, *units, check=True):
        label = {"start": "Starting", "stop": "Stopping", "restart": "Restarting"}[action]
        print(f"{label} {', '.join(units)}", flush=True)
        try:
            subprocess.run(["systemctl", "--user", action, *units], check=check)
        except subprocess.CalledProcessError as error:
            raise RuntimeError(
                f"systemd {action} failed (exit {error.returncode}). "
                f"Inspect `journalctl --user -b {' '.join('-u ' + u for u in units)} -n 60`."
            ) from error

    def start():
        service("start", MOTOR, RECORDER)

    if any(previous[path] != pending[path] for path in previous):
        print(f"Backing up the installed profile to {backup}", flush=True)
        with startup_stage(f"Back up the installed model profile to {backup}"):
            backup.mkdir(mode=0o700)
            for path, original in previous.items():
                atomic_write_bytes(backup / path.name, original, mode=modes[path])
        service("stop", *UNITS, check=False)
        with startup_stage("Confirm old services stopped"):
            running = [unit for unit in UNITS if unit_state(unit) not in {"inactive", "failed"}]
            if running:
                raise RuntimeError("Still active: " + ", ".join(running))
        try:
            print(f"Writing Model {model_id} profile and recorder configuration", flush=True)
            for path, contents in pending.items():
                with startup_stage(f"Write Model {model_id} configuration to {path}"):
                    atomic_write_bytes(path, contents, mode=modes[path])
            start()
            wait_for_model(model_id)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
            print("Model selection failed. Restoring the previous profile.", flush=True)
            try:
                service("stop", *UNITS, check=False)
                for path, contents in previous.items():
                    atomic_write_bytes(path, contents, mode=modes[path])
                start()
            except (OSError, RuntimeError, subprocess.CalledProcessError) as rollback:
                raise RuntimeError(
                    f"{error}\nRestore previous profile from {backup} failed: {rollback}"
                ) from error
            raise
    else:
        service("restart", *UNITS)
        wait_for_model(model_id)
    marker = ROOT / "so101-installed-build.json"
    installed = json.loads(marker.read_text()) if marker.exists() else {}
    if installed.get("layout") == "clean":
        service("start", "so101-video-preview.service", check=False)
    build = f" · build {installed['build']}" if installed else ""
    print(f"Model {model_id} · {model.gripper} · SO-101 {__version__}{build}")
    print(f"Table: {model.table.device}; wrist: {model.wrist.device}")
    print(f"Dashboard on Thor: {THOR_HTTP}/operate")
    print(f"Dashboard on G15 (SSH tunnel): {G15_TUNNEL_HTTP}/operate")
    print("Dashboard and recorder ready. Run preflight before arming.")


def wait_for_model(model_id):
    model = BASE_MODELS[model_id]
    previous = None
    print("Checking dashboard, task cameras, and MCAP recorder", flush=True)
    for _ in range(30):
        try:
            capture = api("/api/mcap/status")
            blockers = []
            if capture["robot_model"] != model_id:
                blockers.append(f"dashboard reports Model {capture['robot_model']!r}")
            recorder = capture["recorder"]
            if not recorder.get("ready"):
                reason = recorder.get("error") or recorder.get("control_error") or "not ready"
                blockers.append(f"MCAP recorder ({RECORDER}): {reason}")
            for role, unit in CAMERA_UNITS.items():
                slot = getattr(model, role)
                relay = capture["task_views"].get(role)
                state = capture["cameras"].get(relay, {})
                if not state.get("live"):
                    reason = state.get("error") or "waiting for fresh frames"
                    blockers.append(f"{role.capitalize()} camera ({slot.device}, {unit}): {reason}")
            if not blockers:
                return
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            blockers = [f"dashboard ({MOTOR}, GET /api/mcap/status): {error}"]
        if blockers != previous:
            print("Waiting for readiness:\n  " + "\n  ".join(blockers), flush=True)
            previous = blockers
        time.sleep(0.5)
    raise RuntimeError(f"Model {model_id} readiness timed out:\n  " + "\n  ".join(blockers))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=ROOT.parent / "runtime")
    commands = parser.add_subparsers(dest="command", required=True)
    base = commands.add_parser("base", help="Select an SO-101 model")
    base.add_argument("-m", "--model", choices=BASE_MODELS, required=True)
    relay = commands.add_parser("relay", help="Run a model's configured camera slot")
    relay.add_argument("role", choices=("table", "wrist"))
    args = parser.parse_args()
    target = f"Model {args.model}" if args.command == "base" else f"{args.role} relay"
    try:
        with startup_stage("Load SO-101 settings"):
            settings = get_settings()
        if args.command == "relay":
            run_relay(args.role, settings)
        else:
            lock_path = args.runtime.parent / ".release.lock"
            print(f"Checking release lock for {target}", flush=True)
            with startup_stage(f"Acquire the model/install lock ({lock_path})"):
                lock = lock_path.open("a")
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    lock.close()
                    raise
            with lock:
                select_model(args.model, args.runtime, settings)
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"roboselect {target}: {error}\n")


if __name__ == "__main__":
    main()
