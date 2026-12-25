# Cannonballs!: the Godot project (browser build)

This folder is the Godot 4.7 project (GDScript, `gl_compatibility` renderer)
that ships as the game. `tools/package_web.sh` exports it as one HTML file,
`../dist/Cannonballs.html`: the hosted page and the download both use that file.
`shell/README.md` has the build steps, the host page, touch screens, the test
harness and the known limits. `PORTING.md` has the engine decision, the SceneKit→Godot
convention map, and the build and test commands.

The project was ported file-for-file from the Swift/SceneKit build, which
carries the Java citations. That build is archived in `../archive/macos/`. The
first target of this project was the Windows desktop, and the folder had the
name `windows/` until 2026-12-18. That export is archived too:
`../archive/package_win.sh` still makes it from this project, but it is not
published (`../archive/README.md`).

Status: complete and playable. The full `--uitest` sequence (menu → lobby →
game → game-over → results, 17 snapshots) passed natively and from the
exported .exe under Wine Staging on 2026-07-10. The web build runs the same
sequence in three browser engines; the results are in `shell/README.md`.

## What the build consumes (all already in this repo)

- **`../shared/Resources/`** — the complete platform-neutral asset tree, decoded
  from the 2002 originals. PNG/JPEG textures and sprite sheets, `skinned.json` /
  `model.json` meshes (see `format-research/GEOM_MESH_FORMAT_SOLVED.md` for the
  schema), decoded WAV SFX + MP3 music, heightmaps + `objects.dat` per map,
  bitmap font sheets, HTML help pages. The macOS build reads this exact tree;
  read it in place, don't copy-diverge it.
- **`../source/`** — the decompiled Java of the original game. This is the spec:
  every gameplay constant, HUD coordinate, particle behavior, and bot decision
  comes from here. When in doubt, this wins over the macOS build.
- **`../format-research/`** — cracked format specs, the fidelity matrix
  (`FIDELITY_MATRIX.md` — the living checklist of original-behavior rows and
  honest approximations), UI transcription, and reference video frames.
- **`../tools/`** — the Python decode/export pipeline that produced
  `shared/Resources` from the original installer (rarely needed unless
  re-exporting assets).

## Porting notes (learned the hard way on macOS — read HANDOFF.md)

- All UI is positioned in the original's 800x600 screen space with original
  sprite sheets; never redraw or stretch art (see `UI_TRANSCRIPTION.md`).
- The 2002 engine alpha-blended in sRGB space with no depth-written sprites;
  modern linear-space pipelines need care (see the overlay-alpha and
  alpha-test-depth-prepass entries in `HANDOFF.md`, 2026-07-09).
- Physics/economy/turn machine constants are documented in the spec files and
  implemented in `../archive/macos/Sources/Cannonballs/` — the Swift is readable and
  line-commented with Java references (file:line), so it doubles as a porting
  guide.

## Engine choice

Godot 4, chosen on 2026-07-10. `PORTING.md` records why, and how each
SceneKit convention maps to Godot.
