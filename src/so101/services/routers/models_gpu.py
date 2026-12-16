"""A supervised Models-page GPU run and its diagnostic recording."""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

from ...atomic_io import atomic_write_json
from ...capture_activity import capture_activity
from ...eval.gpu_trial import GpuTrial, GpuTrialConfig, GpuTrialOutcome
from ..gpu_runner import POLL_S, gpu_ready_problem, motion_block, outcome_details, supervise_trial
from ..mcap_sessions import recorder_status
from ..robot_manager import ControlRejected, RobotManager
from . import mcap

log = logging.getLogger(__name__)
CAPTURE_TIMEOUT_S = 5.0
STOP_TIMEOUT_S = 10.0


def result_path(data_dir: Path) -> Path:
    return data_dir / "mcap" / "last_gpu_rollout.json"


class SingleGpuRollout:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.phase = "idle"
        self.stop_reason = ""
        self.error = ""
        self.model_path: str | None = None
        self.operator_id: str | None = None
        self.capture_id: str | None = None
        self.started_at: float | None = None
        self.max_seconds: float | None = None
        self.last: dict[str, Any] | None = None

    def active(self) -> bool:
        with self.lock:
            return self.thread is not None

    def status(self, data_dir: Path) -> dict[str, Any]:
        with self.lock:
            status = {
                "active": self.thread is not None,
                "runner": "gpu" if self.model_path else None,
                "phase": self.phase,
                "model_path": self.model_path,
                "operator_id": self.operator_id,
                "capture_id": self.capture_id,
                "started_at": self.started_at,
                "max_seconds": self.max_seconds,
                "last": self.last,
                "error": self.error,
            }
        if not status["active"] and status["last"] is None:
            try:
                saved = json.loads(result_path(data_dir).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return status
            if isinstance(saved, dict) and isinstance(saved.get("last"), dict):
                status.update(last=saved["last"], error=str(saved.get("error") or ""), runner="gpu")
        return status

    def start(
        self,
        manager: RobotManager,
        config: GpuTrialConfig,
        operator: str,
        label: str,
    ) -> None:
        generation = manager.safety_authority_generation()
        problem = motion_block(manager) or gpu_ready_problem(manager)
        if problem:
            raise RuntimeError(problem)
        status = manager.status()
        if status.get("torque_state") != "off" or status.get("torque_unconfirmed"):
            raise RuntimeError("the follower must have confirmed torque off before a GPU rollout")
        manager.require_operator_heartbeat(operator)
        recorder = recorder_status(manager.settings.data_dir)
        if not recorder.get("service_ready") or recorder.get("active"):
            raise RuntimeError("the MCAP recorder must be ready and idle before a GPU rollout")
        with self.lock:
            if self.thread is not None:
                raise RuntimeError("a Models GPU rollout is active")
            self.phase = "loading_model"
            self.stop_reason = self.error = ""
            self.stop_event.clear()
            self.model_path = str(config.checkpoint)
            self.operator_id = operator
            self.started_at = time.time()
            self.max_seconds = config.max_seconds
            self.capture_id = None
            self.last = None
            self.thread = threading.Thread(
                name="so101-models-gpu-rollout",
                target=self._run,
                args=(manager, config, operator, label, generation),
                daemon=True,
            )
            try:
                self.thread.start()
            except RuntimeError:
                self.thread = None
                self.phase = "aborted"
                raise

    def _run(
        self,
        manager: RobotManager,
        config: GpuTrialConfig,
        operator: str,
        label: str,
        generation: tuple[int, int, int],
    ) -> None:
        data_dir = manager.settings.data_dir
        outcome: GpuTrialOutcome | None = None
        capture_id: str | None = None
        started_ns = 0
        starting_segment = ""
        error = ""
        armed_seen = False

        def abort() -> str:
            nonlocal armed_seen
            if self.stop_event.is_set():
                return self.stop_reason
            problem = motion_block(manager)
            if problem:
                return problem
            try:
                manager.require_operator_heartbeat(operator)
            except ControlRejected as exc:
                return str(exc)
            current = manager.safety_authority_generation()
            if current[:2] != generation[:2]:
                return "an E-stop or fault happened during GPU rollout"
            control = manager.control_state()
            lease = control.get("lease")
            # On normal exit the client releases its lease before its report
            # is written. It can no longer command the arm during this interval.
            if armed_seen and not lease:
                return ""
            robot = manager.status()
            if robot.get("stop_state") not in (None, "", "none"):
                return "robot stop requested during GPU rollout"
            if lease and lease.get("source") != config.source:
                return "control is leased to another operation"
            if robot.get("mode") not in ("idle", "manual"):
                return "robot control changed during GPU rollout"
            if current != generation and not lease:
                return "robot safety authority changed during GPU rollout"
            if lease and control.get("armed"):
                armed_seen = True
                with self.lock:
                    self.phase = "running"
            return ""

        try:
            with capture_activity(data_dir, "diagnostic", label) as capture:
                capture_id = capture["id"]
                with self.lock:
                    self.capture_id = capture_id
                deadline = time.monotonic() + CAPTURE_TIMEOUT_S
                while not (error := abort()):
                    state = recorder_status(data_dir)
                    if state.get("activity_id") == capture_id and state.get("recording"):
                        started_ns = capture["requested_at_ns"]
                        starting_segment = str(state.get("path") or "")
                        break
                    if time.monotonic() >= deadline:
                        error = "GPU rollout stopped before motion: MCAP recorder did not open"
                        break
                    self.stop_event.wait(POLL_S)

                if not error:

                    def watch() -> str:
                        state = recorder_status(data_dir)
                        if state.get("activity_id") != capture_id or not state.get("recording"):
                            return "GPU rollout capture was lost"
                        return abort()

                    trial = GpuTrial(config, manager.settings.outputs_dir, f"rollout_{capture_id}")
                    outcome = supervise_trial(trial, config, watch, self.stop_event)
                    if not outcome.completed:
                        error = outcome.stop_reason
        except Exception as exc:
            log.exception("Models GPU rollout failed")
            error = str(exc)

        last = outcome_details(outcome) | {"duration_s": outcome.duration_s} if outcome else {}
        try:
            if capture_id and started_ns:
                with self.lock:
                    self.phase = "finalizing_mcap"
                ended_ns = time.time_ns()
                deadline = time.monotonic() + CAPTURE_TIMEOUT_S
                while time.monotonic() < deadline:
                    state = recorder_status(data_dir)
                    path = state.get("last_completed_path")
                    if (
                        state.get("closed_activity_id") == capture_id
                        and state.get("activity_id") != capture_id
                        and path
                    ):
                        last["mcap_path"] = str(path)
                        raw_dir = Path(state.get("storage_path") or data_dir / "mcap").resolve()
                        filename = starting_segment or str(path)
                        segment = Path(filename.removesuffix(".active")).resolve()
                        if segment.is_relative_to(raw_dir) and segment.is_file():
                            mcap.sessions().add_diagnostic(
                                capture_id, label, segment.name, started_ns, ended_ns
                            )
                            last["episode_id"] = capture_id
                        else:
                            error = error or "GPU rollout recording is unavailable for playback"
                        break
                    time.sleep(POLL_S)
                else:
                    error = error or "GPU rollout MCAP did not finalize"
        except Exception as exc:
            log.exception("Models GPU rollout recording could not be finalized")
            error = error or str(exc)
        finally:
            result = {**last, "stop_reason": error or "completed"}
            try:
                atomic_write_json(result_path(data_dir), {"last": result, "error": error})
            except OSError:
                log.exception("Models GPU rollout result could not be saved")
                error = error or "GPU rollout result could not be saved"
                result["stop_reason"] = error
            with self.lock:
                self.error = error
                self.last = result
                self.phase = "aborted" if error else "idle"
                self.thread = None

    def stop(self, reason: str) -> bool | None:
        with self.lock:
            thread = self.thread
            if thread is None:
                return None
            if not self.stop_event.is_set():
                self.stop_reason = reason
                self.stop_event.set()
        thread.join(timeout=STOP_TIMEOUT_S)
        return not thread.is_alive()
