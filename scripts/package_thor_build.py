#!/usr/bin/env python3
"""Package a compiled frontend and the reviewed files for a staged Thor update."""

import argparse
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from roboinstall import FULL_SOFTWARE, PAYLOAD, checksums, sha256

ROOT = Path(__file__).resolve().parents[1]
# Repository files outside the installed software tree that every build carries,
# placed where the runtime looks for them (repository path -> payload path).
# The installed tree has no thor-worker/, so `so101 mcap export-lerobot` finds
# the artifact manifest tool under scripts/ in a build.
BUNDLED = {"thor-worker/scripts/artifact_manifest.py": "scripts/artifact_manifest.py"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number")
    parser.add_argument("--base-checksums", required=True, type=Path)
    parser.add_argument("--baseline-runtime", required=True, type=Path)
    parser.add_argument("--frontend", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--overlay",
        action="append",
        default=[],
        help="Reviewed repository file to place over the baseline tree (repeatable).",
    )
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]{4}", args.number):
        parser.error("build number must have four digits")
    if args.output.exists():
        parser.error("output already exists")
    baseline = {}
    for line in args.base_checksums.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        baseline[name] = digest
    expected = set(PAYLOAD) - {"frontend/dist"} | {"frontend/dist/so101-ui-stamp.json"}
    if baseline.keys() != expected or any(
        not re.fullmatch(r"[0-9a-f]{64}", h) for h in baseline.values()
    ):
        parser.error("expected Thor baseline checksums for all replaced files")

    stamp = json.loads((args.frontend / "so101-ui-stamp.json").read_text())
    files = checksums(args.frontend)
    files.pop("so101-ui-stamp.json")
    if files != stamp["files"]:
        parser.error("frontend files do not match the build stamp")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if stamp["git_head"] != revision:
        parser.error("frontend was built from a different Git revision")

    overlays = sorted(set(args.overlay))
    for name in overlays:
        path = Path(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or path.parts[0] not in FULL_SOFTWARE
            or path.parts[0] == "frontend"
            or name in PAYLOAD
            or not (ROOT / path).is_file()
        ):
            parser.error(f"overlay {name} must be a repository file under the software tree")

    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        staging = Path(tmp)
        build = staging / args.number
        payload = build / "payload"
        payload.mkdir(parents=True)
        for name in FULL_SOFTWARE:
            if name == "frontend":
                continue  # The production runtime needs the built UI, not the frontend checkout.
            source = args.baseline_runtime / name
            target = payload / name
            if source.is_dir():
                shutil.copytree(source, target)
            else:
                shutil.copy2(source, target)
        for name in PAYLOAD:
            dest = payload / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if name == "frontend/dist":
                shutil.copytree(args.frontend, dest)
            else:
                shutil.copy2(ROOT / name, dest)
        for name in overlays:
            dest = payload / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, dest)
        for name, placed in BUNDLED.items():
            dest = payload / placed
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, dest)
        manifest = {
            "build": args.number,
            "layout": "clean",
            "git_base_revision": revision,
            "frontend_source_sha256": stamp["sources"],
            "base_sha256": baseline,
            "overlay": overlays,
            "bundled": BUNDLED,
            "payload_sha256": checksums(payload),
        }
        (build / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        archive = staging / "release.tar.gz"
        with tarfile.open(archive, "w:gz") as bundle:
            bundle.add(build, arcname=args.number)
            bundle.add(ROOT / "scripts/roboinstall.py", arcname="roboinstall.py")
            bundle.add(ROOT / "config/services/roboinstall-system", arcname="roboinstall-system")
        archive.rename(args.output)
    print(f"{sha256(args.output)}  {args.output}")


if __name__ == "__main__":
    main()
