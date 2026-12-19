#!/usr/bin/env python3
"""Make the folder of the hosted site from the single-file build.

    web/tools/make_site.py [dist/Cannonballs.html] OUT_DIR

OUT_DIR gets: index.html (the build), version.json (its SHA-256 and size,
which pages/sw.js compares with its held copy), and each file of pages/
(the service worker, the manifest, the icons, the preview picture).
tools/publish-public.sh and the pwa mode of web_uitest.py use it.
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[2]


def make_site(html: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    data = html.read_bytes()
    (out / "index.html").write_bytes(data)
    for item in sorted((REPO_DIR / "pages").iterdir()):
        if item.is_file() and not item.name.startswith("."):
            shutil.copyfile(item, out / item.name)
    version = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    (out / "version.json").write_text(json.dumps(version) + "\n")
    return version


def main() -> int:
    args = sys.argv[1:]
    if len(args) not in (1, 2):
        print(__doc__)
        return 2
    html = Path(args[0]) if len(args) == 2 else REPO_DIR / "dist" / "Cannonballs.html"
    version = make_site(html, Path(args[-1]))
    print(f"site: {args[-1]}  sha256 {version['sha256']}  {version['bytes']} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
