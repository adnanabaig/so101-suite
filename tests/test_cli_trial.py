"""Offline provenance and frame checks for the first supervised trial."""

import json

import cv2
import numpy as np
import pytest
from mcap.writer import Writer
from typer.testing import CliRunner

from so101.cli_trial import app
from so101.services.mcap_review import McapReview

ATTEMPT = "a" * 32
RECOVERY = "b" * 32


@pytest.fixture
def recordings(tmp_path):
    raw = tmp_path / "mcap"
    raw.mkdir()
    episodes = []
    ok, encoded = cv2.imencode(".jpg", np.zeros((16, 24, 3), dtype=np.uint8))
    assert ok
    image = encoded.tobytes()
    length = len(image)
    payload = bytes((0x12, 0x80 | (length % 128), length // 128)) + image
    for index, (episode_id, source) in enumerate(
        ((ATTEMPT, "policy_rollout"), (RECOVERY, "leader_teleop")), start=1
    ):
        start = index * 1_000_000_000
        duration = 160_000_000
        path = raw / f"{index}.mcap"
        episodes.append(
            {
                "id": episode_id,
                "source": source,
                "status": "saved",
                "started_at_ns": start,
                "ended_at_ns": start + duration,
                "starting_segment": str(path),
            }
        )
        with path.open("wb") as file:
            writer = Writer(file, enable_data_crcs=True)
            writer.start()
            ticks = writer.register_channel("/robot/control_tick", "json", 0)
            table = writer.register_channel("/camera/realsense/image", "protobuf", 0)
            wrist = writer.register_channel("/camera/d405/image", "protobuf", 0)
            for offset in range(0, duration + 1, 20_000_000):
                stamp = start + offset
                tick = json.dumps({"timestamp_ns": stamp, "episode_id": episode_id}).encode()
                writer.add_message(ticks, stamp, tick, stamp)
                writer.add_message(table, stamp, payload, stamp)
                if index == 1:
                    writer.add_message(wrist, stamp, payload, stamp)
            writer.finish()
    (raw / "episodes.json").write_text(json.dumps({"episodes": episodes}))
    return McapReview(tmp_path, raw)


def test_trial_check_decodes_both_cameras_and_flags_missing_wrist(recordings):
    runner = CliRunner()
    flags = ["--data-dir", str(recordings.data_dir)]
    matched = runner.invoke(app, ["check", ATTEMPT, *flags])
    assert matched.exit_code == 0
    report = json.loads(matched.output)
    assert report["playback_screen_passed"]
    assert report["samples"][0]["cameras"]["d405"]["width"] == 24
    missing = runner.invoke(app, ["check", RECOVERY, *flags])
    assert missing.exit_code == 1
    assert "No recorded camera frame" in missing.output


def test_trial_link_preserves_recreated_provenance_and_rejects_fake_attempt(recordings):
    runner = CliRunner()
    flags = [
        "--origin",
        "recreated",
        "--checkpoint",
        "frozen-act",
        "--outcome",
        "failure",
        "--data-dir",
        str(recordings.data_dir),
    ]
    linked = runner.invoke(app, ["link", ATTEMPT, RECOVERY, *flags])
    assert linked.exit_code == 0
    saved = list((recordings.data_dir / "trials").glob("*.json"))
    assert len(saved) == 1
    report = json.loads(saved[0].read_text())
    assert report["recovery_origin"] == "recreated"
    assert report["training_review"] == "pending"
    reversed_roles = runner.invoke(app, ["link", RECOVERY, ATTEMPT, *flags])
    assert reversed_roles.exit_code == 1
    assert "Attempt must be a recorded policy rollout" in reversed_roles.output
