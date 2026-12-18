#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["remotezip"]
# ///
"""Install the Godot Web export templates that package_web.sh needs.

The official template archive (Godot_v<ver>_export_templates.tpz) holds every
platform and is 1.35 GB for Godot 4.8. The web build uses two members of it
(approximately 20 MB together). This script reads the archive's zip directory
with HTTP range requests and downloads those two members only.

    uv run windows/tools/fetch_web_templates.py            # version of `godot` on PATH
    GODOT=/path/to/godot uv run windows/tools/fetch_web_templates.py

The templates go to Godot's own template folder, where the exporter looks:
    macOS    ~/Library/Application Support/Godot/export_templates/<ver>/
    Linux    ~/.local/share/godot/export_templates/<ver>/
    Windows  %APPDATA%/Godot/export_templates/<ver>/
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from remotezip import RemoteZip

# The no-thread templates: a page opened from file:// is not cross-origin
# isolated, so it has no SharedArrayBuffer and cannot run the threaded build.
MEMBERS = ("web_nothreads_release.zip", "web_nothreads_debug.zip")
# GODOT_TEMPLATE_MEMBERS=a,b fetches other members with the same method. The
# Windows installer (package_win.sh) needs windows_release_x86_64.exe and
# windows_debug_x86_64.exe.
if os.environ.get("GODOT_TEMPLATE_MEMBERS"):
    MEMBERS = tuple(os.environ["GODOT_TEMPLATE_MEMBERS"].split(","))
URL = ("https://github.com/godotengine/godot-builds/releases/download/"
       "{tag}/Godot_v{tag}_export_templates.tpz")
# A neutral name: the request goes to GitHub and must not name this project.
HEADERS = {"User-Agent": "godot-template-fetch/1.0"}


def godot_version() -> tuple[str, str]:
    """('4.8-stable', '4.8.stable') from `godot --version` (4.8.stable.official.<hash>)."""
    godot = os.environ.get("GODOT", "godot")
    raw = subprocess.run([godot, "--version"], capture_output=True, text=True,
                         check=True).stdout.strip()
    parts = raw.split(".")
    for i, part in enumerate(parts):
        if not part.isdigit():              # the status field: stable, rc1, beta2
            numbers, status = ".".join(parts[:i]), part
            return f"{numbers}-{status}", f"{numbers}.{status}"
    raise SystemExit(f"cannot read a Godot version from {raw!r}")


def templates_root() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Godot/export_templates"
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "Godot/export_templates"
    data = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))
    return Path(data) / "godot/export_templates"


def main() -> int:
    tag, folder = godot_version()
    dest = templates_root() / folder
    if all((dest / m).is_file() for m in MEMBERS):
        print(f"web templates for {folder} are already in {dest}")
        return 0

    url = URL.format(tag=tag)
    print(f"reading the zip directory of {url}")
    # Each member lands in a new empty folder first, then moves into place, so
    # a stopped download never leaves a partial template where Godot looks.
    with tempfile.TemporaryDirectory(prefix="godot-web-templates-") as tmp:
        # GitHub's release host answers 501 to a suffix range ("bytes=-N"), so
        # remotezip must ask for the size first and send absolute ranges. Its
        # size request is a HEAD, which follows the release redirect only when
        # allow_redirects is set.
        with RemoteZip(url, headers=HEADERS, timeout=60, allow_redirects=True,
                       support_suffix_range=False) as archive:
            names = {Path(n).name: n for n in archive.namelist()}
            missing = [m for m in MEMBERS if m not in names]
            if missing:
                raise SystemExit(f"archive has no {missing}; members: {sorted(names)[:40]}")
            for member in MEMBERS:
                info = archive.getinfo(names[member])
                print(f"downloading {member} ({info.compress_size / 1e6:.1f} MB)", flush=True)
                with archive.open(info) as src, open(Path(tmp) / member, "wb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
        dest.mkdir(parents=True, exist_ok=True)
        for member in MEMBERS:
            shutil.move(str(Path(tmp) / member), str(dest / member))
    (dest / "version.txt").write_text(folder + "\n")
    print(f"installed {', '.join(MEMBERS)} in {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
