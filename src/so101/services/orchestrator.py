"""Read-only health and user-journal inspection for the fixed workstation suite."""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Event, Lock, Thread
from time import monotonic
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..bringup.preflight import run_api_preflight
from ..bringup.schemas import PreflightReport

logger = logging.getLogger(__name__)
PREFLIGHT_INTERVAL_S = 5
PREFLIGHT_MAX_AGE_S = 20


@dataclass(frozen=True)
class Unit:
    label: str
    required: bool = False
    camera: str | None = None


UNIT_CATALOG = {
    "so101-motor.service": Unit("Motor API", required=True),
    "so101-camera.service": Unit("Camera services", required=True),
    "so101-arm-camera.service": Unit("OBSBOT arm camera", camera="obsbot"),
    "so101-camera-1.service": Unit("icSpring camera 1", camera="camera_1"),
    "so101-camera-2.service": Unit("icSpring camera 2", camera="camera_2"),
    "so101-realsense.service": Unit("D435i table camera", required=True, camera="realsense"),
    "so101-d405.service": Unit("D405 wrist camera", required=True, camera="d405"),
    "so101-visualization.service": Unit("Visualization services", required=True),
    "so101-foxglove.service": Unit("Foxglove", required=True),
    "so101-cad-review.service": Unit("CAD review"),
    "so101-recording.service": Unit("MCAP recorder", required=True),
}
UNITS = tuple(UNIT_CATALOG)
REQUIRED_UNITS = tuple(unit for unit, spec in UNIT_CATALOG.items() if spec.required)
THOR_UNITS = {
    "so101-thor.service": Unit("Motor API", required=True),
    "so101-thor-table.service": Unit("D435i table camera", required=True, camera="realsense"),
    "so101-thor-wrist.service": Unit("Wrist camera", required=True, camera="d405"),
    "so101-thor-recording.service": Unit("MCAP recorder", required=True),
}


def thor_catalog(wrist: str) -> dict[str, Unit]:
    label = "USB wrist camera" if wrist == "camera_1" else "D405 wrist camera"
    return {**THOR_UNITS, "so101-thor-wrist.service": Unit(label, required=True, camera=wrist)}


ServiceState = Literal["ready", "degraded", "offline", "unknown"]


class ServiceStatus(BaseModel):
    id: str
    label: str
    state: ServiceState
    detail: str
    code: str | None = None
    journal: list[str] = Field(default_factory=list)


class OrchestratorStatus(BaseModel):
    services: list[ServiceStatus]
    preflight: PreflightReport | None
    faults: list[ActiveFault] = Field(default_factory=list)
    teleop_ready: bool = False


class ActiveFault(BaseModel):
    id: str
    code: str
    title: str
    message: str
    recovery: Literal["recoverable", "non_recoverable"] = "recoverable"
    critical: bool = True
    remediation: str = ""


PREFLIGHT_FAULT_CODES = {
    "serial_ports": "serial_port_unavailable",
    "motors": "motor_communication_fault",
    "supply_voltage": "motor_voltage_check_failed",
    "temperature": "motor_temperature_check_failed",
    "firmware": "actuator_firmware_mismatch",
    "calibration": "motor_calibration_check_failed",
}


class AutomaticPreflight:
    """Refresh the real rig's preflight while idle, through RobotManager's read-only bus."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._result: tuple[PreflightReport | None, float, bool] = (None, 0, False)
        self._stop = Event()
        self._thread: Thread | None = None

    @property
    def report(self) -> PreflightReport | None:
        return self._result[0]

    def start(self, manager: Any) -> None:
        self._thread = Thread(
            target=self._watch, args=(manager,), name="so101-auto-preflight", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)

    def _watch(self, manager: Any) -> None:
        while not self._stop.is_set():
            self.refresh(manager)
            self._stop.wait(PREFLIGHT_INTERVAL_S)

    def refresh(self, manager: Any, *, wait: bool = False) -> bool:
        if not self._lock.acquire(blocking=wait):
            return False
        try:
            status = manager.status()
            control = manager.control_state()
            if (
                self._stop.is_set()
                or status.get("mode") != "idle"
                or status.get("torque_state") != "off"
                or status.get("estopped")
                or status.get("torque_unconfirmed")
                or status.get("fault")
                or control.get("armed")
                or control.get("lease")
            ):
                return False
            report = run_api_preflight(manager)
            self._result = (report, monotonic(), False)
            return report.ready_for_hardware
        except Exception:
            logger.exception("automatic hardware preflight failed")
            self._result = (None, monotonic(), True)
            return False
        finally:
            self._lock.release()

    def ready(self) -> bool:
        report, checked_at, _ = self._result
        return bool(
            report and report.ready_for_hardware and monotonic() - checked_at <= PREFLIGHT_MAX_AGE_S
        )

    def faults(self, status: dict[str, Any]) -> list[ActiveFault]:
        if status.get("torque_unconfirmed"):
            return [
                ActiveFault(
                    id="torque",
                    code="torque_off_unconfirmed",
                    title="Motor torque",
                    message="Torque off could not be confirmed.",
                    recovery="non_recoverable",
                    remediation="Use the physical power cutoff. Follow supervised fault recovery.",
                )
            ]
        if status.get("estopped"):
            return [
                ActiveFault(
                    id="estop",
                    code="software_estop_latched",
                    title="E-stop",
                    message="Software E-stop is latched.",
                    remediation="Resolve the cause and use the existing E-stop reset.",
                )
            ]
        if status.get("fault"):
            return [
                ActiveFault(
                    id="fault",
                    code="runtime_fault",
                    title="Robot fault",
                    message=str(status["fault"]),
                    remediation="Resolve the cause and use the existing supervised fault reset.",
                )
            ]
        report, checked_at, failed = self._result
        if failed or (report and monotonic() - checked_at > PREFLIGHT_MAX_AGE_S):
            if status.get("mode") != "idle":
                return []
            return [
                ActiveFault(
                    id="preflight",
                    code="automatic_preflight_unavailable",
                    title="Preflight unavailable",
                    message="A fresh automatic preflight result is unavailable.",
                    remediation=(
                        "Allow the checks to retry. If they stay unavailable, "
                        "inspect the motor service journal."
                    ),
                )
            ]
        if report is None:
            return []
        failed_arms = {check.arm for check in report.checks if check.status == "fail" and check.arm}
        return [
            ActiveFault(
                id=check.key,
                code=PREFLIGHT_FAULT_CODES.get(check.id, "startup_self_test_failed"),
                title=check.title,
                message=check.message,
                critical=check.status == "fail" or (check.status == "skip" and check.blocking),
                remediation=check.remediation,
            )
            for check in report.checks
            if check.status in {"fail", "warn"}
            or (check.status == "skip" and check.blocking and check.arm not in failed_arms)
        ]


def active_service_faults(services: list[ServiceStatus], required: set[str]) -> list[ActiveFault]:
    faults = []
    for service in services:
        if service.id not in required or service.state == "ready":
            continue
        restart = service.state == "offline"
        faults.append(
            ActiveFault(
                id=service.id,
                code=service.code or "service_status_unavailable",
                title=service.label,
                message=service.detail,
                recovery="non_recoverable" if restart else "recoverable",
                remediation=(
                    "Inspect the journal. Restart the affected service once the rig is safe."
                    if restart
                    else "Restore the service or device and wait for the automatic check."
                ),
            )
        )
    return faults


def unit_states(units: tuple[str, ...] = UNITS) -> dict[str, str]:
    """Read all known unit states in one bounded call, even if a unit is absent."""
    states = dict.fromkeys(units, "unknown")
    try:
        result = subprocess.run(
            [
                "systemctl",
                "--user",
                "show",
                "--no-pager",
                "--property=Id,LoadState,ActiveState",
                "--",
                *units,
            ],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=1,
            start_new_session=True,
        )
    except (OSError, subprocess.TimeoutExpired):
        return states
    for stanza in result.stdout.strip().split("\n\n"):
        values = dict(line.split("=", 1) for line in stanza.splitlines() if "=" in line)
        unit = values.get("Id")
        if unit is not None and unit in states:
            states[unit] = (
                "not-found"
                if values.get("LoadState") == "not-found"
                else values.get("ActiveState") or "unknown"
            )
    return states


def _journal(units: tuple[str, ...], *, warning_only: bool) -> dict[str, list[str]]:
    """Fetch bounded recent messages with a single journal query for these units."""
    units = tuple(unit for unit in units if unit in UNIT_CATALOG or unit in THOR_UNITS)
    if not units:
        return {}
    unit_fields = ("_SYSTEMD_USER_UNIT", "USER_UNIT", "OBJECT_SYSTEMD_USER_UNIT", "UNIT")
    command = [
        "journalctl",
        "--user",
        "--boot",
        "--no-pager",
        "--output=json",
        "--output-fields=" + ",".join(("MESSAGE", *unit_fields)),
        "--lines=33",
    ]
    if warning_only:
        command.append("--priority=warning")
    for unit in units:
        command.extend(("-u", unit))
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, errors="replace", timeout=1
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if result.returncode:
        return {}

    entries: dict[str, list[str]] = {}
    for line in result.stdout.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or not isinstance(entry.get("MESSAGE"), str):
            continue
        entry_unit = next(
            (entry[field] for field in unit_fields if entry.get(field) in units), None
        )
        if not isinstance(entry_unit, str):
            continue
        # Strip terminal controls and bound each message for both the browser and CLI.
        message = "".join(char if char.isprintable() else " " for char in entry["MESSAGE"][:600])
        timestamp = entry.get("__REALTIME_TIMESTAMP")
        if isinstance(timestamp, str) and timestamp.isdecimal() and len(timestamp) <= 16:
            stamp = datetime.fromtimestamp(int(timestamp) / 1_000_000, tz=timezone.utc)
            message = f"{stamp.isoformat(timespec='seconds')}  {message}"
        entries.setdefault(entry_unit, []).append(message)
    return {unit: messages[-3:] for unit, messages in entries.items()}


def recent_unit_faults(unit: str) -> list[str]:
    """Include failure context even when the unit writes errors at INFO priority."""
    return _journal((unit,), warning_only=False).get(unit, [])


def recorder_healthy(recording: dict[str, Any]) -> bool:
    """An idle recorder needs a responsive motor API and a recording needs telemetry."""
    if recording.get("active"):
        return bool(recording.get("recording") and recording.get("telemetry_fresh"))
    return bool(
        recording.get("service_ready")
        and recording.get("api_fresh")
        and not recording.get("api_error")
    )


def _health(
    unit: str,
    spec: Unit,
    process_state: str,
    *,
    motor_ready: bool,
    cameras: dict[str, dict[str, Any]],
    recording: dict[str, Any],
) -> tuple[ServiceState, str, str | None]:
    if process_state == "failed":
        return "offline", "Systemd unit failed", "service_failed"
    if process_state in {"inactive", "not-found"}:
        detail = "Unit is not installed" if process_state == "not-found" else "Systemd unit stopped"
        return "offline", detail, "service_offline"
    if process_state in {"activating", "deactivating", "reloading", "maintenance", "refreshing"}:
        return "degraded", f"Systemd unit {process_state}", "service_transition"
    if process_state != "active":
        return "unknown", "Systemd status unavailable", "service_status_unavailable"

    camera = spec.camera
    if camera is not None:
        facts = cameras.get(camera, {})
        if not facts.get("live"):
            error = facts.get("error")
            detail = error[:600] if isinstance(error, str) and error else "Waiting for fresh frames"
            stalled = any(
                keyword in detail.lower() for keyword in ("frame timeout", "frame didn't arrive")
            )
            return "degraded", detail, "camera_stall" if stalled else "camera_feed_unavailable"
        return "ready", "Fresh camera frames received", None
    if unit in {"so101-recording.service", "so101-thor-recording.service"}:
        if not recorder_healthy(recording):
            error = recording.get("error") or recording.get(
                "telemetry_error" if recording.get("active") else "api_error"
            )
            detail = (
                error[:600]
                if isinstance(error, str) and error
                else "Recorder heartbeat or data is stale"
            )
            return "degraded", detail, "mcap_recorder_unavailable"
        return "ready", "Recording" if recording.get("active") else "Waiting for activity", None
    if unit in {"so101-motor.service", "so101-thor.service"}:
        if not motor_ready:
            return "degraded", "Real motor API unavailable", "motor_api_unavailable"
        return "ready", "Real motor API online", None
    return "ready", "Systemd unit active", None


def service_statuses(
    states: dict[str, str],
    *,
    motor_ready: bool,
    cameras: dict[str, dict[str, Any]],
    recording: dict[str, Any],
    catalog: dict[str, Unit] | None = None,
) -> list[ServiceStatus]:
    services = []
    for unit, spec in (UNIT_CATALOG if catalog is None else catalog).items():
        state, detail, code = _health(
            unit,
            spec,
            states.get(unit, "unknown"),
            motor_ready=motor_ready,
            cameras=cameras,
            recording=recording,
        )
        services.append(
            ServiceStatus(id=unit, label=spec.label, state=state, detail=detail, code=code)
        )
    return services


def add_service_journal(services: list[ServiceStatus]) -> None:
    """Attach current-boot warnings and recent context for degraded or failed units."""
    warnings = _journal(tuple(service.id for service in services), warning_only=True)
    context = _journal(
        tuple(
            service.id
            for service in services
            if service.state == "degraded" or service.code == "service_failed"
        ),
        warning_only=False,
    )
    for service in services:
        service.journal = list(
            dict.fromkeys([*warnings.get(service.id, []), *context.get(service.id, [])])
        )
