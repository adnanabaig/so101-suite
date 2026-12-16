"""Teleoperation control."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from ...hardware.backend import current_backend
from ..orchestrator import active_service_faults
from ..robot_manager import RobotManager, get_manager
from ..schemas import Ack, TeleopRequest
from .mcap import sessions
from .operations import collect_services

router = APIRouter(prefix="/api/teleop", tags=["teleop"])


@router.post("/start", response_model=Ack)
def start(req: TeleopRequest, request: Request) -> Ack:
    try:
        manager = get_manager()
        if req.review_before_recording:
            sessions().require_review()
        if current_backend(manager.settings) == "real":
            require_teleop_ready(manager, request)
        manager.start_teleop(fps=req.fps, operator_id=req.operator_id)
    except (RuntimeError, ValueError) as e:
        raise HTTPException(409, str(e)) from e
    return Ack(ok=True, detail=f"teleop started @ {req.fps} fps")


def require_teleop_ready(manager: RobotManager, request: Request) -> None:
    monitor = getattr(request.app.state, "automatic_preflight", None)
    if monitor is None:
        raise RuntimeError("Automatic hardware preflight is unavailable.")
    passed = monitor.refresh(manager, wait=True)
    services, required = collect_services(manager.settings)
    status = manager.status()
    faults = monitor.faults(status) + active_service_faults(services, required)
    blockers = [f"{fault.title}: {fault.message}" for fault in faults if fault.critical]
    if blockers:
        raise RuntimeError("Teleop blocked. " + " ".join(blockers))
    if not passed or status.get("mode") != "idle" or status.get("torque_state") != "off":
        raise RuntimeError("Waiting for the idle rig to pass automatic preflight.")


@router.post("/stop", response_model=Ack)
def stop() -> Ack:
    """End of teleop is a HALT (design doc §5)."""
    if not get_manager().soft_stop(reason="teleop stop"):
        raise HTTPException(
            500, "teleop did not stop cleanly; torque-off attempted and a fault latched"
        )
    return Ack(ok=True, detail="teleop stopped; the arm holds (halt)")
