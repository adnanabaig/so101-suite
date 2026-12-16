#!/usr/bin/env python3
"""Install a staged Thor build while the real services are stopped."""

import argparse
import fcntl
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

UNITS = (
    "so101-thor.service",
    "so101-thor-recording.service",
    "so101-thor-table.service",
    "so101-thor-wrist.service",
)
PAYLOAD = (
    "scripts/record_mcap.py",
    "scripts/foxglove_viewer.py",
    "scripts/roboselect.py",
    "src/so101/services/routers/mcap.py",
    "src/so101/simulation/policy.py",
    "frontend/dist",
)
STATE = "so101-installed-build.json"
FULL_SOFTWARE = (
    "LICENSE",
    "README.md",
    "frontend",
    "hardware",
    "hatch_build.py",
    "pyproject.toml",
    "scripts",
    "src",
)
RUNTIME_DATA = ("data", "datasets", "outputs")
FULL_UNITS = (*UNITS, "so101-video-preview.service", "so101-thor-sim.service")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checksums(root):
    files = sorted(root.rglob("*"))
    if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in files):
        raise ValueError("Only regular files and directories are supported.")
    return {str(p.relative_to(root)): sha256(p) for p in files if p.is_file()}


def unit_state(unit):
    return subprocess.check_output(
        ["systemctl", "--user", "show", unit, "-p", "ActiveState", "--value"],
        text=True,
    ).strip()


def require_stopped(units=UNITS):
    for unit in units:
        state = unit_state(unit)
        if state != "inactive":
            raise RuntimeError(f"{unit} is {state}. Finish the session and stop the stack first.")


def read_status(path):
    try:
        with urlopen(f"http://127.0.0.1:8000{path}", timeout=3) as response:
            return json.load(response)
    except (OSError, ValueError) as error:
        raise RuntimeError(f"Could not check GET {path}: {error}") from error


def stop_services():
    print("Checking SO-101 service state before shutdown", flush=True)
    states = {unit: unit_state(unit) for unit in FULL_UNITS}
    if all(state == "inactive" for state in states.values()):
        print("SO-101 services are already stopped.", flush=True)
        return
    unsettled = [
        f"{unit} ({state})" for unit, state in states.items() if state not in {"active", "inactive"}
    ]
    if unsettled:
        raise RuntimeError("Check service state: " + ", ".join(unsettled))
    motor, recorder = UNITS[:2]
    if states[motor] == "active":
        print("Checking robot idle state, torque off, and recorder finalization", flush=True)
        robot = read_status("/api/robot/status")
        control = read_status("/api/control/state")
        capture = read_status("/api/mcap/status")
        recording = capture["recorder"]
        checks = [
            (robot["mode"] != "idle", f"robot mode is {robot['mode']}"),
            (robot["torque_state"] != "off", f"torque state is {robot['torque_state']}"),
            (robot["torque_unconfirmed"] is not False, "torque off is unconfirmed"),
            (robot["stop_state"] != "none", f"robot stop state is {robot['stop_state']}"),
            (robot["operation_owner"] is not None, "robot operation is active"),
            (robot["estopped"] is not False, "E-stop is latched"),
            (robot["fault"] is not None, f"robot fault: {robot['fault']}"),
            (control["armed"] is not False, "robot is armed"),
            (control["lease"] is not None, "control lease is active"),
            (capture["active"] is not None, "MCAP episode is active"),
        ]
        if states[recorder] == "active":
            checks.extend(
                (
                    (recording["fresh"] is not True, "recorder status is stale"),
                    (
                        recording["active"] is not False or recording["recording"] is not False,
                        "MCAP recorder has an open capture",
                    ),
                )
            )
        blockers = [message for blocked, message in checks if blocked]
        if blockers:
            raise RuntimeError(
                "Finish recording and wait for idle, disarmed and confirmed torque off."
                + " Blocked by "
                + "; ".join(blockers)
            )
    elif states[recorder] == "active":
        raise RuntimeError("The recorder is running without an observable motor service.")
    active = [unit for unit, state in states.items() if state == "active"]
    print(f"Stopping {', '.join(active)}", flush=True)
    journal = ["journalctl", "--user", "--follow", "--lines=0", "--no-pager", "--output=short-iso"]
    for unit in active:
        journal.extend(("--user-unit", unit))
    with subprocess.Popen(journal) as follower:
        try:
            subprocess.run(["systemctl", "--user", "stop", *active], check=True)
        finally:
            follower.terminate()
    require_stopped(FULL_UNITS)
    print("SO-101 services are stopped.", flush=True)


def install_clean(build, runtime, manifest):
    source = build / "payload"
    print(f"Verifying staged build {build.name} payload", flush=True)
    if set(p.name for p in source.iterdir()) != set(FULL_SOFTWARE):
        raise ValueError("The clean build has unexpected or missing software directories.")
    payload = checksums(source)
    if payload != manifest["payload_sha256"]:
        raise ValueError("The staged payload failed checksum verification.")
    baseline = manifest["base_sha256"]
    expected = set(PAYLOAD) - {"frontend/dist"} | {"frontend/dist/so101-ui-stamp.json"}
    print("Verifying installed baseline", flush=True)
    if baseline.keys() != expected:
        raise ValueError("The manifest does not list the expected baseline checksums.")
    for name, digest in baseline.items():
        if sha256(runtime / name) != digest:
            raise ValueError(f"Installed baseline differs at {name}. No files changed.")
    names = set(p.name for p in runtime.iterdir())
    unknown = names - set(FULL_SOFTWARE) - set(RUNTIME_DATA) - {STATE}
    if unknown:
        print(
            f"Moving unrecognized paths to the previous-build backup: {', '.join(sorted(unknown))}",
            flush=True,
        )
    transaction = Path(tempfile.mkdtemp(prefix=f"before-build-{build.name}-", dir=runtime.parent))
    staged, backup = transaction / "staged", transaction / "backup"
    staged.mkdir()
    for item in sorted(source.iterdir()):
        print(f"Staging {item.name}", flush=True)
        target = staged / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)
    print("Verifying staged copy before replacing the installed software", flush=True)
    if checksums(staged) != payload:
        raise ValueError("Copied build failed checksum verification.")
    (staged / STATE).write_text(json.dumps(manifest, indent=2) + "\n")
    stop_services()
    print(f"Moving the previous software installation to {backup}", flush=True)
    runtime.rename(backup)
    preserved = []
    try:
        for name in RUNTIME_DATA:
            if (backup / name).exists():
                print(f"Preserving {name}", flush=True)
                (backup / name).rename(staged / name)
                preserved.append(name)
        print(f"Installing the freshly staged build {build.name}", flush=True)
        staged.rename(runtime)
    except BaseException:
        print("Install interrupted. Restoring the previous software.", flush=True)
        for name in reversed(preserved):
            (staged / name).rename(backup / name)
        backup.rename(runtime)
        raise
    print(f"Build {build.name} installed. Previous software saved in {backup}.", flush=True)
    print("Services remain stopped. Select the model with sudo roboselect base -m 02.", flush=True)


def install(build, runtime):
    print(f"Reading staged Build {build.name} manifest at {build / 'manifest.json'}", flush=True)
    manifest = json.loads((build / "manifest.json").read_text())
    if manifest["build"] != build.name:
        raise ValueError("The staged directory and manifest build numbers differ.")
    if manifest.get("layout") == "clean":
        install_clean(build, runtime, manifest)
        return
    source = build / "payload"
    print(f"Verifying staged build {build.name} payload", flush=True)
    payload = checksums(source)
    if payload != manifest["payload_sha256"] or any(
        name not in PAYLOAD and not name.startswith("frontend/dist/") for name in payload
    ):
        raise ValueError("The staged payload failed checksum verification.")
    base_files = {name for name in PAYLOAD if name != "frontend/dist"}
    base_files.add("frontend/dist/so101-ui-stamp.json")
    if set(manifest["base_sha256"]) != base_files:
        raise ValueError("The manifest is missing an expected baseline checksum.")
    print("Verifying installed baseline", flush=True)
    for name, digest in manifest["base_sha256"].items():
        if sha256(runtime / name) != digest:
            raise ValueError(f"Installed baseline differs at {name}. No files changed.")
    print("Checking that SO-101 services are stopped", flush=True)
    require_stopped()
    marker = runtime / STATE
    if marker.exists() and json.loads(marker.read_text()).get("build") == build.name:
        raise ValueError(f"Build {build.name} is already installed.")

    transaction = Path(tempfile.mkdtemp(prefix=f"before-build-{build.name}-", dir=runtime.parent))
    staged = transaction / "staged"
    backup = transaction / "backup"
    staged.mkdir()
    backup.mkdir()
    for name in PAYLOAD:
        print(f"Staging {name}", flush=True)
        origin, destination = source / name, staged / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if origin.is_dir():
            shutil.copytree(origin, destination)
        else:
            shutil.copy2(origin, destination)
    print("Verifying staged copy before replacing the installed software", flush=True)
    if checksums(staged) != payload:
        raise ValueError("Copied build failed checksum verification.")
    (staged / STATE).write_text(json.dumps(manifest, indent=2) + "\n")
    require_stopped()
    moved = []
    try:
        for name in (*PAYLOAD, STATE):
            target, saved = runtime / name, backup / name
            print(f"Installing {name}", flush=True)
            saved.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                target.rename(saved)
            moved.append(name)
            (staged / name).rename(target)
        require_stopped()
    except BaseException:
        print("Install interrupted. Restoring the previous software.", flush=True)
        for name in reversed(moved):
            target, saved = runtime / name, backup / name
            if target.exists():
                target.rename(staged / name)
            if saved.exists():
                saved.rename(target)
        raise
    print(f"Build {build.name} installed. Previous files saved in {backup}.", flush=True)
    print("Services remain stopped. Select the model with sudo roboselect base -m 02.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build"])
    parser.add_argument("number", help="Four-digit staged build number")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]{4}", args.number):
        parser.error("build number must have four digits")
    home = Path.home()
    runtime = home / "so101-thor-smoke/g15-runtime"
    try:
        print(f"Checking release lock for Build {args.number}", flush=True)
        with (runtime.parent / ".release.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            install(home / ".local/share/so101/builds" / args.number, runtime)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Build {args.number} install stopped: {error}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
