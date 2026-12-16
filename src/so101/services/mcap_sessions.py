"""Passive shared-feed status and durable episode annotations for MCAP logs."""

from __future__ import annotations

import json
import threading
import time
import urllib.request
import uuid
from collections.abc import Set
from pathlib import Path
from typing import Any

from ..atomic_io import atomic_write_json
from ..hardware.camanalyze import CAMERA_PORTS
from ..hardware.camera_spec import CameraSpec
from ..hardware.rig_models import BASE_MODELS

RELAY_PORTS = CAMERA_PORTS


def task_camera_views(camera_specs: list[CameraSpec], model: str = "") -> dict[str, str]:
    if model:
        selected = BASE_MODELS[model]
        return {"table": selected.table.relay, "wrist": selected.wrist.relay}
    usb_wrist = any(spec.name == "wrist" and spec.kind == "opencv" for spec in camera_specs)
    return {"table": "realsense", "wrist": "camera_1" if usb_wrist else "d405"}


def relay_status(names: Set[str] | None = None) -> dict[str, dict[str, Any]]:
    cameras = {}
    for name, port in RELAY_PORTS.items():
        if names is not None and name not in names:
            continue
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/status.json", timeout=0.3
            ) as response:
                state = json.load(response)
            if not isinstance(state, dict):
                raise ValueError("Invalid camera relay status")
            state["live"] = state.get("live") is True and 0 <= state.get("age_seconds", 999) < 2
            cameras[name] = state
        except (OSError, ValueError, TypeError) as exc:
            cameras[name] = {"live": False, "error": str(exc)}
    return cameras


def recorder_status(data_dir: Path) -> dict[str, Any]:
    try:
        state = json.loads((data_dir / "mcap/status.json").read_text())
        now = time.time()
        state["fresh"] = 0 <= now - state["updated_at"] < 5
        state["recording"] = bool(
            state.get("active") and state["fresh"] and state.get("bytes", 0) > 0
        )
        state["telemetry_fresh"] = 0 <= now - state.get("telemetry_received_at", 0) < 5
        state["service_ready"] = bool(state.get("ready") and state["fresh"])
        state["api_fresh"] = 0 <= now - state.get("api_received_at", 0) < 5
        return state
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"recording": False, "telemetry_fresh": False, "error": str(exc)}


class McapEpisodes:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "mcap/episodes.json"
        self._lock = threading.RLock()
        self.state: dict[str, Any] = {"schema_version": 1, "active": None, "episodes": []}
        if self.path.exists():
            self.state = json.loads(self.path.read_text())
            if self.state.get("active"):
                self._finish("server_restarted")

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.path, self.state)

    def _finish(self, reason: str) -> dict[str, Any]:
        episode = dict(self.state["active"])
        episode.update(
            ended_at_ns=time.time_ns(),
            end_reason=reason,
            status="saved" if reason == "operator_saved" else "interrupted",
        )
        if episode["status"] == "saved":
            episode["review_decision"] = "pending"
        replacement = {**self.state, "active": None, "episodes": [*self.state["episodes"], episode]}
        atomic_write_json(self.path, replacement)
        self.state = replacement
        return self._public(episode)

    @staticmethod
    def _public(episode: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in episode.items() if key != "operator_id"}

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": self._public(self.state["active"]) if self.state["active"] else None,
                "episodes": [self._public(item) for item in self.state["episodes"][-20:]],
            }

    def start(
        self, operator_id: str, task: str, source: str, segment: str, *, pending: bool = False
    ) -> dict[str, Any]:
        with self._lock:
            if self.state["active"] is not None:
                raise ValueError("An MCAP episode is already active")
            self.require_review()
            episode = {
                "id": uuid.uuid4().hex,
                "operator_id": operator_id,
                "task": task.strip(),
                "source": source,
                "started_at_ns": time.time_ns(),
                "status": "starting" if pending else "recording",
                "starting_segment": segment,
            }
            replacement = {**self.state, "active": episode}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_json(self.path, replacement)
            self.state = replacement
            return self._public(episode)

    def require_review(self) -> None:
        with self._lock:
            if any(item.get("review_decision") == "pending" for item in self.state["episodes"]):
                raise ValueError("Accept or decline the previous episode before starting another.")

    def add_diagnostic(
        self, capture_id: str, label: str, filename: str, start_ns: int, end_ns: int
    ) -> None:
        """Index a finalized diagnostic for playback without a training review gate."""
        episode = {
            "id": capture_id,
            "task": label,
            "source": "gpu_rollout",
            "started_at_ns": start_ns,
            "ended_at_ns": end_ns,
            "end_reason": "diagnostic",
            "status": "interrupted",
            "starting_segment": filename,
        }
        with self._lock:
            replacement = {**self.state, "episodes": [*self.state["episodes"], episode]}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_json(self.path, replacement)
            self.state = replacement

    def review(self, episode_id: str, decision: str, reason: str) -> dict[str, Any]:
        with self._lock:
            for index, episode in enumerate(self.state["episodes"]):
                if episode["id"] != episode_id:
                    continue
                previous = episode.get("review_decision")
                if previous == decision:
                    return self._public(episode)
                # Saved episodes recorded before review gating carry no decision;
                # they take one review, the same as a pending episode.
                legacy = previous is None and episode.get("status") == "saved"
                if previous != "pending" and not legacy:
                    break
                reviewed = {
                    **episode,
                    "review_decision": decision,
                    "review_reason": reason.strip(),
                    "reviewed_at_ns": time.time_ns(),
                }
                episodes = self.state["episodes"].copy()
                episodes[index] = reviewed
                replacement = {**self.state, "episodes": episodes}
                atomic_write_json(self.path, replacement)
                self.state = replacement
                return self._public(reviewed)
            raise ValueError("No pending review matches this episode.")

    def auto_review(
        self, episode_id: str, decision: str, reason: str, verifier: str = ""
    ) -> dict[str, Any]:
        """Record the automatic reviewer's label beside the operator's, never over it.

        The operator's decision (``review_decision``) gates the next recording
        and stays the operator's alone. The automatic label lives in
        ``auto_review`` and a newer automatic run replaces an older one.
        """

        with self._lock:
            for index, episode in enumerate(self.state["episodes"]):
                if episode["id"] != episode_id:
                    continue
                if episode.get("status") != "saved":
                    raise ValueError("Only a saved episode can be reviewed automatically.")
                labelled = {
                    **episode,
                    "auto_review": {
                        "decision": decision,
                        "reason": reason.strip(),
                        "verifier": verifier.strip(),
                        "reviewed_at_ns": time.time_ns(),
                    },
                }
                episodes = self.state["episodes"].copy()
                episodes[index] = labelled
                replacement = {**self.state, "episodes": episodes}
                atomic_write_json(self.path, replacement)
                self.state = replacement
                return self._public(labelled)
            raise ValueError("No saved episode matches this id.")

    def confirm_start(self, operator_id: str, episode_id: str, segment: str) -> dict[str, Any]:
        with self._lock:
            active = self.state["active"]
            if active is None or active["id"] != episode_id or active["operator_id"] != operator_id:
                raise ValueError("The pending episode was interrupted before capture became ready")
            confirmed = {
                **active,
                "status": "recording",
                "started_at_ns": time.time_ns(),
                "starting_segment": segment,
            }
            replacement = {**self.state, "active": confirmed}
            atomic_write_json(self.path, replacement)
            self.state = replacement
            return self._public(confirmed)

    def finish(self, operator_id: str, episode_id: str) -> dict[str, Any]:
        with self._lock:
            active = self.state["active"]
            if active is None:
                prior = next(
                    (item for item in self.state["episodes"] if item["id"] == episode_id), None
                )
                if prior and prior["operator_id"] == operator_id:
                    return self._public(prior)
                raise ValueError("No matching MCAP episode is active")
            if active["operator_id"] != operator_id or active["id"] != episode_id:
                raise ValueError("Only the episode's operator can save it")
            if active["status"] == "starting":
                raise ValueError("Capture is still starting; wait for the recorder acknowledgement")
            return self._finish("operator_saved")

    def interrupt(self, reason: str) -> None:
        with self._lock:
            if self.state["active"] is not None:
                self._finish(reason)
