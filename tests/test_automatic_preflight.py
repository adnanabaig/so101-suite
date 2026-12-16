from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from so101.services import orchestrator
from so101.services.routers import teleop


def test_recoverable_fault_clears_after_a_new_passing_check(monkeypatch):
    idle = {"mode": "idle", "torque_state": "off"}
    manager = SimpleNamespace(status=lambda: idle, control_state=lambda: {})
    failure = SimpleNamespace(
        id="motors",
        key="motors.leader",
        arm="leader",
        title="Leader motors",
        status="fail",
        blocking=True,
        message="No motor answered",
        remediation="Check power",
    )

    def report(checks):
        return SimpleNamespace(checks=checks, ready_for_hardware=not checks)

    probe = Mock(side_effect=[report([failure]), report([])])
    monkeypatch.setattr(orchestrator, "run_api_preflight", probe)
    monitor = orchestrator.AutomaticPreflight()

    monitor.refresh(manager)
    faults = monitor.faults(idle)
    assert [(fault.code, fault.recovery, fault.critical) for fault in faults] == [
        ("motor_communication_fault", "recoverable", True)
    ]
    monitor.refresh(manager)
    assert monitor.faults(idle) == []


def test_restart_required_fault_does_not_displace_physical_cutoff():
    state = {"mode": "idle", "torque_state": "off", "torque_unconfirmed": True}
    fault = orchestrator.AutomaticPreflight().faults(state)[0]
    assert fault.code == "torque_off_unconfirmed"
    assert fault.recovery == "non_recoverable"
    assert "physical power cutoff" in fault.remediation


def test_server_rejects_teleop_before_starting_the_manager(monkeypatch):
    start = Mock()
    manager = SimpleNamespace(settings=object(), start_teleop=start)
    monkeypatch.setattr(teleop, "get_manager", lambda: manager)
    monkeypatch.setattr(teleop, "current_backend", lambda _: "real")

    def block(*_args):
        raise RuntimeError("Leader motors unavailable")

    monkeypatch.setattr(teleop, "require_teleop_ready", block)
    with pytest.raises(HTTPException, match="Leader motors unavailable") as exc:
        teleop.start(teleop.TeleopRequest(fps=30, operator_id="operator"), SimpleNamespace())
    assert exc.value.status_code == 409
    start.assert_not_called()


def test_pending_episode_blocks_recording_teleop_before_the_manager(monkeypatch):
    start = Mock()
    manager = SimpleNamespace(settings=object(), start_teleop=start)
    monkeypatch.setattr(teleop, "get_manager", lambda: manager)
    require_review = Mock(side_effect=ValueError("Accept or decline the previous episode"))
    monkeypatch.setattr(teleop, "sessions", lambda: SimpleNamespace(require_review=require_review))
    request = teleop.TeleopRequest(fps=30, operator_id="operator", review_before_recording=True)
    with pytest.raises(HTTPException, match="Accept or decline") as exc:
        teleop.start(request, SimpleNamespace())
    assert exc.value.status_code == 409
    start.assert_not_called()
