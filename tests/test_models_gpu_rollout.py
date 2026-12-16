"""The Models GPU route, with a fake child and MCAP recorder and a mock arm."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from so101.capture_activity import requested_activity
from so101.config import get_settings
from so101.eval.gpu_trial import GpuTrialOutcome
from so101.services.app import create_app
from so101.services.robot_manager import get_manager
from so101.services.routers import models, models_gpu

OPERATOR = "gpu-model-test"
START = "/api/models/rollout/start"
STATUS = "/api/models/rollout/status"
STOP = "/api/models/rollout/stop"


@pytest.fixture
def gpu(monkeypatch):
    session = models_gpu.SingleGpuRollout()
    monkeypatch.setattr(models, "gpu_rollout", session)
    monkeypatch.setattr(models, "active_backend", lambda: "real")
    helper = Path(__file__)
    monkeypatch.setattr(models, "gpu_runner_paths", lambda: (helper, helper))
    app = create_app()
    preflight = {"ready": True}
    with TestClient(app) as client:
        app.state.automatic_preflight = SimpleNamespace(ready=lambda: preflight["ready"])
        settings = get_settings()
        manager = get_manager()
        manager.operator_heartbeat(OPERATOR)
        mock_status = manager.status
        recorder = {"ready": True, "drop": False, "id": None, "busy": False}
        child_started = threading.Event()
        child_done = threading.Event()
        interrupts = []
        configure = []
        home = {"ready": True}
        monkeypatch.setattr(
            manager, "status", lambda: mock_status() | {"home_ready": home["ready"]}
        )
        path = settings.outputs_dir / "run/checkpoints/last/pretrained_model"
        path.mkdir(parents=True)
        (path / "config.json").write_text(json.dumps({"type": "smolvla", "mock": True}))
        capture_dir = settings.data_dir / "mcap"
        capture_dir.mkdir(exist_ok=True)
        raw = capture_dir / "gpu-test.mcap"

        def recorder_status(data_dir):
            capture = requested_activity(data_dir / "mcap")
            if capture:
                recorder["id"] = capture["id"]
                return {
                    "service_ready": True,
                    "recording": not recorder["drop"],
                    "activity_id": capture["id"],
                    "path": str(raw) + ".active",
                }
            if recorder["id"]:
                raw.touch()
                return {
                    "closed_activity_id": recorder["id"],
                    "last_completed_path": str(raw),
                    "storage_path": str(capture_dir),
                }
            return {"service_ready": recorder["ready"], "active": recorder["busy"]}

        class Trial:
            def __init__(self, config, *_):
                configure.append(config)

            def start(self):
                child_started.set()

            def running(self):
                return not child_done.is_set()

            def over_time(self):
                return False

            def interrupt(self, reason, grace):
                interrupts.append((reason, grace))
                child_done.set()

            def outcome(self):
                reason = interrupts[-1][0] if interrupts else "completed"
                return GpuTrialOutcome(
                    not interrupts, reason, 0, 0.1, {"effective_hz": 24.0}, "trial.log"
                )

        def no_cpu(*_args, **_kwargs):
            pytest.fail("GPU request reached the CPU policy loop")

        monkeypatch.setattr(models_gpu, "recorder_status", recorder_status)
        monkeypatch.setattr(models_gpu, "GpuTrial", Trial)
        monkeypatch.setattr(manager, "start_rollout", no_cpu)
        yield (
            client,
            {"model_path": str(path), "operator_id": OPERATOR},
            {
                "started": child_started,
                "done": child_done,
                "interrupts": interrupts,
                "config": configure,
                "home": home,
                "recorder": recorder,
                "preflight": preflight,
            },
        )


def test_gpu_warmup_excludes_eval_and_a_second_rollout_and_can_stop(gpu):
    client, request, fake = gpu
    response = client.post(
        START, json=request | {"task": "Unfold the cloth", "first_chunk_steps": 50}
    )
    assert response.status_code == 200, response.text
    assert fake["started"].wait(3)
    assert client.get(STATUS).json()["phase"] == "loading_model"
    assert fake["config"][0].task == "Unfold the cloth"
    assert fake["config"][0].first_chunk_steps == 50
    assert client.post(START, json=request).status_code == 409
    assert client.post("/api/eval/start", json=request).status_code == 409
    assert client.post(STOP).status_code == 200
    assert fake["interrupts"] == [("stopped by operator", 3.0)]
    result = client.get(STATUS).json()
    assert not result["active"]
    assert result["last"]["stop_reason"] == "stopped by operator"
    episode_id = result["last"]["episode_id"]
    recording = client.get("/api/mcap/reviews").json()["recordings"][0]
    assert recording["episode"]["id"] == episode_id
    assert recording["episode"]["status"] == "interrupted"
    assert recording["recording_available"]
    restored = models_gpu.SingleGpuRollout().status(get_settings().data_dir)
    assert restored["last"] == result["last"]


def test_gpu_refuses_missing_heartbeat_home_and_recorder_before_start(gpu):
    client, request, fake = gpu
    assert client.post(START, json=request | {"operator_id": "absent"}).status_code == 409
    fake["preflight"]["ready"] = False
    assert client.post(START, json=request).status_code == 409
    fake["preflight"]["ready"] = True
    fake["home"]["ready"] = False
    assert client.post(START, json=request).status_code == 409
    fake["home"]["ready"] = True
    fake["recorder"]["busy"] = True
    assert client.post(START, json=request).status_code == 409
    assert not fake["started"].is_set()
    assert fake["recorder"]["id"] is None


def test_gpu_estop_interrupts_the_process_and_keeps_recording(gpu):
    client, request, fake = gpu
    reply = client.post(START, json=request)
    assert reply.status_code == 200, reply.text
    assert fake["started"].wait(3)
    assert client.post("/api/robot/estop").status_code == 200
    deadline = time.monotonic() + 3
    while client.get(STATUS).json()["active"] and time.monotonic() < deadline:
        time.sleep(0.01)
    last = client.get(STATUS).json()["last"]
    assert "E-stop" in last["stop_reason"]
    assert last["episode_id"]
    assert fake["interrupts"]
