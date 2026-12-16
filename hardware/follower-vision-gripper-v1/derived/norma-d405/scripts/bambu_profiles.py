"""Flatten Bambu Studio system profiles (resolve 'inherits') for headless slicing.

The CLI does not resolve the inheritance of a user process file, so it silently
falls back to generic defaults (500 mm/s2, 60 mm/s walls, density 0). This
writes fully resolved machine / process / filament JSONs instead.
"""
import json
import os
import subprocess

FLATPAK = "com.bambulab.BambuStudio"
SANDBOX_ROOT = "/app/share/BambuStudio/profiles/BBL"


def host_root():
    loc = subprocess.run(["flatpak", "info", "--show-location", FLATPAK], capture_output=True, text=True, check=True).stdout.strip()
    return os.path.join(loc, "files", "share", "BambuStudio", "profiles", "BBL")


def resolve(kind, name, root=None):
    root = root or host_root()
    path = os.path.join(root, kind, name + ".json")
    d = json.load(open(path))
    parent = d.get("inherits")
    base = resolve(kind, parent, root) if parent else {}
    base.update({k: v for k, v in d.items() if k != "inherits"})
    return base


def write_resolved(kind, name, out_path, overrides=None, rename=None):
    d = resolve(kind, name)
    d.update(overrides or {})
    d["name"] = rename or name
    d["from"] = "User" if overrides else d.get("from", "system")
    d.pop("inherits", None)
    d["instantiation"] = "true"
    json.dump(d, open(out_path, "w"), indent=1)
    return d
