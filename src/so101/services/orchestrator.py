"""Read-only health and user-journal inspection for the fixed workstation suite."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..bringup.schemas import PreflightReport


@dataclass(frozen=True)
class Unit:
    label: str
    required: bool = False
    camera: str | None = None


UNIT_CATALOG = {
    "so101-motor.service": Unit("Motor API", required=True),
    "so101-arm-camera.service": Unit("OBSBOT arm camera", camera="obsbot"),
    "so101-camera-1.service": Unit("icSpring camera 1", camera="camera_1"),
    "so101-camera-2.service": Unit("icSpring camera 2", camera="camera_2"),
    "so101-realsense.service": Unit("RealSense camera", required=True, camera="realsense"),
    "so101-foxglove.service": Unit("Foxglove", required=True),
    "so101-recording.service": Unit("MCAP recorder", required=True),
}
UNITS = tuple(UNIT_CATALOG)
REQUIRED_UNITS = tuple(unit for unit, spec in UNIT_CATALOG.items() if spec.required)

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


def unit_states() -> dict[str, str]:
    """Read all known unit states in one bounded call, even if a unit is absent."""
    states = dict.fromkeys(UNITS, "unknown")
    try:
        result = subprocess.run(
            [
                "systemctl",
                "--user",
                "show",
                "--no-pager",
                "--property=Id,LoadState,ActiveState",
                "--",
                *UNITS,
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
    units = tuple(unit for unit in units if unit in UNIT_CATALOG)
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

    camera = UNIT_CATALOG[unit].camera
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
    if unit == "so101-recording.service":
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
    if unit == "so101-motor.service":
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
) -> list[ServiceStatus]:
    services = []
    for unit, spec in UNIT_CATALOG.items():
        state, detail, code = _health(
            unit,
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
    warnings = _journal(UNITS, warning_only=True)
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
