import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

from so101.hardware.rig_models import BASE_MODELS

tool = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/roboselect.py"))


def test_model_selects_only_expected_realsense_model():
    devices = [
        SimpleNamespace(name="Intel RealSense D435I", serial="table"),
        SimpleNamespace(name="Intel RealSense D405", serial="wrist"),
    ]
    model = BASE_MODELS["02"]
    assert tool["select_camera"](model.table, None, realsense=devices) == "realsense:table"
    assert tool["select_camera"](model.wrist, None, realsense=devices) == "realsense:wrist"
    with pytest.raises(ValueError, match="Expected one D405"):
        tool["select_camera"](model.wrist, None, realsense=devices[:1])


def test_usb_discovery_failure_identifies_stage_and_preserves_driver_error(
    tmp_path, monkeypatch, capsys
):
    main = tool["main"]
    env = main.__globals__
    monkeypatch.setattr(
        env["sys"],
        "argv",
        ["roboselect", "--runtime", str(tmp_path / "runtime"), "base", "-m", "02"],
    )
    monkeypatch.setitem(env, "require_idle", lambda: None)
    monkeypatch.setitem(env, "get_settings", lambda: SimpleNamespace(camera_specs=[]))

    def fail():
        raise RuntimeError("get_xu(...). xioctl(UVCIOC_CTRL_QUERY) failed: Protocol error")

    monkeypatch.setitem(env, "list_realsense_devices", fail)
    with pytest.raises(SystemExit, match="1"):
        main()
    captured = capsys.readouterr()
    assert "Checking robot and recorder are idle" in captured.out
    assert "Discovering table camera (D435i)" in captured.out
    assert "roboselect Model 02: Table camera discovery (D435i)" in captured.err
    assert "any connected RealSense can fail the scan" in captured.err
    assert "journalctl -k -b" in captured.err
    assert "UVCIOC_CTRL_QUERY" in captured.err


def test_wait_prints_changed_blockers_and_reports_the_failing_wrist(monkeypatch, capsys):
    wait = tool["wait_for_model"]
    env = wait.__globals__
    states = {
        "robot_model": "02",
        "task_views": {"table": "realsense", "wrist": "d405"},
        "recorder": {"ready": True},
        "cameras": {
            "realsense": {"live": True},
            "d405": {"live": False, "error": "No frames received"},
        },
    }
    monkeypatch.setitem(env, "api", lambda path: states)
    monkeypatch.setattr(env["time"], "sleep", lambda seconds: None)
    with pytest.raises(RuntimeError, match=r"Wrist camera \(D405, so101-thor-wrist.service\)"):
        wait("02")
    output = capsys.readouterr().out
    assert output.count("Waiting for readiness") == 1
    assert "No frames received" in output
    assert "Table camera" not in output


def test_stock_wrist_requires_an_unambiguous_icSpring_stream(tmp_path):
    usb = [tmp_path / f"usb-icSpring_icspring_camera_{index}-video-index0" for index in (1, 2)]
    for path in usb:
        path.touch()
    (tmp_path / "usb-icSpring_icspring_camera-video-index1").touch()
    selector = tool["select_camera"]
    slot = BASE_MODELS["01"].wrist
    with pytest.raises(ValueError, match="found 2"):
        selector(slot, None, by_id=tmp_path)
    assert selector(slot, str(usb[1]), by_id=tmp_path) == str(usb[1])


def test_model_02_d405_records_jpeg_to_keep_the_capture_loop_responsive(monkeypatch):
    from unittest.mock import Mock

    run_relay = tool["run_relay"]
    environment = run_relay.__globals__
    monkeypatch.setitem(environment, "camera_source", lambda *args: "realsense:wrist")
    execute = Mock()
    monkeypatch.setattr(environment["os"], "execv", execute)
    run_relay("wrist", SimpleNamespace(robot_model="02"))

    command = execute.call_args.args[1]
    assert command[command.index("--jpeg-quality") + 1] == "95"
    assert "--lossless-recording" not in command


def test_success_prints_dashboard_urls(tmp_path, monkeypatch, capsys):
    (tmp_path / "suite.env").write_text("")
    (tmp_path / "mcap-storage.json").write_text("{}")
    select_model = tool["select_model"]
    environment = select_model.__globals__
    monkeypatch.setitem(environment, "require_idle", lambda: None)
    monkeypatch.setitem(environment, "camera_source", lambda role, *_: role)
    monkeypatch.setitem(environment, "unit_state", lambda _unit: "inactive")
    monkeypatch.setitem(environment, "wait_for_model", lambda _model: None)
    monkeypatch.setattr(environment["subprocess"], "run", lambda *_args, **_kwargs: None)

    select_model("01", tmp_path, SimpleNamespace(follower_id="follower"))

    output = capsys.readouterr().out
    assert "http://127.0.0.1:8000/operate" in output
    assert "http://127.0.0.1:18000/operate" in output
    assert "SSH tunnel" in output


@pytest.mark.parametrize(
    ("model_id", "old_follower_id", "gripper", "follower_id", "data_dir"),
    [
        ("02", "follower-m02", "stock", "follower", "data"),
        ("03", "follower", "Norma", "follower-m02", "data-model-02"),
    ],
)
def test_d405_models_keep_the_calibration_for_their_gripper(
    tmp_path, monkeypatch, model_id, old_follower_id, gripper, follower_id, data_dir
):
    from so101.config import Settings
    from so101.services.mcap_sessions import task_camera_views

    (tmp_path / "suite.env").write_text("")
    (tmp_path / "mcap-storage.json").write_text("{}")
    select_model = tool["select_model"]
    environment = select_model.__globals__
    monkeypatch.setitem(environment, "require_idle", lambda: None)
    monkeypatch.setitem(environment, "camera_source", lambda role, *_: f"realsense:{role}")
    monkeypatch.setitem(environment, "unit_state", lambda _: "inactive")
    monkeypatch.setitem(environment, "wait_for_model", lambda _: None)
    monkeypatch.setattr(environment["subprocess"], "run", lambda *_args, **_kwargs: None)

    select_model(model_id, tmp_path, SimpleNamespace(follower_id=old_follower_id))

    assert BASE_MODELS[model_id].gripper == gripper
    assert f"SO101_FOLLOWER_ID={follower_id}\n" in (tmp_path / "suite.env").read_text()
    assert f"SO101_DATA_DIR={tmp_path / data_dir}\n" in (tmp_path / "suite.env").read_text()
    assert Settings(robot_model=model_id).robot_model == model_id
    assert task_camera_views([], model_id) == {"table": "realsense", "wrist": "d405"}


def test_reselecting_the_same_model_restarts_all_services(tmp_path, monkeypatch):
    (tmp_path / "suite.env").write_text("")
    (tmp_path / "mcap-storage.json").write_text("{}")
    select_model = tool["select_model"]
    environment = select_model.__globals__
    calls = []
    monkeypatch.setitem(environment, "require_idle", lambda: None)
    monkeypatch.setitem(environment, "camera_source", lambda role, *_: role)
    monkeypatch.setitem(environment, "unit_state", lambda _: "inactive")
    monkeypatch.setitem(environment, "wait_for_model", lambda _: None)
    monkeypatch.setattr(
        environment["subprocess"], "run", lambda command, **_: calls.append(command)
    )
    settings = SimpleNamespace(follower_id="follower")
    select_model("01", tmp_path, settings)
    profile = (tmp_path / "suite.env").read_bytes()
    recorder = (tmp_path / "mcap-storage.json").read_bytes()
    calls.clear()

    select_model("01", tmp_path, settings)

    assert calls == [["systemctl", "--user", "restart", *tool["UNITS"]]]
    assert (tmp_path / "suite.env").read_bytes() == profile
    assert (tmp_path / "mcap-storage.json").read_bytes() == recorder


def test_relay_serves_depth_only_when_the_setting_names_it(monkeypatch):
    from unittest.mock import Mock

    run_relay = tool["run_relay"]
    environment = run_relay.__globals__
    execute = Mock()
    monkeypatch.setattr(environment["os"], "execv", execute)
    monkeypatch.setitem(environment, "camera_source", lambda *args: "realsense:serial")
    for names, role, expected in (
        (frozenset(), "wrist", False),
        (frozenset({"d405"}), "wrist", True),
        (frozenset({"d405"}), "table", False),
    ):
        run_relay(role, SimpleNamespace(robot_model="02", relay_depth_names=names))
        command = execute.call_args.args[1]
        assert ("--enable-depth" in command) is expected
        if expected:
            assert command[-4:] == ["--depth-width", "1280", "--depth-height", "720"]
        else:
            assert "--depth-width" not in command
    monkeypatch.setitem(environment, "camera_source", lambda *args: "/dev/video0")
    with pytest.raises(ValueError, match="not a RealSense"):
        run_relay("table", SimpleNamespace(robot_model="02", relay_depth_names={"realsense"}))
