"""Guard the single-joint calibration transaction and encoder frame."""

from __future__ import annotations

import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def tool(monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    return runpy.run_path(str(scripts / "adjust_wrist_calibration.py"))


def test_home_preserves_physical_bounds_and_native_range(tool):
    plan = tool["make_plan"](
        current_offset=553,
        raw_position=2147,
        previous_bounds=(-70.0, 70.0),
        home=True,
    )
    assert plan["homing_offset"] == 100
    assert plan["position"] == 2047
    assert plan["bounds"][0] == pytest.approx(-70.0 + 453 * 360 / 4095)
    assert plan["bounds"][1] == pytest.approx(70.0 + 453 * 360 / 4095)


def test_out_of_range_reading_cannot_be_wrapped_into_a_home(tool):
    with pytest.raises(ValueError, match="represent"):
        tool["make_plan"](
            current_offset=553,
            raw_position=-1606,
            previous_bounds=(-70.0, 70.0),
            home=True,
        )


def test_limits_only_retains_homing_offset_and_checks_position(tool):
    options = dict(current_offset=553, raw_position=2600, previous_bounds=(-70.0, 70.0), home=False)
    plan = tool["make_plan"](**options, limits=(1800, 2300))
    assert plan["homing_offset"] == 553
    assert plan["bounds"] == pytest.approx(tuple((x - 2047.5) * 360 / 4095 for x in (1800, 2300)))
    with pytest.raises(ValueError, match="current position"):
        tool["make_plan"](**options, limits=(500, 1500))


def test_home_and_raw_limits_use_new_encoder_frame(tool):
    plan = tool["make_plan"](
        current_offset=553,
        raw_position=2147,
        previous_bounds=(-70.0, 70.0),
        home=True,
        limits=(1500, 2900),
    )
    assert plan["homing_offset"] == 100
    assert plan["bounds"] == pytest.approx(tuple((x - 2047.5) * 360 / 4095 for x in (1400, 2800)))


def test_gripper_realigns_measured_travel_inside_saved_native_limits(tool):
    plan = tool.get("make_gripper_offset_plan")
    assert plan is not None
    assert plan(199, 799, 1719, 799, 1314, 2836) == {
        "homing_offset": -1116,
        "position": 1915,
        "reported_endpoints": (1315, 2835),
        "raw_endpoints": (199, 1719),
    }
    with pytest.raises(ValueError, match="fit"):
        plan(199, 799, 1800, 799, 1314, 2836)


@pytest.mark.parametrize("joint", ["wrist_roll", "gripper"])
def test_failed_file_write_restores_homing_and_file_bytes(tool, tmp_path, monkeypatch, joint):
    state = {
        "Homing_Offset": 553,
        "Min_Position_Limit": 0,
        "Max_Position_Limit": 4095,
        "Operating_Mode": 0,
        "Lock": 1,
    }
    original = dict(state)
    writes = []

    def write(register, target, value, *, normalize):
        assert target == joint and register in ("Homing_Offset", "Lock")
        assert normalize is False
        writes.append((register, value))
        state[register] = value

    def offset(bus, value, *, joint):
        bus.write("Lock", joint, 0, normalize=False)
        bus.write("Homing_Offset", joint, value, normalize=False)

    suite, native = tmp_path / "suite.json", tmp_path / "native.json"
    for path in (suite, native):
        path.write_bytes(b"old")
    environment = tool["apply_plan"].__globals__
    atomic_write = environment["atomic_write_bytes"]

    def fail_once(path, data, *, mode):
        if path == native and data != b"old":
            raise OSError("disk write failed")
        atomic_write(path, data, mode=mode)

    monkeypatch.setitem(environment, "atomic_write_bytes", fail_once)
    monkeypatch.setitem(environment, "snapshot", lambda _bus, **_kwargs: dict(state))
    monkeypatch.setitem(environment, "settled_position", lambda _bus, **_kwargs: 2047)
    monkeypatch.setitem(environment, "write_offset", offset)
    monkeypatch.setattr(tool["capture"], "torque_off", lambda _bus: None)
    with pytest.raises(OSError, match="disk write failed"):
        tool["apply_plan"](
            SimpleNamespace(write=write),
            None,
            {"homing_offset": 100, "position": 2047, "bounds": (-50, 60)},
            original,
            {suite: (b"old", 0o600), native: (b"old", 0o600)},
            {suite: {"new": "suite"}, native: {"new": "native"}},
            tmp_path,
            joint=joint,
        )
    assert state == original
    assert suite.read_bytes() == native.read_bytes() == b"old"
    assert ("Homing_Offset", 100) in writes and ("Homing_Offset", 553) in writes
