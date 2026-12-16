"""Shared admission and process supervision for server-managed GPU rollouts."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..config import get_settings
from ..eval.gpu_trial import GpuTrial, GpuTrialConfig, GpuTrialOutcome
from .mcap_sessions import RELAY_PORTS, task_camera_views
from .robot_manager import RobotManager

admission_lock = threading.Lock()
POLL_S = 0.05
GPU_INTERRUPT_GRACE_S = 3.0
ESTOP_ERROR = "E-stop engaged"


def motion_block(manager: RobotManager) -> str:
    if manager.guard.estopped:
        return ESTOP_ERROR
    fault = manager.fault
    return f"runtime fault: {fault}" if fault else ""


def gpu_ready_problem(manager: RobotManager) -> str:
    status = manager.status()
    if manager.control_state()["lease"] is not None:
        return "a control lease is still active; wait for the last trial's Halt to end"
    if status.get("mode") != "idle" or (status.get("stop_state") or "none") != "none":
        return "the arm is still stopping or homing; wait for Home to finish"
    if not status.get("home_ready"):
        return "the arm is not confirmed at rest; press Home first"
    return ""


def gpu_runner_paths() -> tuple[Path, Path] | None:
    settings = get_settings()
    python = settings.gpu_eval_python.strip()
    if not python:
        return None
    script = settings.gpu_eval_script.strip()
    default_script = Path(__file__).resolve().parents[3] / "scripts/gpu_rollout_client.py"
    return Path(python).expanduser(), Path(script).expanduser() if script else default_script


def gpu_trial_config(
    paths: tuple[Path, Path] | None,
    checkpoint: Path,
    fps: int,
    *,
    max_seconds: float,
    max_step_deg: float,
    n_action_steps: int | None,
    temporal_ensemble_coeff: float | None,
    task: str | None = None,
    first_chunk_steps: int | None = None,
    source: str | None = None,
) -> GpuTrialConfig:
    if paths is None:
        raise ValueError("the GPU runner is not configured on this server (SO101_GPU_EVAL_PYTHON)")
    if temporal_ensemble_coeff is not None and (
        n_action_steps not in (None, 1) or first_chunk_steps is not None
    ):
        raise ValueError("temporal ensembling requires a one-step action horizon")
    python, script = paths
    for label, path in (("GPU Python", python), ("GPU lease client", script)):
        if not path.is_file():
            raise ValueError(f"{label} {str(path)!r} does not exist")
    settings = get_settings()
    views = task_camera_views(settings.camera_specs, settings.robot_model)
    return GpuTrialConfig(
        python=python,
        script=script,
        checkpoint=checkpoint,
        api_url=f"http://127.0.0.1:{settings.port}",
        table_snapshot_url=f"http://127.0.0.1:{RELAY_PORTS[views['table']]}/snapshot.jpg",
        wrist_snapshot_url=f"http://127.0.0.1:{RELAY_PORTS[views['wrist']]}/snapshot.jpg",
        fps=fps,
        max_seconds=max_seconds,
        max_step_deg=max_step_deg,
        n_action_steps=n_action_steps,
        temporal_ensemble_coeff=temporal_ensemble_coeff,
        task=task,
        first_chunk_steps=first_chunk_steps,
        source=source,
    )


def supervise_trial(
    trial: GpuTrial,
    config: GpuTrialConfig,
    abort: Callable[[], str],
    stop: threading.Event,
) -> GpuTrialOutcome:
    try:
        reason = abort()
        if reason:
            return GpuTrialOutcome(False, reason, None, 0, {}, "")
        trial.start()
        while trial.running():
            reason = abort()
            if not reason and trial.over_time():
                reason = f"GPU trial passed its {config.wall_limit_s:g} s limit"
            if reason:
                trial.interrupt(reason, GPU_INTERRUPT_GRACE_S)
                break
            stop.wait(POLL_S)
    except BaseException:
        trial.interrupt("GPU rollout supervisor error", GPU_INTERRUPT_GRACE_S)
        raise
    return trial.outcome()


def outcome_details(outcome: GpuTrialOutcome) -> dict[str, Any]:
    return {
        "stop_reason": outcome.stop_reason,
        "exit_code": outcome.exit_code,
        "log": outcome.log_path,
        **{
            key: outcome.report[key]
            for key in ("steps_sent", "effective_hz", "max_chunk_ms", "n_action_steps")
            if key in outcome.report
        },
    }
