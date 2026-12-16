"""Describe camera devices and report what their running relays actually see."""

from pathlib import Path
from typing import Any

CAMERA_PORTS = {
    "obsbot": 8765,
    "camera_1": 8768,
    "camera_2": 8769,
    "realsense": 8770,
    "d405": 8771,
}


def _read_attribute(device: Path, key: str) -> str | None:
    try:
        return (device / key).read_text().strip() or None
    except OSError:
        return None


def _usb_facts(device: Path) -> dict[str, str | None]:
    return {
        "usb_speed_mbps": _read_attribute(device, "speed"),
        "usb_declared_max_power": _read_attribute(device, "bMaxPower"),
        "usb_device_release": _read_attribute(device, "bcdDevice"),
        "usb_runtime_status": _read_attribute(device / "power", "runtime_status"),
    }


def video_device_facts(configured: str, *, sysfs: Path = Path("/sys")) -> dict[str, Any]:
    device = Path(configured)
    if not device.exists():
        return {"detected": False}
    video_node = sysfs / "class/video4linux" / device.resolve().name / "device"
    usb_device = next(
        (parent for parent in video_node.resolve().parents if (parent / "idVendor").is_file()),
        None,
    )
    return {"detected": True, **(_usb_facts(usb_device) if usb_device else {})}


def realsense_usb_facts(serial: str, *, sysfs: Path = Path("/sys")) -> dict[str, str | None]:
    for device in (sysfs / "bus/usb/devices").glob("*"):
        if _read_attribute(device, "serial") == serial:
            return _usb_facts(device)
    return {}


def inventory() -> dict[str, Any]:
    """Enumerate local devices even with the relays stopped, without streaming."""
    from dataclasses import asdict

    from .realsense import bus_diagnosis, list_realsense_devices, scan_usb_realsense

    video_nodes = [
        {
            "node": node.name,
            "name": _read_attribute(node, "name"),
            **video_device_facts(f"/dev/{node.name}"),
        }
        for node in sorted(Path("/sys/class/video4linux").glob("video*"))
    ]
    report: dict[str, Any] = {
        "video_nodes": video_nodes,
        "realsense_usb": [asdict(device) for device in scan_usb_realsense()],
        "realsense": [],
    }
    try:
        report["realsense"] = [
            {**device.to_dict(), **realsense_usb_facts(device.serial or "")}
            for device in list_realsense_devices()
        ]
    except (OSError, RuntimeError, ImportError) as error:
        report["realsense_error"] = str(error)
    diagnosis = bus_diagnosis(len(report["realsense"]))
    if diagnosis:
        report["realsense_diagnosis"] = {"detail": diagnosis[0], "remediation": diagnosis[1]}
    return report


def relay_facts(reply: dict[str, Any]) -> dict[str, Any]:
    from .realsense import firmware_older

    age = reply.get("age_seconds")
    live = reply.get("live") is True and (
        age is None or isinstance(age, (int, float)) and 0 <= age < 2.0
    )
    stream_state = "waiting for fresh frames"
    if live:
        stream_state = "below target" if reply.get("fps_target_met") is False else "live"
    return {
        **reply,
        "live": live,
        "software": "relay online" if "sequence" in reply else "relay unavailable",
        "stream_state": stream_state,
        "firmware_outdated": firmware_older(
            reply.get("firmware"), reply.get("recommended_firmware")
        ),
    }


def camera_summary(camera: dict[str, Any]) -> str:
    parts = [camera["stream_state"], camera.get("software", "relay status unknown")]
    for key, label in (
        ("actual_capture_fps", "capture fps"),
        ("actual_preview_fps", "preview fps"),
        ("requested_preview_fps", "target fps"),
        ("capture_poll_hz", "read polls/s"),
    ):
        value = camera.get(key)
        if isinstance(value, (int, float)):
            parts.append(f"{value:.1f} {label}")
    for key, label in (
        ("driver", "driver"),
        ("firmware", "firmware"),
        ("recommended_firmware", "recommended firmware"),
        ("usb_speed_mbps", "USB Mb/s"),
        ("usb_declared_max_power", "USB declared max power"),
    ):
        if camera.get(key):
            parts.append(f"{label} {camera[key]}")
    if camera.get("detected") is False:
        parts.append("device absent")
    if camera.get("firmware_outdated"):
        parts.append("firmware below SDK recommendation")
    if camera.get("error"):
        parts.append(str(camera["error"]))
    return " · ".join(parts)
