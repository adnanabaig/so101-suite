"""Offline capture checks and provenance for supervised pick-and-place trials."""

from __future__ import annotations

import json
import math
import uuid
from pathlib import Path
from typing import Annotated, Literal

import typer
from mcap.exceptions import McapError

from .atomic_io import atomic_write_json
from .config import get_settings
from .services.mcap_review import McapReview
from .services.mcap_sessions import recorder_status

app = typer.Typer(help="Check saved MCAPs and link a supervised trial without moving the arm.")
CAMERAS = ("realsense", "d405")


def _store(data_dir: Path | None, recordings: Path | None) -> McapReview:
    state = data_dir if data_dir is not None else get_settings().data_dir
    recorded_root = recorder_status(state).get("storage_path")
    raw = recordings if recordings is not None else Path(recorded_root or state / "mcap")
    return McapReview(state, raw)


def check_episode(store: McapReview, episode_id: str, *, max_skew_ms: float = 50) -> dict:
    import cv2
    import numpy as np

    if not math.isfinite(max_skew_ms) or max_skew_ms <= 0:
        raise ValueError("The screening skew limit must be positive and finite")
    timeline = store.timeline(episode_id)
    episode = timeline["episode"]
    ticks = timeline["ticks"]
    issues = []
    if episode.get("status") != "saved":
        issues.append("Episode was interrupted or was never saved")
    if timeline["samples_without_episode_identity"]:
        issues.append("Some control ticks have no episode identity")
    if len(ticks) < 2:
        issues.append("Fewer than two control ticks")
    if timeline["max_control_gap_seconds"] * 1000 > 100:
        issues.append("A control gap exceeded the 100 ms screening limit")
    samples = []
    for fraction in (0.1, 0.3, 0.5, 0.7, 0.9):
        seconds = ticks[round((len(ticks) - 1) * fraction)]["seconds"]
        sample: dict = {"control_seconds": seconds, "cameras": {}}
        stamps = []
        for camera in CAMERAS:
            try:
                encoded, stamp, target = store.frame(episode_id, camera, seconds)
                image = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
                if image is None:
                    raise ValueError("Camera image could not be decoded")
                skew = (stamp - target) / 1e6
                stamps.append(stamp)
                sample["cameras"][camera] = {
                    "frame_time_ns": stamp,
                    "skew_ms": skew,
                    "width": image.shape[1],
                    "height": image.shape[0],
                }
                if abs(skew) > max_skew_ms:
                    issues.append(f"{camera} frame exceeded skew limit at {seconds:.3f} s")
            except (OSError, ValueError, cv2.error) as error:
                issues.append(f"{camera} at {seconds:.3f} s: {error}")
        if len(stamps) == 2:
            sample["camera_pair_skew_ms"] = abs(stamps[0] - stamps[1]) / 1e6
            if sample["camera_pair_skew_ms"] > max_skew_ms:
                issues.append(f"Camera pair exceeded skew limit at {seconds:.3f} s")
        samples.append(sample)
    return {
        "episode_id": episode_id,
        "source": episode.get("source"),
        "control_samples": timeline["sample_count"],
        "control_hz": timeline["measured_control_hz"],
        "control_max_gap_seconds": timeline["max_control_gap_seconds"],
        "screening_max_skew_ms": max_skew_ms,
        "samples": samples,
        "issues": issues,
        "playback_screen_passed": not issues,
    }


DataDir = Annotated[Path | None, typer.Option(help="Suite data directory for episode annotations.")]
Recordings = Annotated[Path | None, typer.Option(help="Override the recorder's MCAP directory.")]


@app.command("check")
def check(
    episode_id: str,
    data_dir: DataDir = None,
    recordings: Recordings = None,
    max_skew_ms: float = 50,
) -> None:
    """Decode five synchronized checkpoints and report gaps and skew."""
    try:
        result = check_episode(_store(data_dir, recordings), episode_id, max_skew_ms=max_skew_ms)
    except (OSError, ValueError, McapError, ImportError) as error:
        typer.echo(f"Capture check could not complete: {error}", err=True)
        raise typer.Exit(1) from error
    typer.echo(json.dumps(result, indent=2))
    if not result["playback_screen_passed"]:
        raise typer.Exit(1)


@app.command("link")
def link(
    attempt_id: str,
    recovery_id: str,
    origin: Annotated[Literal["same_state", "recreated"], typer.Option()],
    checkpoint: Annotated[str, typer.Option(help="Policy checkpoint used for the attempt.")],
    outcome: Annotated[Literal["success", "failure", "aborted"], typer.Option()],
    data_dir: DataDir = None,
    recordings: Recordings = None,
) -> None:
    """Save a trial manifest referencing two existing, finalized MCAP episodes."""
    store = _store(data_dir, recordings)
    try:
        if attempt_id == recovery_id or not checkpoint.strip():
            raise ValueError("Use distinct episode IDs and identify the attempt checkpoint")
        attempt = store.episode(attempt_id)
        recovery = store.episode(recovery_id)
        if attempt.get("source") != "policy_rollout":
            raise ValueError("Attempt must be a recorded policy rollout")
        if recovery.get("source") != "leader_teleop" or recovery.get("status") != "saved":
            raise ValueError("Recovery must be a saved leader teleop episode")
        if attempt["ended_at_ns"] > recovery["started_at_ns"]:
            raise ValueError("Recovery must begin after the recorded attempt ends")
        for episode in (attempt, recovery):
            store.sources(episode)
        trial_id = uuid.uuid4().hex
        path = store.data_dir / "trials" / f"{trial_id}.json"
        atomic_write_json(
            path,
            {
                "schema_version": 1,
                "trial_id": trial_id,
                "attempt_episode_id": attempt_id,
                "recovery_episode_id": recovery_id,
                "recovery_origin": origin,
                "outcome": outcome,
                "policy_checkpoint": checkpoint.strip(),
                "training_review": "pending",
            },
        )
    except (OSError, ValueError, McapError) as error:
        typer.echo(f"Trial not linked: {error}", err=True)
        raise typer.Exit(1) from error
    typer.echo(str(path))
