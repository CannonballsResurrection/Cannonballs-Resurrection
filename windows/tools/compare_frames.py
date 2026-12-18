#!/usr/bin/env python3
"""Compare two folders of --uitest frames, for example a desktop run and a Web run.

    python3 windows/tools/compare_frames.py windows/build/snapshots windows/snapshots/web-chromium
    python3 windows/tools/compare_frames.py A B --sheet /tmp/sheet.png --rows 6

For each uitest-<name>.png that both folders hold, it prints how far the two
frames are apart, and it writes contact sheets with three columns: frame A,
frame B, and the difference (amplified 4 times, so a small drift shows).

Read the numbers with the frame in mind. Screens that are all 2D art (settings,
lobby, results) must agree almost to the pixel. Frames with the 3D world differ
by design between two runs: the menu backdrop map is random without --seed, the
camera orbits by wall-clock time, and particles, clouds and bots use the random
number generator. For those frames, read the sheet and ignore the number.

Needs Pillow and numpy.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

THUMB = (400, 300)


def load(path: Path, size: tuple[int, int] | None = None) -> Image.Image:
    img = Image.open(path).convert("RGB")
    if size and img.size != size:
        img = img.resize(size, Image.LANCZOS)
    return img


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--sheet", type=Path, help="contact sheet path; pages get -1, -2, ... before the suffix")
    ap.add_argument("--rows", type=int, default=6, help="frames per sheet page")
    ap.add_argument("--threshold", type=int, default=16, help="a pixel counts as different above this (0-255)")
    opts = ap.parse_args()

    names = sorted(p.name for p in opts.a.glob("uitest-*.png") if (opts.b / p.name).is_file())
    if not names:
        raise SystemExit(f"no uitest-*.png present in both {opts.a} and {opts.b}")

    rows = []
    print(f"{'frame':24s} {'size A':>10s} {'size B':>10s} {'mean diff':>10s} {'pixels > %d' % opts.threshold:>12s}")
    for name in names:
        a = load(opts.a / name)
        b_raw = Image.open(opts.b / name)
        b = load(opts.b / name, a.size)
        diff = np.abs(np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16)).astype(np.uint8)
        over = float((diff.max(axis=2) > opts.threshold).mean())
        print(f"{name[7:-4]:24s} {'%dx%d' % a.size:>10s} {'%dx%d' % b_raw.size:>10s} "
              f"{diff.mean():10.2f} {over * 100:11.1f}%")
        amplified = Image.fromarray(np.clip(diff.astype(np.int16) * 4, 0, 255).astype(np.uint8))
        rows.append((name[7:-4], a, b, amplified))

    if opts.sheet:
        for page, start in enumerate(range(0, len(rows), opts.rows), 1):
            chunk = rows[start:start + opts.rows]
            sheet = Image.new("RGB", (THUMB[0] * 3, (THUMB[1] + 16) * len(chunk)), "black")
            draw = ImageDraw.Draw(sheet)
            for r, (name, a, b, d) in enumerate(chunk):
                y = r * (THUMB[1] + 16)
                draw.text((4, y + 2), f"{name}:  A = {opts.a.name}   |   B = {opts.b.name}   |   difference x4",
                          fill="white")
                for c, img in enumerate((a, b, d)):
                    sheet.paste(img.resize(THUMB, Image.LANCZOS), (c * THUMB[0], y + 16))
            out = opts.sheet.with_name(f"{opts.sheet.stem}-{page}{opts.sheet.suffix}")
            out.parent.mkdir(parents=True, exist_ok=True)
            sheet.save(out)
            print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
