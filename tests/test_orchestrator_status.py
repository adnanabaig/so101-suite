"""Orchestrator reads saved diagnostics without running preflight or exposing LAN logs."""

from __future__ import annotations

import json
import time
from io import BytesIO
from subprocess import CompletedProcess

from fastapi.testclient import TestClient

from so101.bringup.preflight import save_report
from so101.bringup.schemas import PreflightReport
from so101.config import get_settings
from so101.services.app import create_app
from so101.services.routers import operations
from so101.services.store import ControlStore


def test_audit_cursor_returns_the_next_older_page(tmp_path, monkeypatch):
    store = ControlStore(tmp_path / "audit.sqlite")
    monkeypatch.setattr(operations, "get_store", lambda: store)
    first, second, third = [store.append_event("robot.test", str(index)) for index in range(3)]

    with TestClient(create_app()) as client:
        newest = client.get("/api/events?limit=2").json()["events"]
        older = client.get(f"/api/events?limit=2&before_id={second['id']}").json()["events"]

    assert [event["id"] for event in newest] == [third["id"], second["id"]]
    assert [event["id"] for event in older] == [first["id"]]


def test_orchestrator_reports_process_and_device_health_with_local_journal(tmp_path, monkeypatch):
    monkeypatch.delenv("SO101_MOCK")
    monkeypatch.setenv("SO101_BACKEND", "real")
    report = PreflightReport(
        created_at="2026-12-08T00:00:00+00:00",
        so101_version="test",
        origin="api",
        backend="real",
        rehearsal=False,
        arms=["follower", "leader"],
        bus_access="refused",
        overall="incomplete",
        ready_for_hardware=False,
        exit_code=1,
        counts={},
        checks=[],
    )
    save_report(get_settings(), report)
    path = tmp_path / "data/mcap/status.json"
    path.parent.mkdir(parents=True)
    now = time.time()
    path.write_text(
        json.dumps(
            {
                "ready": True,
                "active": True,
                "bytes": 1024,
                "updated_at": now,
                "api_received_at": now,
                "telemetry_received_at": now - 20,
                "telemetry_error": "Telemetry stream disconnected",
            }
        )
    )
    calls = []

    def command(args, **kwargs):
        calls.append(args)
        if args[0] == "systemctl":
            records = {
                "so101-motor.service": ("loaded", "active"),
                "so101-d405.service": ("loaded", "active"),
                "so101-camera-1.service": ("not-found", "inactive"),
                "so101-recording.service": ("loaded", "active"),
                "so101-foxglove.service": ("loaded", "failed"),
            }
            output = "\n\n".join(
                f"Id={unit}\nLoadState={loaded}\nActiveState={active}"
                for unit, (loaded, active) in records.items()
            )
            return CompletedProcess(args, 1, output)
        return CompletedProcess(
            args,
            0,
            json.dumps(
                {
                    "_SYSTEMD_USER_UNIT": "so101-foxglove.service",
                    "MESSAGE": "Private local viewer failure",
                    "PRIORITY": "3",
                }
            ),
        )

    monkeypatch.setattr("subprocess.run", command)
    monkeypatch.setattr(
        "so101.services.mcap_sessions.urllib.request.urlopen",
        lambda url, **kwargs: BytesIO(
            b'{"live":true,"age_seconds":9,"error":"Frame timeout from D405"}'
        ),
    )
    app = create_app()
    local = TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 55555))
    lan = TestClient(app, client=("192.0.2.12", 55555))

    reply = local.get("/api/orchestrator/status?unit=sshd.service")
    assert reply.status_code == 200
    result = reply.json()
    services = {service["id"]: service for service in result["services"]}
    assert len(services) == 11
    assert services["so101-motor.service"]["state"] == "ready"
    assert services["so101-d405.service"]["state"] == "degraded"
    assert services["so101-d405.service"]["detail"] == "Frame timeout from D405"
    assert services["so101-d405.service"]["code"] == "camera_stall"
    assert services["so101-camera-1.service"]["state"] == "offline"
    assert services["so101-recording.service"]["state"] == "degraded"
    assert services["so101-recording.service"]["detail"] == "Telemetry stream disconnected"
    assert services["so101-foxglove.service"]["state"] == "offline"
    assert services["so101-foxglove.service"]["journal"] == ["Private local viewer failure"]
    assert result["preflight"]["bus_access"] == "refused"
    assert result["preflight"]["ready_for_hardware"] is False
    assert all("sshd.service" not in args for args in calls)

    calls.clear()
    lan_reply = lan.get("/api/orchestrator/status", headers={"X-Forwarded-For": "127.0.0.1"})
    assert lan_reply.status_code == 200
    assert all(not item["journal"] for item in lan_reply.json()["services"])
    assert all(args[0] != "journalctl" for args in calls)

    origin_reply = local.get(
        "/api/orchestrator/status", headers={"Origin": "http://127.0.0.1:9999"}
    )
    assert origin_reply.status_code == 200
    assert all(not item["journal"] for item in origin_reply.json()["services"])
    assert all(args[0] != "journalctl" for args in calls)


def test_orchestrator_reports_unknown_when_systemd_is_unavailable(monkeypatch):
    def unavailable(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr("subprocess.run", unavailable)
    with TestClient(create_app()) as client:
        response = client.get("/api/orchestrator/status")
    assert response.status_code == 200
    assert {service["state"] for service in response.json()["services"]} == {"unknown"}
    assert response.json()["preflight"] is None


def test_thor_reports_model_wrist_instead_of_inactive_g15_services(monkeypatch):
    monkeypatch.delenv("SO101_MOCK")
    monkeypatch.setenv("SO101_BACKEND", "real")
    monkeypatch.setenv("SO101_SERVICE_LAYOUT", "thor")
    monkeypatch.setenv("SO101_ROBOT_MODEL", "01")
    get_settings.cache_clear()

    def command(args, **_kwargs):
        if args[0] == "systemctl":
            assert "so101-thor-wrist.service" in args
            assert "so101-d405.service" not in args
            return CompletedProcess(
                args, 0, "Id=so101-thor-wrist.service\nLoadState=loaded\nActiveState=active"
            )
        return CompletedProcess(args, 0, "")

    monkeypatch.setattr("subprocess.run", command)

    def relay(url, **_kwargs):
        assert ":8768/" in url
        return BytesIO(b'{"live":true,"age_seconds":0.1}')

    monkeypatch.setattr("so101.services.mcap_sessions.urllib.request.urlopen", relay)
    with TestClient(create_app()) as client:
        response = client.get("/api/orchestrator/status")
    assert response.status_code == 200
    services = {service["id"]: service for service in response.json()["services"]}
    assert len(services) == 4
    assert services["so101-thor-wrist.service"]["state"] == "ready"
