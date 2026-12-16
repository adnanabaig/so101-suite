"""MCAP episode boundaries are durable observations, never motor authority."""

import json
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from so101.config import get_settings
from so101.services.app import create_app
from so101.services.mcap_sessions import McapEpisodes, recorder_status
from so101.services.routers import mcap


def test_camera_snapshot_uses_existing_relay_and_never_caches(monkeypatch):
    import io

    requested = []

    def read(url, timeout):
        requested.append((url, timeout))
        return io.BytesIO(b"jpeg-frame")

    monkeypatch.setattr(mcap.urllib.request, "urlopen", read)
    result = mcap.camera_snapshot("realsense")
    assert result.body == b"jpeg-frame"
    assert result.headers["cache-control"] == "no-store"
    assert requested == [("http://127.0.0.1:8770/snapshot.jpg", 2)]
    with pytest.raises(mcap.HTTPException) as error:
        mcap.camera_snapshot("unconfigured")
    assert error.value.status_code == 404


def test_saved_episodes_are_owned_idempotent_and_survive_restart(tmp_path):
    episodes = McapEpisodes(tmp_path)
    started = episodes.start("operator", "move cube", "leader_teleop", "segment.mcap")
    assert "operator_id" not in started
    with pytest.raises(ValueError, match="already active"):
        episodes.start("operator", "duplicate", "leader_teleop", "segment.mcap")
    with pytest.raises(ValueError, match="Only"):
        episodes.finish("other", started["id"])
    saved = episodes.finish("operator", started["id"])
    assert saved["status"] == "saved"
    assert saved["ended_at_ns"] >= saved["started_at_ns"]
    assert episodes.finish("operator", started["id"]) == saved
    assert McapEpisodes(tmp_path).snapshot()["episodes"] == [saved]


def test_interrupted_episode_is_retained_instead_of_claiming_success(tmp_path):
    episodes = McapEpisodes(tmp_path)
    started = episodes.start("operator", "move cube", "leader_teleop", "segment.mcap")
    recovered = McapEpisodes(tmp_path).snapshot()
    assert recovered["active"] is None
    assert recovered["episodes"][0]["id"] == started["id"]
    assert recovered["episodes"][0]["status"] == "interrupted"
    assert recovered["episodes"][0]["end_reason"] == "server_restarted"


def test_failed_metadata_write_preserves_active_episode(tmp_path, monkeypatch):
    from so101.services import mcap_sessions

    episodes = McapEpisodes(tmp_path)
    started = episodes.start("operator", "task", "leader_teleop", "segment.mcap")
    before = episodes.path.read_bytes()

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(mcap_sessions, "atomic_write_json", fail)
    with pytest.raises(OSError, match="disk full"):
        episodes.finish("operator", started["id"])
    assert episodes.snapshot()["active"]["id"] == started["id"]
    assert episodes.path.read_bytes() == before


@pytest.fixture
def api(monkeypatch):
    settings = get_settings()
    folder = settings.data_dir / "mcap"
    folder.mkdir(parents=True)
    (folder / "status.json").write_text(
        json.dumps(
            {
                "active": True,
                "updated_at": time.time(),
                "bytes": 100,
                "telemetry_received_at": time.time(),
                "path": str(folder / "segment.mcap.active"),
            }
        )
    )
    state = {"mode": "teleop", "backend": "mock", "torque_state": "on"}

    def heartbeat(operator):
        if operator != "operator":
            raise RuntimeError("Fresh operator heartbeat required")

    manager = SimpleNamespace(
        settings=settings,
        status=lambda: state,
        require_operator_heartbeat=heartbeat,
        owns_operation=lambda operator: operator == "operator",
    )
    monkeypatch.setattr(mcap, "get_manager", lambda: manager)
    monkeypatch.setattr(
        mcap, "relay_status", lambda: {name: {"live": True} for name in ("realsense", "d405")}
    )
    return TestClient(create_app()), state, folder


@pytest.mark.parametrize("payload", [{}, {"task": ""}, {"task": " \t\n "}])
def test_episode_start_rejects_blank_task(api, payload):
    client, _, _ = api
    result = client.post("/api/mcap/episodes/start", json={"operator_id": "operator", **payload})
    assert result.status_code == 422
    assert mcap.sessions().snapshot()["active"] is None


def test_saved_episode_requires_persisted_review_before_next_recording(api):
    client, _, folder = api
    start = {"operator_id": "operator", "task": "fold_yellow_cloth_v1"}
    episode = client.post("/api/mcap/episodes/start", json=start).json()
    episode_id = episode["id"]
    saved = client.post(
        "/api/mcap/episodes/save", json={"operator_id": "operator", "episode_id": episode_id}
    )
    assert saved.json()["review_decision"] == "pending"
    assert client.post("/api/mcap/episodes/start", json=start).status_code == 409
    review = {"episode_id": episode_id, "decision": "accepted"}
    assert client.post("/api/mcap/episodes/review", json=review).status_code == 422
    review.update(task_complete=True, views_usable=True, motion_usable=True)
    result = client.post("/api/mcap/episodes/review", json=review)
    assert result.json()["review_decision"] == "accepted"
    assert client.post("/api/mcap/episodes/review", json=review).json() == result.json()
    saved_on_disk = json.loads((folder / "episodes.json").read_text())["episodes"][-1]
    assert saved_on_disk["review_decision"] == "accepted"
    assert client.post("/api/mcap/episodes/start", json=start).status_code == 200


def test_declined_episode_is_saved_and_does_not_block_retries(tmp_path):
    episodes = McapEpisodes(tmp_path)
    initial = episodes.start("operator", "test", "leader_teleop", "segment.mcap")
    episode_id = initial["id"]
    episodes.finish("operator", episode_id)
    declined = episodes.review(episode_id, "declined", " Camera occluded ")
    assert declined["status"] == "saved"
    assert declined["review_decision"] == "declined"
    assert declined["review_reason"] == "Camera occluded"
    episodes = McapEpisodes(tmp_path)
    assert episodes.snapshot()["episodes"] == [declined]
    assert episodes.start("operator", "test", "leader_teleop", "next.mcap")["id"] != episode_id


@pytest.mark.parametrize(
    "missing,expected", [(None, None), ("d405", "D405 wrist"), ("realsense", "D435i table")]
)
def test_episode_start_requires_only_training_feeds(api, monkeypatch, missing, expected):
    client, _, _ = api
    feeds = {"realsense": {"live": True}, "d405": {"live": True}, "camera_1": {"live": False}}
    if missing:
        feeds.pop(missing)
    monkeypatch.setattr(mcap, "relay_status", lambda: feeds)

    result = client.post(
        "/api/mcap/episodes/start", json={"operator_id": "operator", "task": " pick "}
    )

    if expected:
        assert result.status_code == 409
        assert expected in result.json()["detail"]
        assert mcap.sessions().snapshot()["active"] is None
    else:
        assert result.status_code == 200, result.text
        assert result.json()["task"] == "pick"


def test_episode_uses_configured_usb_wrist_camera(api, monkeypatch):
    client, _, _ = api
    monkeypatch.setattr(
        mcap.get_manager().settings,
        "cameras",
        "table=realsense:12345,wrist=/dev/v4l/by-id/usb-wrist-video-index0",
    )
    feeds = {"realsense": {"live": True}, "camera_1": {"live": False}}
    monkeypatch.setattr(mcap, "relay_status", lambda: feeds)
    assert client.get("/api/mcap/status").json()["task_views"]["wrist"] == "camera_1"
    failed = client.post(
        "/api/mcap/episodes/start", json={"operator_id": "operator", "task": "pick"}
    )
    assert failed.status_code == 409
    assert "USB wrist camera" in failed.json()["detail"]
    feeds["camera_1"]["live"] = True
    result = client.post(
        "/api/mcap/episodes/start", json={"operator_id": "operator", "task": "pick"}
    )
    assert result.status_code == 200


def test_api_episode_flow_requires_live_recorder_and_leader_mode(api):
    client, state, folder = api
    state["mode"] = "idle"
    assert (
        client.post(
            "/api/mcap/episodes/start", json={"operator_id": "operator", "task": "pick"}
        ).status_code
        == 409
    )
    state["mode"] = "teleop"
    assert (
        client.post(
            "/api/mcap/episodes/start", json={"operator_id": "other", "task": "pick"}
        ).status_code
        == 409
    )
    response = client.post(
        "/api/mcap/episodes/start", json={"operator_id": "operator", "task": "pick"}
    )
    assert response.status_code == 200, response.text
    episode = response.json()
    assert client.get("/api/mcap/status").json()["active"]["id"] == episode["id"]
    assert (
        client.post(
            "/api/mcap/episodes/save", json={"operator_id": "other", "episode_id": episode["id"]}
        ).status_code
        == 409
    )
    saved = client.post(
        "/api/mcap/episodes/save", json={"operator_id": "operator", "episode_id": episode["id"]}
    )
    assert saved.json()["status"] == "saved"
    assert client.get("/api/mcap/status").json()["active"] is None
    (folder / "status.json").write_text('{"active":false,"updated_at":0}')
    assert (
        client.post(
            "/api/mcap/episodes/start", json={"operator_id": "operator", "task": "pick"}
        ).status_code
        == 409
    )


def test_stop_marks_active_episode_interrupted_and_stale_recording_is_visible(api):
    client, state, folder = api
    client.post("/api/mcap/episodes/start", json={"operator_id": "operator", "task": "pick"})
    state["mode"] = "idle"
    before = (folder / "episodes.json").read_bytes()
    status = client.get("/api/mcap/status").json()
    assert status["active"] is not None
    assert (folder / "episodes.json").read_bytes() == before
    manager = mcap.get_manager()
    stop, thread = mcap.start_supervisor(manager)
    try:
        deadline = time.monotonic() + 2
        while mcap.sessions().snapshot()["active"] and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        stop.set()
        thread.join(timeout=2)
    status = client.get("/api/mcap/status").json()
    assert status["active"] is None and status["episodes"][0]["status"] == "interrupted"
    data = json.loads((folder / "status.json").read_text())
    data["updated_at"] = 0
    (folder / "status.json").write_text(json.dumps(data))
    assert not recorder_status(folder.parent)["recording"]


def test_camera_proxy_only_reads_fixed_local_relays(api, monkeypatch):
    client, _, _ = api
    calls = []

    class Response:
        def read1(self, size):
            return b""

        def close(self):
            calls.append("closed")

    def open_url(url, **kwargs):
        calls.append(url)
        return Response()

    monkeypatch.setattr(mcap.urllib.request, "urlopen", open_url)
    assert client.get("/api/mcap/cameras/unknown/stream.mjpg").status_code == 404
    assert not calls
    response = client.get("/api/mcap/cameras/obsbot/stream.mjpg")
    assert response.status_code == 200
    assert calls == ["http://127.0.0.1:8765/stream.mjpg", "closed"]


@pytest.mark.parametrize("failure", ["gap", "stale", "error", "wrong_activity"])
def test_real_episode_is_interrupted_when_control_capture_is_lost(api, failure):
    client, state, folder = api
    episode = client.post(
        "/api/mcap/episodes/start", json={"operator_id": "operator", "task": "pick"}
    ).json()
    state["backend"] = "real"
    recording = json.loads((folder / "status.json").read_text())
    recording.update(activity_id=episode["id"], control_received_at=time.time())
    if failure == "gap":
        recording["control_gap_count"] = 1
    elif failure == "stale":
        recording["control_received_at"] = 0
    elif failure == "error":
        recording["control_error"] = "Trace request failed"
    else:
        recording["activity_id"] = "different"
    (folder / "status.json").write_text(json.dumps(recording))
    stop, thread = mcap.start_supervisor(mcap.get_manager())
    try:
        deadline = time.monotonic() + 2
        while mcap.sessions().snapshot()["active"] and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        stop.set()
        thread.join(timeout=2)
    saved = mcap.sessions().snapshot()["episodes"][-1]
    assert saved["status"] == "interrupted"
    assert saved["end_reason"] == "control_capture_unhealthy"
    assert state["mode"] == "teleop"


def test_ready_idle_recorder_acknowledges_capture_before_episode_can_be_demonstrated(
    api, monkeypatch
):
    client, _, folder = api
    original_start = []

    def recording_status(data_dir):
        active = mcap.sessions().snapshot()["active"]
        if active is None:
            return {
                "recording": False,
                "telemetry_fresh": False,
                "service_ready": True,
                "api_fresh": True,
            }
        original_start.append(active["started_at_ns"])
        return {
            "recording": True,
            "telemetry_fresh": True,
            "service_ready": True,
            "activity_id": active["id"],
            "path": str(folder / "episode.mcap.active"),
        }

    monkeypatch.setattr(mcap, "recorder_status", recording_status)
    response = client.post(
        "/api/mcap/episodes/start", json={"operator_id": "operator", "task": "pick"}
    )
    assert response.status_code == 200, response.text
    episode = response.json()
    assert episode["status"] == "recording"
    assert episode["started_at_ns"] >= original_start[0]
    assert episode["starting_segment"].endswith("episode.mcap.active")


def test_saved_episode_from_before_review_gating_takes_one_review(tmp_path):
    episodes = McapEpisodes(tmp_path)
    initial = episodes.start("operator", "fold_yellow_cloth_v1", "leader_teleop", "segment.mcap")
    episode_id = initial["id"]
    episodes.finish("operator", episode_id)
    index = tmp_path / "mcap/episodes.json"
    state = json.loads(index.read_text())
    state["episodes"][-1].pop("review_decision")  # as recorded by build 0001
    index.write_text(json.dumps(state))
    episodes = McapEpisodes(tmp_path)
    episodes.require_review()  # legacy episodes never block recording
    accepted = episodes.review(episode_id, "accepted", "")
    assert accepted["review_decision"] == "accepted"
    with pytest.raises(ValueError, match="No pending review"):
        episodes.review(episode_id, "declined", "changed my mind")
    unsaved = episodes.start("operator", "fold_yellow_cloth_v1", "leader_teleop", "b.mcap")
    with pytest.raises(ValueError, match="No pending review"):
        episodes.review(unsaved["id"], "accepted", "")


def test_the_automatic_label_sits_beside_the_operators_review(tmp_path):
    episodes = McapEpisodes(tmp_path)
    episode_id = episodes.start("operator", "fold_yellow_cloth_v1", "leader_teleop", "a.mcap")["id"]
    episodes.finish("operator", episode_id)

    labelled = episodes.auto_review(episode_id, "accepted", "auto-review: clean", "v1")

    # The operator's pending review still gates the next recording.
    assert labelled["review_decision"] == "pending"
    assert labelled["auto_review"]["decision"] == "accepted"
    assert labelled["auto_review"]["verifier"] == "v1"
    with pytest.raises(ValueError, match="Accept or decline"):
        episodes.require_review()
    # The operator's decision never moves the automatic label, and a newer
    # automatic run replaces the older one.
    reviewed = episodes.review(episode_id, "declined", "folded back")
    assert reviewed["review_decision"] == "declined"
    assert reviewed["auto_review"]["decision"] == "accepted"
    again = episodes.auto_review(episode_id, "declined", "rerun", "v2")
    assert again["review_decision"] == "declined" and again["auto_review"]["verifier"] == "v2"
    # Both survive a restart.
    reloaded = McapEpisodes(tmp_path).snapshot()["episodes"][-1]
    assert reloaded["review_decision"] == "declined"
    assert reloaded["auto_review"]["decision"] == "declined"


def test_only_a_saved_episode_takes_an_automatic_label(tmp_path):
    episodes = McapEpisodes(tmp_path)
    active = episodes.start("operator", "fold_yellow_cloth_v1", "leader_teleop", "a.mcap")
    with pytest.raises(ValueError, match="saved"):
        episodes.auto_review(active["id"], "accepted", "", "")
    with pytest.raises(ValueError, match="No saved episode"):
        episodes.auto_review("0" * 32, "accepted", "", "")


def test_auto_review_route_keeps_the_operator_gate(api):
    client, _, _ = api
    start = {"operator_id": "operator", "task": "fold_yellow_cloth_v1"}
    episode_id = client.post("/api/mcap/episodes/start", json=start).json()["id"]
    client.post(
        "/api/mcap/episodes/save", json={"operator_id": "operator", "episode_id": episode_id}
    )

    label = {"episode_id": episode_id, "decision": "accepted", "verifier": "test"}
    result = client.post("/api/mcap/episodes/auto-review", json=label)

    assert result.status_code == 200, result.text
    assert result.json()["auto_review"]["decision"] == "accepted"
    assert result.json()["review_decision"] == "pending"
    assert client.post("/api/mcap/episodes/start", json=start).status_code == 409
    bad = {**label, "decision": "maybe"}
    assert client.post("/api/mcap/episodes/auto-review", json=bad).status_code == 422
