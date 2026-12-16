"""Trained-model registry + autonomous rollout control."""

from __future__ import annotations

import inspect
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from ...models import list_models
from ...policy.checkpoint import (
    ModelNotFoundError,
    PolicyBackendError,
    active_backend,
    preflight_policy,
    resolve_control_fps,
)
from ...training.run_manifest import checkpoint_defaults
from ..gpu_runner import admission_lock, gpu_runner_paths, gpu_trial_config
from ..robot_manager import get_manager
from ..schemas import Ack, ModelSummary, RolloutRequest
from ..store import get_store
from . import eval as evaluation
from .models_gpu import SingleGpuRollout

router = APIRouter(prefix="/api/models", tags=["models"])
gpu_rollout = SingleGpuRollout()


def gpu_rollout_active() -> bool:
    return gpu_rollout.active()


def shutdown_rollout() -> None:
    if gpu_rollout.stop("server shutdown") is False:
        raise RuntimeError("Models GPU rollout did not stop during shutdown")


@router.get("/rollout/status")
def rollout_status() -> dict[str, Any]:
    manager = get_manager()
    result = gpu_rollout.status(manager.settings.data_dir)
    paths = gpu_runner_paths() if active_backend() == "real" else None
    result["gpu_available"] = paths is not None and all(path.is_file() for path in paths)
    if not result["active"] and manager.mode.value == "rollout":
        result.update(active=True, phase="running", runner="cpu")
    return result


@router.get("", response_model=list[ModelSummary])
def index() -> list[ModelSummary]:
    return [ModelSummary(**m.__dict__) for m in list_models()]


def _accepts_task(start_rollout: Any) -> bool:
    try:
        return "task" in inspect.signature(start_rollout).parameters
    except (TypeError, ValueError):
        return False


@router.post("/rollout/start", response_model=Ack)
def rollout_start(req: RolloutRequest, request: Request) -> Ack:
    if not admission_lock.acquire(blocking=False):
        raise HTTPException(409, "another policy start is in progress")
    try:
        if gpu_rollout_active() or evaluation.get_session().busy():
            raise HTTPException(409, "a policy rollout or evaluation is active")
        return _start(req, request)
    finally:
        admission_lock.release()


def _start(req: RolloutRequest, request: Request) -> Ack:
    # Validate the checkpoint before the control loop exists: a bad path must
    # be a client error, not a runtime fault latched by the rollout thread.
    # Only registered models may run (audit B16).
    try:
        info = preflight_policy(req.model_path, task=req.task, registered_only=True)
        fps = resolve_control_fps(req.fps, info)
    except ModelNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except (PolicyBackendError, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    manager = get_manager()
    real = active_backend() == "real"
    paths = gpu_runner_paths() if real else None
    if req.runner == "gpu" and not real:
        raise HTTPException(422, "the Models GPU runner requires the real backend")
    if req.runner == "gpu" or (req.runner == "auto" and paths is not None):
        if info.policy_type not in {"act", "smolvla"}:
            raise HTTPException(422, "the Models GPU runner supports ACT and SmolVLA checkpoints")
        if info.policy_type != "act" and req.temporal_ensemble_coeff is not None:
            raise HTTPException(422, "temporal ensembling requires an ACT checkpoint")
        source = f"gpu_model_{uuid.uuid4().hex}"
        try:
            config = gpu_trial_config(
                paths,
                info.path,
                fps,
                max_seconds=req.max_seconds,
                max_step_deg=req.max_step_deg,
                n_action_steps=req.n_action_steps,
                temporal_ensemble_coeff=req.temporal_ensemble_coeff,
                task=info.task,
                first_chunk_steps=req.first_chunk_steps,
                source=source,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        monitor = getattr(request.app.state, "automatic_preflight", None)
        if monitor is None or not monitor.ready():
            raise HTTPException(409, "Waiting for the idle rig to pass automatic preflight.")
        try:
            get_store().append_event(
                "models.gpu_rollout_requested",
                f"GPU rollout requested for {info.label}",
                source=source,
                detail={"operator_id": req.operator_id, "model_path": str(info.path)},
                durable=True,
            )
        except Exception as exc:
            raise HTTPException(503, "could not persist the GPU rollout request") from exc
        try:
            gpu_rollout.start(manager, config, req.operator_id, f"GPU rollout · {info.label}")
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc
        return Ack(ok=True, detail=f"GPU rollout starting: {info.label}")
    kwargs: dict[str, Any] = {}
    explicit_task = (req.task or "").strip()
    if explicit_task:
        if _accepts_task(manager.start_rollout):
            kwargs["task"] = info.task
        elif explicit_task != (checkpoint_defaults(info.path).task or ""):
            # The rollout loop loads the policy with the checkpoint's training
            # task; never run a different prompt than the one requested.
            raise HTTPException(
                422,
                "this server's rollout loop applies only the checkpoint's training task; "
                'omit "task" to use it, or run with an explicit task via `so101 run --task`',
            )
    try:
        manager.start_rollout(str(info.path), fps=fps, operator_id=req.operator_id, **kwargs)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    detail = f"rollout started: {info.label} ({info.path}) at {fps} fps"
    if info.task:
        detail += f", task {info.task!r}"
    return Ack(ok=True, detail=detail)


@router.post("/rollout/stop", response_model=Ack)
def rollout_stop() -> Ack:
    stopped = gpu_rollout.stop("stopped by operator")
    if stopped is False:
        raise HTTPException(503, "GPU rollout shutdown is still in progress")
    if stopped is True:
        return Ack(ok=True, detail="GPU rollout stopped")
    if not get_manager().soft_stop():
        raise HTTPException(
            500, "rollout did not stop cleanly; torque-off attempted and a fault latched"
        )
    return Ack(ok=True, detail="rollout stopped; the arm holds (halt)")
