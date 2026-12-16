"""Availability and stopping decisions preserve the motor safety boundary."""

import importlib.util
import json
import time
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from so101.bringup.preflight import save_report
from so101.bringup.schemas import PreflightReport

spec = importlib.util.spec_from_file_location(
    "suite", Path(__file__).resolve().parents[1] / "scripts/service_suite.py"
)
assert spec and spec.loader
suite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(suite)


def test_online_services_do_not_hide_motor_fault_and_stale_recording(tmp_path, monkeypatch):
    monkeypatch.setattr(suite, "ROOT", tmp_path)
    monkeypatch.setattr(suite, "unit_states", lambda: dict.fromkeys(suite.UNITS, "active"))

    def fetch(url):
        if url.endswith("control/state"):
            return {"armed": False, "safety_state": "fault"}
        if url.endswith("robot/status"):
            return {"backend": "real", "torque_state": "off"}
        return {"live": True}

    monkeypatch.setattr(suite, "fetch", fetch)
    path = tmp_path / "data/real/mcap/status.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "active": True,
                "updated_at": time.time(),
                "bytes": 1024,
                "telemetry_received_at": time.time(),
            }
        )
    )
    report = suite.status()
    assert report["all_local_online"]
    assert report["startup_ready"]
    assert report["motion_state"]["safety_state"] == "fault"
    assert not report["upload"]["enabled"]
    path.write_text(json.dumps({"active": True, "updated_at": 0, "bytes": 1024}))
    report = suite.status()
    assert not report["all_local_online"]
    assert not report["startup_ready"]


@pytest.mark.parametrize("wrist_live", [True, False])
def test_startup_requires_training_feeds_but_allows_missing_observation_cameras(
    tmp_path, monkeypatch, wrist_live
):
    monkeypatch.setattr(suite, "ROOT", tmp_path)
    monkeypatch.setattr(suite, "unit_states", lambda: dict.fromkeys(suite.UNITS, "active"))
    replies = {
        "http://127.0.0.1:8000/api/robot/status": {"backend": "real", "torque_state": "off"},
        "http://127.0.0.1:8770/status.json": {"live": True},
        "http://127.0.0.1:8771/status.json": {"live": wrist_live},
    }
    monkeypatch.setattr(suite, "fetch", lambda url: replies.get(url, {"live": False}))
    path = tmp_path / "data/real/mcap/status.json"
    path.parent.mkdir(parents=True)
    now = time.time()
    path.write_text(
        json.dumps({"ready": True, "active": False, "updated_at": now, "api_received_at": now})
    )

    report = suite.status()

    assert not report["all_local_online"]
    assert report.get("startup_ready") is wrist_live
    assert report["startup_blockers"] == (
        [] if wrist_live else ["D405 wrist camera feed unavailable"]
    )


def test_down_refuses_energized_arm(monkeypatch):
    monkeypatch.setattr("sys.argv", ["services", "down"])
    monkeypatch.setattr(suite, "fetch", lambda url: {"torque_state": "on", "armed": True})
    monkeypatch.setattr(
        suite.subprocess, "run", lambda *args, **kwargs: pytest.fail("Must not stop services")
    )
    with pytest.raises(SystemExit, match="torque off"):
        suite.main()


@pytest.mark.parametrize("offline_endpoint", ["robot/status", "control/state"])
def test_down_explains_unreachable_motor_api_without_stopping_services(
    monkeypatch, offline_endpoint
):
    monkeypatch.setattr("sys.argv", ["services", "down"])

    def fetch(url):
        if url.endswith(offline_endpoint):
            raise urllib.error.URLError(ConnectionRefusedError())
        return {"torque_state": "off", "stop_state": "none", "armed": False}

    monkeypatch.setattr(suite, "fetch", fetch)
    monkeypatch.setattr(
        suite.subprocess, "run", lambda *args, **kwargs: pytest.fail("Must not stop services")
    )

    with pytest.raises(SystemExit, match="Motor API is unreachable") as failure:
        suite.main()
    assert "No services were stopped" in str(failure.value)
    assert "so101 status" in str(failure.value)


def test_camanalyze_only_reads_camera_relays_and_rejects_stale_frames(monkeypatch, capsys):
    observed = []

    def fetch(url):
        observed.append(url)
        return {"sequence": 50, "live": True, "age_seconds": 2.1, "firmware": "5.17"}

    monkeypatch.setattr(suite, "fetch", fetch)
    monkeypatch.setattr("sys.argv", ["services", "camanalyze", "--json"])
    suite.main()
    report = json.loads(capsys.readouterr().out)
    assert set(report) == set(suite.CAMERA_PORTS)
    assert all(url.endswith("/status.json") for url in observed)
    assert not report["d405"]["live"]
    assert report["d405"]["firmware"] == "5.17"


def test_status_json_includes_saved_real_preflight_even_when_api_is_offline(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr("sys.argv", ["services", "status", "--json"])
    monkeypatch.setattr(suite, "ROOT", tmp_path)
    monkeypatch.setattr(suite, "unit_states", lambda: dict.fromkeys(suite.UNITS, "inactive"))
    monkeypatch.setattr(
        suite.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="")
    )

    def unavailable(url):
        raise urllib.error.URLError(ConnectionRefusedError())

    monkeypatch.setattr(suite, "fetch", unavailable)
    save_report(
        SimpleNamespace(data_dir=tmp_path / "data/real", backend="real"),
        PreflightReport(
            created_at="2026-12-08T00:00:00+00:00",
            so101_version="test",
            origin="api",
            backend="real",
            rehearsal=False,
            arms=["follower"],
            bus_access="refused",
            overall="incomplete",
            ready_for_hardware=False,
            exit_code=1,
            counts={},
            checks=[],
        ),
    )

    suite.main()
    report = json.loads(capsys.readouterr().out)
    assert report["startup_ready"] is False
    assert report["services"]["so101-motor.service"]["state"] == "inactive"
    assert report["orchestrator"]["preflight"]["overall"] == "incomplete"
    services = {item["id"]: item for item in report["orchestrator"]["services"]}
    assert services["so101-motor.service"]["state"] == "offline"


def restart_state(monkeypatch):
    replies = {
        "robot/status": {
            "torque_state": "off",
            "torque_unconfirmed": False,
            "mode": "idle",
            "stop_state": "none",
            "operation_owner": None,
        },
        "control/state": {"armed": False, "lease": None},
        "mcap/status": {"active": None, "recorder": {"active": False, "recording": False}},
    }
    monkeypatch.setattr(
        suite,
        "fetch",
        lambda url: next(value for suffix, value in replies.items() if url.endswith(suffix)),
    )
    return replies


@pytest.mark.parametrize(
    "section,key,value",
    [
        ("robot/status", "torque_state", "on"),
        ("robot/status", "torque_state", "unconfirmed"),
        ("robot/status", "mode", "calibrating"),
        ("robot/status", "mode", "teleop"),
        ("robot/status", "stop_state", "halt"),
        ("robot/status", "operation_owner", "operator"),
        ("control/state", "armed", True),
        ("control/state", "lease", {"owner": "operator"}),
        ("mcap/status", "active", {"id": "episode"}),
    ],
)
def test_restart_refuses_active_operations(monkeypatch, section, key, value):
    replies = restart_state(monkeypatch)
    replies[section][key] = value
    monkeypatch.setattr("sys.argv", ["services", "restart"])
    monkeypatch.setattr(
        suite.subprocess, "run", lambda *args, **kwargs: pytest.fail("Must not restart")
    )
    with pytest.raises(RuntimeError, match="Refresh refused"):
        suite.main()


def test_restart_refuses_active_recorder(monkeypatch):
    replies = restart_state(monkeypatch)
    replies["mcap/status"]["recorder"]["active"] = True
    with pytest.raises(RuntimeError, match="Refresh refused"):
        suite.require_idle_restart()


def test_restart_allows_observed_idle_torque_off(monkeypatch):
    restart_state(monkeypatch)
    suite.require_idle_restart()


def test_restart_fails_closed_when_control_unavailable(monkeypatch):
    restart_state(monkeypatch)

    def unavailable(url):
        raise urllib.error.URLError("timeout")

    monkeypatch.setattr(suite, "fetch", unavailable)
    with pytest.raises(RuntimeError, match="unresponsive"):
        suite.require_idle_restart()


@pytest.mark.parametrize(
    "motor_state,recorder_state,allowed",
    [
        ("inactive", "inactive", True),
        ("failed", "inactive", True),
        ("active", "inactive", False),
        ("inactive", "active", False),
        ("", "inactive", False),
    ],
)
def test_restart_when_api_is_not_running(monkeypatch, motor_state, recorder_state, allowed):
    def unavailable(url):
        raise urllib.error.URLError(ConnectionRefusedError())

    monkeypatch.setattr(suite, "fetch", unavailable)
    monkeypatch.setattr(
        suite.subprocess,
        "run",
        lambda command, **kwargs: SimpleNamespace(
            stdout=motor_state if command[-1] == "so101-motor.service" else recorder_state
        ),
    )
    if allowed:
        suite.require_idle_restart()
    else:
        with pytest.raises(RuntimeError):
            suite.require_idle_restart()


def test_restart_installs_new_units_before_stopping_and_starting(monkeypatch, tmp_path):
    restart_state(monkeypatch)
    monkeypatch.setattr("sys.argv", ["services", "restart", "--json", "--open"])
    monkeypatch.setattr(suite.Path, "home", lambda: tmp_path)
    calls = []
    monkeypatch.setattr(suite.subprocess, "run", lambda command, **kwargs: calls.append(command))
    monkeypatch.setattr(suite.shutil, "copyfile", lambda *args: None)
    monkeypatch.setattr(suite, "status", lambda: {"startup_ready": True, "all_local_online": False})
    monkeypatch.setattr(
        suite, "inspection", lambda report: suite.OrchestratorStatus(services=[], preflight=None)
    )
    opened = []
    monkeypatch.setattr(suite.webbrowser, "open", opened.append)
    suite.main()
    assert [command[2] for command in calls] == ["daemon-reload", "stop", "start"]
    assert all(unit in calls[1] for unit in suite.UNITS)
    assert calls[-1] == ["systemctl", "--user", "start", "so101-suite.target"]
    assert opened[0].startswith("http://127.0.0.1:8000/teleop?refresh=")
