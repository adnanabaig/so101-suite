"""Inspect arm encoders or adjust follower wrist roll or gripper with torque off."""

from __future__ import annotations

import argparse
import json
import math
import signal
import sys
import time
from stat import S_IMODE
from urllib.request import Request, urlopen
from uuid import uuid4

from calibrate_wrist_roll import JOINT, capture, snapshot, write_offset

from so101 import JOINT_NAMES
from so101.atomic_io import atomic_write_bytes, atomic_write_json
from so101.bringup.buses import open_feetech_bus
from so101.bringup.standalone import standalone_access
from so101.config import get_settings
from so101.hardware.backend import current_backend
from so101.hardware.lerobot_paths import lerobot_calibration_file
from so101.hardware.safety import DEFAULT_LIMITS
from so101.services.store import persist_standalone_fault

TICK_DEGREES = 360 / 4095
REGISTERS = {
    "Homing_Offset": "homing_offset",
    "Min_Position_Limit": "range_min",
    "Max_Position_Limit": "range_max",
}


def make_plan(*, current_offset, raw_position, previous_bounds, home, limits=None):
    offset = raw_position - 2047 if home else current_offset
    position = raw_position - offset
    if abs(offset) > 2047 or not 0 <= position <= 4095:
        raise ValueError("This pose cannot be represented in the wrist encoder frame.")
    safety_low, safety_high = DEFAULT_LIMITS[JOINT]
    if limits is None:
        delta = (current_offset - offset) * TICK_DEGREES
        low = max(safety_low, previous_bounds[0]) + delta
        high = min(safety_high, previous_bounds[1]) + delta
        if not -180 <= low < high <= 180:
            raise ValueError("Old physical limits do not fit the new frame. Measure fresh limits.")
    else:
        first, last = (limit - offset if home else limit for limit in limits)
        if not 0 <= first < last <= 4095 or last - first < 100:
            raise ValueError(
                "Limits must span at least 100 ticks inside 0..4095 in the target frame."
            )
        low, high = ((tick - 2047.5) * TICK_DEGREES for tick in (first, last))
    lower, upper = max(safety_low, low), min(safety_high, high)
    if not lower < upper or not lower <= (position - 2047.5) * TICK_DEGREES <= upper:
        raise ValueError("The current position must be inside the new effective limits.")
    return {"homing_offset": offset, "position": position, "bounds": (low, high)}


def make_gripper_offset_plan(pinch, midpoint, wide_open, raw_position, low, high):
    if not pinch < midpoint < wide_open or wide_open - pinch < 100:
        raise ValueError("Need ordered pinch, midpoint and wide-open readings spanning 100 ticks.")
    offset = round((pinch + wide_open - low - high) / 2)
    first, last = pinch - offset, wide_open - offset
    if abs(offset) > 2047 or not 0 <= low <= first < last <= high <= 4095:
        raise ValueError("Measured gripper endpoints do not fit the saved native limits.")
    if not pinch <= raw_position <= wide_open:
        raise ValueError("The live gripper position must be inside the measured jaw travel.")
    return {
        "homing_offset": offset,
        "position": raw_position - offset,
        "reported_endpoints": (first, last),
        "raw_endpoints": (pinch, wide_open),
    }


def inspect(port, arm):
    url = f"http://127.0.0.1:{port}/api/preflight/bus?arm={arm}"
    with urlopen(Request(url, method="POST"), timeout=20) as response:
        result = json.load(response)
    if result["backend"] != "real" or result["bus_access"] != "opened":
        raise RuntimeError(result.get("bus_access_detail") or "The real bus is unavailable.")
    bus = result["buses"][arm]
    positions = bus["position_samples"]
    values = bus["registers"]
    print(f"{arm}: raw absolute = reported position + homing offset (ticks, no wrap)")
    print("ID  Joint               Raw absolute  Reported  Native min  Native max  Offset  Torque")
    incomplete = False
    for number, joint in enumerate(JOINT_NAMES, 1):
        present = positions[-1].get(joint) if positions else None
        offset, low, high = (values.get(register, {}).get(joint) for register in REGISTERS)
        torque = values.get("Torque_Enable", {}).get(joint)
        raw = None if present is None or offset is None else present + offset
        fields = (raw, present, low, high, offset, torque)
        incomplete |= any(field is None for field in fields)
        formatted = [str(field) if field is not None else "unknown" for field in fields]
        print(
            f"{number:<3} {joint:<19} "
            + " ".join(
                item.rjust(width)
                for item, width in zip(formatted, (12, 9, 11, 11, 7, 7), strict=True)
            )
        )
    if incomplete:
        raise RuntimeError("Some motor registers could not be read.")


def settled_position(bus, *, joint=JOINT):
    points = []
    for _ in range(3):
        capture.torque_off(bus)
        direct = int(bus.read("Present_Position", joint, normalize=False))
        synced = int(bus.sync_read("Present_Position", [joint], normalize=False)[joint])
        points.extend((direct, synced))
        time.sleep(0.05)
    if max(points) - min(points) > 3:
        raise RuntimeError(f"{joint} must stay still while its position is read.")
    return round(sum(points) / len(points))


def apply_plan(bus, settings, plan, before, files, payloads, evidence, *, joint=JOINT):
    report = evidence / "change.json"
    atomic_write_json(report, {"state": "pending", "before": before, "plan": plan})
    change_offset = plan["homing_offset"] != before["Homing_Offset"]
    offset_attempted = False
    attempted = []
    try:
        capture.torque_off(bus)
        if change_offset:
            offset_attempted = True
            write_offset(bus, plan["homing_offset"], joint=joint)
            bus.write("Lock", joint, before["Lock"], normalize=False)
        expected = {**before, "Homing_Offset": plan["homing_offset"]}
        if (
            snapshot(bus, joint=joint) != expected
            or abs(settled_position(bus, joint=joint) - plan["position"]) > 3
        ):
            raise RuntimeError(f"{joint} position or register verification failed.")
        for path, payload in payloads.items():
            attempted.append(path)
            atomic_write_bytes(
                path, (json.dumps(payload, indent=2) + "\n").encode(), mode=files[path][1]
            )
            if json.loads(path.read_bytes()) != payload:
                raise RuntimeError(f"Calibration file read-back failed: {path}")
        capture.torque_off(bus)
        atomic_write_json(
            report, {"state": "verified", "before": before, "after": expected, "plan": plan}
        )
    except BaseException as exc:
        errors = []
        torque_unconfirmed = False
        try:
            capture.torque_off(bus)
        except Exception as error:
            torque_unconfirmed = True
            errors.append(str(error))
        if offset_attempted and not torque_unconfirmed:
            try:
                if snapshot(bus, joint=joint) != before:
                    write_offset(bus, before["Homing_Offset"], joint=joint)
                    bus.write("Lock", joint, before["Lock"], normalize=False)
                if snapshot(bus, joint=joint) != before:
                    raise RuntimeError(f"Original {joint} registers did not read back.")
            except Exception as error:
                errors.append(str(error))
        for path in reversed(attempted):
            try:
                original, mode = files[path]
                atomic_write_bytes(path, original, mode=mode)
                if path.read_bytes() != original:
                    raise RuntimeError(f"Original file did not read back: {path}")
            except Exception as error:
                errors.append(str(error))
        if errors:
            persist_standalone_fault(
                settings,
                RuntimeError(f"{joint} rollback failed: {errors}"),
                device_name="follower",
                torque_unconfirmed=torque_unconfirmed,
                energized=False,
            )
        atomic_write_json(
            report,
            {
                "state": "rollback_failed" if errors else "rolled_back",
                "error": str(exc),
                "rollback_errors": errors,
                "before": before,
                "plan": plan,
            },
        )
        raise


def adjust(args, settings):
    if current_backend(settings) != "real" or not sys.stdin.isatty():
        raise RuntimeError("Use an interactive terminal on the real robot host.")
    print(
        "Stop the dashboard, support the arm, clear pinch points, "
        "and keep the physical cutoff reachable."
    )
    gripper = args.command == "gripper-offset"
    joint = "gripper" if gripper else JOINT
    motor_id = JOINT_NAMES.index(joint) + 1
    if args.command == "home":
        print(
            "Place wrist roll at its physical neutral. "
            "Keep the cable slack and hold the wrist still."
        )
    if gripper:
        print("Set the jaws somewhere inside the measured travel and hold them still.")
    if input("Type READY to confirm the physical setup and torque off: ").strip() != "READY":
        raise RuntimeError("Setup not confirmed.")
    native_path = lerobot_calibration_file("follower", settings.follower_id)
    suite_path = settings.data_dir / "calibration_follower.json"
    with standalone_access(f"follower {joint} calibration adjustment", settings=settings):
        bus = open_feetech_bus(settings.follower_port, baudrate=settings.baudrate)
        try:
            capture.torque_off(bus)
            if int(bus.read("ID", joint, normalize=False)) != motor_id:
                raise RuntimeError(f"{joint} did not answer as motor ID {motor_id}.")
            files = {
                path: (path.read_bytes(), S_IMODE(path.stat().st_mode))
                for path in (native_path, suite_path)
            }
            native, suite = (json.loads(files[path][0]) for path in (native_path, suite_path))
            if (
                set(native) != set(JOINT_NAMES)
                or set(suite["joints"]) != set(JOINT_NAMES)
                or suite.get("arm") != "follower"
                or suite.get("device_id") != settings.follower_id
                or suite.get("port") != settings.follower_port
                or suite.get("backend") != "lerobot"
            ):
                raise ValueError("A matching six-joint follower calibration is required.")
            before = snapshot(bus, joint=joint)
            native_joint = native[joint]
            native_limits = (native_joint["range_min"], native_joint["range_max"])
            if (
                native_joint["id"] != motor_id
                or before["Operating_Mode"] != 0
                or (not gripper and native_limits != (0, 4095))
                or any(
                    before[register] != native_joint[field] for register, field in REGISTERS.items()
                )
            ):
                raise ValueError(f"Motor {motor_id} must match the installed position calibration.")
            raw = settled_position(bus, joint=joint) + before["Homing_Offset"]
            payloads = {}
            if gripper:
                plan = make_gripper_offset_plan(*args.readings, raw, *native_limits)
                first, last = plan["reported_endpoints"]
                print(
                    f"Motor 6 offset {before['Homing_Offset']} → {plan['homing_offset']}. "
                    f"Pinch/open would report {first}..{last}. "
                    f"Native limits stay {native_limits[0]}..{native_limits[1]}."
                )
            else:
                bounds = suite["joints"][joint]
                old_bounds = (float(bounds["min"]), float(bounds["max"]))
                if (
                    not all(math.isfinite(bound) for bound in old_bounds)
                    or old_bounds[0] >= old_bounds[1]
                ):
                    raise ValueError("Stored wrist bounds are invalid.")
                print(f"Current absolute wrist reading: {raw} ticks", flush=True)
                home = args.command == "home"
                plan = make_plan(
                    current_offset=before["Homing_Offset"],
                    raw_position=raw,
                    previous_bounds=old_bounds,
                    home=home,
                    limits=args.raw_limits if home else args.limits,
                )
                low, high = plan["bounds"]
                print(
                    f"Motor 5 offset {before['Homing_Offset']} → {plan['homing_offset']}. "
                    f"Software limits {low:.2f}° to {high:.2f}°. Native limits stay 0–4095."
                )
                payloads[suite_path] = suite
                suite["joints"][joint] = {"min": low, "max": high, "offset": (low + high) / 2}
            if not args.apply:
                print("Preview. Use --apply to save this change.")
                return
            if input("Type APPLY to save this calibration: ").strip() != "APPLY":
                raise RuntimeError("Change cancelled.")
            if (
                snapshot(bus, joint=joint) != before
                or abs(settled_position(bus, joint=joint) + before["Homing_Offset"] - raw) > 3
                or any(path.read_bytes() != previous[0] for path, previous in files.items())
            ):
                raise RuntimeError(f"{joint} position or calibration changed during review.")
            name = "gripper" if gripper else "wrist"
            evidence = settings.data_dir / f"{name}_calibration_adjustments" / uuid4().hex
            evidence.mkdir(parents=True, mode=0o700)
            for label, path in (("native", native_path), ("suite", suite_path)):
                atomic_write_bytes(evidence / f"previous_{label}.json", files[path][0], mode=0o600)
            if plan["homing_offset"] != native_joint["homing_offset"]:
                native_joint["homing_offset"] = plan["homing_offset"]
                payloads[native_path] = native
            print(f"Calibration evidence: {evidence}", flush=True)
            apply_plan(bus, settings, plan, before, files, payloads, evidence, joint=joint)
        finally:
            bus.disconnect(disable_torque=False)
    print(
        "Calibration verified with torque off. Check the saved rest pose "
        "and rerun preflight before arming."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    reader = commands.add_parser(
        "inspect", help="Read all six joints through the running dashboard"
    )
    reader.add_argument("--arm", choices=("follower", "leader"), default="follower")
    reader.add_argument("--api-port", type=int, default=8000)
    home = commands.add_parser("home", help="Set the wrist zero from a manually held neutral")
    home.add_argument(
        "--raw-limits",
        nargs=2,
        type=int,
        metavar=("MIN", "MAX"),
        help="Optional measured endpoints in raw absolute ticks",
    )
    limits = commands.add_parser("limits", help="Set wrist software limits and preserve the offset")
    limits.add_argument(
        "limits",
        nargs=2,
        type=int,
        metavar="TICKS",
        help="Minimum and maximum in the current reported encoder frame",
    )
    gripper = commands.add_parser(
        "gripper-offset", help="Align measured jaw travel to motor 6 limits"
    )
    gripper.add_argument(
        "readings",
        nargs=3,
        type=int,
        metavar="RAW",
        help="Pinch, midpoint and wide-open readings in raw ticks",
    )
    for command in (home, limits, gripper):
        command.add_argument(
            "--apply", action="store_true", help="Save after showing the proposed change"
        )
    args = parser.parse_args()

    def cancel(signum, _frame):
        raise RuntimeError(f"Interrupted by signal {signum}.")

    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, cancel)
    try:
        if args.command == "inspect":
            inspect(args.api_port, args.arm)
        else:
            adjust(args, get_settings())
    except (Exception, KeyboardInterrupt) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
