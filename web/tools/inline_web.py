#!/usr/bin/env python3
"""Fold a Godot Web export folder into one self-contained .html file.

    python3 web/tools/inline_web.py web/build/web dist/Cannonballs.html

The export (made with the shell at web/shell/shell.html) is a page plus its
neighbors: index.js, index.wasm, index.pck and two audio worklets. A page that
a browser opens from file:// cannot fetch neighbors, so this step puts all of
them inside the page:

  index.js          -> an inline <script>
  index.wasm, .pck  -> gzip, then base64 text in <script type="application/
                       octet-stream"> blocks (a browser does not run those)
  *.worklet.js      -> base64 text blocks
  icons             -> data: URLs

Each file is split into blocks of 256 KiB of text, so the page can show how
much of the file has arrived. The shell reads the blocks through the
`CannonballsEmbedded` table this step writes (name -> block ids, text length,
file size, MIME type, gzip flag). Every byte is a mechanical
copy: nothing is re-encoded, and the output is the same for the same input.
"""
from __future__ import annotations

import base64
import gzip
import json
import re
import sys
from pathlib import Path

TYPES = {".wasm": "application/wasm", ".pck": "application/octet-stream", ".js": "text/javascript"}
GZIP = {".wasm", ".pck"}        # the two large files; the worklets are 10 kB together
CHUNK = 1 << 18                 # characters of base64 in one block (256 KiB)


def script_safe(js: str) -> str:
    """JavaScript text that the HTML parser cannot end early. Inside a script
    element, `</script` closes it and `<!--` starts an escape state; in
    JavaScript both only occur in strings or comments, where `<\\/` and `<\\!`
    are the same text."""
    return js.replace("</script", "<\\/script").replace("<!--", "<\\!--")


def data_url(path: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def main(folder: Path, out: Path) -> int:
    page = (folder / "index.html").read_text(encoding="utf-8")
    if "CannonballsEmbedded" not in page:
        raise SystemExit("index.html was not exported with web/shell/shell.html "
                         "(html/custom_html_shell in the Web preset)")
    config = json.loads(re.search(r"const GODOT_CONFIG = (\{.*?\});\n", page).group(1))
    exe = config["executable"]

    # 1. the engine loader, inline
    tag = f'<script src="{exe}.js"></script>'
    if page.count(tag) != 1:
        raise SystemExit(f"expected one {tag} in index.html, found {page.count(tag)}")
    loader = script_safe((folder / f"{exe}.js").read_text(encoding="utf-8"))

    # 2. the files the engine asks for by URL, as text blocks plus their table
    names = [f"{exe}.wasm", f"{exe}.pck"] + sorted(p.name for p in folder.glob(f"{exe}.*.worklet.js"))
    table, blocks, report = {}, [], []
    for i, name in enumerate(names):
        raw = (folder / name).read_bytes()
        suffix = Path(name).suffix
        packed = gzip.compress(raw, compresslevel=9, mtime=0) if suffix in GZIP else raw
        text = base64.b64encode(packed).decode("ascii")
        # Blocks of CHUNK characters (a multiple of 4: whole base64 groups), so
        # the page can count the blocks that arrived (shell.html `LoadBar`).
        ids = []
        for j in range(0, len(text), CHUNK):
            block_id = f"cannonballs-file-{i}-{j // CHUNK}"
            ids.append(block_id)
            blocks.append(f'<script type="application/octet-stream" id="{block_id}">'
                          f'{text[j:j + CHUNK]}</script>')
        table[name] = {"ids": ids, "chars": len(text), "size": len(raw),
                       "type": TYPES[suffix], "gzip": suffix in GZIP}
        report.append((name, len(raw), len(packed)))
    embedded = ("<script>const CannonballsEmbedded = "
                + json.dumps(table, separators=(",", ":")) + ";</script>")

    # The blocks sit after the page's own markup and before its scripts, so the
    # browser can draw the start gate while it still reads the blocks.
    page = page.replace(tag, "\n".join([embedded, *blocks, f"<script>{loader}</script>"]))

    # 3. the icon links. Godot's exporter writes the project icon two times: at
    # full size (index.icon.png, 612 kB) and at 180 px (index.apple-touch-icon.png).
    # Both links take the 180 px file.
    icon = data_url(folder / f"{exe}.apple-touch-icon.png", "image/png")
    for href in (f"{exe}.icon.png", f"{exe}.apple-touch-icon.png"):
        if page.count(f'href="{href}"') != 1:
            raise SystemExit(f'expected one href="{href}" in index.html')
        page = page.replace(f'href="{href}"', f'href="{icon}"')

    left = re.findall(rf'(?:src|href)="{re.escape(exe)}\.[^"]*"', page)
    if left:
        raise SystemExit(f"index.html still points at neighbor files: {left}")

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")

    for name, raw, packed in report:
        print(f"  {name:38s} {raw / 1e6:7.2f} MB -> {packed * 4 / 3 / 1e6:7.2f} MB of base64"
              f"{' (after gzip)' if packed != raw else ''}")
    print(f"wrote {out}  ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
