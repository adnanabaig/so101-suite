#!/usr/bin/env python3
"""Safe CUDA ACT rollout client speaking strictly through RobotManager's lease API.

Designed to run inside Thor's GPU training environment (``train-gpu``) so live
ACT inference runs on CUDA (~40-60 ms per chunk pass instead of >2 s on CPU)
while ``so101-thor.service`` (``RobotManager``) retains sole ownership of the
motor bus, SafetyGuard, watchdog, E-stop, Halt, and Home semantics.

Safety defaults:
- Defaults to ``--dry-run`` (reads live cameras + joint state, runs CUDA
  inference, prints predicted targets and latency, acquires NO lease, sends NO
  motion).
- ``--execute`` verifies ``mode == "idle"``, ``stop_state == "none"``,
  ``estopped == False``, and ``home_ready == True`` before acquiring a lease,
  runs CUDA warmup before arming, applies a per-tick client-side slew cap on
  top of RobotManager's SafetyGuard, and always ends with
  ``DELETE /api/control/lease/{id}`` (owner-scoped HALT, never silent torque-off).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from so101 import JOINT_NAMES
from so101.policy.image_inputs import prepare_policy_images


@dataclass(frozen=True)
class RolloutConfig:
    checkpoint: Path
    api_url: str = "http://127.0.0.1:8000"
    table_snapshot_url: str = "http://127.0.0.1:8770/snapshot.jpg"
    wrist_snapshot_url: str = "http://127.0.0.1:8771/snapshot.jpg"
    source: str = "gpu_act_rollout"
    fps: float = 30.0
    max_seconds: float = 20.0
    lease_ttl_s: float = 15.0
    command_ttl_ms: int = 500
    max_step_deg: float = 6.0
    max_gripper_step: float = 10.0
    n_action_steps: int | None = 50
    first_chunk_steps: int | None = None
    temporal_ensemble_coeff: float | None = None
    min_frame_luma: float = 40.0
    require_home_ready: bool = True
    execute: bool = False
    dry_run_steps: int = 5


def clamp_step(
    current: Mapping[str, float],
    target: Mapping[str, float],
    *,
    max_step_deg: float,
    max_gripper_step: float,
) -> dict[str, float]:
    """Rate-limit one command tick toward ``target`` from ``current``."""
    bounded: dict[str, float] = {}
    for joint in JOINT_NAMES:
        cur = float(current[joint])
        dst = float(target[joint])
        if not (math.isfinite(cur) and math.isfinite(dst)):
            raise ValueError(f"Non-finite joint value for {joint}: cur={cur}, dst={dst}")
        limit = max_gripper_step if joint == "gripper" else max_step_deg
        delta = dst - cur
        if abs(delta) > limit:
            dst = cur + math.copysign(limit, delta)
        bounded[joint] = dst
    return bounded


def check_camera_lighting(table_rgb: np.ndarray, wrist_rgb: np.ndarray, *, min_luma: float) -> None:
    """Refuse to arm if either camera is dark/occluded (e.g. room lights off)."""
    if min_luma <= 0:
        return
    for name, frame in (("table", table_rgb), ("wrist", wrist_rgb)):
        mean_luma = float(frame.mean())
        if mean_luma < min_luma:
            raise RuntimeError(
                f"Refused: {name} camera is too dark (mean luma {mean_luma:.1f} < {min_luma:g}; "
                "turn on room lights / uncover lens before arming)"
            )


def check_preconditions(status: Mapping[str, Any], *, require_home_ready: bool = True) -> None:
    """Refuse to arm unless RobotManager reports a clean, idle, unlatched state."""
    if status.get("estopped"):
        raise RuntimeError("Refused: robot is E-stopped")
    stop_state = status.get("stop_state")
    if stop_state not in (None, "none"):
        raise RuntimeError(f"Refused: stop_state is {stop_state!r}, expected 'none'")
    mode = status.get("mode")
    if mode != "idle":
        raise RuntimeError(f"Refused: robot mode is {mode!r}, expected 'idle'")
    if require_home_ready and not status.get("home_ready"):
        raise RuntimeError("Refused: home_ready is False (press Home first)")


def obs_dict_to_joints(observation: Mapping[str, Any]) -> dict[str, float]:
    """Extract canonical ``JOINT_NAMES`` floats from ``<joint>.pos`` or bare keys."""
    result: dict[str, float] = {}
    for joint in JOINT_NAMES:
        if f"{joint}.pos" in observation:
            result[joint] = float(observation[f"{joint}.pos"])
        elif joint in observation:
            result[joint] = float(observation[joint])
        else:
            raise KeyError(f"Missing joint {joint!r} in observation keys {sorted(observation)}")
    return result


def joints_to_state_array(joints: Mapping[str, float]) -> np.ndarray:
    return np.array([float(joints[joint]) for joint in JOINT_NAMES], dtype=np.float32)


def http_json(
    url: str,
    *,
    method: str = "GET",
    payload: Mapping[str, Any] | None = None,
    timeout_s: float = 5.0,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with opener(req, timeout=timeout_s) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def fetch_rgb_snapshot(
    url: str,
    *,
    timeout_s: float = 3.0,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> np.ndarray:
    """Fetch a JPEG/PNG snapshot and return an HxWx3 uint8 RGB array."""
    import cv2

    with opener(url, timeout=timeout_s) as resp:
        raw = resp.read()
    bgr = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if bgr is None:
        raise RuntimeError(f"Could not decode camera snapshot from {url}")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def read_idle_joints_ws(api_url: str, *, timeout_s: float = 3.0) -> dict[str, float]:
    """Read one joint observation from ``/ws/telemetry`` without acquiring a lease."""
    import websockets

    ws_url = api_url.rstrip("/").replace("http://", "ws://").replace("https://", "wss://")
    ws_url = f"{ws_url}/ws/telemetry"

    async def _once() -> dict[str, float]:
        async with websockets.connect(ws_url, open_timeout=timeout_s) as ws:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout_s))
            obs = msg.get("observation")
            if not isinstance(obs, dict):
                raise RuntimeError(f"Telemetry message missing 'observation': {list(msg)}")
            return obs_dict_to_joints(obs)

    return asyncio.run(_once())


def _prepare_obs(
    policy: Any,
    joints: Mapping[str, float],
    table_rgb: np.ndarray,
    wrist_rgb: np.ndarray,
) -> dict[str, np.ndarray]:
    """Build and crop/resize observation identically to PolicyRunner."""
    obs: dict[str, np.ndarray] = {
        "observation.state": joints_to_state_array(joints),
        "observation.images.table": table_rgb,
        "observation.images.wrist": wrist_rgb,
    }
    declared = getattr(policy, "input_feature_keys", None)
    if declared is not None:
        for role, camera in (("table", "camera1"), ("wrist", "camera2")):
            alias = f"observation.images.{camera}"
            if alias in declared:
                obs[alias] = obs[f"observation.images.{role}"]
        obs = {key: value for key, value in obs.items() if key in declared}
    return prepare_policy_images(
        obs,
        declared=declared,
        preprocessing=getattr(policy, "image_preprocessing", None),
        expected_shapes=getattr(policy, "input_image_shapes", None),
    )


def _extract_action_dict(raw_action: Any) -> dict[str, float]:
    if isinstance(raw_action, Mapping):
        return obs_dict_to_joints(raw_action)
    arr = np.asarray(raw_action, dtype=np.float32).reshape(-1)
    if arr.size != len(JOINT_NAMES):
        raise ValueError(f"Expected {len(JOINT_NAMES)} action dims, got {arr.size}")
    return {joint: float(arr[i]) for i, joint in enumerate(JOINT_NAMES)}


def run_dry_run(
    config: RolloutConfig,
    policy: Any,
    *,
    http_fn: Callable[..., dict[str, Any]] = http_json,
    snapshot_fn: Callable[[str], np.ndarray] = fetch_rgb_snapshot,
    ws_joints_fn: Callable[[str], dict[str, float]] = read_idle_joints_ws,
) -> dict[str, Any]:
    """Verify status, live frames, and CUDA inference latency with zero arm motion."""
    base = config.api_url.rstrip("/")
    status = http_fn(f"{base}/api/robot/status", method="GET")
    joints = ws_joints_fn(base)
    table_rgb = snapshot_fn(config.table_snapshot_url)
    wrist_rgb = snapshot_fn(config.wrist_snapshot_url)

    obs = _prepare_obs(policy, joints, table_rgb, wrist_rgb)
    applied_steps, applied_te = configure_act_inference(
        policy,
        n_action_steps=config.n_action_steps,
        temporal_ensemble_coeff=config.temporal_ensemble_coeff,
    )
    policy.reset()
    t_warm = time.perf_counter()
    _ = _extract_action_dict(policy.select_action(obs))
    warmup_ms = (time.perf_counter() - t_warm) * 1000.0

    policy.reset()
    latencies_ms: list[float] = []
    preds: list[dict[str, float]] = []
    for _ in range(max(1, config.dry_run_steps)):
        t0 = time.perf_counter()
        pred = _extract_action_dict(policy.select_action(obs))
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        preds.append(pred)

    first_delta = {j: round(preds[0][j] - joints[j], 2) for j in JOINT_NAMES}
    clamped = clamp_step(
        joints,
        preds[0],
        max_step_deg=config.max_step_deg,
        max_gripper_step=config.max_gripper_step,
    )
    return {
        "mode": "dry_run",
        "robot_status": {
            k: status.get(k)
            for k in ("mode", "home_ready", "stop_state", "estopped", "torque_state")
        },
        "table_shape_hwc": list(table_rgb.shape),
        "wrist_shape_hwc": list(wrist_rgb.shape),
        "prepared_table_shape_hwc": list(obs["observation.images.table"].shape),
        "prepared_wrist_shape_hwc": list(obs["observation.images.wrist"].shape),
        "current_joints": {j: round(joints[j], 2) for j in JOINT_NAMES},
        "first_pred": {j: round(preds[0][j], 2) for j in JOINT_NAMES},
        "first_delta_raw": first_delta,
        "first_cmd_clamped": {j: round(clamped[j], 2) for j in JOINT_NAMES},
        "warmup_ms": round(warmup_ms, 1),
        "chunk_pass_ms": round(latencies_ms[0], 1),
        "cached_step_ms": round(
            float(np.mean(latencies_ms[1:])) if len(latencies_ms) > 1 else 0.0, 2
        ),
        "n_action_steps": applied_steps,
        "temporal_ensemble_coeff": applied_te,
    }


class _TelemetryWatcher:
    """Background WebSocket subscriber keeping the latest follower joints fresh while armed."""

    def __init__(self, api_url: str, initial_joints: Mapping[str, float]) -> None:
        ws_url = api_url.rstrip("/").replace("http://", "ws://").replace("https://", "wss://")
        self._ws_url = f"{ws_url}/ws/telemetry"
        self._lock = threading.Lock()
        self._joints = dict(initial_joints)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def latest(self) -> dict[str, float]:
        with self._lock:
            return dict(self._joints)

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1.5)

    def _run(self) -> None:
        import websockets

        async def _loop() -> None:
            while not self._stop.is_set():
                try:
                    async with websockets.connect(self._ws_url, open_timeout=3.0) as ws:
                        while not self._stop.is_set():
                            raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
                            msg = json.loads(raw)
                            obs = msg.get("observation")
                            if isinstance(obs, dict):
                                try:
                                    parsed = obs_dict_to_joints(obs)
                                except KeyError:
                                    continue
                                with self._lock:
                                    self._joints = parsed
                except TimeoutError:
                    continue
                except Exception:
                    if not self._stop.is_set():
                        await asyncio.sleep(0.1)

        asyncio.run(_loop())


class _CameraWatcher:
    """Background HTTP snapshot reader keeping latest RGB frames fresh off the 30 Hz loop."""

    def __init__(
        self,
        url: str,
        initial_frame: np.ndarray,
        *,
        snapshot_fn: Callable[[str], np.ndarray] = fetch_rgb_snapshot,
    ) -> None:
        self._url = url
        self._snapshot_fn = snapshot_fn
        self._lock = threading.Lock()
        self._frame = initial_frame
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def latest(self) -> np.ndarray:
        with self._lock:
            return self._frame

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1.5)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                frame = self._snapshot_fn(self._url)
                with self._lock:
                    self._frame = frame
            except Exception:
                time.sleep(0.05)


def configure_act_inference(
    policy: Any,
    *,
    n_action_steps: int | None,
    temporal_ensemble_coeff: float | None,
) -> tuple[int | None, float | None]:
    """Configure ACT chunk horizon or live Temporal Ensembling before reset()."""
    inner = getattr(policy, "_policy", None)
    cfg = getattr(inner, "config", None)
    if inner is None or cfg is None:
        return None, None
    is_act = str(getattr(cfg, "type", "act") or "act") == "act"
    if temporal_ensemble_coeff is not None and temporal_ensemble_coeff > 0 and is_act:
        from lerobot.policies.act.modeling_act import ACTTemporalEnsembler

        cfg.temporal_ensemble_coeff = float(temporal_ensemble_coeff)
        cfg.n_action_steps = 1
        chunk_size = int(getattr(cfg, "chunk_size", 100))
        inner.temporal_ensembler = ACTTemporalEnsembler(cfg.temporal_ensemble_coeff, chunk_size)
        return 1, cfg.temporal_ensemble_coeff
    if n_action_steps is not None and n_action_steps > 0 and hasattr(cfg, "n_action_steps"):
        chunk_size = int(getattr(cfg, "chunk_size", n_action_steps))
        clamped = min(int(n_action_steps), chunk_size)
        cfg.n_action_steps = clamped
        return clamped, None
    return getattr(cfg, "n_action_steps", None), getattr(cfg, "temporal_ensemble_coeff", None)


def run_execute(
    config: RolloutConfig,
    policy: Any,
    *,
    http_fn: Callable[..., dict[str, Any]] = http_json,
    snapshot_fn: Callable[[str], np.ndarray] = fetch_rgb_snapshot,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
    joints_source_fn: Callable[[], dict[str, float]] | None = None,
    async_cameras: bool = True,
) -> dict[str, Any]:
    """Run a supervised closed-loop rollout through RobotManager's lease API."""
    base = config.api_url.rstrip("/")
    status = http_fn(f"{base}/api/robot/status", method="GET")
    check_preconditions(status, require_home_ready=config.require_home_ready)

    # Pre-arm camera check & CUDA warmup while motors are still OFF.
    table_rgb = snapshot_fn(config.table_snapshot_url)
    wrist_rgb = snapshot_fn(config.wrist_snapshot_url)
    check_camera_lighting(table_rgb, wrist_rgb, min_luma=config.min_frame_luma)
    applied_chunk_steps, applied_te = configure_act_inference(
        policy,
        n_action_steps=config.n_action_steps,
        temporal_ensemble_coeff=config.temporal_ensemble_coeff,
    )
    first_steps = config.first_chunk_steps
    first_horizon = None
    if first_steps is not None:
        if applied_te is not None or applied_chunk_steps is None:
            raise ValueError(
                "first-chunk steps require a queued policy without temporal ensembling"
            )
        first_horizon, _ = configure_act_inference(
            policy, n_action_steps=first_steps, temporal_ensemble_coeff=None
        )
    lease = http_fn(
        f"{base}/api/control/lease",
        method="POST",
        payload={"source": config.source, "ttl_seconds": config.lease_ttl_s},
    )
    lease_id = str(lease["id"])
    steps_sent = 0
    stop_reason = "completed"
    chunk_times_ms: list[float] = []
    watcher: _TelemetryWatcher | None = None
    table_cam: _CameraWatcher | None = None
    wrist_cam: _CameraWatcher | None = None
    loop_start = clock_fn()

    try:
        # /api/control/observe is torque-off only: call once BEFORE arming.
        obs_resp = http_fn(
            f"{base}/api/control/observe",
            method="POST",
            payload={"lease_id": lease_id},
        )
        current = obs_dict_to_joints(obs_resp["observation"])

        # Warm up CUDA kernels before arming.
        policy.reset()
        _ = _extract_action_dict(
            policy.select_action(_prepare_obs(policy, current, table_rgb, wrist_rgb))
        )
        policy.reset()

        if joints_source_fn is None:
            watcher = _TelemetryWatcher(base, current)
            watcher.start()
            read_joints = watcher.latest
        else:
            read_joints = joints_source_fn

        if async_cameras:
            table_cam = _CameraWatcher(
                config.table_snapshot_url, table_rgb, snapshot_fn=snapshot_fn
            )
            wrist_cam = _CameraWatcher(
                config.wrist_snapshot_url, wrist_rgb, snapshot_fn=snapshot_fn
            )
            table_cam.start()
            wrist_cam.start()
            read_table = table_cam.latest
            read_wrist = wrist_cam.latest
        else:

            def read_table() -> np.ndarray:
                return snapshot_fn(config.table_snapshot_url)

            def read_wrist() -> np.ndarray:
                return snapshot_fn(config.wrist_snapshot_url)

        http_fn(f"{base}/api/control/arm", method="POST", payload={"lease_id": lease_id})

        dt = 1.0 / config.fps
        total_steps = max(1, int(round(config.max_seconds * config.fps)))
        loop_start = clock_fn()
        deadline = loop_start + config.max_seconds
        last_hb = loop_start
        commanded = dict(current)

        for seq in range(1, total_steps + 1):
            tick_start = clock_fn()
            if tick_start >= deadline:
                break
            if first_horizon is not None and seq == first_horizon + 1:
                configure_act_inference(
                    policy, n_action_steps=applied_chunk_steps, temporal_ensemble_coeff=None
                )
                policy.reset()
            if tick_start - last_hb >= min(3.0, config.lease_ttl_s * 0.4):
                http_fn(f"{base}/api/control/lease/{lease_id}/heartbeat", method="POST")
                last_hb = tick_start

            current = read_joints()
            table_rgb = read_table()
            wrist_rgb = read_wrist()

            t_inf = clock_fn()
            raw_target = _extract_action_dict(
                policy.select_action(_prepare_obs(policy, current, table_rgb, wrist_rgb))
            )
            inf_ms = (clock_fn() - t_inf) * 1000.0
            if inf_ms > 20.0:
                chunk_times_ms.append(inf_ms)
            if clock_fn() >= deadline:
                break

            # Slew relative to the previous commanded pose (tracks SafetyGuard smoothly).
            commanded = clamp_step(
                commanded,
                raw_target,
                max_step_deg=config.max_step_deg,
                max_gripper_step=config.max_gripper_step,
            )
            http_fn(
                f"{base}/api/control/command",
                method="POST",
                payload={
                    "lease_id": lease_id,
                    "source": config.source,
                    "sequence": seq,
                    "sent_at": time.time(),
                    "ttl_ms": config.command_ttl_ms,
                    "deadman": True,
                    "targets": commanded,
                },
            )
            steps_sent = seq

            remaining = dt - (clock_fn() - tick_start)
            if remaining > 0:
                sleep_fn(remaining)
    except KeyboardInterrupt:
        stop_reason = "operator_keyboard_interrupt"
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        stop_reason = f"http_{exc.code}: {detail}"
    finally:
        # Owner-scoped HALT + lease release: holds arm safely, never silent torque-off.
        try:
            http_fn(f"{base}/api/control/lease/{lease_id}", method="DELETE")
        except Exception as exc:
            if stop_reason == "completed":
                stop_reason = "lease release failed; check the robot stop state"
            print(f"WARN: lease release returned error: {exc}", file=sys.stderr)
        finally:
            if table_cam is not None:
                table_cam.stop()
            if wrist_cam is not None:
                wrist_cam.stop()
            if watcher is not None:
                watcher.stop()

    elapsed = max(1e-6, clock_fn() - loop_start)
    return {
        "mode": "execute",
        "steps_sent": steps_sent,
        "effective_hz": round(steps_sent / elapsed, 1) if steps_sent else 0.0,
        "n_action_steps": applied_chunk_steps,
        "temporal_ensemble_coeff": applied_te,
        "stop_reason": stop_reason,
        "chunk_passes": len(chunk_times_ms),
        "max_chunk_ms": round(max(chunk_times_ms), 1) if chunk_times_ms else 0.0,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CUDA policy rollout client via RobotManager control lease (dry-run default)."
    )
    parser.add_argument(
        "checkpoint",
        type=Path,
        help="Path to stamped pretrained_model checkpoint directory.",
    )
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--source", default="gpu_act_rollout")
    parser.add_argument("--task")
    parser.add_argument("--first-chunk-steps", type=int, choices=range(1, 201), metavar="1..200")
    parser.add_argument("--table-snapshot-url", default="http://127.0.0.1:8770/snapshot.jpg")
    parser.add_argument("--wrist-snapshot-url", default="http://127.0.0.1:8771/snapshot.jpg")
    parser.add_argument("--fps", type=float, default=30.0)
    parser.add_argument("--max-seconds", type=float, default=20.0)
    parser.add_argument(
        "--max-step-deg",
        type=float,
        default=6.0,
        help="Client-side arm joint slew cap per tick (deg); default 6.0 deg @ 30 Hz = 180 deg/s.",
    )
    parser.add_argument("--max-gripper-step", type=float, default=10.0)
    parser.add_argument(
        "--n-action-steps",
        type=int,
        default=50,
        help="ACT replan horizon in steps (default 50 = 1.67 s; ignored if temporal ensemble set).",
    )
    parser.add_argument(
        "--temporal-ensemble-coeff",
        type=float,
        default=0.0,
        help="Enable live ACT Temporal Ensembling (e.g. 0.01); 0 disables.",
    )
    parser.add_argument(
        "--allow-unhomed",
        action="store_true",
        help="Skip home_ready precondition check (for simulation only).",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually arm and stream bounded commands through RobotManager (default is dry-run).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = RolloutConfig(
        checkpoint=args.checkpoint.expanduser().resolve(),
        api_url=args.api_url,
        source=args.source,
        table_snapshot_url=args.table_snapshot_url,
        wrist_snapshot_url=args.wrist_snapshot_url,
        fps=args.fps,
        max_seconds=args.max_seconds,
        max_step_deg=args.max_step_deg,
        max_gripper_step=args.max_gripper_step,
        n_action_steps=args.n_action_steps if args.n_action_steps > 0 else None,
        first_chunk_steps=args.first_chunk_steps,
        temporal_ensemble_coeff=(
            args.temporal_ensemble_coeff if args.temporal_ensemble_coeff > 0 else None
        ),
        require_home_ready=not args.allow_unhomed,
        execute=args.execute,
    )
    from so101.policy.server import load_policy

    policy = load_policy(config.checkpoint, task=args.task)
    report = run_execute(config, policy) if config.execute else run_dry_run(config, policy)
    print(json.dumps(report, indent=2))
    ok_reasons = ("completed", "operator_keyboard_interrupt")
    return 0 if report.get("stop_reason", "completed") in ok_reasons else 1


if __name__ == "__main__":
    raise SystemExit(main())
