"""Deterministic unit tests for scripts/gpu_rollout_client.py (zero hardware/network)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from so101 import JOINT_NAMES

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts/gpu_rollout_client.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("gpu_rollout_client", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mod = _load_module()


class _FakePolicy:
    def __init__(self, target: dict[str, float], *, fail_on_call: int | None = None) -> None:
        self.target = target
        self.fail_on_call = fail_on_call
        self.calls = 0
        self.resets = 0

    def reset(self) -> None:
        self.resets += 1

    def select_action(self, obs: dict[str, Any]) -> dict[str, float]:
        self.calls += 1
        assert obs["observation.state"].shape == (6,)
        assert obs["observation.images.table"].shape == (1080, 1920, 3)
        assert obs["observation.images.wrist"].shape == (720, 1280, 3)
        if self.fail_on_call is not None and self.calls == self.fail_on_call:
            raise KeyboardInterrupt
        return dict(self.target)


def _fake_snapshot(url: str) -> np.ndarray:
    if "8770" in url:
        return np.full((1080, 1920, 3), 110, dtype=np.uint8)
    return np.full((720, 1280, 3), 120, dtype=np.uint8)


def test_clamp_step_caps_arm_and_gripper_deltas() -> None:
    cur = {j: 0.0 for j in JOINT_NAMES}
    dst = {j: 50.0 for j in JOINT_NAMES}
    clamped = mod.clamp_step(cur, dst, max_step_deg=3.0, max_gripper_step=8.0)
    for j in JOINT_NAMES:
        expected = 8.0 if j == "gripper" else 3.0
        assert clamped[j] == pytest.approx(expected)


def test_check_preconditions_refuses_estop_unhomed_and_busy() -> None:
    clean = {"estopped": False, "stop_state": "none", "mode": "idle", "home_ready": True}
    with pytest.raises(RuntimeError, match="E-stopped"):
        mod.check_preconditions({**clean, "estopped": True, "stop_state": "estop"})
    with pytest.raises(RuntimeError, match="stop_state"):
        mod.check_preconditions({**clean, "stop_state": "halt"})
    with pytest.raises(RuntimeError, match="mode"):
        mod.check_preconditions({**clean, "mode": "teleop"})
    with pytest.raises(RuntimeError, match="home_ready"):
        mod.check_preconditions({**clean, "home_ready": False})
    mod.check_preconditions(clean)


def test_check_camera_lighting_refuses_dark_room() -> None:
    dark = np.full((10, 10, 3), 2, dtype=np.uint8)
    lit = np.full((10, 10, 3), 110, dtype=np.uint8)
    with pytest.raises(RuntimeError, match="too dark"):
        mod.check_camera_lighting(dark, lit, min_luma=40.0)
    mod.check_camera_lighting(lit, lit, min_luma=40.0)


def test_dry_run_never_acquires_lease_or_moves() -> None:
    calls: list[tuple[str, str]] = []

    def fake_http(url: str, *, method: str = "GET", payload: Any = None) -> dict[str, Any]:
        calls.append((method, url))
        return {"mode": "idle", "home_ready": True, "stop_state": "none", "estopped": False}

    pol = _FakePolicy({j: 10.0 for j in JOINT_NAMES})
    cfg = mod.RolloutConfig(checkpoint=Path("/tmp/ckpt"), dry_run_steps=3)
    report = mod.run_dry_run(
        cfg,
        pol,
        http_fn=fake_http,
        snapshot_fn=_fake_snapshot,
        ws_joints_fn=lambda _u: {j: 0.0 for j in JOINT_NAMES},
    )
    assert report["mode"] == "dry_run"
    assert calls == [("GET", "http://127.0.0.1:8000/api/robot/status")]
    assert report["first_cmd_clamped"]["shoulder_pan"] == pytest.approx(6.0)
    assert report["first_cmd_clamped"]["gripper"] == pytest.approx(10.0)


def test_smolvla_uses_declared_camera_aliases_and_switches_horizon() -> None:
    action = dict.fromkeys(JOINT_NAMES, 0.0)
    horizons: list[int] = []
    checkpoint = SimpleNamespace(type="smolvla", chunk_size=50, n_action_steps=20)

    class Policy:
        _policy = SimpleNamespace(config=checkpoint)
        input_feature_keys = frozenset(
            ("observation.state", "observation.images.camera1", "observation.images.camera2")
        )

        def reset(self):
            pass

        def select_action(self, obs):
            assert obs["observation.images.camera1"][0, 0, 0] == 110
            assert obs["observation.images.camera2"][0, 0, 0] == 120
            horizons.append(checkpoint.n_action_steps)
            return action

    def http(url, **_kwargs):
        if url.endswith("/status"):
            return {"mode": "idle", "home_ready": True, "stop_state": "none"}
        if url.endswith("/observe"):
            return {"observation": {f"{joint}.pos": 0.0 for joint in JOINT_NAMES}}
        return {"id": "lease-test"}

    def snapshot(url):
        value = 110 if "8770" in url else 120
        return np.full((4, 4, 3), value, np.uint8)

    result = mod.run_execute(
        mod.RolloutConfig(
            Path("/tmp/test-checkpoint"),
            fps=4,
            max_seconds=1,
            first_chunk_steps=2,
            n_action_steps=1,
        ),
        Policy(),
        http_fn=http,
        snapshot_fn=snapshot,
        sleep_fn=lambda _s: None,
        clock_fn=lambda: 0,
        joints_source_fn=lambda: action,
        async_cameras=False,
    )
    assert result["steps_sent"] == 4
    assert horizons == [2, 2, 2, 1, 1]


def test_execute_acquires_streams_monotonic_and_always_releases_lease() -> None:
    events: list[tuple[str, str, Any]] = []

    def fake_http(url: str, *, method: str = "GET", payload: Any = None) -> dict[str, Any]:
        events.append((method, url.split("8000")[-1], payload))
        if url.endswith("/api/robot/status"):
            return {"mode": "idle", "home_ready": True, "stop_state": "none", "estopped": False}
        if url.endswith("/api/control/lease") and method == "POST":
            return {"id": "lease-123"}
        if url.endswith("/api/control/observe"):
            return {"observation": {f"{j}.pos": 0.0 for j in JOINT_NAMES}}
        return {"ok": True}

    pol = _FakePolicy({j: 15.0 for j in JOINT_NAMES}, fail_on_call=4)
    cfg = mod.RolloutConfig(
        checkpoint=Path("/tmp/ckpt"),
        fps=30.0,
        max_seconds=0.2,
        max_step_deg=3.0,
        max_gripper_step=8.0,
        execute=True,
    )
    report = mod.run_execute(
        cfg,
        pol,
        http_fn=fake_http,
        snapshot_fn=_fake_snapshot,
        sleep_fn=lambda _s: None,
        joints_source_fn=lambda: {j: 0.0 for j in JOINT_NAMES},
        async_cameras=False,
    )
    assert report["stop_reason"] == "operator_keyboard_interrupt"
    assert report["steps_sent"] == 2
    arm_idx = next(i for i, (_, u, _) in enumerate(events) if u == "/api/control/arm")
    # /api/control/observe is torque-off only and must never be called after /arm.
    assert not any(u == "/api/control/observe" for _, u, _ in events[arm_idx + 1 :])
    cmd_events = [p for m, u, p in events if m == "POST" and u == "/api/control/command"]
    assert [c["sequence"] for c in cmd_events] == [1, 2]
    assert all(c["deadman"] is True for c in cmd_events)
    assert cmd_events[0]["targets"]["shoulder_pan"] == pytest.approx(3.0)
    assert cmd_events[1]["targets"]["shoulder_pan"] == pytest.approx(6.0)
    # Lease ALWAYS released via DELETE (triggers StopKind.HALT) even on interrupt!
    assert events[-1][0] == "DELETE"
    assert events[-1][1] == "/api/control/lease/lease-123"
