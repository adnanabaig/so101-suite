"""One evaluation trial run on the GPU by ``scripts/gpu_rollout_client.py``.

The eval session (``services/routers/eval.py``) can run its trials in Thor's
CUDA training environment instead of the server's CPU rollout loop. The server
starts the lease client as a child process; the client talks only to this
server's control API (lease, observe, arm, command, heartbeat, release), so
RobotManager stays the only owner of the motor bus, and its SafetyGuard,
watchdog, deadman TTL, E-stop, Halt and Home all apply to every command.

The client ends every run by releasing its lease, which is a Halt: the arm
holds, then Homes on the Halt timer. To stop a trial early this module sends
SIGINT, which the client handles in the same ``finally`` that releases the
lease; only a client that ignores SIGINT for ``grace_s`` is killed, and then
the deadman TTL and the lease watchdog stop the arm.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

# The client's report names these when the trial ran to its end.
COMPLETED = "completed"


@dataclass(frozen=True)
class GpuTrialConfig:
    python: Path
    script: Path
    checkpoint: Path
    api_url: str
    fps: int
    max_seconds: float
    table_snapshot_url: str = "http://127.0.0.1:8770/snapshot.jpg"
    wrist_snapshot_url: str = "http://127.0.0.1:8771/snapshot.jpg"
    max_step_deg: float = 6.0
    n_action_steps: int | None = None
    temporal_ensemble_coeff: float | None = None
    task: str | None = None
    first_chunk_steps: int | None = None
    source: str | None = None
    # Loading LeRobot and warming CUDA before arming takes most of a minute.
    startup_s: float = 180.0
    extra_args: Sequence[str] = field(default_factory=tuple)

    def command(self) -> list[str]:
        argv = [
            str(self.python),
            str(self.script),
            str(self.checkpoint),
            "--execute",
            "--api-url",
            self.api_url,
            "--table-snapshot-url",
            self.table_snapshot_url,
            "--wrist-snapshot-url",
            self.wrist_snapshot_url,
            "--fps",
            f"{self.fps:g}",
            "--max-seconds",
            f"{self.max_seconds:g}",
            "--max-step-deg",
            f"{self.max_step_deg:g}",
            # 0 means "keep the checkpoint's value" to the client.
            "--n-action-steps",
            str(self.n_action_steps or 0),
            "--temporal-ensemble-coeff",
            f"{self.temporal_ensemble_coeff or 0:g}",
        ]
        if self.task:
            argv.extend(["--task", self.task])
        if self.first_chunk_steps is not None:
            argv.extend(["--first-chunk-steps", str(self.first_chunk_steps)])
        if self.source:
            argv.extend(["--source", self.source])
        argv.extend(self.extra_args)
        return argv

    @property
    def wall_limit_s(self) -> float:
        return self.startup_s + self.max_seconds + 10.0


@dataclass(frozen=True)
class GpuTrialOutcome:
    completed: bool
    stop_reason: str
    exit_code: int | None
    duration_s: float
    report: dict[str, Any]
    log_path: str


def parse_report(stdout: str) -> dict[str, Any]:
    """The client's JSON report: the last object that starts a line."""

    for index in range(len(stdout) - 1, -1, -1):
        if stdout[index] == "{" and (index == 0 or stdout[index - 1] == "\n"):
            try:
                value = json.loads(stdout[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
    return {}


class GpuTrial:
    """Start, supervise and stop one client run. Not thread-safe; one owner."""

    def __init__(
        self,
        config: GpuTrialConfig,
        log_dir: Path,
        stem: str,
        *,
        popen: Callable[..., Any] = subprocess.Popen,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self._popen = popen
        self._clock = clock
        self._sleep = sleep
        self.stdout_path = log_dir / f"{stem}.out.json"
        self.log_path = log_dir / f"{stem}.log"
        self._proc: Any = None
        self._files: list[IO[str]] = []
        self._started = 0.0
        self.interrupted = ""

    def start(self) -> None:
        self.stdout_path.parent.mkdir(parents=True, exist_ok=True)
        out = self.stdout_path.open("w", encoding="utf-8")
        self._files = [out]
        env = dict(os.environ)
        # The child must not inherit the server's ROS or venv import paths.
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2])
        env.pop("AMENT_PREFIX_PATH", None)
        env["PYTHONUNBUFFERED"] = "1"
        env["SO101_POLICY_DEVICE"] = "cuda"
        self._started = self._clock()
        try:
            err = self.log_path.open("w", encoding="utf-8")
            self._files.append(err)
            self._proc = self._popen(
                self.config.command(),
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                env=env,
                start_new_session=True,
            )
        except BaseException:
            self._close_files()
            raise

    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def over_time(self) -> bool:
        return self._clock() - self._started > self.config.wall_limit_s

    def interrupt(self, reason: str, grace_s: float = 5.0) -> None:
        """SIGINT (the client releases its lease, a Halt), then kill past ``grace_s``."""

        if not self.interrupted:
            self.interrupted = reason
        proc = self._proc
        if proc is None or proc.poll() is not None:
            return
        proc.send_signal(signal.SIGINT)
        deadline = self._clock() + grace_s
        while proc.poll() is None and self._clock() < deadline:
            self._sleep(0.05)
        if proc.poll() is None:
            proc.kill()
            proc.wait()

    def outcome(self) -> GpuTrialOutcome:
        proc = self._proc
        code = None if proc is None else proc.poll()
        duration = round(self._clock() - self._started, 3)
        self._close_files()
        try:
            report = parse_report(self.stdout_path.read_text(encoding="utf-8"))
        except OSError:
            report = {}
        reason = str(report.get("stop_reason") or "")
        if self.interrupted:
            reason = self.interrupted
        elif not reason:
            reason = f"GPU client exited with code {code} and no report; see {self.log_path}"
        completed = not self.interrupted and code == 0 and reason == COMPLETED
        return GpuTrialOutcome(completed, reason, code, duration, report, str(self.log_path))

    def _close_files(self) -> None:
        for handle in self._files:
            try:
                handle.close()
            except OSError:
                pass
        self._files = []
