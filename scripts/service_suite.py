"""Start and inspect the local workstation services without commanding motion."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from types import SimpleNamespace

from so101.bringup.preflight import load_latest_report
from so101.hardware.camanalyze import CAMERA_PORTS, camera_summary, inventory, relay_facts
from so101.services.mcap_sessions import recorder_status
from so101.services.orchestrator import (
    REQUIRED_UNITS,
    UNITS,
    OrchestratorStatus,
    add_service_journal,
    recorder_healthy,
    service_statuses,
    unit_states,
)
from so101.services.orchestrator import (
    recent_unit_faults as recent_unit_faults,
)

ROOT = Path(__file__).resolve().parents[1]


def require_idle_restart():
    """Refuse to interrupt an operation or restart an unobservable live server."""
    try:
        motor = fetch("http://127.0.0.1:8000/api/robot/status")
    except urllib.error.URLError as exc:
        if not isinstance(exc.reason, ConnectionRefusedError):
            raise RuntimeError("Motor API is unresponsive; refusing to interrupt it") from exc
        state = subprocess.run(
            ["systemctl", "--user", "is-active", "so101-motor.service"],
            capture_output=True,
            text=True,
            start_new_session=True,
        ).stdout.strip()
        if state not in {"inactive", "failed", "unknown"}:
            raise RuntimeError(
                "Motor service is not observable; refusing to interrupt it"
            ) from None
        recorder_state = subprocess.run(
            ["systemctl", "--user", "is-active", "so101-recording.service"],
            capture_output=True,
            text=True,
            start_new_session=True,
        ).stdout.strip()
        if recorder_state not in {"inactive", "failed", "unknown"}:
            raise RuntimeError(
                "Recorder is running without the motor API; inspect it before refresh"
            ) from None
        return
    control = fetch("http://127.0.0.1:8000/api/control/state")
    capture = fetch("http://127.0.0.1:8000/api/mcap/status")
    if (
        motor.get("torque_state") != "off"
        or motor.get("torque_unconfirmed", True)
        or motor.get("mode") != "idle"
        or motor.get("stop_state") != "none"
        or motor.get("operation_owner") is not None
        or control.get("armed") is not False
        or control.get("lease") is not None
        or capture.get("active") is not None
        or capture.get("recorder", {}).get("active") is not False
        or capture.get("recorder", {}).get("recording") is not False
    ):
        raise RuntimeError(
            "Refresh refused: finish recording/calibration and the operator stop first; "
            "the arm must be idle, disarmed and confirmed torque OFF"
        )


def fetch(url):
    with urllib.request.urlopen(url, timeout=2) as response:
        return json.load(response)


def camera_status():
    result = {}
    for name, port in CAMERA_PORTS.items():
        try:
            reply = fetch(f"http://127.0.0.1:{port}/status.json")
        except (OSError, ValueError) as error:
            reply = {"online": False, "error": str(error)}
        result[name] = relay_facts(reply)
    return result


def status():
    result = {"services": {unit: {"state": state} for unit, state in unit_states().items()}}
    for name, url in (
        ("motor", "http://127.0.0.1:8000/api/robot/status"),
        ("control", "http://127.0.0.1:8000/api/control/state"),
        ("health", "http://127.0.0.1:8000/api/robot/health"),
    ):
        try:
            result[name] = fetch(url)
        except Exception as exc:
            result[name] = {"online": False, "error": str(exc)}
    result.update(camera_status())
    recording = recorder_status(ROOT / "data/real")
    recording["healthy"] = recorder_healthy(recording)
    result["recording"] = recording
    result["upload"] = {"enabled": False, "state": "awaiting destination and recording selection"}
    blockers = [
        f"{unit} is {result['services'][unit]['state']}"
        for unit in REQUIRED_UNITS
        if result["services"][unit]["state"] != "active"
    ]
    if result["motor"].get("backend") != "real":
        blockers.append("Real robot API unavailable")
    if not result["realsense"].get("live"):
        blockers.append("D435i table camera feed unavailable")
    if not result["d405"].get("live"):
        blockers.append("D405 wrist camera feed unavailable")
    if not result["recording"]["healthy"]:
        blockers.append("MCAP recorder unhealthy")
    result["startup_blockers"] = blockers
    result["startup_ready"] = not blockers
    result["all_local_online"] = (
        result["startup_ready"]
        and all(
            item["state"] == "active"
            for unit, item in result["services"].items()
            if unit != "so101-cad-review.service"
            or (ROOT / ".artifacts/d405-shell-view/index.html").is_file()
        )
        and all(result[name].get("live") for name in ("obsbot", "camera_1", "camera_2"))
    )
    result["motion_state"] = {
        "armed": result["control"].get("armed", False),
        "safety_state": result["control"].get("safety_state", "unavailable"),
        "torque_state": result["motor"].get("torque_state", "unconfirmed"),
        "note": "Service availability is not calibration or motion qualification",
    }
    return result


def inspection(report) -> OrchestratorStatus:
    services = service_statuses(
        {unit: info["state"] for unit, info in report["services"].items()},
        motor_ready=report["motor"].get("backend") == "real",
        cameras={name: report[name] for name in CAMERA_PORTS},
        recording=report["recording"],
    )
    add_service_journal(services)
    settings = SimpleNamespace(data_dir=ROOT / "data/real", backend="real")
    return OrchestratorStatus(services=services, preflight=load_latest_report(settings))


def install_service_units():
    destination = Path.home() / ".config/systemd/user"
    destination.mkdir(parents=True, exist_ok=True)
    for name in (*UNITS, "so101-suite.target"):
        shutil.copyfile(ROOT / "config/services" / name, destination / name)
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True, start_new_session=True)


def start_services(*, install: bool = True):
    if install:
        install_service_units()
    subprocess.run(
        ["systemctl", "--user", "start", "so101-suite.target"],
        check=True,
        start_new_session=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("up", "restart", "status", "down", "camanalyze"), nargs="?", default="up"
    )
    parser.add_argument("--json", action="store_true", help="Print complete status as JSON")
    parser.add_argument(
        "--inventory",
        action="store_true",
        help="Enumerate cameras for CamAnalyze without streaming",
    )
    parser.add_argument(
        "--open", action="store_true", help="Open a fresh data collection dashboard"
    )
    args = parser.parse_args()
    if args.inventory:
        if args.action != "camanalyze":
            parser.error("--inventory requires camanalyze")
        print(json.dumps(inventory(), indent=2))
        return
    if args.action == "restart":
        require_idle_restart()
        install_service_units()
        subprocess.run(["systemctl", "--user", "stop", "so101-suite.target", *UNITS], check=True)
    if args.action in {"up", "restart"}:
        start_services(install=args.action == "up")
        deadline = time.monotonic() + 30
        while not status()["startup_ready"] and time.monotonic() < deadline:
            time.sleep(0.25)
    elif args.action == "down":
        try:
            motor = fetch("http://127.0.0.1:8000/api/robot/status")
            control = fetch("http://127.0.0.1:8000/api/control/state")
        except OSError:
            raise SystemExit(
                "Shutdown blocked. Motor API is unreachable, so torque off could not be verified.\n"
                "No services were stopped. Run `so101 status` to see what is still running."
            ) from None
        except ValueError:
            raise SystemExit(
                "Shutdown blocked. Motor API returned invalid status. "
                "No services were stopped. Run `so101 status` to inspect the suite."
            ) from None
        if motor["torque_state"] != "off" or control["armed"] or motor["stop_state"] != "none":
            raise SystemExit(
                "Shutdown blocked. Finish the operator stop in SoTeleop and confirm torque off, "
                "then run `so101 down` again."
            )
        subprocess.run(["systemctl", "--user", "stop", "so101-suite.target", *UNITS], check=True)
    if args.action == "camanalyze":
        cameras = camera_status()
        if args.json:
            print(json.dumps(cameras, indent=2))
        else:
            for name, camera in cameras.items():
                print(f"{name:14} {camera_summary(camera)}")
        return
    report = status()
    if args.open and report["startup_ready"]:
        webbrowser.open(f"http://127.0.0.1:8000/teleop?refresh={time.time_ns()}")
    orchestrator = inspection(report)
    if args.json:
        report["orchestrator"] = orchestrator.model_dump(mode="json")
        print(json.dumps(report, indent=2))
        return
    for service in orchestrator.services:
        print(f"{service.label:22} {service.state:9} {service.detail}")
        for message in service.journal:
            print(f"  {message}")
    if orchestrator.preflight is None:
        print("Hardware preflight: no saved report")
    else:
        preflight = orchestrator.preflight
        print(f"Hardware preflight: {preflight.overall} · {preflight.created_at}")
        for check in preflight.checks:
            if check.status in {"fail", "warn"} or (check.status == "skip" and check.blocking):
                arm = f" ({check.arm})" if check.arm else ""
                print(f"  {check.title}{arm} · {check.message}")
    for name in CAMERA_PORTS:
        print(f"{name:14} {camera_summary(report[name])}")
    print(
        f"Motor safety: {report['motion_state']['safety_state']} · "
        f"torque {report['motion_state']['torque_state']}"
    )
    recording = report["recording"]
    capture_state = (
        ("recording" if recording.get("active") else "ready · waiting for activity")
        if recording["healthy"]
        else "NOT HEALTHY"
    )
    capture_location = recording.get("path") or recording.get("storage_path")
    print(f"MCAP: {capture_state} · {capture_location or recording.get('error', 'unavailable')}")
    print("Upload: disabled · awaiting destination and selected recordings")
    startup = "ready" if report["startup_ready"] else " · ".join(report["startup_blockers"])
    print(f"Suite startup: {startup}")
    print(
        f"All local services online: {report['all_local_online']} (does not mean ready for motion)"
    )
    if args.action in {"up", "restart"} and not report["startup_ready"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
