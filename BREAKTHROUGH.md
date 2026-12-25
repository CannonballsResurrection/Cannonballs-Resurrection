# What this project accomplished

*Cannonballs!* (WildTangent, 2002) was a native web-plugin game whose engine is
long dead and whose 3D assets sat in an undocumented format for two decades. This
repo takes it from the original commercial installer all the way to a pixel-faithful,
playable, cross-platform build. Here is the original work that made that possible.

## 1. We recovered the `.wsgo` / VIPM mesh format

This is the technical centerpiece. WildTangent's model geometry was stored in an
undocumented quantized format ("VIPM" / internally "geom") with no public spec. We
reverse-engineered it directly from the lost engine's own machine code, disassembling
`actorobject.dll` (`geGeometryRes::ReadData`) and `WDENGINE.dll`
(`VIPM_CreateFromFile`, `geVFileUtil_ReadPackedVecArray2`, `geVFileUtil_ReadFloatArray16`).

The insight that cracked it: the 16-bit quantized vertex values are stored
**byte-planar** — every high byte first, then every low byte — not as interleaved
little-endian int16. That one structural fact is why the geometry reads as noise
under any conventional parse, and why it stayed unsolved. Once recovered from the
disassembly (down to the literal `1.5259021893143654e-05` dequantization constant
baked into the engine's arithmetic), every model decoded clean: arrow, cannon,
chest, torch, and the rest.

We solved the **complete VIPM blob layout byte-exact** — header struct, the nine
packed vertex components (position, color, alpha, UV), optional normals, LOD
collapse records, the triangle list, and skinning data. The parser ends exactly at
EOF on every model tested. Full spec: [`format-research/GEOM_MESH_FORMAT_SOLVED.md`](format-research/GEOM_MESH_FORMAT_SOLVED.md)
and [`format-research/GEOM_DECODE_SPEC.md`](format-research/GEOM_DECODE_SPEC.md);
working decoder in [`tools/wsgo_decode_SOLVED.py`](tools/wsgo_decode_SOLVED.py).

## 2. We recovered the full original asset library

Every asset the game ships was decoded back to a standard, usable format and
organized into one platform-neutral tree ([`shared/Resources/`](shared/Resources/)):

- **All 29 audio files** → standard WAV.
- **All menu backdrops and images** → PNG.
- **All 3D models** → clean geometry with materials and UVs, via the VIPM decode above.
- **Textures, heightmaps, and props** → PNG / heightmap data.

The decode specs for each format live in [`format-research/`](format-research/); the
extraction scripts are in [`tools/`](tools/). We also extended the container reader
to accept WildTangent's earlier **v200** header variant, which recovered six audio
files the standard path rejected.

## 3. We reconstructed the game's behavior from its own source

`game.jar` decompiles into 84 game classes ([`source/`](source/)), which we treat as
the single source of truth. The macOS and Windows builds reimplement the game logic
**transcribed verbatim** from that source: every weapon table, coordinate, physics
formula, draw order, turn-flow rule, timing value, and hidden sentinel is carried
across as an original constant with its `File.java:line` citation, not approximated.
The Fidelity Doctrine ([`CLAUDE.md`](CLAUDE.md)) enforces this: no value is eyeballed
off a screenshot, no art is redrawn, nothing is invented without being marked.

## 4. We rebuilt the lost native runtime's behavior by inference

The original WT runtime was native and is gone, so the engine conventions its API
relied on (rotation signs, anchor points, coordinate handedness) came with no
documentation. We recover them one API at a time using internal probes: find a call
in the source whose correct visual outcome is beyond doubt, then solve for the
convention that produces it. Two worked examples now pinned in code: the cannon
barrel's `setOrientation(0,1,0,θ)` mesh orientation (rest facing −Z, π yaw
compensation) and the minimap arrow's `setBitmapOrientation(t)` ≡ SpriteKit `−t`.
Each solved convention is recorded at its use site.

## 5. We shipped the whole chain, end to end, on two platforms

The complete pipeline — installer → decompiled source → decoded assets → playable
rebuild → packaged installer — lives in this one repo and actually runs:

- **macOS** (13+, Apple Silicon or Intel) — a from-scratch Swift/SceneKit build.
- **Windows** (10/11) — a complete Godot 4 port, feature-matched file-for-file
  against the same Java reference and the same decoded asset tree.

Both reproduce the original flow (Your Name → New Game Settings → Lobby → battle),
the 800×600 UI, all 11 islands, all 12 weapons, bots, wind, and deformable terrain,
and both pass the same `--uitest` snapshot sequence against the same ground truth.
They are the downstream proof that the reverse-engineering is complete and correct.

---

*Built on the shoulders of two prior efforts: diamondman/WTExtractor, whose
WLD3 container/decompression toolchain we vendored and extended, and Kenneth's
Cannonballs! Resurrection community project, preserved in
[`resurrection-archive/`](resurrection-archive/). Full credit in
[`resurrection-archive/CREDITS.md`](resurrection-archive/CREDITS.md).*
