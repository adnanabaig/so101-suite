"""Foreground Suite lifecycle: Ctrl+C Halts; a second Ctrl+C E-stops."""

from __future__ import annotations

import argparse
import fcntl
import importlib.util
import json
import queue
import signal
import subprocess
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("service_suite", ROOT / "scripts/service_suite.py")
assert SPEC and SPEC.loader
suite = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(suite)
AUXILIARY = tuple(unit for unit in suite.UNITS if unit != "so101-motor.service")


def post_stop(kind: str) -> None:
    request = urllib.request.Request(
        f"http://127.0.0.1:8000/api/robot/{kind}",
        method="POST",
        data=json.dumps({"reason": "foreground session interrupt"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        reply = json.load(response)
    if reply.get("ok") is not True:
        raise RuntimeError(f"{kind} was not acknowledged")


def report_hardware_preflight(shutdown: Shutdown) -> None:
    request = urllib.request.Request(
        "http://127.0.0.1:8000/api/preflight",
        method="POST",
        data=b"{}",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            report = json.load(response)
        if report.get("backend") != "real" or report.get("rehearsal") is not False:
            raise RuntimeError("expected a real hardware report")
        verdict, checks = report["overall"], report["checks"]
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
        if not shutdown.requested.is_set():
            print(f"Hardware preflight unavailable · {error}", flush=True)
        return
    if shutdown.requested.is_set():
        return
    print(f"Hardware preflight · {verdict}", flush=True)
    for check in checks:
        if check["status"] in ("fail", "warn") or (
            check["status"] == "skip" and check.get("blocking", True)
        ):
            arm = f" ({check['arm']})" if check.get("arm") else ""
            print(f"  {check['title']}{arm} · {check['message']}", flush=True)


def force_units(units) -> None:
    subprocess.run(
        ["systemctl", "--user", "stop", "--no-block", *units],
        check=False,
        start_new_session=True,
    )
    subprocess.run(
        ["systemctl", "--user", "kill", "--signal=SIGKILL", *units],
        check=False,
        start_new_session=True,
    )


class Shutdown:
    def __init__(self):
        self.stage = 0
        self.lock = threading.RLock()
        self.requested = threading.Event()
        self.halt_done = threading.Event()
        self.estop_done = threading.Event()
        self.motor_off = threading.Event()
        self.last_emergency = 0.0
        self.signals: queue.SimpleQueue[int | None] = queue.SimpleQueue()
        self.closed = False

    def enqueue_signal(self, signum, frame=None) -> None:
        self.signals.put(signum)

    def dispatch_signals(self) -> None:
        while True:
            number = self.signals.get()
            if number is None:
                return
            if not self.closed:
                self.interrupt(number)

    def interrupt(self, signum=None, frame=None) -> None:
        with self.lock:
            if self.motor_off.is_set():
                return
            previous = self.stage
            self.stage = min(2, self.stage + 1)
            current = self.stage
        self.requested.set()
        if current == 1:
            print(
                "\nHALT requested: holding torque, then the existing rest/off timer applies. "
                "Press Ctrl+C again for E-stop / forced worker shutdown.",
                flush=True,
            )
            threading.Thread(target=self.halt, daemon=True).start()
        elif previous < 2:
            print(
                "\nE-STOP requested: torque cut can let the arm drop. "
                "Force-stopping camera/recording workers.",
                flush=True,
            )
            threading.Thread(target=self.emergency, daemon=True).start()
            threading.Thread(target=self.force_workers, daemon=True).start()

    def force_workers(self) -> None:
        force_units(AUXILIARY)

    def halt(self) -> None:
        try:
            post_stop("halt")
            self.halt_done.set()
        except Exception as error:
            print(f"Halt not confirmed: {error}. Requesting E-stop.", flush=True)
            if self.stage < 2:
                self.interrupt()

    def emergency(self) -> None:
        self.last_emergency = time.monotonic()
        try:
            post_stop("estop")
            self.estop_done.set()
        except Exception as error:
            print(
                f"E-stop torque-off NOT CONFIRMED: {error}. "
                "Use the physical power cutoff. Motor service stays alive to finish the stop.",
                flush=True,
            )

    def safe_to_stop_motor(self) -> bool:
        try:
            state = suite.fetch("http://127.0.0.1:8000/api/robot/status")
        except Exception:
            return False
        if state.get("torque_state") != "off" or state.get("torque_unconfirmed", True):
            return False
        if self.stage == 2:
            return self.estop_done.is_set() or state.get("estopped") is True
        return self.halt_done.is_set()

    def finish(self) -> None:
        while True:
            with self.lock:
                stage = self.stage
            if stage == 2 and not self.estop_done.is_set():
                if time.monotonic() - self.last_emergency > 5:
                    self.emergency()
            if self.safe_to_stop_motor():
                with self.lock:
                    if self.stage != stage:
                        continue
                    self.motor_off.set()
                if stage == 2:
                    force_units(suite.UNITS)
                break
            time.sleep(0.2)
        subprocess.run(
            ["systemctl", "--user", "stop", "so101-suite.target", *suite.UNITS],
            check=True,
            start_new_session=True,
        )
        print("Suite stopped. Cameras, simulation publisher and recorder are off.", flush=True)


def run(open_browser: bool) -> None:
    folder = ROOT / ".artifacts/run"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "suite-session.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("A foreground Suite session is already running") from None
        shutdown = Shutdown()
        threading.Thread(target=shutdown.dispatch_signals, daemon=True).start()
        old = {
            number: signal.signal(number, shutdown.enqueue_signal)
            for number in (signal.SIGINT, signal.SIGTERM)
        }
        started = False
        try:
            suite.require_idle_restart()
            if shutdown.requested.is_set():
                return
            started = True
            print("Starting SO-101 services · motion requires operator arming.", flush=True)
            try:
                suite.start_services()
            except subprocess.CalledProcessError as error:
                print(
                    f"Systemd startup returned exit {error.returncode}. Checking unit status.",
                    flush=True,
                )
            previous_blockers = None
            previous_units: dict[str, str] = {}
            previous_cameras: dict[str, str] = {}
            api_seen_at = None
            preflight = None
            preflight_with_services = False
            while not shutdown.requested.is_set():
                report = suite.status()
                if shutdown.requested.is_set():
                    break
                api_ready = report.get("motor", {}).get("backend") == "real"
                services_ready = report["startup_ready"]
                if api_ready and api_seen_at is None:
                    api_seen_at = time.monotonic()
                    print("Motor API online · operator dashboard available.", flush=True)
                    if open_browser:
                        webbrowser.open(f"http://127.0.0.1:8000/operate?refresh={time.time_ns()}")
                initial_preflight_due = (
                    preflight is None
                    and api_seen_at is not None
                    and time.monotonic() - api_seen_at >= 5
                )
                ready_preflight_due = (
                    services_ready
                    and not preflight_with_services
                    and (preflight is None or not preflight.is_alive())
                )
                if api_ready and (initial_preflight_due or ready_preflight_due):
                    preflight_with_services = services_ready
                    print("Checking hardware power, firmware and preflight.", flush=True)
                    preflight = threading.Thread(
                        target=report_hardware_preflight, args=(shutdown,), daemon=True
                    )
                    preflight.start()
                for unit, item in report.get("services", {}).items():
                    state = item["state"] or "unknown"
                    if previous_units.get(unit) == state:
                        continue
                    previous_units[unit] = state
                    print(f"{unit} · {state}", flush=True)
                    if state == "failed":
                        for message in suite.recent_unit_faults(unit):
                            print(f"  {message}", flush=True)
                for name in suite.CAMERA_PORTS:
                    if name not in report:
                        continue
                    camera = report[name]
                    state = camera["stream_state"]
                    if previous_cameras.get(name) != state:
                        previous_cameras[name] = state
                        print(f"{name} · {suite.camera_summary(camera)}", flush=True)
                blockers = tuple(report.get("startup_blockers", ()))
                if blockers != previous_blockers:
                    previous_blockers = blockers
                    if services_ready:
                        print(
                            "Suite running: http://127.0.0.1:8000/operate\n"
                            "Ctrl+C: Halt and safe shutdown. Ctrl+C again: E-stop / force workers.",
                            flush=True,
                        )
                    else:
                        print(f"Services blocked · {' · '.join(blockers)}", flush=True)
                shutdown.requested.wait(2.0 if services_ready else 0.5)
        finally:
            try:
                if started or shutdown.requested.is_set():
                    if not shutdown.requested.is_set():
                        shutdown.interrupt()
                    shutdown.finish()
            finally:
                shutdown.closed = True
                for number, handler in old.items():
                    signal.signal(number, handler)
                shutdown.signals.put(None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open", action="store_true", help="Open the Operate dashboard")
    args = parser.parse_args()
    run(args.open)


if __name__ == "__main__":
    main()
