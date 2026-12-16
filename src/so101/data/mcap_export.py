"""Export accepted MCAP episodes to a local LeRobot v3 dataset.

The source is the finalized MCAP recording, not the review timeline, which
downsamples to 3000 samples. Every full-resolution ``/robot/control_tick``
inside the episode window is eligible for export. An explicit dataset FPS
can select every Nth tick when the recorded rate is an integer multiple. The rules:

* **Selection.** Only episodes that are ``saved``, carry the requested task
  and have ``review_decision == "accepted"`` are exported. Declined, pending
  and legacy (unreviewed) episodes stay playable and are never auto-accepted.
* **Provenance.** Every tick names the episode, belongs to the recording's
  control stream and lies inside the episode window. Exact duplicate ticks
  or frames that appear in more than one segment are dropped once and
  counted. Conflicting duplicates reject the episode.
* **Camera roles.** The policy cameras come from the episode's
  ``/recording/metadata`` ``camera_requirements.task_views`` (``table`` and
  ``wrist``). Image keys use the role, ``observation.images.table`` and
  ``observation.images.wrist``, the same keys the live rollout builds from
  ``SO101_CAMERAS=table=...,wrist=...`` and the simulator adapter uses. The
  relay that filled each role (Model 02: ``realsense`` and ``d405``) is
  recorded in ``so101_export.json``. OBSBOT
  and other observation views are never policy inputs.
* **Timing.** Each tick takes the nearest frame of each task camera by host
  log time. A tie takes the earlier frame, so no frame from the future wins
  a tie. A leading prefix where the streams are still warming up is trimmed
  and reported as pre-roll (capped). After that, any tick whose frame skew,
  camera pair skew or control gap exceeds the gate rejects the episode.
  Uniform downsampling also checks for control gaps in the original stream.
  Motions are never stitched together.
* **Depth (opt-in, ``include_depth``).** A task camera whose relay recorded
  ``/camera/<relay>/depth`` (aligned 16-bit millimetres, same capture stamp
  as its color frame) adds ``observation.images.<role>_depth`` in the
  ``norm_rgb3`` encoding (``so101.policy.depth_inputs``). Only color frames
  with a depth frame at the identical stamp are eligible for matching, the
  color ROI crops depth at the same pixels and any resize is
  nearest-neighbour. Depth is stored as a lossless image feature. With the
  option off, nothing about the export changes.
* **Units.** ``observation.state`` is ``control_tick.observation`` and
  ``action`` is the executed (safety-accepted) ``control_tick.action``, in
  ``JOINT_NAMES`` order. Arm joints are degrees and the gripper is 0..100
  percent. ``desired_action`` (the leader's raw request) is kept as a
  separate feature for analysis and is never used as the action.

The export writes into a sibling staging directory and renames it into place
only after LeRobot has finalized it and ``so101_export.json`` plus a SHA-256
``artifact-manifest.json`` have been written. An existing output is refused,
and raw recordings are only ever opened read-only.
"""

from __future__ import annotations

import bisect
import hashlib
import importlib.util
import json
import math
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

from .. import JOINT_NAMES, __version__

EXPORT_REPORT_NAME = "so101_export.json"
EXPORT_SCHEMA_VERSION = 1
POLICY_ROLES = ("table", "wrist")
# Views that observe the operator or the rig and must never become policy inputs.
NON_POLICY_VIEWS = frozenset({"obsbot", "obsbot_cv"})
STATE_NAMES = [f"{joint}.pos" for joint in JOINT_NAMES]
UNITS = {
    **{name: "degrees" for name in STATE_NAMES if not name.startswith("gripper")},
    "gripper.pos": "percent_0_100",
}


class ExportError(ValueError):
    """The export request or an episode cannot be exported as specified."""


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Roi:
    """A fractional crop box: left, top, right, bottom in 0..1 of the frame."""

    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self) -> None:
        values = (self.left, self.top, self.right, self.bottom)
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
            raise ExportError("ROI bounds must be finite numbers")
        if not (0 <= self.left < self.right <= 1 and 0 <= self.top < self.bottom <= 1):
            raise ExportError("ROI needs 0 <= left < right <= 1 and 0 <= top < bottom <= 1")

    def pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        """Pixel box (x0, y0, x1, y1), half-open, rounded to the nearest pixel."""
        box = (
            round(self.left * width),
            round(self.top * height),
            round(self.right * width),
            round(self.bottom * height),
        )
        if box[2] - box[0] < 1 or box[3] - box[1] < 1:
            raise ExportError(f"ROI {self} leaves no pixels of a {width}x{height} frame")
        return box

    def as_dict(self) -> dict[str, float]:
        return {"left": self.left, "top": self.top, "right": self.right, "bottom": self.bottom}


def parse_roi(text: str) -> tuple[str, Roi]:
    """Parse ``camera=left,top,right,bottom`` (fractions of the full frame).

    ``realsense=0.2,0,1,1`` drops the leftmost 20 % of the D435i view;
    ``realsense=0,0,0.2,1`` keeps only the leftmost 20 %.
    """
    camera, sep, bounds = text.partition("=")
    parts = bounds.split(",")
    if not sep or not camera.strip() or len(parts) != 4:
        raise ExportError(f"ROI must look like camera=left,top,right,bottom, got {text!r}")
    try:
        values = [float(part) for part in parts]
    except ValueError as exc:
        raise ExportError(f"ROI bounds must be numbers, got {text!r}") from exc
    return camera.strip(), Roi(*values)


def parse_resize(text: str) -> tuple[str, tuple[int, int]]:
    """Parse ``camera=WIDTHxHEIGHT``; applied after any ROI with area interpolation."""
    camera, sep, size = text.partition("=")
    width, x, height = size.lower().partition("x")
    if not sep or not camera.strip() or not x:
        raise ExportError(f"resize must look like camera=WIDTHxHEIGHT, got {text!r}")
    try:
        dims = (int(width), int(height))
    except ValueError as exc:
        raise ExportError(f"resize needs integer pixels, got {text!r}") from exc
    if not all(8 <= value <= 4096 for value in dims):
        raise ExportError("resize width and height must be 8..4096 pixels")
    return camera.strip(), dims


@dataclass(frozen=True)
class ExportConfig:
    task: str | Sequence[str]
    max_skew_ms: float = 50.0
    max_control_gap_ms: float = 100.0
    max_preroll_s: float = 3.0
    max_postroll_s: float = 0.5
    rois: dict[str, Roi] = field(default_factory=dict)
    resize: dict[str, tuple[int, int]] = field(default_factory=dict)
    include_depth: bool = False
    # "any": the operator's review, else the automatic reviewer's; "human": operator only.
    labels: str = "any"
    fps: int | None = None

    def __post_init__(self) -> None:
        if not self.tasks or any(not task for task in self.tasks):
            raise ExportError("Name the task to export; blank tasks are never selected")
        if self.labels not in LABEL_POLICIES:
            raise ExportError(f"labels must be one of {LABEL_POLICIES}, not {self.labels!r}")
        if self.fps is not None and not 1 <= self.fps <= 240:
            raise ExportError("dataset fps must be between 1 and 240")
        for label, value in (
            ("max_skew_ms", self.max_skew_ms),
            ("max_control_gap_ms", self.max_control_gap_ms),
        ):
            if not math.isfinite(value) or value <= 0:
                raise ExportError(f"{label} must be positive and finite")
        for label, value in (
            ("max_preroll_s", self.max_preroll_s),
            ("max_postroll_s", self.max_postroll_s),
        ):
            if not math.isfinite(value) or value < 0:
                raise ExportError(f"{label} must be non-negative and finite")
        bad = sorted((set(self.rois) | set(self.resize)) & NON_POLICY_VIEWS)
        if bad:
            raise ExportError(f"{', '.join(bad)} is not a policy camera; no ROI applies")

    @property
    def tasks(self) -> tuple[str, ...]:
        labels = (self.task,) if isinstance(self.task, str) else self.task
        return tuple(dict.fromkeys(label.strip() for label in labels))


# --------------------------------------------------------------------------
# Episode selection
# --------------------------------------------------------------------------


def select_episodes(
    episodes: Iterable[dict[str, Any]],
    task: str | Sequence[str],
    requested_ids: Sequence[str] | None = None,
    *,
    labels: str = "any",
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Return the exportable episodes (oldest first) and the skipped ones with reasons.

    With ``requested_ids`` only those episodes are considered, and an ID that is
    missing from the index is reported as skipped rather than ignored.
    ``labels`` is "any" (the operator's decision when there is one, else the
    automatic reviewer's) or "human" (the operator's decision only).
    """
    wanted = {label.strip() for label in ((task,) if isinstance(task, str) else task)}
    pool = list(episodes)
    if requested_ids is not None:
        by_id = {item.get("id"): item for item in pool}
        skipped = [
            {"episode_id": ident, "reason": "not in the episode index"}
            for ident in requested_ids
            if ident not in by_id
        ]
        pool = [by_id[ident] for ident in dict.fromkeys(requested_ids) if ident in by_id]
    else:
        skipped = []
    selected = []
    for episode in pool:
        ident = str(episode.get("id", ""))
        decision = export_decision(episode, labels)
        if episode.get("status") != "saved":
            reason = f"status is {episode.get('status')!r}, not saved"
        elif str(episode.get("task") or "").strip() not in wanted:
            reason = f"task is {episode.get('task')!r}, not one of {sorted(wanted)!r}"
        elif decision is None:
            reason = "legacy episode without a review decision; accept it in review first"
        elif decision != "accepted":
            reason = f"review decision is {decision!r}"
        elif not episode.get("ended_at_ns") or not episode.get("starting_segment"):
            reason = "episode is not finalized"
        else:
            selected.append(episode)
            continue
        skipped.append({"episode_id": ident, "reason": reason})
    selected.sort(key=lambda item: (item["started_at_ns"], item["id"]))
    return selected, skipped


# --------------------------------------------------------------------------
# Deduplication and alignment (pure)
# --------------------------------------------------------------------------


@dataclass
class EpisodeRejected(Exception):
    episode_id: str
    reason: str

    def __str__(self) -> str:
        return f"{self.episode_id}: {self.reason}"


def dedupe_ticks(ticks: list[dict[str, Any]], episode_id: str) -> tuple[list[dict], int]:
    """Drop exact repeats of a tick, reject conflicting repeats, sort by time."""
    seen: dict[tuple, str] = {}
    unique: list[dict] = []
    duplicates = 0
    for tick in ticks:
        key = (tick.get("stream_id"), tick.get("seq"), tick.get("timestamp_ns"))
        body = json.dumps(tick, sort_keys=True)
        if key in seen:
            if seen[key] != body:
                raise EpisodeRejected(episode_id, f"conflicting duplicate control tick {key}")
            duplicates += 1
            continue
        seen[key] = body
        unique.append(tick)
    unique.sort(key=lambda tick: tick["timestamp_ns"])
    for left, right in zip(unique, unique[1:], strict=False):
        if right["timestamp_ns"] <= left["timestamp_ns"]:
            raise EpisodeRejected(episode_id, "control timestamps repeat with different ticks")
    return unique, duplicates


def dedupe_frames(
    frames: list[tuple[int, str]], episode_id: str, camera: str
) -> tuple[list[tuple[int, str]], int]:
    """``frames`` is ``(log_time_ns, sha256)``. Drop exact repeats; reject clashes."""
    by_time: dict[int, str] = {}
    duplicates = 0
    for stamp, digest in frames:
        previous = by_time.get(stamp)
        if previous is None:
            by_time[stamp] = digest
        elif previous == digest:
            duplicates += 1
        else:
            raise EpisodeRejected(episode_id, f"{camera} has two different frames at {stamp} ns")
    return sorted(by_time.items()), duplicates


def nearest_index(stamps: Sequence[int], target: int) -> int:
    """Index of the stamp nearest ``target``; an exact tie takes the earlier frame."""
    if not stamps:
        raise ValueError("no frames")
    right = bisect.bisect_left(stamps, target)
    if right == 0:
        return 0
    if right == len(stamps):
        return len(stamps) - 1
    left = right - 1
    return left if target - stamps[left] <= stamps[right] - target else right


@dataclass
class Alignment:
    first: int  # index of the first exported tick
    last: int  # index of the last exported tick (inclusive)
    frame_index: dict[str, list[int]]  # per camera, one frame index per exported tick
    report: dict[str, Any]


def align_episode(
    episode_id: str,
    tick_times: Sequence[int],
    frame_times: Mapping[str, Sequence[int]],
    config: ExportConfig,
) -> Alignment:
    """Match each tick to its nearest task-camera frames and apply the gates."""
    if len(tick_times) < 2:
        raise EpisodeRejected(episode_id, "fewer than two control ticks")
    cameras = list(frame_times)
    for camera in cameras:
        if not frame_times[camera]:
            raise EpisodeRejected(episode_id, f"no {camera} frames in the episode window")
    gate = config.max_skew_ms * 1e6
    matches: dict[str, list[int]] = {camera: [] for camera in cameras}
    skews: dict[str, list[int]] = {camera: [] for camera in cameras}
    pair: list[int] = []
    ok: list[bool] = []
    for stamp in tick_times:
        chosen = []
        good = True
        for camera in cameras:
            index = nearest_index(frame_times[camera], stamp)
            frame_time = frame_times[camera][index]
            matches[camera].append(index)
            skews[camera].append(frame_time - stamp)
            chosen.append(frame_time)
            good = good and abs(frame_time - stamp) <= gate
        spread = max(chosen) - min(chosen)
        pair.append(spread)
        ok.append(good and spread <= gate)
    if not any(ok):
        raise EpisodeRejected(episode_id, "no control tick has every task camera within the gate")
    first = ok.index(True)
    last = len(ok) - 1 - ok[::-1].index(True)
    preroll = (tick_times[first] - tick_times[0]) / 1e9
    postroll = (tick_times[-1] - tick_times[last]) / 1e9
    if preroll > config.max_preroll_s:
        raise EpisodeRejected(
            episode_id, f"startup pre-roll {preroll:.3f} s exceeds {config.max_preroll_s} s"
        )
    if postroll > config.max_postroll_s:
        raise EpisodeRejected(
            episode_id, f"trailing post-roll {postroll:.3f} s exceeds {config.max_postroll_s} s"
        )
    for index in range(first, last + 1):
        if ok[index]:
            continue
        seconds = (tick_times[index] - tick_times[first]) / 1e9
        worst = {camera: skews[camera][index] / 1e6 for camera in cameras}
        raise EpisodeRejected(
            episode_id,
            f"interior gap at {seconds:.3f} s after the first exported tick: frame skew "
            f"{ {k: round(v, 1) for k, v in worst.items()} } ms, pair skew "
            f"{pair[index] / 1e6:.1f} ms (gate {config.max_skew_ms} ms)",
        )
    kept = tick_times[first : last + 1]
    if len(kept) < 2:
        raise EpisodeRejected(episode_id, "fewer than two control ticks pass the camera gate")
    gaps = [(b - a) / 1e6 for a, b in zip(kept, kept[1:], strict=False)]
    worst_gap = max(gaps)
    if worst_gap > config.max_control_gap_ms:
        at = gaps.index(worst_gap)
        raise EpisodeRejected(
            episode_id,
            f"control gap {worst_gap:.1f} ms at {(kept[at] - kept[0]) / 1e9:.3f} s exceeds "
            f"{config.max_control_gap_ms} ms",
        )
    span = (kept[-1] - kept[0]) / 1e9
    camera_report = {}
    for camera in cameras:
        window = skews[camera][first : last + 1]
        indexes = matches[camera][first : last + 1]
        camera_report[camera] = {
            "max_abs_skew_ms": max(abs(v) for v in window) / 1e6,
            "mean_abs_skew_ms": sum(abs(v) for v in window) / len(window) / 1e6,
            "unique_frames": len(set(indexes)),
            "reused_frame_ticks": len(indexes) - len(set(indexes)),
            "frames_in_window": len(frame_times[camera]),
        }
    report = {
        "source_ticks": len(tick_times),
        "exported_frames": len(kept),
        "preroll_ticks": first,
        "preroll_seconds": preroll,
        "postroll_ticks": len(tick_times) - 1 - last,
        "postroll_seconds": postroll,
        "duration_seconds": span,
        "measured_control_hz": (len(kept) - 1) / span if span > 0 else 0.0,
        "max_control_gap_ms": worst_gap,
        "max_camera_pair_skew_ms": max(pair[first : last + 1]) / 1e6,
        "cameras": camera_report,
    }
    return Alignment(
        first,
        last,
        {camera: matches[camera][first : last + 1] for camera in cameras},
        report,
    )


def ordered_vector(values: Any, label: str, episode_id: str) -> list[float]:
    if not isinstance(values, dict):
        raise EpisodeRejected(episode_id, f"control tick {label} is missing")
    missing = [name for name in STATE_NAMES if name not in values]
    if missing:
        raise EpisodeRejected(episode_id, f"control tick {label} lacks {missing}")
    vector = []
    for name in STATE_NAMES:
        value = values[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise EpisodeRejected(episode_id, f"{label} {name} is not a number")
        if not math.isfinite(value):
            raise EpisodeRejected(episode_id, f"{label} {name} is not finite")
        vector.append(float(value))
    return vector


def check_tick_units(ticks: Sequence[dict[str, Any]], episode_id: str) -> None:
    for tick in ticks:
        profile = tick.get("control_profile")
        if not isinstance(profile, dict):
            raise EpisodeRejected(episode_id, "control tick has no control_profile to prove units")
        if profile.get("angular_unit") != "degrees" or profile.get("gripper_unit") != "percent":
            raise EpisodeRejected(
                episode_id,
                f"units are {profile.get('angular_unit')!r}/{profile.get('gripper_unit')!r}, "
                "not degrees/percent",
            )


def policy_views(metadata: dict[str, Any] | None, episode_id: str) -> dict[str, str]:
    """``{"table": relay, "wrist": relay}`` from the recording metadata, or reject."""
    views = ((metadata or {}).get("camera_requirements") or {}).get("task_views")
    if not isinstance(views, dict) or set(views) != set(POLICY_ROLES):
        raise EpisodeRejected(
            episode_id, "recording metadata has no table/wrist task_views; roles are unproven"
        )
    for role, relay in views.items():
        if not isinstance(relay, str) or not relay:
            raise EpisodeRejected(episode_id, f"task view {role} has no camera")
        if relay in NON_POLICY_VIEWS:
            raise EpisodeRejected(episode_id, f"{relay} is an observation view, not {role}")
    if views["table"] == views["wrist"]:
        raise EpisodeRejected(episode_id, "table and wrist name the same camera")
    return {role: views[role] for role in POLICY_ROLES}


# --------------------------------------------------------------------------
# Reading one episode from the finalized MCAP segments
# --------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass
class EpisodeStreams:
    episode: dict[str, Any]
    metadata: dict[str, Any]
    views: dict[str, str]
    ticks: list[dict[str, Any]]
    frame_times: dict[str, list[int]]
    sources: list[Path]
    duplicate_ticks: int
    duplicate_frames: dict[str, int]
    # Relays whose depth frames pair with color (include_depth only).
    depth_relays: tuple[str, ...] = ()


def _sample_control_ticks(streams: EpisodeStreams, config: ExportConfig) -> tuple[int, int]:
    """Return the source rate and integer stride without changing the recorded ticks."""
    rates = {tick.get("requested_fps") for tick in streams.ticks}
    episode_id = streams.episode["id"]
    if len(rates) != 1:
        raise EpisodeRejected(episode_id, "expected one recorded requested_fps")
    rate = rates.pop()
    if type(rate) is not int or not 1 <= rate <= 240:
        raise EpisodeRejected(episode_id, "invalid recorded requested_fps")
    if config.fps is None:
        return rate, 1
    stride, remainder = divmod(rate, config.fps)
    if stride < 1 or remainder:
        raise EpisodeRejected(
            episode_id, f"cannot export {rate} Hz control ticks at {config.fps} Hz"
        )
    if stride > 1:
        for before, after in pairwise(streams.ticks):
            if after["timestamp_ns"] - before["timestamp_ns"] > config.max_control_gap_ms * 1e6:
                raise EpisodeRejected(
                    episode_id, "recorded control gap exceeds the gate before sampling"
                )
            if type(before.get("seq")) is not int or after.get("seq") != before["seq"] + 1:
                raise EpisodeRejected(
                    episode_id, "recorded control sequence has a gap before sampling"
                )
    return rate, stride


def read_episode_streams(
    store: Any, episode: dict[str, Any], *, include_depth: bool = False
) -> EpisodeStreams:
    """Collect every control tick and the task-camera frame times of one episode.

    With ``include_depth``, a task camera that recorded depth keeps only the
    color frames whose capture stamp also has a depth frame.
    """
    from mcap.reader import make_reader

    ident = episode["id"]
    start, end = episode["started_at_ns"], episode["ended_at_ns"]
    sources = store.sources(episode)
    metadata: dict[str, Any] | None = None
    for source in sources:
        with source.open("rb") as handle:
            for _, channel, message in make_reader(handle, validate_crcs=True).iter_messages(
                topics=["/recording/metadata"], end_time=end + 1
            ):
                data = json.loads(message.data)
                if data.get("episode_id") == ident and channel.message_encoding == "json":
                    metadata = data
        if metadata is not None:
            break
    views = policy_views(metadata, ident)
    assert metadata is not None
    raw_ticks: list[dict[str, Any]] = []
    raw_frames: dict[str, list[tuple[int, str]]] = {relay: [] for relay in views.values()}
    topics = {f"/camera/{relay}/image": relay for relay in views.values()}
    depth_topics = (
        {f"/camera/{relay}/depth": relay for relay in views.values()} if include_depth else {}
    )
    raw_depth: dict[str, list[tuple[int, str]]] = {relay: [] for relay in depth_topics.values()}
    for source in sources:
        with source.open("rb") as handle:
            for _, channel, message in make_reader(handle, validate_crcs=True).iter_messages(
                topics=["/robot/control_tick", *topics, *depth_topics],
                start_time=start,
                end_time=end + 1,
            ):
                if channel.topic == "/robot/control_tick":
                    raw_ticks.append(json.loads(message.data))
                elif channel.message_encoding != "protobuf":
                    continue
                elif channel.topic in depth_topics:
                    raw_depth[depth_topics[channel.topic]].append(
                        (message.log_time, hashlib.sha256(message.data).hexdigest())
                    )
                else:
                    raw_frames[topics[channel.topic]].append(
                        (message.log_time, hashlib.sha256(message.data).hexdigest())
                    )
    stream = metadata.get("control_stream_id")
    for tick in raw_ticks:
        if tick.get("episode_id") != ident:
            raise EpisodeRejected(ident, "a control tick does not name this episode")
        if stream and tick.get("stream_id") != stream:
            raise EpisodeRejected(ident, "a control tick belongs to another control stream")
        if not start <= tick.get("timestamp_ns", -1) <= end:
            raise EpisodeRejected(ident, "a control tick lies outside the episode window")
    ticks, duplicate_ticks = dedupe_ticks(raw_ticks, ident)
    backends = {tick.get("backend") for tick in ticks}
    if len(backends) > 1:
        raise EpisodeRejected(ident, f"mixed control backends {sorted(map(str, backends))}")
    check_tick_units(ticks, ident)
    frame_times: dict[str, list[int]] = {}
    duplicate_frames: dict[str, int] = {}
    for relay, frames in raw_frames.items():
        unique, duplicate_frames[relay] = dedupe_frames(frames, ident, relay)
        frame_times[relay] = [stamp for stamp, _ in unique]
    depth_relays = []
    for relay, frames in raw_depth.items():
        if not frames:
            continue
        unique, duplicate_frames[f"{relay}_depth"] = dedupe_frames(frames, ident, f"{relay} depth")
        paired = {stamp for stamp, _ in unique}
        frame_times[relay] = [stamp for stamp in frame_times[relay] if stamp in paired]
        depth_relays.append(relay)
    if include_depth and not depth_relays:
        raise EpisodeRejected(
            ident, "no task camera recorded aligned depth (enable it with SO101_RELAY_DEPTH)"
        )
    return EpisodeStreams(
        episode,
        metadata,
        views,
        ticks,
        frame_times,
        list(sources),
        duplicate_ticks,
        duplicate_frames,
        tuple(sorted(depth_relays)),
    )


def load_frames(
    store: Any, streams: EpisodeStreams, wanted: dict[str, set[int]], *, kind: str = "image"
) -> dict[str, dict[int, bytes]]:
    """Return the encoded images (``kind`` image or depth) at the requested log times."""
    from mcap.reader import make_reader

    from ..services.mcap_review import compressed_image

    topics = {f"/camera/{relay}/{kind}": relay for relay in wanted}
    images: dict[str, dict[int, bytes]] = {relay: {} for relay in wanted}
    episode = streams.episode
    for source in streams.sources:
        with source.open("rb") as handle:
            for _, channel, message in make_reader(handle, validate_crcs=True).iter_messages(
                topics=list(topics),
                start_time=episode["started_at_ns"],
                end_time=episode["ended_at_ns"] + 1,
            ):
                relay = topics[channel.topic]
                if message.log_time in wanted[relay] and message.log_time not in images[relay]:
                    images[relay][message.log_time] = compressed_image(message.data)
    for relay, stamps in wanted.items():
        missing = stamps - set(images[relay])
        if missing:
            raise EpisodeRejected(
                episode["id"],
                f"{len(missing)} {relay} {'depth ' if kind == 'depth' else ''}"
                "frames could not be read",
            )
    return images


def decode_rgb(
    encoded: bytes, roi: Roi | None, size: tuple[int, int] | None = None
) -> tuple[Any, tuple[int, int, int, int] | None, tuple[int, int]]:
    """JPEG/PNG bytes to RGB uint8, cropped to ``roi`` then resized to ``size`` (W, H)."""
    import cv2
    import numpy as np

    image = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("camera image could not be decoded")
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    source = (int(image.shape[0]), int(image.shape[1]))
    box = None
    if roi is not None:
        height, width = image.shape[:2]
        box = roi.pixels(width, height)
        x0, y0, x1, y1 = box
        image = image[y0:y1, x0:x1]
    if size is not None and (image.shape[1], image.shape[0]) != size:
        image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    return np.ascontiguousarray(image), box, source


def decode_depth(
    encoded: bytes, roi: Roi | None, size: tuple[int, int] | None = None
) -> tuple[Any, tuple[int, int, int, int] | None, tuple[int, int]]:
    """16-bit PNG millimetres to ``norm_rgb3``: crop like color, nearest resize, encode."""
    import cv2
    import numpy as np

    from ..policy.depth_inputs import encode_depth_rgb3

    depth = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if depth is None or depth.dtype != np.uint16 or depth.ndim != 2:
        raise ValueError("depth image is not a single-channel 16-bit PNG")
    source = (int(depth.shape[0]), int(depth.shape[1]))
    box = None
    if roi is not None:
        height, width = depth.shape[:2]
        box = roi.pixels(width, height)
        x0, y0, x1, y1 = box
        depth = depth[y0:y1, x0:x1]
    if size is not None and (depth.shape[1], depth.shape[0]) != size:
        depth = cv2.resize(depth, size, interpolation=cv2.INTER_NEAREST)
    return encode_depth_rgb3(depth), box, source


# --------------------------------------------------------------------------
# Writing the dataset
# --------------------------------------------------------------------------


def image_key(role: str) -> str:
    return f"observation.images.{role}"


def dataset_features(
    shapes: dict[str, tuple[int, int, int]],
    depth_shapes: dict[str, tuple[int, int, int]] | None = None,
) -> dict[str, dict[str, Any]]:
    """``shapes`` maps a policy role (``table``/``wrist``) to its exported HxWx3 shape.

    ``depth_shapes`` adds ``<role>_depth`` keys as lossless images (never video).
    """
    from ..policy.depth_inputs import depth_key

    vector = {"dtype": "float32", "shape": (len(STATE_NAMES),), "names": STATE_NAMES}
    features: dict[str, dict[str, Any]] = {
        "observation.state": dict(vector),
        "action": dict(vector),
        "desired_action": dict(vector),
    }
    for role, shape in shapes.items():
        features[image_key(role)] = {
            "dtype": "video",
            "shape": shape,
            "names": ["height", "width", "channels"],
        }
    for role, shape in (depth_shapes or {}).items():
        features[depth_key(role)] = {
            "dtype": "image",
            "shape": shape,
            "names": ["height", "width", "channels"],
        }
    return features


def initial_state_summary(first_ticks: Sequence[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Per-joint min/max/mean/std of the first exported observation of each episode."""
    summary: dict[str, dict[str, float]] = {}
    for name in STATE_NAMES:
        values = [float(tick["observation"][name]) for tick in first_ticks]
        mean = sum(values) / len(values)
        std = math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))
        summary[name] = {"min": min(values), "max": max(values), "mean": mean, "std": std}
    return summary


def stats_check(path: Path) -> dict[str, Any]:
    """Check LeRobot's state/action statistics are finite; flag zero-variance joints."""
    try:
        stats = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise ExportError(f"LeRobot wrote no readable {path.name}: {exc}") from exc
    flat: dict[str, Any] = {}
    for key in ("observation.state", "action"):
        entry = stats.get(key)
        if not isinstance(entry, dict) or "mean" not in entry or "std" not in entry:
            raise ExportError(f"{path.name} has no mean/std for {key}")
        mean, std = entry["mean"], entry["std"]
        values = [*mean, *std]
        if len(mean) != len(STATE_NAMES) or len(std) != len(STATE_NAMES):
            raise ExportError(f"{path.name} {key} statistics are not six joints")
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
            raise ExportError(f"{path.name} {key} statistics are not finite")
        flat[key] = {
            "zero_std_joints": [n for n, v in zip(STATE_NAMES, std, strict=True) if v <= 1e-6]
        }
    return flat


# Decisions posted by scripts/auto_review_mcap.py carry this reason prefix.
AUTO_REVIEW_PREFIX = "auto-review"
AUTO_REVIEW_SOURCE = "auto:mcap_review"


LABEL_POLICIES = ("any", "human")


def episode_labels(episode: dict[str, Any]) -> tuple[str | None, str | None]:
    """The operator's and the automatic reviewer's decisions, kept apart.

    The automatic label lives in ``auto_review`` (POST /api/mcap/episodes/auto-review).
    Before build 0005 the reviewer posted through the operator's review with an
    "auto-review" reason; such a decision counts as automatic, not the operator's.
    """

    human = episode.get("review_decision")
    auto = (episode.get("auto_review") or {}).get("decision")
    if str(episode.get("review_reason") or "").startswith(AUTO_REVIEW_PREFIX):
        auto = auto or human
        human = None
    return human, auto


def export_decision(episode: dict[str, Any], labels: str = "any") -> str | None:
    """The decision export acts on: the operator's wins; the automatic one fills a gap."""

    if labels not in LABEL_POLICIES:
        raise ExportError(f"labels must be one of {LABEL_POLICIES}, not {labels!r}")
    human, auto = episode_labels(episode)
    if human in ("accepted", "declined") or labels == "human":
        return human
    return auto if auto in ("accepted", "declined") else human


def review_source(episode: dict[str, Any]) -> str:
    """Who accepted the episode: the operator ("human") or the automatic reviewer."""
    from .inspection import HUMAN_OUTCOME_SOURCE

    if str(episode.get("review_reason") or "").startswith(AUTO_REVIEW_PREFIX):
        return AUTO_REVIEW_SOURCE
    human, auto = episode_labels(episode)
    if human not in ("accepted", "declined") and auto == "accepted":
        return AUTO_REVIEW_SOURCE
    return HUMAN_OUTCOME_SOURCE


def _write_outcomes(root: Path, repo_id: str, report: dict[str, Any]) -> None:
    from .inspection import OUTCOMES_SIDECAR, OUTCOMES_SIDECAR_SCHEMA

    episodes = {
        str(index): {
            "outcome": "success",
            "outcome_source": entry.get("review_source") or review_source(entry),
            "notes": f"accepted in MCAP review: episode {entry['episode_id']}"
            + (f" ({entry['review_reason']})" if entry.get("review_reason") else ""),
        }
        for index, entry in enumerate(report["episodes"])
    }
    (root / OUTCOMES_SIDECAR).write_text(
        json.dumps(
            {"schema_version": OUTCOMES_SIDECAR_SCHEMA, "repo_id": repo_id, "episodes": episodes},
            indent=2,
            sort_keys=True,
        )
    )


def _source_commit(repo_root: Path) -> tuple[str | None, bool]:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = bool(
            subprocess.run(
                ["git", "status", "--porcelain", "--", "src/so101"],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        )
        return commit, dirty
    except (OSError, subprocess.CalledProcessError):
        return None, False


# The checkout keeps the tool in thor-worker/; a Thor build bundles it under
# scripts/ (scripts/package_thor_build.py BUNDLED).
MANIFEST_TOOL_PATHS = (
    Path("thor-worker/scripts/artifact_manifest.py"),
    Path("scripts/artifact_manifest.py"),
)


def _manifest_module(repo_root: Path) -> Any:
    candidates = [repo_root / relative for relative in MANIFEST_TOOL_PATHS]
    path = next((candidate for candidate in candidates if candidate.is_file()), None)
    if path is None:
        listed = ", ".join(str(candidate) for candidate in candidates)
        raise ExportError(f"artifact manifest tool is missing (looked in {listed})")
    spec = importlib.util.spec_from_file_location("so101_artifact_manifest", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass
class ExportResult:
    output: Path | None
    report: dict[str, Any]


def export_lerobot(
    store: Any,
    config: ExportConfig,
    output: Path,
    *,
    repo_id: str,
    episode_ids: Sequence[str] | None = None,
    dry_run: bool = False,
    dataset_cls: type | None = None,
    repo_root: Path = REPO_ROOT,
) -> ExportResult:
    """Export the accepted episodes of ``config.task`` to a new dataset at ``output``.

    Any rejected episode stops the export, so nothing is published with
    episodes silently dropped. Use ``episode_ids`` to choose the set explicitly.
    """
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise ExportError(f"{output} already exists; exports never overwrite a dataset")
    for relay in config.rois:
        if not relay.replace("_", "").isalnum():
            raise ExportError(f"invalid ROI camera name {relay!r}")
    selected, skipped = select_episodes(
        store.episodes(), config.tasks, episode_ids, labels=config.labels
    )
    if episode_ids is not None and skipped:
        raise ExportError(
            "requested episodes are not exportable: "
            + "; ".join(f"{s['episode_id']}: {s['reason']}" for s in skipped)
        )
    if not selected:
        raise ExportError(f"no accepted, saved episodes match {list(config.tasks)!r}")
    plans = []
    sampling = {}
    rejected = []
    views_seen: set[tuple[str, str]] = set()
    for episode in selected:
        try:
            streams = read_episode_streams(store, episode, include_depth=config.include_depth)
            source_fps, stride = _sample_control_ticks(streams, config)
            sampling[episode["id"]] = {
                "source_requested_fps": source_fps,
                "raw_control_ticks": len(streams.ticks),
                "control_tick_stride": stride,
            }
            if stride > 1:
                streams = replace(streams, ticks=streams.ticks[::stride])
            alignment = align_episode(
                episode["id"],
                [tick["timestamp_ns"] for tick in streams.ticks],
                {relay: streams.frame_times[relay] for relay in streams.views.values()},
                config,
            )
            kept = streams.ticks[alignment.first : alignment.last + 1]
            for tick in kept:
                ordered_vector(tick.get("observation"), "observation", episode["id"])
                ordered_vector(tick.get("action"), "action", episode["id"])
                ordered_vector(
                    tick.get("desired_action") or tick.get("action"),
                    "desired_action",
                    episode["id"],
                )
        except EpisodeRejected as error:
            rejected.append({"episode_id": error.episode_id, "reason": error.reason})
            continue
        views_seen.add((streams.views["table"], streams.views["wrist"]))
        plans.append((streams, alignment))
    unknown_roi = (set(config.rois) | set(config.resize)) - {
        relay for pair in views_seen for relay in pair
    }
    if unknown_roi:
        raise ExportError(f"ROI names cameras that are not task views: {sorted(unknown_roi)}")
    if len(views_seen) > 1:
        raise ExportError(f"episodes disagree on camera roles: {sorted(views_seen)}")
    depth_seen = {streams.depth_relays for streams, _ in plans}
    if len(depth_seen) > 1:
        raise ExportError(
            f"episodes disagree on which cameras recorded depth: {sorted(depth_seen)}"
        )
    report: dict[str, Any] = {
        "schema_version": EXPORT_SCHEMA_VERSION,
        "kind": "so101-mcap-lerobot-export",
        "repo_id": repo_id,
        "task": config.tasks[0] if len(config.tasks) == 1 else None,
        "tasks": list(config.tasks),
        "software_version": __version__,
        "gates": {
            "max_skew_ms": config.max_skew_ms,
            "max_control_gap_ms": config.max_control_gap_ms,
            "max_preroll_s": config.max_preroll_s,
            "max_postroll_s": config.max_postroll_s,
            "selection": "status == saved, task matches, decision == accepted",
            "labels": config.labels,
            "frame_match": "nearest host log time per task camera; ties take the earlier frame",
        },
        "skipped": skipped,
        "rejected": rejected,
        "episodes": [],
    }
    if rejected:
        report["result"] = "rejected"
        return ExportResult(None, report)
    table, wrist = next(iter(views_seen))
    report["camera_roles"] = {
        "table": table,
        "wrist": wrist,
        "image_keys": {"table": image_key("table"), "wrist": image_key("wrist")},
        "excluded_views": "every recorded view other than the two task views (OBSBOT included)",
        "source": "/recording/metadata camera_requirements.task_views",
    }
    report["rois"] = {relay: roi.as_dict() for relay, roi in sorted(config.rois.items())}
    report["resize"] = {
        relay: {"width": w, "height": h, "interpolation": "INTER_AREA", "after": "roi"}
        for relay, (w, h) in sorted(config.resize.items())
    }
    report["units"] = {
        "joint_order": STATE_NAMES,
        "per_joint": UNITS,
        "observation.state": "control_tick.observation (measured follower position)",
        "action": "control_tick.action (executed, safety-accepted command)",
        "desired_action": "control_tick.desired_action (leader request; not the action)",
        "normalization": "none; LeRobot computes dataset statistics at training time",
        "images": "RGB uint8, decoded from the recorded JPEG/PNG",
    }
    if config.include_depth and plans:
        from ..policy.depth_inputs import depth_key, spec

        depth_relays = plans[0][0].depth_relays
        report["depth"] = {
            **spec(),
            "image_keys": {
                role: depth_key(role)
                for role, relay in plans[0][0].views.items()
                if relay in depth_relays
            },
            "cameras": list(depth_relays),
            "storage": "LeRobot image feature (lossless PNG), not video",
            "frame_match": "color frames with a depth frame at the identical capture stamp",
            "roi": "the color ROI at the same pixels; resize INTER_NEAREST",
        }
    fps_values = {
        config.fps or sampling[streams.episode["id"]]["source_requested_fps"]
        for streams, _ in plans
    }
    if len(fps_values) != 1:
        raise ExportError(f"episodes have different recorded rates {sorted(fps_values)}; set --fps")
    fps = fps_values.pop()
    report["fps"] = fps
    report["timing"] = (
        f"frame k has timestamp k/{fps} s (LeRobot convention). The recorded control "
        "timestamps are kept per episode under timing; the action at frame k is the "
        "command executed in the same control step as observation k."
    )
    for streams, alignment in plans:
        episode = streams.episode
        report["episodes"].append(
            {
                "episode_id": episode["id"],
                "task": episode.get("task"),
                "reviewed_at_ns": episode.get("reviewed_at_ns"),
                "review_reason": episode.get("review_reason", ""),
                "review_source": review_source(episode),
                "robot_model": streams.metadata.get("robot_model"),
                "software_build": streams.metadata.get("software_build"),
                "wrist_mount": streams.metadata.get("wrist_mount"),
                "control_stream_id": streams.metadata.get("control_stream_id"),
                "backend": streams.ticks[0].get("backend"),
                **sampling[episode["id"]],
                "first_tick_ns": streams.ticks[alignment.first]["timestamp_ns"],
                "last_tick_ns": streams.ticks[alignment.last]["timestamp_ns"],
                "duplicate_ticks_dropped": streams.duplicate_ticks,
                "duplicate_frames_dropped": streams.duplicate_frames,
                "sources": [
                    {"name": path.name, "size": path.stat().st_size} for path in streams.sources
                ],
                "timing": alignment.report,
            }
        )
    report["initial_state"] = initial_state_summary(
        [streams.ticks[alignment.first] for streams, alignment in plans]
    )
    if dry_run:
        report["result"] = "dry_run"
        return ExportResult(None, report)
    for entry, (streams, _) in zip(report["episodes"], plans, strict=True):
        for source in entry["sources"]:
            path = next(p for p in streams.sources if p.name == source["name"])
            source["sha256"] = sha256_file(path)
    _write_dataset(store, plans, config, output, repo_id, fps, report, dataset_cls, repo_root)
    return ExportResult(output, report)


def _write_dataset(
    store: Any,
    plans: list[tuple[EpisodeStreams, Alignment]],
    config: ExportConfig,
    output: Path,
    repo_id: str,
    fps: int,
    report: dict[str, Any],
    dataset_cls: Any,
    repo_root: Path,
) -> None:
    import numpy as np

    from ..policy.depth_inputs import depth_key
    from ..policy.depth_inputs import spec as depth_spec

    if dataset_cls is None:
        from lerobot.datasets import LeRobotDataset  # type: ignore[import-not-found]

        dataset_cls = LeRobotDataset
    manifest_tool = _manifest_module(repo_root)
    commit, dirty = _source_commit(repo_root)
    report["source_commit"] = commit
    report["source_tree_dirty"] = dirty
    output.parent.mkdir(parents=True, exist_ok=True)
    staging_parent = Path(tempfile.mkdtemp(prefix=f".{output.name}-export-", dir=output.parent))
    staging = staging_parent / output.name
    dataset = None
    try:
        shapes: dict[str, tuple[int, int, int]] = {}
        boxes: dict[str, tuple[int, int, int, int] | None] = {}
        sources: dict[str, tuple[int, int]] = {}
        depth_shapes: dict[str, tuple[int, int, int]] = {}
        for streams, alignment in plans:
            relays = list(streams.views.values())
            wanted = {
                relay: {streams.frame_times[relay][i] for i in alignment.frame_index[relay]}
                for relay in relays
            }
            images = load_frames(store, streams, wanted)
            decoded: dict[str, dict[int, Any]] = {relay: {} for relay in relays}
            for relay in relays:
                for stamp, encoded in images[relay].items():
                    array, box, source = decode_rgb(
                        encoded, config.rois.get(relay), config.resize.get(relay)
                    )
                    shape = tuple(array.shape)
                    if shapes.setdefault(relay, shape) != shape:
                        raise ExportError(
                            f"{streams.episode['id']}: {relay} frames are {shape}, "
                            f"earlier frames were {shapes[relay]}"
                        )
                    if sources.setdefault(relay, source) != source:
                        raise ExportError(f"{relay} source frames changed size mid-export")
                    if boxes.setdefault(relay, box) != box:
                        raise ExportError(f"{relay} ROI resolved to different pixel boxes")
                    decoded[relay][stamp] = array
            depth_relays = streams.depth_relays if config.include_depth else ()
            depth_images = load_frames(
                store, streams, {relay: wanted[relay] for relay in depth_relays}, kind="depth"
            )
            depths: dict[str, dict[int, Any]] = {relay: {} for relay in depth_relays}
            for relay in depth_relays:
                for stamp, encoded in depth_images[relay].items():
                    array, box, source = decode_depth(
                        encoded, config.rois.get(relay), config.resize.get(relay)
                    )
                    if source != sources[relay] or box != boxes[relay]:
                        raise ExportError(
                            f"{streams.episode['id']}: {relay} depth is {source}, color is "
                            f"{sources[relay]}; depth must be aligned to the color frame"
                        )
                    shape = tuple(array.shape)
                    if depth_shapes.setdefault(relay, shape) != shape:
                        raise ExportError(f"{relay} depth frames changed shape mid-export")
                    depths[relay][stamp] = array
            if dataset is None:
                dataset = dataset_cls.create(
                    repo_id=repo_id,
                    fps=fps,
                    features=dataset_features(
                        {role: shapes[relay] for role, relay in streams.views.items()},
                        {
                            role: depth_shapes[relay]
                            for role, relay in streams.views.items()
                            if relay in depths
                        },
                    ),
                    root=staging,
                    robot_type="so_follower",
                    use_videos=True,
                    image_writer_threads=4 * len(shapes),
                )
            kept = streams.ticks[alignment.first : alignment.last + 1]
            ident = streams.episode["id"]
            for position, tick in enumerate(kept):
                frame: dict[str, Any] = {
                    "observation.state": np.asarray(
                        ordered_vector(tick["observation"], "observation", ident), np.float32
                    ),
                    "action": np.asarray(
                        ordered_vector(tick["action"], "action", ident), np.float32
                    ),
                    "desired_action": np.asarray(
                        ordered_vector(
                            tick.get("desired_action") or tick["action"], "desired_action", ident
                        ),
                        np.float32,
                    ),
                    "task": streams.episode["task"].strip(),
                }
                for role, relay in streams.views.items():
                    stamp = streams.frame_times[relay][alignment.frame_index[relay][position]]
                    frame[image_key(role)] = decoded[relay][stamp]
                    if relay in depths:
                        frame[depth_key(role)] = depths[relay][stamp]
                dataset.add_frame(frame)
            dataset.save_episode()
        assert dataset is not None
        dataset.finalize()
        report["image_shapes"] = {relay: list(shape) for relay, shape in shapes.items()}
        report["roi_pixels"] = {relay: list(box) for relay, box in boxes.items() if box}
        views = plans[0][0].views
        # What a rollout must do to a live frame before the policy sees it.
        report["image_preprocessing"] = {
            image_key(role): {
                "role": role,
                "camera": relay,
                "color": "RGB",
                "source_hw": list(sources[relay]),
                "roi": config.rois[relay].as_dict() if relay in config.rois else None,
                "roi_pixels": list(box) if (box := boxes.get(relay)) else None,
                "resize_wh": list(config.resize[relay]) if relay in config.resize else None,
                "interpolation": "INTER_AREA" if relay in config.resize else None,
                "shape_hwc": list(shapes[relay]),
            }
            for role, relay in views.items()
        }
        for role, relay in views.items():
            if relay not in depth_shapes:
                continue
            report["image_preprocessing"][depth_key(role)] = {
                **depth_spec(),
                "role": role,
                "camera": relay,
                "source_hw": list(sources[relay]),
                "roi": config.rois[relay].as_dict() if relay in config.rois else None,
                "roi_pixels": list(box) if (box := boxes.get(relay)) else None,
                "resize_wh": list(config.resize[relay]) if relay in config.resize else None,
                "shape_hwc": list(depth_shapes[relay]),
            }
        report["episode_index"] = {
            entry["episode_id"]: index for index, entry in enumerate(report["episodes"])
        }
        report["stats_check"] = stats_check(staging / "meta" / "stats.json")
        _write_outcomes(staging, repo_id, report)
        report["outcomes"] = (
            "so101_outcomes.json labels every exported episode success (source human: "
            "accepted in MCAP review)"
        )
        report["result"] = "exported"
        (staging / EXPORT_REPORT_NAME).write_text(json.dumps(report, indent=2, sort_keys=True))
        name = "".join(c if c.isalnum() or c in "._-" else "-" for c in output.name)[:128]
        if commit is None:
            raise ExportError("the export needs a git checkout to record its source commit")
        manifest_tool.create_bundle_manifest(
            staging, kind="dataset", name=name or "so101-export", source_commit=commit
        )
        if output.exists() or output.is_symlink():
            raise ExportError(f"{output} appeared during the export; not replacing it")
        os.rename(staging, output)
    finally:
        shutil.rmtree(staging_parent, ignore_errors=True)
