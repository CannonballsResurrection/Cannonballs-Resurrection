# Cannonballs!: source & reverse-engineering

The decompiled **source code** of WildTangent's 2002 pirate-artillery game
*Cannonballs!*, plus the reverse-engineered decoders for its proprietary asset
formats: everything needed to understand how the game actually works. A
rebuild that runs on the original assets is included as a **downstream
project**, and it plays in a desktop browser. The whole pipeline (installer →
decompiled source → decoded assets → rebuild) lives in this one repo; see
**[`PIPELINE.md`](PIPELINE.md)**. For what was actually accomplished here, see
**[`BREAKTHROUGH.md`](BREAKTHROUGH.md)**.

![Cannonballs](Cannonballs.jpg)

## Play

The game is one 39 MB HTML file with the original art and sound inside it.

- **[Play it in your browser](https://CannonballsResurrection.github.io/Cannonballs-Resurrection/).**
  Nothing to install. The page is the whole game, so the first load takes a
  moment.
- **Download it for offline play.** The start screen of that page has a
  "Download for offline play" link, which saves the page as `Cannonballs.html`.
  The same file is on the
  [latest release](https://github.com/CannonballsResurrection/Cannonballs-Resurrection/releases/latest/download/Cannonballs.html).
  Double-click the file and it opens in your browser. It needs no server and no
  network, and you can copy it to other computers.

- **Install it as an app.** In Chrome or Edge, the start screen has an
  "Install as an app" link. In Safari, use Share and then Add to Home Screen
  on an iPhone or iPad, or File and then Add to Dock on a Mac. The app plays
  with no network and gets new versions of the game by itself.

The page and the download are the same file. Use desktop Chrome, Firefox or
Safari. Your player name is saved in the browser that opened the file.

**Phones and tablets.** Open the page and turn the phone on its side. Drag on
the island to aim. Tap to start the power bar, and tap again to fire. Tap the
name line or the chat line to type. A tap on a button or a menu does what a
click does, and the screen has no added buttons. This passes the automated
tests with emulated touch screens and in the Safari of the iPhone Simulator.
Nobody tested it on a physical phone
([what was checked](web/shell/README.md#touch-screens)).

To build the file yourself, run `./web/tools/package_web.sh`. It writes
`dist/Cannonballs.html` (setup in [`web/shell/README.md`](web/shell/README.md)).

The earlier macOS and Windows apps are archived (see
[Archived native ports](#archived-native-ports)).

## The core: how the game works

- **[`source/`](source/)**: the game's decompiled Java (CFR output). The reference
  of record; start with [`source/README.md`](source/README.md) for a reading order.
  Weapon tables, turn flow, physics, the 800×600 UI layout: it's all here.
  [`source/engine/`](source/engine/) holds the WildTangent WebDriver API it calls,
  so the codebase resolves and reads as a whole.
- **[`raw/`](raw/)**: the provenance root: the original installer, the extracted
  `game.jar`, and the encoded `game-media/` assets everything is derived from.
- **[`format-research/`](format-research/)**: write-ups + decode specs for the
  WLD3 asset formats, reverse-engineered from the engine and the source:

  | Format | What it hid | Status |
  |---|---|---|
  | `.wwv` audio | rolling-XOR + CAB/MSZIP around RIFF/WAVE | ✅ decoded |
  | `.wsgo` / VIPM meshes | byte-planar 16-bit quantized geometry | ✅ decoded |
  | `.wjp` images | WLD3 container around plain JPEG | ✅ decoded |
  | textures / maps / props | WLD3 container blocks | ✅ decoded |

- **[`tools/`](tools/)**: our extraction/decode scripts (container, audio, mesh, image).
- **[`third-party/WTExtractor`](https://github.com/diamondman/WTExtractor)**: the vendored community
  WLD3 toolchain our tools build on, kept as a pinned submodule of our fork (attribution inside).
- **[`source/engine/native/dlls/`](source/engine/native/dlls/)**: recovered WildTangent engine DLLs used to
  crack the formats (provenance inside).
- **[`decoded-assets/`](decoded-assets/)**: decoded original audio + menu-art masters.
- **`PIPELINE.md`**: the end-to-end flow. **`HANDOFF.md` / `ROADMAP.md`**: resume point + what's left.

### Convert `.wsgo` meshes yourself

The mesh decoder ships as a standalone converter. Point it at any `.wsgo`,
from this game or another WildTangent title of the era:

```bash
git clone --recursive https://github.com/CannonballsResurrection/Cannonballs-Resurrection.git
cd Cannonballs-Resurrection
pip install numpy   # numpy is the only dependency; no external CAB extractor needed
python3 tools/wsgo2obj.py raw/game-media/OBJECTS/SHIP -o converted/   # a model dir
python3 tools/wsgo2obj.py path/to/your/actor.wsgo -o converted/       # any single file
```

Each mesh becomes an OBJ + MTL (positions, UVs, normals, vertex colors where
the model has them, one group per material) with sibling `.wsbm` textures
decoded to JPEG/PNG alongside; directory inputs also get a `model.json`
manifest. Skeletons and skin weights don't fit in OBJ, so
`tools/wsgo_export_skinned.py` exports those as JSON. The full byte-level spec
is in [`format-research/GEOM_MESH_FORMAT_SOLVED.md`](format-research/GEOM_MESH_FORMAT_SOLVED.md)
(minimal reference decoder: [`tools/wsgo_decode_SOLVED.py`](tools/wsgo_decode_SOLVED.py)).
If a `.wsgo` from another WT game fails to decode, open an issue and attach
the file.

## Downstream: the browser rebuild

> **Why reimplement instead of running the original engine?** WildTangent's WT
> runtime was native, proprietary, and is lost, so there is no binary to boot.
> But even if there were, a clean reimplementation is the *more* faithful path,
> not a fallback. The game's fidelity lives in three recoverable layers: the
> original **assets**, the **game logic** (the decompiled Java, transcribed
> verbatim: every coordinate, formula, draw order, timing, and sentinel), and
> the **engine conventions** (rotation signs, anchor points, handedness) we pin
> one API at a time. The runtime was only the substrate that executed the Java's
> drawing and math calls; re-hosting those same calls on a modern engine against
> the same conventions yields identical pixels. What emulation would add (memory
> layout, internal dispatch) produces no visible difference, while transcription
> buys what a lost black box can't: every value cites `File.java:line`, results
> diff against the reference frames, and it runs in a desktop browser. This is *resurrection* (inspectable, portable, maintainable), not
> preservation of an untouched binary.

- **[`shared/Resources/`](shared/Resources/)**: the platform-neutral decoded
  asset tree (textures, meshes, audio, maps, fonts, help pages) produced by
  `tools/` and consumed by the build. One tree, no per-platform copies.
- **[`web/`](web/)**: the Godot 4 project (GDScript, `gl_compatibility`)
  that becomes the browser build. It reproduces the original flow (Your Name →
  New Game Settings → Lobby → battle), the 800×600 UI, all 11 islands, 12
  weapons, bots, wind, and deformable terrain.

  ```sh
  ./web/tools/package_web.sh        # build dist/Cannonballs.html
  godot --path web                      # run the same project natively while you work on it
  ```

  The build exports the project for WebGL 2 and folds the export into a single
  39 MB `.html` that opens from disk by double click, with no server and no
  network. See [`web/shell/README.md`](web/shell/README.md).

## Archived native ports

Two desktop builds came first. They are not maintained, and their last
installers stay on the
[v1.0 release](https://github.com/CannonballsResurrection/Cannonballs-Resurrection/releases/tag/v1.0)
(unsigned, so Gatekeeper and SmartScreen warn before the first start).

- **macOS**: [`archive/macos/`](archive/macos/), the Swift/SceneKit port and
  the first full rebuild. The Godot project was translated from it, file by
  file. It still builds with `cd archive/macos && swift run -c release`.
- **Windows**: the Godot project above, exported as `Cannonballs.exe` by
  `archive/package_win.sh`. The browser build replaced it.

Details are in [`archive/README.md`](archive/README.md).

## Standing on Kenneth's shoulders 🏴‍☠️

This work builds on **Kenneth** (htennek98 / CaptSmokey6 / CrazyCannon), who kept
Cannonballs! alive for years with his **Cannonballs! Resurrection** project: the
website, the "Access all Islands" patch, and the community around it. His project,
preserved as-is, lives in [`resurrection-archive/`](resurrection-archive/), with
full credit in [`resurrection-archive/CREDITS.md`](resurrection-archive/CREDITS.md).

## Legal

Non-commercial preservation of a discontinued product (IP held by Gamigo). The
decompiled source, engine DLLs, and game assets are © the rights holder and are
included for study, preservation, and interoperability. See [`LEGAL.md`](LEGAL.md)
for details and a takedown contact.
