"""Deterministic unit tests for scripts/auto_review_mcap.py."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from so101.data.mcap_export import EpisodeStreams

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts/auto_review_mcap.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("auto_review_mcap", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mod = _load_module()


def _make_episode(
    episode_id: str,
    *,
    task: str = "unfold_yellow_cloth_v4",
    duration_s: float = 12.0,
    status: str = "saved",
    review_decision: str | None = None,
) -> dict[str, Any]:
    start = 1_000_000_000_000
    return {
        "id": episode_id,
        "task": task,
        "status": status,
        "review_decision": review_decision,
        "started_at_ns": start,
        "ended_at_ns": start + int(duration_s * 1e9),
        "starting_segment": "/tmp/fake.mcap",
    }


def _make_streams(
    episode: dict[str, Any],
    *,
    start_gripper: float = 2.0,
    gripper_span: float = 25.0,
    control_gap_ms: float = 33.3,
    frame_skew_ms: float = 4.0,
    clip_deg: float = 0.5,
) -> EpisodeStreams:
    start = episode["started_at_ns"]
    end = episode["ended_at_ns"]
    step_ns = int(control_gap_ms * 1e6)
    ticks = []
    times = []
    t = start
    i = 0
    while t <= end and i < 120:
        g = start_gripper + (gripper_span if i % 2 else 0.0)
        ticks.append(
            {
                "episode_id": episode["id"],
                "stream_id": "s1",
                "seq": i,
                "timestamp_ns": t,
                "observation": {"gripper.pos": g},
                "desired_action": {"shoulder_pan.pos": clip_deg},
                "action": {"shoulder_pan.pos": 0.0},
            }
        )
        times.append(t)
        t += step_ns
        i += 1
    skew_ns = int(frame_skew_ms * 1e6)
    return EpisodeStreams(
        episode=episode,
        metadata={"episode_id": episode["id"]},
        views={"table": "realsense", "wrist": "d405"},
        ticks=ticks,
        frame_times={
            "realsense": [ts + skew_ns for ts in times],
            "d405": [ts + skew_ns for ts in times],
        },
        sources=[Path("/tmp/fake.mcap")],
        duplicate_ticks=0,
        duplicate_frames={"realsense": 0, "d405": 0},
    )


class _FakeStore:
    def frame(self, episode_id: str, camera: str, seconds: float):
        if camera == "d405":
            return (b"wrist", 0, 0)
        if seconds <= 1.0:
            return (b"start", 0, 0)
        if seconds <= 10.0:
            return (b"mid", 0, 0)
        return (b"end", 0, 0)


def _clean_frame_fn(raw: bytes, _crop: float) -> Any:
    if raw == b"start":
        return mod.FrameMetrics(yellow_area=1000, luma_mean=115.0, sharpness=80.0)
    if raw == b"mid":
        return mod.FrameMetrics(yellow_area=1400, luma_mean=116.0, sharpness=80.0)
    if raw == b"end":
        return mod.FrameMetrics(yellow_area=1850, luma_mean=115.0, sharpness=80.0)
    return mod.FrameMetrics(yellow_area=0, luma_mean=118.0, sharpness=120.0)


def test_evaluate_accepts_clean_episode(monkeypatch: pytest.MonkeyPatch) -> None:
    ep = _make_episode("ep-clean", duration_s=12.0)
    monkeypatch.setattr(mod, "read_episode_streams", lambda _s, e: _make_streams(e))
    verdict = mod.evaluate_episode(
        _FakeStore(),
        ep,
        index=1,
        policy=mod.AutoReviewPolicy(),
        frame_fn=_clean_frame_fn,
    )
    assert verdict.decision == "accepted"
    assert verdict.reasons == []
    assert verdict.hsv_ratio == pytest.approx(1.85)
    assert verdict.luma_delta == pytest.approx(1.0)
    assert verdict.wrist_sharpness == pytest.approx(120.0)
    assert "auto-review pass" in verdict.reason_text


def test_evaluate_declines_short_and_long_outliers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "read_episode_streams", lambda _s, e: _make_streams(e))
    short_ep = _make_episode("ep-short", duration_s=1.8)
    long_ep = _make_episode("ep-long", duration_s=33.0)
    policy = mod.AutoReviewPolicy(min_duration_s=5.0, max_duration_s=30.0)

    v_short = mod.evaluate_episode(
        _FakeStore(), short_ep, index=1, policy=policy, frame_fn=_clean_frame_fn
    )
    v_long = mod.evaluate_episode(
        _FakeStore(), long_ep, index=2, policy=policy, frame_fn=_clean_frame_fn
    )
    assert v_short.decision == "declined"
    assert any("short(" in r for r in v_short.reasons)
    assert v_long.decision == "declined"
    assert any("long(" in r for r in v_long.reasons)


def test_evaluate_declines_non_monotonic_already_unfolded_episode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Catches #91-style episodes that start unfolded, fold mid-way, then unfold."""
    ep = _make_episode("ep-91-like", duration_s=17.9)
    monkeypatch.setattr(mod, "read_episode_streams", lambda _s, e: _make_streams(e))

    def reversal_frame_fn(raw: bytes, _crop: float) -> Any:
        if raw == b"start":
            return mod.FrameMetrics(yellow_area=2200, luma_mean=115.0, sharpness=80.0)
        if raw == b"mid":
            return mod.FrameMetrics(yellow_area=1200, luma_mean=115.0, sharpness=80.0)
        if raw == b"end":
            return mod.FrameMetrics(yellow_area=1880, luma_mean=116.0, sharpness=80.0)
        return mod.FrameMetrics(yellow_area=0, luma_mean=115.0, sharpness=90.0)

    verdict = mod.evaluate_episode(
        _FakeStore(),
        ep,
        index=91,
        policy=mod.AutoReviewPolicy(),
        frame_fn=reversal_frame_fn,
    )
    assert verdict.decision == "declined"
    assert any("hsv_ratio(" in r for r in verdict.reasons)
    assert any("non_monotonic_unfold(" in r for r in verdict.reasons)


def test_evaluate_declines_mid_reach_clip_luma_drift_and_wrist_blur(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ep = _make_episode("ep-noisy", duration_s=12.0)
    monkeypatch.setattr(
        mod,
        "read_episode_streams",
        lambda _s, e: _make_streams(e, start_gripper=35.0, clip_deg=28.0),
    )

    def degraded_frame_fn(raw: bytes, _crop: float) -> Any:
        if raw == b"start":
            return mod.FrameMetrics(yellow_area=1000, luma_mean=90.0, sharpness=80.0)
        if raw == b"mid":
            return mod.FrameMetrics(yellow_area=1400, luma_mean=145.0, sharpness=80.0)
        if raw == b"end":
            return mod.FrameMetrics(yellow_area=1850, luma_mean=110.0, sharpness=80.0)
        return mod.FrameMetrics(yellow_area=0, luma_mean=110.0, sharpness=5.0)

    verdict = mod.evaluate_episode(
        _FakeStore(),
        ep,
        index=4,
        policy=mod.AutoReviewPolicy(),
        frame_fn=degraded_frame_fn,
    )
    assert verdict.decision == "declined"
    assert any("mid_reach_start(" in r for r in verdict.reasons)
    assert any("safety_clip(" in r for r in verdict.reasons)
    assert any("luma_drift(" in r for r in verdict.reasons)
    assert any("wrist_blur(" in r for r in verdict.reasons)


def test_evaluate_skips_already_reviewed_and_unsaved(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "read_episode_streams", lambda _s, e: _make_streams(e))
    already = _make_episode("ep-done", review_decision="accepted")
    recording = _make_episode("ep-live", status="recording")
    policy = mod.AutoReviewPolicy(min_hsv_ratio=None, check_camera_quality=False)

    assert mod.evaluate_episode(_FakeStore(), already, index=1, policy=policy).decision == "skip"
    assert mod.evaluate_episode(_FakeStore(), recording, index=2, policy=policy).decision == "skip"


def test_apply_reviews_posts_exact_schema() -> None:
    captured: list[tuple[str, dict[str, Any]]] = []

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    def fake_urlopen(req, timeout=10.0):
        body = json.loads(req.data.decode("utf-8"))
        captured.append((req.full_url, body))
        return _FakeResp(json.dumps({"review_decision": body["decision"]}).encode("utf-8"))

    verdicts = [
        mod.EpisodeVerdict(
            index=1,
            episode_id="ep-a",
            task="unfold_yellow_cloth_v4",
            current_decision=None,
            decision="accepted",
            duration_s=12.0,
            gripper_span=25.0,
            hsv_ratio=1.8,
            luma_delta=1.0,
            wrist_sharpness=110.0,
            max_clip_deg=0.5,
            reasons=[],
            reason_text="auto-review pass (dur=12.0s)",
        ),
        mod.EpisodeVerdict(
            index=2,
            episode_id="ep-b",
            task="unfold_yellow_cloth_v4",
            current_decision="pending",
            decision="declined",
            duration_s=1.8,
            gripper_span=0.5,
            hsv_ratio=1.0,
            luma_delta=2.0,
            wrist_sharpness=95.0,
            max_clip_deg=0.2,
            reasons=["short(1.8s<5s)"],
            reason_text="auto-review fail: short(1.8s<5s)",
        ),
        mod.EpisodeVerdict(
            index=3,
            episode_id="ep-skip",
            task="unfold_yellow_cloth_v4",
            current_decision="accepted",
            decision="skip",
            duration_s=12.0,
            gripper_span=None,
            hsv_ratio=None,
            luma_delta=None,
            wrist_sharpness=None,
            max_clip_deg=None,
            reasons=["already accepted"],
            reason_text="skipped",
        ),
    ]

    applied, errors = mod.apply_reviews(
        verdicts, api_url="http://127.0.0.1:8000", opener=fake_urlopen
    )
    assert errors == []
    assert len(applied) == 2
    # The automatic label has its own route and never fills the operator's review.
    assert captured[0][0] == "http://127.0.0.1:8000/api/mcap/episodes/auto-review"
    assert captured[0][1]["decision"] == "accepted"
    assert captured[0][1]["verifier"] == "scripts/auto_review_mcap.py"
    assert "task_complete" not in captured[0][1]
    assert captured[1][1]["decision"] == "declined"
