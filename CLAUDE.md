# Cannonballs! Resurrection — project instructions

Read `HANDOFF.md` for the current state of the work. The rules below override
convenience every time they conflict with it.

## The Fidelity Doctrine (non-negotiable)

This project is a **to-the-pixel faithful resurrection** of WildTangent's 2002
*Cannonballs!* (official title includes the `!`). The entire game should be
comprised of its **original assets**, rendered and placed by its **original
source code** whenever possible.

1. **The decompiled source (`source/*.java`) is the single source of truth** for
   every coordinate, size, color, UV rect, draw order, timing, formula, and
   behavior. To implement or fix anything, first find its data in the source and
   transcribe it verbatim (keep the original constants in the code, convert
   units in one visible place, and cite `File.java:line` in a comment).
2. **Reference material is a guide, never a data source.** The original video
   frames (`format-research/originals/`), website screenshots, and archived
   footage exist to *verify* results and *disambiguate* engine conventions —
   nothing else. Never hard-code a coordinate measured off a screenshot, never
   color-pick from an image, never eyeball a size, position, animation, or
   color. If a value can't be found in the source, say so explicitly and mark
   the interpolation in a comment rather than passing it off as original.
3. **Original assets only.** Never redraw, restyle, stretch, or substitute art.
   Use the decoded originals (`shared/Resources/`, from `raw/game-media/`);
   mechanical format conversions (e.g. image+alpha pairs merged to RGBA PNG)
   are fine, creative edits are not.
4. **Pin ambiguous engine semantics with internal probes, not taste.** The WT
   runtime is native and lost; when an API's convention is unknown (rotation
   signs, anchor points, coordinate handedness), find a usage in the source
   whose correct visual outcome is beyond doubt and solve for the convention.
   Worked examples: the cannon barrel pins `setOrientation(0,1,0,θ)` for
   meshes (rest facing -Z, π yaw compensation, `Cannon.buildParts`); the
   minimap arrow pins `setBitmapOrientation(t)` ≡ SpriteKit `-t`
   (`HUDScene.updateMinimap`). Record each newly solved convention in a comment at
   the use site.
5. **Sentinels, hidden states, and edge behavior count as fidelity too.** The
   original's `-1000` "never fired" sentinels, show/hide lifecycles, and
   draw-order option numbers are part of the game. Port them, don't
   approximate them.

## Practical notes

- **Every change set goes to the released page** (the owner's rule,
  2026-12-22). After the commit, run `bin/ship`: it builds, runs the play
  test, pushes the private repo and runs `tools/publish-public.sh`. Do not
  ask first, and do not leave a fix on the private repo only.
- The game ships as one file, `dist/Cannonballs.html`, built by
  `web/tools/package_web.sh` from the Godot project in `web/`. The
  hosted page and the release download are that same file. Make every fix in
  `web/`.
- The Swift/SceneKit port in `archive/macos/` and the Windows desktop export are
  archived (2026-12-18, `archive/README.md`). Do not port fixes to them. The
  Swift files stay useful as a second reading of the Java: the Godot comments
  cite them.
- WT HUD screen units: 0.002736 per pixel, origin at screen center, +y up
  (see `HUDScene._wt()` in `web/src/ui/hud_scene.gd`); positions are quad
  centers.
- Touch screens (owner's rule, 2026-12-18): a finger does only what the mouse
  and the keys do, and the screen gets no new control. That code has no 2002
  counterpart and is marked OURS: `web/src/touch_controls.gd`, and `TextEntry`
  and `OfflineCopy` in `web/shell/shell.html`. Check a change to it with the
  `touch`, `offline` and `ios` modes of `web/tools/web_uitest.py`.
- A seat for an outside program (owner's request, 2026-12-19): the page
  argument `--seat` lets `bin/cannonballs-seat` hold the seat of one bot over
  a loopback WebSocket. That code is OURS: `web/src/remote_seat.gd` and the
  `remote` flag of `BotState`. The far end does only what a player at a
  cannon can do, and the screen gets no new control. Check a change to it
  with the `seat` mode of `web/tools/web_uitest.py`.
- Verify visual work with `python3 web/tools/web_uitest.py` (browsers with
  no window; frames go to `web/snapshots/web-<browser>/`), then compare
  against `format-research/originals/video_frames/`, as a check, not a ruler.
  `godot --path web -- --uitest` writes the same sequence from the desktop
  engine, but it opens a window.
