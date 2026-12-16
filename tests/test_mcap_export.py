"""MCAP to LeRobot export: selection, provenance, alignment gates, units, ROI."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from mcap.writer import Writer
from typer.testing import CliRunner

from so101 import JOINT_NAMES
from so101.cli_mcap import app
from so101.data.mcap_export import (
    STATE_NAMES,
    EpisodeRejected,
    ExportConfig,
    ExportError,
    Roi,
    align_episode,
    dedupe_frames,
    dedupe_ticks,
    export_lerobot,
    nearest_index,
    parse_resize,
    parse_roi,
    policy_views,
    select_episodes,
)
from so101.services.mcap_review import McapReview

MS = 1_000_000
TASK = "fold_yellow_cloth_v1"
VIEWS = {"table": "realsense", "wrist": "d405"}
PROFILE = {"angular_unit": "degrees", "gripper_unit": "percent"}


def _payload(color: tuple[int, int, int], width: int = 40, height: int = 20) -> bytes:
    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[:, : width // 2] = color  # BGR order for OpenCV
    return _wrap(image)


def _depth_mm(width: int = 40, height: int = 20) -> np.ndarray:
    """Left half no data; right half alternating 100/110 mm columns."""
    depth = np.zeros((height, width), dtype=np.uint16)
    depth[:, width // 2 :: 2] = 100
    depth[:, width // 2 + 1 :: 2] = 110
    return depth


def _wrap(image: np.ndarray) -> bytes:
    """A PNG inside a foxglove.CompressedImage protobuf (field 2, ``data``)."""
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    data = encoded.tobytes()
    length = len(data)
    varint = bytearray()
    while True:
        byte = length & 0x7F
        length >>= 7
        varint.append(byte | (0x80 if length else 0))
        if not length:
            break
    return bytes((0x12,)) + bytes(varint) + data


def _vector(base: float) -> dict[str, float]:
    return {f"{joint}.pos": base + index for index, joint in enumerate(JOINT_NAMES)}


def _write_episode(
    raw: Path,
    episode_id: str,
    start: int,
    *,
    ticks: int = 10,
    tick_ms: int = 33,
    requested_fps: int = 30,
    camera_offsets: dict[str, list[int | None]] | None = None,
    views: dict | None = VIEWS,
    duplicate_segment: bool = False,
    stream: str = "s1",
    depth: dict[str, list[bool]] | None = None,
) -> list[Path]:
    """Write one episode; ``camera_offsets[cam][i]`` is ms from tick i (None: no frame).

    ``depth[cam][i]`` also records an aligned depth frame at that color frame's stamp.
    """
    offsets = camera_offsets or {}
    frames = {cam: offsets.get(cam, [0] * ticks) for cam in ("realsense", "d405", "obsbot")}
    paths = []
    for segment in range(2 if duplicate_segment else 1):
        path = raw / f"{start:020d}-{segment}.mcap"
        with path.open("wb") as handle:
            writer = Writer(handle, enable_data_crcs=True)
            writer.start()
            meta = writer.register_channel("/recording/metadata", "json", 0)
            control = writer.register_channel("/robot/control_tick", "json", 0)
            images = {
                cam: writer.register_channel(f"/camera/{cam}/image", "protobuf", 0)
                for cam in frames
            }
            depth_channels = {
                cam: writer.register_channel(f"/camera/{cam}/depth", "protobuf", 0)
                for cam in depth or {}
            }
            metadata = {"episode_id": episode_id, "control_stream_id": stream, "robot_model": "02"}
            if views is not None:
                metadata["camera_requirements"] = {"task_views": views}
            writer.add_message(meta, start - MS, json.dumps(metadata).encode(), start - MS)
            for index in range(ticks):
                stamp = start + index * tick_ms * MS
                tick = {
                    "stream_id": stream,
                    "seq": index,
                    "timestamp_ns": stamp,
                    "episode_id": episode_id,
                    "backend": "real",
                    "requested_fps": requested_fps,
                    "control_profile": PROFILE,
                    "observation": _vector(index),
                    "action": _vector(100 + index),
                    "desired_action": _vector(200 + index),
                }
                writer.add_message(control, stamp, json.dumps(tick).encode(), stamp)
                for cam, cam_offsets in frames.items():
                    if cam_offsets[index] is None:
                        continue
                    when = stamp + cam_offsets[index] * MS
                    color = {"realsense": (0, 0, 255), "d405": (255, 0, 0)}.get(cam, (0, 255, 0))
                    writer.add_message(images[cam], when, _payload(color), when)
                    if depth and cam in depth and depth[cam][index]:
                        writer.add_message(depth_channels[cam], when, _wrap(_depth_mm()), when)
            writer.finish()
        paths.append(path)
    return paths


def _store(tmp_path: Path, episodes: list[dict]) -> McapReview:
    raw = tmp_path / "mcap"
    raw.mkdir(exist_ok=True)
    (raw / "episodes.json").write_text(json.dumps({"episodes": episodes}))
    return McapReview(tmp_path, raw)


def _episode(
    episode_id: str,
    start: int,
    path: Path,
    *,
    ticks: int = 10,
    tick_ms: int = 33,
    decision: str | None = "accepted",
    task: str = TASK,
) -> dict:
    episode = {
        "id": episode_id,
        "task": task,
        "status": "saved",
        "source": "leader_teleop",
        "started_at_ns": start,
        "ended_at_ns": start + (ticks - 1) * tick_ms * MS + 5 * MS,
        "starting_segment": str(path),
    }
    if decision is not None:
        episode["review_decision"] = decision
    return episode


class FakeDataset:
    instances: list[FakeDataset] = []

    def __init__(self, root: Path, features: dict, fps: int):
        self.root, self.features, self.fps = root, features, fps
        self.frames: list[dict] = []
        self.episodes: list[list[dict]] = []

    @classmethod
    def create(cls, *, repo_id, fps, features, root, **_kwargs):
        Path(root).mkdir(parents=True)
        dataset = cls(Path(root), features, fps)
        cls.instances.append(dataset)
        return dataset

    def add_frame(self, frame):
        self.frames.append(frame)

    def save_episode(self):
        self.episodes.append(self.frames)
        self.frames = []

    def finalize(self):
        (self.root / "meta").mkdir()
        (self.root / "meta" / "info.json").write_text(json.dumps({"fps": self.fps}))
        stats = {"mean": [1.0] * 6, "std": [1.0] * 5 + [0.0]}
        (self.root / "meta" / "stats.json").write_text(
            json.dumps({"observation.state": stats, "action": stats})
        )


# ---------------------------------------------------------------- selection


def test_selection_skips_legacy_declined_pending_and_other_tasks():
    episodes = [
        {
            "id": "a",
            "status": "saved",
            "task": TASK,
            "review_decision": "accepted",
            "started_at_ns": 2,
            "ended_at_ns": 3,
            "starting_segment": "x",
        },
        {"id": "b", "status": "saved", "task": TASK, "started_at_ns": 1},
        {"id": "c", "status": "saved", "task": TASK, "review_decision": "declined"},
        {"id": "d", "status": "saved", "task": TASK, "review_decision": "pending"},
        {"id": "e", "status": "interrupted", "task": TASK, "review_decision": "accepted"},
        {"id": "f", "status": "saved", "task": "other", "review_decision": "accepted"},
        {"id": "g", "status": "saved", "task": "", "review_decision": "accepted"},
    ]
    selected, skipped = select_episodes(episodes, f"  {TASK} ")
    assert [item["id"] for item in selected] == ["a"]
    reasons = {item["episode_id"]: item["reason"] for item in skipped}
    assert "legacy" in reasons["b"]
    assert "declined" in reasons["c"] and "pending" in reasons["d"]
    assert "interrupted" in reasons["e"] and "task" in reasons["f"] and "task" in reasons["g"]


def test_selection_reports_unknown_requested_ids():
    selected, skipped = select_episodes([], TASK, ["0" * 32])
    assert selected == [] and skipped[0]["reason"] == "not in the episode index"


def test_blank_task_is_refused():
    with pytest.raises(ExportError):
        ExportConfig(task="   ")


# ---------------------------------------------------------------- alignment


def test_nearest_frame_tie_takes_earlier_frame():
    assert nearest_index([0, 10, 20], 5) == 0
    assert nearest_index([0, 10, 20], 6) == 1
    assert nearest_index([0, 10, 20], 25) == 2
    assert nearest_index([10, 20], 0) == 0


def test_startup_prefix_is_trimmed_and_reported():
    ticks = [i * 60 * MS for i in range(10)]
    frames = {"realsense": [t + MS for t in ticks[3:]], "d405": list(ticks)}
    alignment = align_episode("e", ticks, frames, ExportConfig(task=TASK))
    assert alignment.first == 3 and alignment.last == 9
    assert alignment.report["preroll_ticks"] == 3
    assert alignment.report["preroll_seconds"] == pytest.approx(0.18)
    assert alignment.report["exported_frames"] == 7


def test_excessive_preroll_rejects():
    ticks = [i * 33 * MS for i in range(10)]
    frames = {"realsense": ticks[6:], "d405": ticks}
    with pytest.raises(EpisodeRejected, match="pre-roll"):
        align_episode("e", ticks, frames, ExportConfig(task=TASK, max_preroll_s=0.1))


def test_interior_camera_gap_rejects_instead_of_dropping_ticks():
    ticks = [i * 33 * MS for i in range(20)]
    frames = {"realsense": ticks[:8] + ticks[12:], "d405": ticks}
    with pytest.raises(EpisodeRejected, match="interior gap"):
        align_episode("e", ticks, frames, ExportConfig(task=TASK))


def test_camera_pair_skew_is_gated():
    ticks = [i * 100 * MS for i in range(5)]
    frames = {"realsense": [t + 30 * MS for t in ticks], "d405": [t - 30 * MS for t in ticks]}
    with pytest.raises(EpisodeRejected):
        align_episode("e", ticks, frames, ExportConfig(task=TASK))
    ok = align_episode("e", ticks, frames, ExportConfig(task=TASK, max_skew_ms=61))
    assert ok.report["max_camera_pair_skew_ms"] == pytest.approx(60)


def test_interior_control_gap_rejects():
    ticks = [0, 33 * MS, 66 * MS, 300 * MS, 333 * MS]
    frames = {"realsense": ticks, "d405": ticks}
    with pytest.raises(EpisodeRejected, match="control gap"):
        align_episode("e", ticks, frames, ExportConfig(task=TASK))


def test_duplicates_are_dropped_once_and_conflicts_reject():
    tick = {"stream_id": "s", "seq": 1, "timestamp_ns": 5, "action": 1}
    unique, dropped = dedupe_ticks([tick, dict(tick)], "e")
    assert len(unique) == 1 and dropped == 1
    with pytest.raises(EpisodeRejected, match="conflicting"):
        dedupe_ticks([tick, {**tick, "action": 2}], "e")
    frames, dropped = dedupe_frames([(1, "a"), (1, "a"), (2, "b")], "e", "d405")
    assert frames == [(1, "a"), (2, "b")] and dropped == 1
    with pytest.raises(EpisodeRejected):
        dedupe_frames([(1, "a"), (1, "b")], "e", "d405")


# ---------------------------------------------------------------- roles and ROI


def test_policy_views_exclude_obsbot_and_require_metadata():
    meta = {"camera_requirements": {"task_views": VIEWS}}
    assert policy_views(meta, "e") == VIEWS
    with pytest.raises(EpisodeRejected, match="roles are unproven"):
        policy_views({}, "e")
    bad = {"camera_requirements": {"task_views": {"table": "obsbot", "wrist": "d405"}}}
    with pytest.raises(EpisodeRejected, match="observation view"):
        policy_views(bad, "e")
    with pytest.raises(ExportError):
        ExportConfig(task=TASK, rois={"obsbot": Roi(0, 0, 1, 1)})


def test_roi_parsing_and_pixels():
    camera, roi = parse_roi("realsense=0.2,0,1,1")
    assert camera == "realsense"
    assert roi.pixels(1920, 1080) == (384, 0, 1920, 1080)
    assert parse_roi("realsense=0,0,0.2,1")[1].pixels(1920, 1080) == (0, 0, 384, 1080)
    for text in ("realsense", "realsense=1,0,0.5,1", "realsense=a,b,c,d", "x=0,0,1"):
        with pytest.raises(ExportError):
            parse_roi(text)


def test_resize_parsing_and_obsbot_refusal():
    assert parse_resize("realsense=640x450") == ("realsense", (640, 450))
    for text in ("realsense=640", "realsense=0x10", "=64x64", "realsense=axb"):
        with pytest.raises(ExportError):
            parse_resize(text)
    with pytest.raises(ExportError):
        ExportConfig(task=TASK, resize={"obsbot": (64, 64)})


# ---------------------------------------------------------------- end to end


def test_export_writes_executed_action_rgb_roi_and_manifest(tmp_path):
    FakeDataset.instances.clear()
    start = 1_000 * MS * 1000
    offsets = {"realsense": [None, None] + [2] * 8, "d405": [0] * 10}
    raw = tmp_path / "mcap"
    raw.mkdir()
    paths = _write_episode(
        raw, "a" * 32, start, tick_ms=60, camera_offsets=offsets, duplicate_segment=True
    )
    store = _store(tmp_path, [_episode("a" * 32, start, paths[0], tick_ms=60)])
    config = ExportConfig(
        task=TASK, rois={"realsense": Roi(0.5, 0, 1, 1)}, resize={"d405": (20, 10)}
    )
    output = tmp_path / "out"
    result = export_lerobot(store, config, output, repo_id="local/out", dataset_cls=FakeDataset)
    dataset = FakeDataset.instances[0]
    assert result.output == output and output.is_dir()
    assert set(dataset.features) == {
        "observation.state",
        "action",
        "desired_action",
        "observation.images.table",
        "observation.images.wrist",
    }
    assert dataset.features["observation.images.table"]["shape"] == (20, 20, 3)
    assert dataset.features["observation.images.wrist"]["shape"] == (10, 20, 3)
    frames = dataset.episodes[0]
    assert len(frames) == 8  # two warm-up ticks trimmed
    first = frames[0]
    assert first["observation.state"].tolist() == [2.0 + i for i in range(6)]
    assert first["action"].tolist() == [102.0 + i for i in range(6)]
    assert first["desired_action"].tolist() == [202.0 + i for i in range(6)]
    # ROI kept the right half, which is black; the left half was red in BGR.
    assert first["observation.images.table"].max() == 0
    assert first["observation.images.wrist"][0, 0].tolist() == [0, 0, 255]  # RGB blue
    assert first["task"] == TASK
    report = json.loads((output / "so101_export.json").read_text())
    entry = report["episodes"][0]
    assert entry["timing"]["preroll_ticks"] == 2
    assert entry["duplicate_ticks_dropped"] == 10
    assert all(len(source["sha256"]) == 64 for source in entry["sources"])
    assert report["camera_roles"]["image_keys"] == {
        "table": "observation.images.table",
        "wrist": "observation.images.wrist",
    }
    assert report["camera_roles"]["table"] == "realsense"
    assert report["camera_roles"]["wrist"] == "d405"
    table = report["image_preprocessing"]["observation.images.table"]
    assert table["camera"] == "realsense" and table["source_hw"] == [20, 40]
    assert table["roi_pixels"] == [20, 0, 40, 20] and table["shape_hwc"] == [20, 20, 3]
    wrist = report["image_preprocessing"]["observation.images.wrist"]
    assert wrist["resize_wh"] == [20, 10] and wrist["roi"] is None
    assert "obsbot" not in json.dumps(dataset.features)
    assert report["units"]["joint_order"] == STATE_NAMES
    assert report["initial_state"]["shoulder_pan.pos"]["mean"] == 2.0
    assert report["stats_check"]["action"]["zero_std_joints"] == ["gripper.pos"]
    outcomes = json.loads((output / "so101_outcomes.json").read_text())
    assert outcomes["episodes"]["0"]["outcome"] == "success"
    assert outcomes["episodes"]["0"]["outcome_source"] == "human"
    from so101.data.inspection import read_outcome_sidecar

    records, problem = read_outcome_sidecar(output)
    assert problem is None and records[0]["outcome"] == "success"
    manifest = json.loads((output / "artifact-manifest.json").read_text())
    assert {item["path"] for item in manifest["files"]} == {
        "meta/info.json",
        "meta/stats.json",
        "so101_export.json",
        "so101_outcomes.json",
    }
    with pytest.raises(ExportError, match="already exists"):
        export_lerobot(store, config, output, repo_id="local/out", dataset_cls=FakeDataset)
    assert not list(tmp_path.glob(".out-export-*"))


def test_one_rejected_episode_refuses_the_whole_export(tmp_path):
    raw = tmp_path / "mcap"
    raw.mkdir()
    good = _write_episode(raw, "a" * 32, 10**12)
    gap = [0] * 4 + [None] * 4 + [0] * 2
    bad = _write_episode(raw, "b" * 32, 2 * 10**12, camera_offsets={"d405": gap})
    store = _store(
        tmp_path, [_episode("a" * 32, 10**12, good[0]), _episode("b" * 32, 2 * 10**12, bad[0])]
    )
    result = export_lerobot(
        store,
        ExportConfig(task=TASK),
        tmp_path / "out",
        repo_id="local/out",
        dataset_cls=FakeDataset,
    )
    assert result.output is None and result.report["result"] == "rejected"
    assert result.report["rejected"][0]["episode_id"] == "b" * 32
    assert not (tmp_path / "out").exists()


def test_legacy_episode_without_task_views_is_rejected(tmp_path):
    raw = tmp_path / "mcap"
    raw.mkdir()
    paths = _write_episode(raw, "a" * 32, 10**12, views=None)
    store = _store(tmp_path, [_episode("a" * 32, 10**12, paths[0])])
    result = export_lerobot(
        store, ExportConfig(task=TASK), tmp_path / "out", repo_id="local/out", dry_run=True
    )
    assert "roles are unproven" in result.report["rejected"][0]["reason"]


def test_cli_refuses_pending_episode_and_dry_run_reports(tmp_path):
    raw = tmp_path / "mcap"
    raw.mkdir()
    paths = _write_episode(raw, "a" * 32, 10**12)
    pending = _write_episode(raw, "b" * 32, 2 * 10**12)
    _store(
        tmp_path,
        [
            _episode("a" * 32, 10**12, paths[0]),
            _episode("b" * 32, 2 * 10**12, pending[0], decision="pending"),
        ],
    )
    runner = CliRunner()
    flags = ["--task", TASK, "--data-dir", str(tmp_path), "--recordings", str(raw)]
    refused = runner.invoke(
        app, ["export-lerobot", str(tmp_path / "o"), *flags, "--episode", "b" * 32]
    )
    assert refused.exit_code == 1 and "pending" in refused.output
    dry = runner.invoke(app, ["export-lerobot", str(tmp_path / "o"), *flags, "--dry-run"])
    assert dry.exit_code == 0, dry.output
    report = json.loads(dry.stdout)
    assert report["result"] == "dry_run"
    assert [e["episode_id"] for e in report["episodes"]] == ["a" * 32]
    assert report["skipped"][0]["episode_id"] == "b" * 32
    assert not (tmp_path / "o").exists()


def test_export_samples_60_hz_ticks_into_a_mixed_rate_dataset(tmp_path):
    raw = tmp_path / "mcap"
    raw.mkdir()
    start = 10**12
    slow = _write_episode(raw, "a" * 32, start)
    fast = _write_episode(
        raw,
        "b" * 32,
        2 * start,
        tick_ms=17,
        requested_fps=60,
        camera_offsets={"realsense": [0, None] * 5, "d405": [0, None] * 5},
    )
    store = _store(
        tmp_path,
        [_episode("a" * 32, start, slow[0]), _episode("b" * 32, 2 * start, fast[0], tick_ms=17)],
    )
    result = export_lerobot(
        store,
        ExportConfig(task=TASK, fps=30),
        tmp_path / "out",
        repo_id="local/out",
        dataset_cls=FakeDataset,
    )
    dataset = FakeDataset.instances[-1]
    assert dataset.fps == result.report["fps"] == 30
    assert [len(frames) for frames in dataset.episodes] == [10, 5]
    assert [frame["action"][0] for frame in dataset.episodes[1]] == [100, 102, 104, 106, 108]
    fast_report = result.report["episodes"][1]
    assert fast_report["source_requested_fps"] == 60
    assert fast_report["control_tick_stride"] == 2
    assert fast_report["raw_control_ticks"] == 10


@pytest.mark.parametrize(
    ("fps", "tick_ms", "message"),
    [(40, 17, "cannot export 60 Hz"), (30, 120, "gap exceeds the gate before sampling")],
)
def test_cli_rejects_invalid_sampling_or_control_gaps(tmp_path, fps, tick_ms, message):
    raw = tmp_path / "mcap"
    raw.mkdir()
    start = 10**12
    paths = _write_episode(raw, "a" * 32, start, tick_ms=tick_ms, requested_fps=60)
    _store(tmp_path, [_episode("a" * 32, start, paths[0], tick_ms=tick_ms)])
    result = CliRunner().invoke(
        app,
        [
            "export-lerobot",
            str(tmp_path / "out"),
            "--task",
            TASK,
            "--data-dir",
            str(tmp_path),
            "--recordings",
            str(raw),
            "--fps",
            str(fps),
            "--dry-run",
        ],
    )
    assert result.exit_code == 1
    assert message in result.output


def test_review_source_separates_the_automatic_reviewer_from_the_operator():
    from so101.data.mcap_export import AUTO_REVIEW_SOURCE, review_source

    assert review_source({"review_reason": "auto-review pass (12.4s, grip 30, hsv 1.9x)"}) == (
        AUTO_REVIEW_SOURCE
    )
    assert review_source({"review_reason": "looks good"}) == "human"
    assert review_source({"review_reason": ""}) == "human"
    assert review_source({}) == "human"
    # The sidecar reader accepts the automatic source name.
    from so101.data.inspection import _AUTO_OUTCOME_SOURCE

    assert _AUTO_OUTCOME_SOURCE.match(AUTO_REVIEW_SOURCE)


def test_the_manifest_tool_is_found_where_a_thor_build_bundles_it(tmp_path):
    """A Thor build has no thor-worker/; the packager bundles the tool under scripts/."""

    from so101.data import mcap_export

    source = mcap_export.REPO_ROOT / "thor-worker/scripts/artifact_manifest.py"
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/artifact_manifest.py").write_bytes(source.read_bytes())

    module = mcap_export._manifest_module(tmp_path)

    assert callable(module.canonical_json_bytes)


def test_a_missing_manifest_tool_names_every_place_it_looked(tmp_path):
    from so101.data import mcap_export

    with pytest.raises(mcap_export.ExportError, match="scripts/artifact_manifest.py"):
        mcap_export._manifest_module(tmp_path)


# -------------------------------------------------------------------- depth


def _depth_export(tmp_path, config, *, depth=None, name="out"):
    FakeDataset.instances.clear()
    raw = tmp_path / name / "mcap"
    raw.mkdir(parents=True)
    paths = _write_episode(raw, "a" * 32, 10**12, depth=depth)
    store = _store(tmp_path / name, [_episode("a" * 32, 10**12, paths[0])])
    result = export_lerobot(
        store, config, tmp_path / name / "dataset", repo_id="local/out", dataset_cls=FakeDataset
    )
    return result, FakeDataset.instances[0] if FakeDataset.instances else None


def test_depth_export_crops_like_color_resizes_nearest_and_stays_lossless(tmp_path):
    from so101.policy.depth_inputs import FAR_MM, encode_depth_rgb3

    config = ExportConfig(
        task=TASK,
        rois={"d405": Roi(0.5, 0, 1, 1)},
        resize={"d405": (15, 10)},  # not a whole factor, so both column depths survive
        include_depth=True,
    )
    result, dataset = _depth_export(tmp_path, config, depth={"d405": [True] * 10})
    assert result.report["result"] == "exported" and dataset is not None
    feature = dataset.features["observation.images.wrist_depth"]
    names = ["height", "width", "channels"]
    assert feature == {"dtype": "image", "shape": (10, 15, 3), "names": names}
    assert dataset.features["observation.images.wrist"]["dtype"] == "video"
    assert "observation.images.table_depth" not in dataset.features
    encoded = dataset.episodes[0][0]["observation.images.wrist_depth"]
    assert encoded.shape == (10, 15, 3) and encoded.dtype == np.uint8
    # The ROI kept the valid right half, so every pixel has depth ...
    assert (encoded[:, :, 2] == 255).all()
    # ... and nearest-neighbour kept recorded depths; an area/linear filter would
    # have produced the 105 mm average between the 100 and 110 mm columns.
    recorded = {int(encode_depth_rgb3(np.array([[mm]], np.uint16))[0, 0, 0]) for mm in (100, 110)}
    assert set(np.unique(encoded[:, :, 0]).tolist()) == recorded
    average = int(encode_depth_rgb3(np.array([[105]], np.uint16))[0, 0, 0])
    assert average not in recorded and FAR_MM == (50, 450)
    report = json.loads((tmp_path / "out" / "dataset" / "so101_export.json").read_text())
    spec = report["image_preprocessing"]["observation.images.wrist_depth"]
    color = report["image_preprocessing"]["observation.images.wrist"]
    assert spec["kind"] == "depth" and spec["interpolation"] == "INTER_NEAREST"
    assert spec["roi_pixels"] == color["roi_pixels"] == [20, 0, 40, 20]
    assert spec["source_hw"] == color["source_hw"] and spec["resize_wh"] == [15, 10]
    assert report["depth"]["image_keys"] == {"wrist": "observation.images.wrist_depth"}


def test_depth_pairs_only_color_frames_with_a_depth_frame_at_the_same_stamp(tmp_path):
    config = ExportConfig(task=TASK, include_depth=True)
    # Depth on every other wrist frame: unpaired color frames are not eligible, so a
    # tick takes a paired frame within the gate (33 ms here) or is rejected.
    pattern = [index % 2 == 0 for index in range(10)]
    result, dataset = _depth_export(tmp_path, config, depth={"d405": pattern})
    assert result.report["result"] == "exported" and dataset is not None
    timing = result.report["episodes"][0]["timing"]["cameras"]["d405"]
    assert timing["frames_in_window"] == 5 and timing["unique_frames"] == 5


def test_depth_requested_but_not_recorded_rejects_and_names_the_setting(tmp_path):
    result, _ = _depth_export(tmp_path, ExportConfig(task=TASK, include_depth=True))
    assert result.report["result"] == "rejected"
    assert "SO101_RELAY_DEPTH" in result.report["rejected"][0]["reason"]


def test_flag_off_export_is_unchanged_by_recorded_depth(tmp_path):
    config = ExportConfig(task=TASK, resize={"d405": (20, 10)})
    plain, plain_dataset = _depth_export(tmp_path, config, name="plain")
    with_depth, depth_dataset = _depth_export(
        tmp_path, config, depth={"d405": [True] * 10}, name="depth"
    )
    assert plain_dataset is not None and depth_dataset is not None
    assert plain_dataset.features == depth_dataset.features
    assert len(plain_dataset.episodes[0]) == len(depth_dataset.episodes[0])
    for a, b in zip(plain_dataset.episodes[0], depth_dataset.episodes[0], strict=True):
        assert a.keys() == b.keys()
        for key in a:
            np.testing.assert_array_equal(np.asarray(a[key]), np.asarray(b[key]))
    assert "depth" not in with_depth.report
    assert plain.report["image_preprocessing"] == with_depth.report["image_preprocessing"]


def test_cli_include_depth_reaches_the_export(tmp_path):
    raw = tmp_path / "mcap"
    raw.mkdir()
    paths = _write_episode(raw, "a" * 32, 10**12)
    _store(tmp_path, [_episode("a" * 32, 10**12, paths[0])])
    flags = ["--task", TASK, "--data-dir", str(tmp_path), "--recordings", str(raw)]
    result = CliRunner().invoke(
        app, ["export-lerobot", str(tmp_path / "o"), *flags, "--dry-run", "--include-depth"]
    )
    assert "SO101_RELAY_DEPTH" in result.output


def test_norm_rgb3_channels_and_invalid_pixels():
    from so101.policy.depth_inputs import encode_depth_rgb3

    encoded = encode_depth_rgb3(np.array([[0, 50, 200, 450, 1000]], dtype=np.uint16))
    assert encoded[0, :, 0].tolist() == [0, 0, 96, 255, 255]
    assert encoded[0, :, 1].tolist() == [0, 0, 255, 255, 255]
    assert encoded[0, :, 2].tolist() == [0, 255, 255, 255, 255]
    with pytest.raises(ValueError, match="uint16"):
        encode_depth_rgb3(np.zeros((2, 2), dtype=np.float32))


def _labelled(ident, human=None, auto=None, reason=""):
    episode = {
        "id": ident,
        "status": "saved",
        "task": TASK,
        "started_at_ns": 1,
        "ended_at_ns": 2,
        "starting_segment": "x",
        "review_reason": reason,
    }
    if human is not None:
        episode["review_decision"] = human
    if auto is not None:
        episode["auto_review"] = {"decision": auto}
    return episode


def test_the_operators_review_wins_and_the_automatic_label_fills_a_gap():
    from so101.data.mcap_export import review_source

    episodes = [
        _labelled("h_acc", human="accepted", auto="declined"),
        _labelled("h_dec", human="declined", auto="accepted"),
        _labelled("pending_auto_acc", human="pending", auto="accepted"),
        _labelled("pending_auto_dec", human="pending", auto="declined"),
        _labelled("legacy_auto", human="accepted", reason="auto-review: clean"),
    ]
    selected, skipped = select_episodes(episodes, TASK)
    assert sorted(item["id"] for item in selected) == ["h_acc", "legacy_auto", "pending_auto_acc"]
    reasons = {item["episode_id"]: item["reason"] for item in skipped}
    assert "declined" in reasons["h_dec"] and "declined" in reasons["pending_auto_dec"]
    sources = {item["id"]: review_source(item) for item in selected}
    assert sources == {
        "h_acc": "human",
        "legacy_auto": "auto:mcap_review",
        "pending_auto_acc": "auto:mcap_review",
    }


def test_human_labels_only_ignores_the_automatic_reviewer():
    episodes = [
        _labelled("h_acc", human="accepted"),
        _labelled("pending_auto_acc", human="pending", auto="accepted"),
        _labelled("legacy_auto", human="accepted", reason="auto-review: clean"),
    ]
    selected, _ = select_episodes(episodes, TASK, labels="human")
    assert [item["id"] for item in selected] == ["h_acc"]
    with pytest.raises(ExportError, match="labels"):
        select_episodes(episodes, TASK, labels="robots")


def test_select_episodes_accepts_multiple_exact_batch_labels():
    records = [
        {
            "id": str(index),
            "task": task,
            "status": "saved",
            "review_decision": "accepted",
            "started_at_ns": index,
            "ended_at_ns": index + 1,
            "starting_segment": "episode.mcap",
        }
        for index, task in enumerate(("v4", "v5_corrective", "v5", ""), start=1)
    ]
    selected, skipped = select_episodes(records, ("v5_corrective", " v4 "))
    assert [item["id"] for item in selected] == ["1", "2"]
    assert [item["episode_id"] for item in skipped] == ["3", "4"]
