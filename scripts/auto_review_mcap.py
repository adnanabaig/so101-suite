#!/usr/bin/env python3
"""Offline data-hygiene auto-reviewer for saved MCAP episodes.

Evaluates saved unreviewed (``None``) or ``pending`` MCAP episodes against
strictly local, deterministic + CV hygiene gates:

1. Duration bounds (cuts short taps and stalled multi-attempt outliers).
2. Exact ``mcap_export.py`` timing & camera sync gates.
3. Kinematics & control hygiene (gripper span, start gripper sanity,
   SafetyGuard desired-vs-executed clipping).
4. Camera & image quality (table luma range/drift, wrist Laplacian sharpness).
5. Visual task-completion check (3-point start/mid/end yellow-cloth unfold
   expansion + non-reversal check; opt-out via ``--no-hsv``).

Defaults to dry-run. Never opens motor buses, never sends robot commands, and
never transmits frames to any external service.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from so101 import JOINT_NAMES
from so101.config import get_settings
from so101.data.mcap_export import (
    EpisodeRejected,
    ExportConfig,
    align_episode,
    read_episode_streams,
)
from so101.services.mcap_review import McapReview
from so101.services.mcap_sessions import recorder_status

YELLOW_HSV_LOWER = (15, 70, 70)
YELLOW_HSV_UPPER = (42, 255, 255)


@dataclass(frozen=True)
class FrameMetrics:
    """Local CV quality metrics for one decoded camera frame."""

    yellow_area: int
    luma_mean: float
    sharpness: float


@dataclass(frozen=True)
class AutoReviewPolicy:
    """Objective quality gates for automatic MCAP episode review."""

    min_duration_s: float = 5.0
    max_duration_s: float | None = 30.0
    min_gripper_span: float = 10.0
    max_start_gripper: float | None = 20.0
    max_action_clip_deg: float | None = 20.0
    min_hsv_ratio: float | None = 1.35
    min_mid_to_start_ratio: float = 0.75
    hsv_camera: str = "realsense"
    wrist_camera: str = "d405"
    hsv_crop_left: float = 0.25
    hsv_min_start_px: int = 500
    check_camera_quality: bool = True
    min_luma: float = 40.0
    max_luma: float = 225.0
    max_luma_delta: float = 25.0
    min_wrist_sharpness: float = 15.0
    max_skew_ms: float = 50.0
    max_control_gap_ms: float = 100.0
    max_preroll_s: float = 3.0
    max_postroll_s: float = 0.5

    def __post_init__(self) -> None:
        if not math.isfinite(self.min_duration_s) or self.min_duration_s < 0:
            raise ValueError("min_duration_s must be non-negative and finite")
        if self.max_duration_s is not None and (
            not math.isfinite(self.max_duration_s) or self.max_duration_s <= self.min_duration_s
        ):
            raise ValueError("max_duration_s must exceed min_duration_s")
        if not math.isfinite(self.min_gripper_span) or self.min_gripper_span < 0:
            raise ValueError("min_gripper_span must be non-negative and finite")
        if self.min_hsv_ratio is not None and (
            not math.isfinite(self.min_hsv_ratio) or self.min_hsv_ratio <= 0
        ):
            raise ValueError("min_hsv_ratio must be positive and finite")
        if not (0.0 <= self.hsv_crop_left < 1.0):
            raise ValueError("hsv_crop_left must lie in [0, 1)")


@dataclass(frozen=True)
class EpisodeVerdict:
    """Grading outcome for one episode."""

    index: int
    episode_id: str
    task: str
    current_decision: str | None
    decision: Literal["accepted", "declined", "skip"]
    duration_s: float
    gripper_span: float | None
    hsv_ratio: float | None
    luma_delta: float | None
    wrist_sharpness: float | None
    max_clip_deg: float | None
    reasons: list[str]
    reason_text: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def inspect_frame(encoded_frame: bytes, *, crop_left: float = 0.25) -> FrameMetrics:
    """Compute local yellow-cloth area, mean luma, and Laplacian sharpness."""
    import cv2
    import numpy as np

    buf = np.frombuffer(encoded_frame, dtype=np.uint8)
    image = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Could not decode camera image")
    width = image.shape[1]
    crop = image[:, int(width * crop_left) :]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    luma_mean = float(gray.mean())
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(
        hsv,
        np.array(YELLOW_HSV_LOWER, dtype=np.uint8),
        np.array(YELLOW_HSV_UPPER, dtype=np.uint8),
    )
    return FrameMetrics(
        yellow_area=int(np.count_nonzero(mask)),
        luma_mean=luma_mean,
        sharpness=sharpness,
    )


def _max_action_clip(ticks: Sequence[dict[str, Any]]) -> float | None:
    """Return max |desired_action - action| across arm joints (degrees), if recorded."""
    arm_keys = [f"{joint}.pos" for joint in JOINT_NAMES if joint != "gripper"]
    worst: float | None = None
    for tick in ticks:
        desired = tick.get("desired_action")
        executed = tick.get("action")
        if not isinstance(desired, dict) or not isinstance(executed, dict):
            continue
        for key in arm_keys:
            if key in desired and key in executed:
                diff = abs(float(desired[key]) - float(executed[key]))
                worst = diff if worst is None else max(worst, diff)
    return worst


def _format_reason(
    decision: str,
    duration_s: float,
    gripper_span: float | None,
    hsv_ratio: float | None,
    luma_delta: float | None,
    wrist_sharpness: float | None,
    reasons: Sequence[str],
) -> str:
    metrics = [f"dur={duration_s:.1f}s"]
    if gripper_span is not None:
        metrics.append(f"grip={gripper_span:.1f}")
    if hsv_ratio is not None:
        metrics.append(f"hsv={hsv_ratio:.2f}x")
    if luma_delta is not None:
        metrics.append(f"dluma={luma_delta:.1f}")
    if wrist_sharpness is not None:
        metrics.append(f"sharp={wrist_sharpness:.0f}")
    metric_str = ", ".join(metrics)
    if decision == "accepted":
        return f"auto-review pass ({metric_str})"
    joined = "; ".join(reasons)
    return f"auto-review fail: {joined} ({metric_str})"


def evaluate_episode(
    store: Any,
    episode: dict[str, Any],
    *,
    index: int,
    policy: AutoReviewPolicy,
    frame_fn: Callable[[bytes, float], FrameMetrics] | None = None,
) -> EpisodeVerdict:
    """Evaluate one saved episode against all configured gates without mutating state."""
    eid = str(episode.get("id", ""))
    task = str(episode.get("task") or "").strip()
    current = episode.get("review_decision")
    started = episode.get("started_at_ns") or 0
    ended = episode.get("ended_at_ns") or 0
    duration_s = max(0.0, (ended - started) / 1e9) if ended and started else 0.0

    if episode.get("status") != "saved" or not ended or not episode.get("starting_segment"):
        return EpisodeVerdict(
            index=index,
            episode_id=eid,
            task=task,
            current_decision=current,
            decision="skip",
            duration_s=round(duration_s, 2),
            gripper_span=None,
            hsv_ratio=None,
            luma_delta=None,
            wrist_sharpness=None,
            max_clip_deg=None,
            reasons=[f"status={episode.get('status')!r} (not saved/finalized)"],
            reason_text="skipped: not saved/finalized",
        )

    if current in ("accepted", "declined"):
        return EpisodeVerdict(
            index=index,
            episode_id=eid,
            task=task,
            current_decision=current,
            decision="skip",
            duration_s=round(duration_s, 2),
            gripper_span=None,
            hsv_ratio=None,
            luma_delta=None,
            wrist_sharpness=None,
            max_clip_deg=None,
            reasons=[f"already {current}"],
            reason_text=f"skipped: already {current}",
        )

    reasons: list[str] = []
    if duration_s < policy.min_duration_s:
        reasons.append(f"short({duration_s:.1f}s<{policy.min_duration_s:g}s)")
    if policy.max_duration_s is not None and duration_s > policy.max_duration_s:
        reasons.append(f"long({duration_s:.1f}s>{policy.max_duration_s:g}s)")

    gripper_span: float | None = None
    max_clip_deg: float | None = None
    export_cfg = ExportConfig(
        task=task or "_unnamed",
        max_skew_ms=policy.max_skew_ms,
        max_control_gap_ms=policy.max_control_gap_ms,
        max_preroll_s=policy.max_preroll_s,
        max_postroll_s=policy.max_postroll_s,
    )
    try:
        streams = read_episode_streams(store, episode)
        tick_times = [tick["timestamp_ns"] for tick in streams.ticks]
        align_episode(eid, tick_times, streams.frame_times, export_cfg)
        grippers = [float(tick["observation"]["gripper.pos"]) for tick in streams.ticks]
        if grippers:
            gripper_span = max(grippers) - min(grippers)
            if gripper_span < policy.min_gripper_span:
                reasons.append(
                    f"low_gripper_motion({gripper_span:.1f}<{policy.min_gripper_span:g})"
                )
            if policy.max_start_gripper is not None and grippers[0] > policy.max_start_gripper:
                reasons.append(
                    f"mid_reach_start(gripper0={grippers[0]:.1f}>{policy.max_start_gripper:g})"
                )
        max_clip_deg = _max_action_clip(streams.ticks)
        if (
            policy.max_action_clip_deg is not None
            and max_clip_deg is not None
            and max_clip_deg > policy.max_action_clip_deg
        ):
            reasons.append(f"safety_clip({max_clip_deg:.1f}deg>{policy.max_action_clip_deg:g}deg)")
    except EpisodeRejected as exc:
        reasons.append(f"export:{exc.reason}")
    except Exception as exc:
        reasons.append(f"stream_error:{type(exc).__name__}:{exc}")

    measure = frame_fn or (lambda raw, crop: inspect_frame(raw, crop_left=crop))
    hsv_ratio: float | None = None
    luma_delta: float | None = None
    wrist_sharpness: float | None = None

    if policy.min_hsv_ratio is not None or policy.check_camera_quality:
        try:
            start_s = min(0.5, duration_s * 0.1)
            mid_s = max(start_s, duration_s * 0.5)
            end_s = max(start_s, duration_s - 0.5)
            f0, _, _ = store.frame(eid, policy.hsv_camera, start_s)
            fm, _, _ = store.frame(eid, policy.hsv_camera, mid_s)
            f1, _, _ = store.frame(eid, policy.hsv_camera, end_s)
            m0 = measure(f0, policy.hsv_crop_left)
            mm = measure(fm, policy.hsv_crop_left)
            m1 = measure(f1, policy.hsv_crop_left)

            if policy.check_camera_quality:
                lumas = (m0.luma_mean, mm.luma_mean, m1.luma_mean)
                luma_delta = max(lumas) - min(lumas)
                if min(lumas) < policy.min_luma or max(lumas) > policy.max_luma:
                    reasons.append(
                        f"luma_range({min(lumas):.0f}..{max(lumas):.0f}"
                        f" outside {policy.min_luma:g}..{policy.max_luma:g})"
                    )
                if luma_delta > policy.max_luma_delta:
                    reasons.append(f"luma_drift({luma_delta:.1f}>{policy.max_luma_delta:g})")

            if policy.min_hsv_ratio is not None:
                hsv_ratio = (
                    (m1.yellow_area / m0.yellow_area)
                    if m0.yellow_area >= policy.hsv_min_start_px
                    else 0.0
                )
                if hsv_ratio < policy.min_hsv_ratio:
                    reasons.append(f"hsv_ratio({hsv_ratio:.2f}x<{policy.min_hsv_ratio:g}x)")
                if (
                    m0.yellow_area >= policy.hsv_min_start_px
                    and (mm.yellow_area / m0.yellow_area) < policy.min_mid_to_start_ratio
                ):
                    reasons.append(
                        f"non_monotonic_unfold(mid/start={mm.yellow_area / m0.yellow_area:.2f}x"
                        f"<{policy.min_mid_to_start_ratio:g}x)"
                    )
        except Exception as exc:
            reasons.append(f"table_frame_error:{type(exc).__name__}:{exc}")

    if policy.check_camera_quality and policy.min_wrist_sharpness > 0:
        try:
            mid_s = max(0.2, duration_s * 0.5)
            fw, _, _ = store.frame(eid, policy.wrist_camera, mid_s)
            mw = measure(fw, 0.0)
            wrist_sharpness = mw.sharpness
            if wrist_sharpness < policy.min_wrist_sharpness:
                reasons.append(
                    f"wrist_blur(sharp={wrist_sharpness:.1f}<{policy.min_wrist_sharpness:g})"
                )
        except Exception as exc:
            reasons.append(f"wrist_frame_error:{type(exc).__name__}:{exc}")

    decision: Literal["accepted", "declined"] = "declined" if reasons else "accepted"
    reason_text = _format_reason(
        decision, duration_s, gripper_span, hsv_ratio, luma_delta, wrist_sharpness, reasons
    )
    return EpisodeVerdict(
        index=index,
        episode_id=eid,
        task=task,
        current_decision=current,
        decision=decision,
        duration_s=round(duration_s, 2),
        gripper_span=round(gripper_span, 2) if gripper_span is not None else None,
        hsv_ratio=round(hsv_ratio, 3) if hsv_ratio is not None else None,
        luma_delta=round(luma_delta, 2) if luma_delta is not None else None,
        wrist_sharpness=round(wrist_sharpness, 2) if wrist_sharpness is not None else None,
        max_clip_deg=round(max_clip_deg, 2) if max_clip_deg is not None else None,
        reasons=reasons,
        reason_text=reason_text[:1000],
    )


def plan_reviews(
    store: Any,
    episodes: Sequence[dict[str, Any]],
    *,
    tasks: Sequence[str],
    policy: AutoReviewPolicy,
    frame_fn: Callable[[bytes, float], FrameMetrics] | None = None,
) -> list[EpisodeVerdict]:
    """Evaluate all episodes matching any requested task."""
    wanted = {task.strip() for task in tasks if task.strip()}
    if not wanted:
        raise ValueError("Provide at least one non-empty --task")
    verdicts: list[EpisodeVerdict] = []
    for idx, episode in enumerate(episodes, start=1):
        task = str(episode.get("task") or "").strip()
        if task not in wanted:
            continue
        verdicts.append(
            evaluate_episode(store, episode, index=idx, policy=policy, frame_fn=frame_fn)
        )
    return verdicts


def post_review(
    api_url: str,
    verdict: EpisodeVerdict,
    *,
    timeout_s: float = 10.0,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> dict[str, Any]:
    """Record one automatic label through ``POST /api/mcap/episodes/auto-review``.

    The label sits beside the operator's review and never replaces it.
    """
    if verdict.decision not in ("accepted", "declined"):
        raise ValueError(f"Cannot submit verdict with decision={verdict.decision!r}")
    payload = {
        "episode_id": verdict.episode_id,
        "decision": verdict.decision,
        "reason": verdict.reason_text,
        "verifier": "scripts/auto_review_mcap.py",
    }
    url = f"{api_url.rstrip('/')}/api/mcap/episodes/auto-review"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener(request, timeout=timeout_s) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else {}


def apply_reviews(
    verdicts: Sequence[EpisodeVerdict],
    *,
    api_url: str,
    timeout_s: float = 10.0,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Submit all non-skipped verdicts through the API, returning (applied, errors)."""
    applied: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for verdict in verdicts:
        if verdict.decision == "skip":
            continue
        try:
            result = post_review(api_url, verdict, timeout_s=timeout_s, opener=opener)
            applied.append(
                {
                    "index": verdict.index,
                    "episode_id": verdict.episode_id,
                    "task": verdict.task,
                    "decision": result.get("review_decision", verdict.decision),
                }
            )
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            errors.append(
                {
                    "episode_id": verdict.episode_id,
                    "error": f"HTTP {exc.code}: {detail}",
                }
            )
        except Exception as exc:
            errors.append({"episode_id": verdict.episode_id, "error": str(exc)})
    return applied, errors


def _resolve_store(
    data_dir: Path | None,
    recordings: Path | None,
    episodes: Sequence[dict[str, Any]],
) -> tuple[Path, Path, McapReview]:
    state = (data_dir if data_dir is not None else get_settings().data_dir).resolve()
    if recordings is not None:
        raw = recordings.resolve()
    else:
        recorded_root = recorder_status(state).get("storage_path")
        if recorded_root and Path(recorded_root).is_dir():
            raw = Path(recorded_root).resolve()
        else:
            inferred: Path | None = None
            for ep in reversed(episodes):
                seg = ep.get("starting_segment")
                if seg and Path(seg).parent.is_dir():
                    inferred = Path(seg).parent.resolve()
                    break
            raw = inferred or (state / "mcap").resolve()
    return state, raw, McapReview(state, raw)


def _print_summary(verdicts: Sequence[EpisodeVerdict], *, applied: bool) -> None:
    by_task: dict[str, list[EpisodeVerdict]] = {}
    for verdict in verdicts:
        by_task.setdefault(verdict.task, []).append(verdict)
    mode = "APPLIED" if applied else "DRY-RUN"
    for task, items in by_task.items():
        acc = [v for v in items if v.decision == "accepted"]
        dec = [v for v in items if v.decision == "declined"]
        skp = [v for v in items if v.decision == "skip"]
        print(f"=== {task} [{mode}] ({len(items)} episodes) ===")
        print(f"  skipped (already reviewed / unsaved): {len(skp)}")
        if acc:
            durs = [v.duration_s for v in acc]
            hsvs = [v.hsv_ratio for v in acc if v.hsv_ratio is not None]
            hsv_msg = f"; hsv {min(hsvs):.2f}..{max(hsvs):.2f}x" if hsvs else ""
            print(
                f"  ACCEPT:  {len(acc)} "
                f"(dur {min(durs):.1f}..{max(durs):.1f}s, "
                f"med {statistics.median(durs):.1f}s{hsv_msg})"
            )
        else:
            print("  ACCEPT:  0")
        print(f"  DECLINE: {len(dec)}")
        for item in dec:
            print(f"    #{item.index} {item.episode_id[:8]} -> {item.reason_text}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Auto-review saved MCAP episodes via local hygiene gates (dry-run by default)."
    )
    parser.add_argument(
        "--task",
        action="append",
        required=True,
        help="Exact task label to grade (repeatable).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Suite data directory containing mcap/episodes.json.",
    )
    parser.add_argument(
        "--recordings",
        type=Path,
        default=None,
        help="Directory containing finalized .mcap segments.",
    )
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="Running so101 API base URL for POST /api/mcap/episodes/review.",
    )
    parser.add_argument("--min-duration", type=float, default=5.0, help="Min episode duration (s).")
    parser.add_argument(
        "--max-duration",
        type=float,
        default=30.0,
        help="Max episode duration (s); pass 0 to disable upper bound.",
    )
    parser.add_argument(
        "--min-gripper-span",
        type=float,
        default=10.0,
        help="Min gripper motion range (0..100 scale); pass 0 to disable.",
    )
    parser.add_argument(
        "--max-start-gripper",
        type=float,
        default=20.0,
        help="Max initial gripper opening (0..100); pass 0 to disable.",
    )
    parser.add_argument(
        "--max-action-clip-deg",
        type=float,
        default=20.0,
        help="Max desired-vs-executed SafetyGuard clip (deg); pass 0 to disable.",
    )
    parser.add_argument(
        "--min-hsv-ratio",
        type=float,
        default=1.35,
        help="Min end/start yellow cloth area ratio on table view.",
    )
    parser.add_argument(
        "--no-hsv",
        action="store_true",
        help="Disable the yellow-cloth HSV visual completion gate.",
    )
    parser.add_argument(
        "--no-camera-quality",
        action="store_true",
        help="Disable luma stability and wrist Laplacian sharpness checks.",
    )
    parser.add_argument("--min-wrist-sharpness", type=float, default=15.0)
    parser.add_argument("--max-luma-delta", type=float, default=25.0)
    parser.add_argument("--max-skew-ms", type=float, default=50.0)
    parser.add_argument("--max-control-gap-ms", type=float, default=100.0)
    parser.add_argument("--max-preroll-s", type=float, default=3.0)
    parser.add_argument("--max-postroll-s", type=float, default=0.5)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="POST decisions to /api/mcap/episodes/review (default is dry-run).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print machine-readable JSON report.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    policy = AutoReviewPolicy(
        min_duration_s=args.min_duration,
        max_duration_s=None if args.max_duration <= 0 else args.max_duration,
        min_gripper_span=args.min_gripper_span,
        max_start_gripper=None if args.max_start_gripper <= 0 else args.max_start_gripper,
        max_action_clip_deg=None if args.max_action_clip_deg <= 0 else args.max_action_clip_deg,
        min_hsv_ratio=None if args.no_hsv else args.min_hsv_ratio,
        check_camera_quality=not args.no_camera_quality,
        min_wrist_sharpness=args.min_wrist_sharpness,
        max_luma_delta=args.max_luma_delta,
        max_skew_ms=args.max_skew_ms,
        max_control_gap_ms=args.max_control_gap_ms,
        max_preroll_s=args.max_preroll_s,
        max_postroll_s=args.max_postroll_s,
    )
    state_dir = (args.data_dir if args.data_dir is not None else get_settings().data_dir).resolve()
    episodes_path = state_dir / "mcap/episodes.json"
    if not episodes_path.is_file():
        print(f"episodes.json not found at {episodes_path}", file=sys.stderr)
        return 1
    episodes = json.loads(episodes_path.read_text(encoding="utf-8")).get("episodes", [])
    _, _, store = _resolve_store(args.data_dir, args.recordings, episodes)
    verdicts = plan_reviews(store, episodes, tasks=args.task, policy=policy)

    applied: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    if args.apply:
        applied, errors = apply_reviews(verdicts, api_url=args.api_url)

    if args.as_json:
        print(
            json.dumps(
                {
                    "mode": "apply" if args.apply else "dry_run",
                    "verdicts": [v.as_dict() for v in verdicts],
                    "applied": applied,
                    "errors": errors,
                },
                indent=2,
            )
        )
    else:
        _print_summary(verdicts, applied=args.apply)
        if errors:
            print(f"ERRORS ({len(errors)}):", file=sys.stderr)
            for err in errors:
                print(f"  {err['episode_id']}: {err['error']}", file=sys.stderr)

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
