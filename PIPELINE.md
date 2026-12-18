# The full pipeline

End-to-end, from the original commercial installer to a game that plays in a
browser. Every stage lives in this repo.

```
raw/cannonballs-setup.exe              original installer (NSIS)
        │  NSIS extract  (tools/, third-party/WTExtractor)
        ▼
raw/game.jar  +  raw/game-media/       compiled game + encoded assets
        │                     │
 CFR decompile          WLD3 decode  (tools/ + third-party/WTExtractor/libwld3)
 (cfr.jar)                    │
        ▼                     ▼
source/  ── imports ──►  decoded-assets/ + shared/Resources/
source/engine/            format-research/     readable game logic + decoded
        │                     │                assets (how each format works)
        └──────── understanding ───────┐
                                        ▼
                                    windows/          playable rebuild (Godot)
                                        │             on the shared assets
                                        ▼
                             dist/Cannonballs.html     one-file browser build,
                                        │             hosted page + download
                                        ▼
                             GitHub Pages + Releases
```

The Swift/SceneKit port in `archive/macos/` and the Windows desktop export were
earlier rebuilds of stage 4. They are archived (`archive/README.md`).

## Stages

1. **Installer → files.** `raw/cannonballs-setup.exe` is an NSIS installer. The
   extractor (`tools/`, backed by `third-party/WTExtractor`) unpacks it into
   `raw/game.jar` and the `raw/game-media/` asset tree.
2. **Bytecode → source.** `raw/game.jar` is decompiled with CFR `0.152` into
   [`source/`](source/) (84 game classes). The engine API it calls lives in
   [`source/engine/`](source/engine/); the native engine is in
   [`source/engine/native/dlls/`](source/engine/native/dlls/).
3. **Encoded assets → usable data.** The WildTangent formats in `raw/game-media/`
   are cracked by the scripts in [`tools/`](tools/) (documented in
   [`format-research/`](format-research/)):
   - `.wwv` audio → WAV (`tools/wwv2wav.py`)
   - `.wsgo` meshes → OBJ (`tools/wsgo2obj.py`, standalone CLI; minimal
     reference decoder `tools/wsgo_decode_SOLVED.py`)
   - `.wjp` images → PNG (WLD3 container → JPEG)
   - textures / maps / props → PNG / heightmaps
   Masters land in [`decoded-assets/`](decoded-assets/); the game-ready tree the
   builds consume lands in [`shared/Resources/`](shared/Resources/) (the export
   tools write there directly).
4. **Understanding → rebuild.** The Godot project in [`windows/`](windows/)
   (Godot 4.7 / GDScript, `gl_compatibility`) reimplements the game logic from
   `source/`, running on `shared/Resources/`. It was ported file-for-file from
   the Swift/SceneKit build, now archived in [`archive/macos/`](archive/macos/).
   Both passed the same `--uitest` snapshot sequence against the same ground
   truth. The rebuild is the downstream proof that stages 1–3 are complete and
   correct.
5. **Rebuild → one HTML file.** `windows/tools/package_web.sh` exports the
   Godot project for WebGL 2 and folds the export into `dist/Cannonballs.html`.
   That one file is the hosted page on GitHub Pages and the download on the
   **Releases** page. The `.dmg` and `.zip` installers of the archived ports
   stay on the v1.0 release.

## Reproducing it

- Decode one asset: `python tools/wwv2wav.py raw/game-media/MUSIC/TITLE/sound.wwv out.wav`
- Re-decompile: `java -jar cfr.jar game.jar --outputdir source/` (CFR is a free,
  separately-downloaded tool: https://www.benf.org/other/cfr/)
- Build the browser file: `./windows/tools/package_web.sh` (writes
  `dist/Cannonballs.html`; one-time setup in `windows/web/README.md`)
- Run the rebuild natively while you work on it: open `windows/` in Godot 4.7
  (headless commands in `windows/PORTING.md`)
- Archived builds: `cd archive/macos && swift run -c release` (macOS),
  `windows/tools/package_win.sh` (Windows desktop), `archive/publish-native.sh`
  (both installers to Releases)
