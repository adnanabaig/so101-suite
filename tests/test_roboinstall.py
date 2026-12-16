"""The Thor build installer leaves an operating runtime untouched."""

import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

tool = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/roboinstall.py"))
install = tool["install"]


@pytest.fixture
def release(tmp_path):
    build = tmp_path / "0001"
    payload = build / "payload"
    runtime = tmp_path / "g15-runtime"
    base = {}
    for name in tool["PAYLOAD"]:
        if name == "frontend/dist":
            name += "/so101-ui-stamp.json"
        for folder, text in ((payload, "new"), (runtime, "old")):
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        base[name] = tool["sha256"](runtime / name)
    manifest = {"build": "0001", "base_sha256": base, "payload_sha256": tool["checksums"](payload)}
    (build / "manifest.json").write_text(json.dumps(manifest))
    return build, runtime


def test_install_refuses_active_services(release, monkeypatch):
    monkeypatch.setattr(tool["subprocess"], "check_output", lambda *args, **kwargs: "active\n")
    build, runtime = release
    before = tool["checksums"](runtime)
    with pytest.raises(RuntimeError, match="Finish the session"):
        install(build, runtime)
    assert tool["checksums"](runtime) == before


def test_install_stages_build_prints_paths_and_keeps_previous_build(release, monkeypatch, capsys):
    monkeypatch.setattr(tool["subprocess"], "check_output", lambda *args, **kwargs: "inactive\n")
    build, runtime = release
    install(build, runtime)
    backup = next(runtime.parent.glob("before-build-0001-*/backup"))
    output = capsys.readouterr().out
    stages = [
        "Reading staged Build 0001 manifest",
        "Verifying staged build 0001 payload",
        "Verifying installed baseline",
        "Staging scripts/record_mcap.py",
        "Verifying staged copy",
        "Installing scripts/record_mcap.py",
        "Build 0001 installed.",
    ]
    positions = [output.index(stage) for stage in stages]
    assert positions == sorted(positions)
    for name in tool["PAYLOAD"]:
        assert f"Installing {name}" in output
        if name == "frontend/dist":
            name += "/so101-ui-stamp.json"
        assert (runtime / name).read_text() == "new"
        assert (backup / name).read_text() == "old"
    assert json.loads((runtime / tool["STATE"]).read_text())["build"] == "0001"


def test_clean_install_replaces_software_and_preserves_recordings(release, monkeypatch, capsys):
    build, runtime = release
    payload = build / "payload"
    for name in tool["FULL_SOFTWARE"]:
        path = payload / name
        if not path.exists():
            path.write_text("clean")
    manifest_path = build / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest.update(layout="clean", payload_sha256=tool["checksums"](payload))
    manifest_path.write_text(json.dumps(manifest))
    for name in ("scripts/obsolete.py", "data/rest_pose.json", "datasets/demo.mcap"):
        path = runtime / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("old")
    stopped = []
    monkeypatch.setitem(install.__globals__, "stop_services", lambda: stopped.append(True))
    install(build, runtime)
    assert stopped == [True]
    backup = next(runtime.parent.glob("before-build-0001-*/backup"))
    assert (backup / "scripts/obsolete.py").is_file()
    assert not (runtime / "scripts/obsolete.py").exists()
    assert (runtime / "data/rest_pose.json").read_text() == "old"
    assert (runtime / "datasets/demo.mcap").read_text() == "old"
    assert "Installing the freshly staged build 0001" in capsys.readouterr().out


@pytest.mark.parametrize("recording", [True, False])
def test_installer_stops_owned_services_only_when_recording_is_finalized(monkeypatch, recording):
    stop = tool["stop_services"]
    env = stop.__globals__
    services = dict.fromkeys(tool["FULL_UNITS"], "active")
    paths = {
        "/api/robot/status": dict(
            mode="idle",
            torque_state="off",
            torque_unconfirmed=False,
            stop_state="none",
            operation_owner=None,
            estopped=False,
            fault=None,
        ),
        "/api/control/state": {"armed": False, "lease": None},
        "/api/mcap/status": {
            "active": None,
            "recorder": {"fresh": True, "active": recording, "recording": recording},
        },
    }
    monkeypatch.setitem(env, "unit_state", services.__getitem__)
    monkeypatch.setitem(env, "read_status", paths.__getitem__)
    actions = []

    def run(command, *, check):
        actions.append(command)
        for name in command[3:]:
            services[name] = "inactive"

    def popen(command):
        actions.append(command)
        return SimpleNamespace()

    monkeypatch.setattr(tool["subprocess"], "run", run)
    if recording:
        monkeypatch.setattr(tool["subprocess"], "Popen", popen)
        with pytest.raises(RuntimeError, match="MCAP recorder has an open capture"):
            stop()
        assert actions == []
    else:

        class Journal:
            def __enter__(self):
                actions.append("journal")
                return self

            def __exit__(self, *args):
                pass

            def terminate(self):
                actions.append("closed")

        monkeypatch.setattr(tool["subprocess"], "Popen", lambda command: Journal())
        stop()
        assert actions == ["journal", ["systemctl", "--user", "stop", *services], "closed"]


def test_packager_overlays_reviewed_files_onto_the_installed_tree(tmp_path):
    import hashlib
    import subprocess
    import sys
    import tarfile

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    from roboinstall import FULL_SOFTWARE, PAYLOAD, checksums

    baseline = tmp_path / "baseline"
    for name in FULL_SOFTWARE:
        if name == "frontend":
            continue
        if (root / name).is_dir():
            (baseline / name).mkdir(parents=True)
            (baseline / name / "kept.txt").write_text("from the installed build\n")
        else:
            (baseline / name).parent.mkdir(parents=True, exist_ok=True)
            (baseline / name).write_text("installed\n")
    frontend = tmp_path / "dist"
    frontend.mkdir()
    (frontend / "index.html").write_text("<html></html>\n")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    stamp = {"format": 1, "sources": "0" * 64, "git_head": head, "files": checksums(frontend)}
    (frontend / "so101-ui-stamp.json").write_text(json.dumps(stamp))
    base = tmp_path / "base.sha256"
    names = sorted(set(PAYLOAD) - {"frontend/dist"} | {"frontend/dist/so101-ui-stamp.json"})
    base.write_text("".join(f"{'a' * 64}  {name}\n" for name in names))
    overlay = "src/so101/policy/image_inputs.py"
    command = [
        sys.executable,
        str(root / "scripts/package_thor_build.py"),
        "0099",
        "--base-checksums",
        str(base),
        "--baseline-runtime",
        str(baseline),
        "--frontend",
        str(frontend),
    ]
    refused = subprocess.run(
        [*command, "--output", str(tmp_path / "bad.tar.gz"), "--overlay", "../etc/passwd"],
        capture_output=True,
        text=True,
    )
    assert refused.returncode != 0 and "overlay" in refused.stderr
    out = tmp_path / "build.tar.gz"
    subprocess.run([*command, "--output", str(out), "--overlay", overlay], check=True)
    with tarfile.open(out) as bundle:
        bundle.extractall(tmp_path / "x", filter="data")
    payload = tmp_path / "x/0099/payload"
    manifest = json.loads((tmp_path / "x/0099/manifest.json").read_text())
    assert manifest["overlay"] == [overlay]
    assert (payload / overlay).read_bytes() == (root / overlay).read_bytes()
    assert (payload / "src/kept.txt").read_text() == "from the installed build\n"
    digest = hashlib.sha256((payload / overlay).read_bytes()).hexdigest()
    assert manifest["payload_sha256"][overlay] == digest
    # Every build carries the export manifest tool where the installed tree finds it.
    tool = root / "thor-worker/scripts/artifact_manifest.py"
    assert (payload / "scripts/artifact_manifest.py").read_bytes() == tool.read_bytes()
    assert manifest["bundled"] == {
        "thor-worker/scripts/artifact_manifest.py": "scripts/artifact_manifest.py"
    }
    assert "scripts/artifact_manifest.py" in manifest["payload_sha256"]
