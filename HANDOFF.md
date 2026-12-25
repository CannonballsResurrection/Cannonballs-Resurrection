# Cannonballs native macOS remake + format crack — HANDOFF / resume point

**Read this first.** It lets a fresh assistant pick up exactly where we are without
repeating finished work or re-walking dead ends. Everything referenced here is in
this repo folder unless it says "(ephemeral)".

## 2026-12-25: TWO MATCHES ON ONE SCREEN (WEB BUILD)

- Report (owner, 2026-12-25): "Loot's Turn" and "Your Turn" showed together,
  and the names in the player list were drawn over each other.
- Cause: the lobby still took input in the 1 s that the iris closes. A second
  click or Enter on Begin The Game! started a second match, and the HUD and
  the island of the first one stayed on the screen. Esc two times in a match
  had the same fault with the menu.
- Rule in the source: Menu_Manager.KeyDown and processMouseMenu have no case
  for the transition states 100 to 104, and IO.java sends input by GameState.
  The port now ignores clicks and keys until the iris is open
  (`iris_transition.gd is_running`). A key release still goes in.
- Test: `web_uitest.py --mode twice`, which `bin/ship` runs. The build of
  2026-12-22 shows the double HUD in it. The `touch` and `ios` modes now wait
  for the iris before they tap. The `ios` mode was not run with this build.

## 2026-12-19: A SEAT FOR AN OUTSIDE PROGRAM (WEB BUILD)

- Request (owner, 2026-12-19): a command-line tool that plays a match with
  the owner, on the local copy of the installed page.
- `web/src/remote_seat.gd` (new, OURS). With the page argument `--seat` the
  page opens a WebSocket, and the program at the other end holds the seat of
  one bot. It can do what a player at a cannon can do: turn the barrel, pick
  a weapon, fire with a power level, use a defensive item off its turn, and
  write a chat line. It reads what a player sees. Without the argument the
  node does not exist, and the page opens no socket.
- The held cannon stays a bot cannon in each rule of the game. `BotState`
  has a `remote` flag that stops the bot's decisions and its chat lines.
  The barrel turns with the bot's slew, at MaxSpinSpeed, and has the
  player's tilt range. If the socket closes, the bot takes the seat again.
- `bin/cannonballs-seat` (new) is the other end. It serves `dist/Cannonballs.html`
  on 127.0.0.1 port 5066 as an installable page whose manifest starts with
  `#--seat`, and its commands play the seat: `start`, `join`, `wait`,
  `state`, `shoot`, `aim`, `profile`, `say`, `leave`, `stop`. The control
  channel refuses a connection that has an Origin header.
- `shell.html`: `--seat` is not a test argument. A page with only that
  argument quits, installs and updates as a normal run does.
- Test: `web_uitest.py --mode seat`, 21 checks, Chromium. The `quit` and
  `pwa` modes pass with the same build.
- Not done: the hosted page. The public build does not have this code yet,
  and an https page that connects to a loopback WebSocket was not tested.
  Firefox and WebKit were not run in the seat mode.
- The multiplayer of `docs/plans/networking.md` is separate work. The seat
  socket carries one cannon over the loopback address and decides none of
  the open questions there.

## 2026-12-18: STUCK TURN, SHORT CHAT PANEL, LOAD BAR, INSTALLED APP (WEB BUILD)

- **A turn that did not end.** Report (owner, 2026-12-18): a match on the
  hosted page stopped on a bot's turn. Cause: `cannon.gd fire()` set
  `fired_on_turn` on the cannon after `game.launch()`, and `launch` runs
  the shot's first tick. A shot that ended in that tick (a muzzle against
  a hill, a prop or a chest) got to `projectile_died` before the flag was
  set. The cannon then had `has_fired_this_turn` with no live shot, which
  stops the bot, the hot-seat clock and the turn switch. The same path was
  open to a person. Weapon.java:55 and :1171-1180 keep `FiredOnTurn` on
  the shot and set it before the shot moves. The port does that now
  (`projectile.gd fired_on_turn`), and the cannon's flag is gone.
  - Evidence: a headless run of bots only on a fast clock gave 1 stuck
    turn in 54 matches before the change. A direct test (a Molehill shot
    that starts 1 unit under the ground, far from both cannons) left the
    turn open for 120 simulated seconds before, and the turn passed after
    3.0 s with the change. In 30 more bot matches with the change, 1 shot
    of the current player ended in its launch tick and no turn stuck.
  - The stuck match itself was not read: Chrome does not draw a window
    that is behind other windows, and the page has no state hook in a
    normal run. That this path was the cause of that match is an
    inference from the rates above.
  - This is a different fault from the hang of 2026-07-11 (no target at
    the start of a turn).
- **The short chat panel.** `hud_art.gd short_popup_panel` squashed all 128
  rows of the two sheets into 88 px. The art is in rows 0-87 only, so the
  panel was 60 px high and the third chat line and the scroll buttons were
  below it. PopUp.java:55-74 crops: the left half from `sleft`, the right
  half from `srightscroll`, the top 88 rows, no stretch. The port now
  does the same.
- **Load note and bar.** See "Load progress" in `web/shell/README.md`.
  `inline_web.py` cuts each file into 262,144-character blocks, and the
  page counts the blocks that the parser has added. With the page served
  at 3 MB/s the bar was 1.7% behind the server's sent bytes at most, never
  ahead, and never went back (Chromium, Firefox, WebKit).
- **Installed app.** See "The installed app" in `web/shell/README.md`.
  `pages/sw.js`, `pages/manifest.webmanifest`, icons from
  `AppIcon_1024.png`, and `web/tools/make_site.py`, which the publish
  script now uses for the Pages folder. New test mode: `pwa`.
- Published the same day (build `d0ba781d...`, 38,715,120 bytes). The
  Pages page, `version.json` and the release asset have that sha256, and
  the seven files of `pages/` on the site are the local bytes. A headless
  Chromium on the hosted site: the worker was active 30 s after the gate
  and held that hash, and a reload with no network got to the gate in
  0.4 s.
- Not tested: a real install (the dialog of Chrome, a Home Screen, a Dock),
  the storage of a phone, and the worker on the hosted site with a real
  second deploy.

## 2026-12-18: THE SPIKEROLLER ROLLED SIDEWAYS (WEB BUILD)

- Report (owner, 2026-12-18): the SpikeRoller sometimes rolls fully sideways
  while it moves forward. The 2002 roller leans with the terrain only.
- Cause: `projectile.gd` turned the node about the world X axis and never
  turned it to face its path. A shot along X thus rolled about its direction
  of travel. Weapon.java:159-202 faces the roller along its horizontal path,
  leans it on the mean of five terrain normals plus world up, and spins the
  model about its own right axis. `_orient_spike_roller` does that now, with
  `terrain.gd normal()` for Island.java:601 `calculateNormal`.
- Measured with a headless probe (12 headings on map 0, 1359 rolling
  frames): the roll axis was up to 90 degrees off square to the path before,
  653 frames more than 45 off. After: 0 degrees on each frame.
- The same probe found that a bare `node.basis =` resets the holder scale of
  `_decoded_model`. The X-Shot, Dumbfire and TNT flew at 0.84 to 0.92 of
  their set size. Both places now keep the scale.
- Not checked against footage: the spin rate (the port's earlier
  |traj xz| / 2 rad/s; Java passes |traj xz| * 0.5 to `setRotation` each
  frame).
- Published the same day. The Pages file and the release asset have the
  sha256 of the local build (`3ebe7d52...`, 38,691,295 bytes). The same
  publish replaced the bundle id of the archived macOS port.

## 2026-12-18: TOUCH SCREENS AND THE OFFLINE DOWNLOAD LINK (WEB BUILD)

- Request (owner, 2026-12-18): make the game possible to use on a phone with
  no change to the UI. Also put a "download for offline play" button on the
  Pages site, and keep it off the game field.
- Touch: `web/src/touch_controls.gd` (new, OURS). A finger does what the
  mouse and the keys do. The engine makes the game's click from a tap. On the
  island, a drag holds the arrow keys of its direction and a tap is the space
  bar. A second finger can fire while the first one aims. The node must stay
  an earlier child of `boot.gd` than the menu and the HUD. It takes a click
  only after they refused it.
- Keyboard: the page has a text input that nobody sees (`shell.html`
  `TextEntry`). A tap on the Your Name line or the chat line gives it the
  focus. The game types the difference of each change with its own key
  events, and the canvas moves up while the keyboard covers the line.
- `mouse_pointer.gd`: no cutlass for a finger.
- Download link: `shell.html` `OfflineCopy`. It shows on the start gate, and
  in a match only in a black bar adjacent to or below the view. It does not
  show on iOS, in a copy from disk, and on a phone in a match.
- Tests: `web_uitest.py --mode touch`, `--mode offline` and `--mode ios` (the
  Safari of the iPhone Simulator, no window, a driver script in a copy of the
  page). `boot.gd --probe` lets a test read the state of the game in a run
  with no test sequence. The results and the open items are in
  `web/shell/README.md`.
- Facts that cost time:
  - Godot gives `_unhandled_input` to a child before its parent, and to a
    subsequent child before an earlier one (measured in 4.8). `hud_scene.gd` and
    `menu_scene.gd` each have their own `_unhandled_input`.
  - The DevTools call `Input.dispatchTouchEvent` waits for a frame. Chromium
    with no GPU draws 7 frames per second at 844x390 with 2 device pixels for
    each page pixel. A tap of three calls then needed 0.7 to 1.5 s. The long
    run uses 1 device pixel for each page pixel.
  - A `touchEnd` of that call names the fingers that go up.
  - Playwright's Firefox with `has_touch` sends a mouse move as `mousemove`
    with no `pointermove`, and the engine reads the mouse from `pointermove`.
  - Desktop WebKit has no `Touch` constructor. A plain `Event` that carries
    the three touch lists works in each engine.
  - The first turn of a match is random, so a touch test waits for the
    player's turn.
  - Android's default long press is 0.4 s (`ViewConfiguration`), and iOS's is
    0.5 s. The tap limit of `touch_controls.gd` is 0.6 s.
- Published the same day with `tools/publish-public.sh`. Release v2.0 keeps
  its tag and has the new file. A check over the VPN found the same sha256
  (`19e4fefb...`, 38,689,167 bytes) for the Pages file, the release asset and
  the local `dist/Cannonballs.html`. A click on the link of the live page, in
  Chromium with no window, saved that file as `Cannonballs.html`.
- The first run of the script stopped in the push: the SSH connection closed
  and the remote did not change. The VPN exit changed during that run. The
  second run was complete. The download of the release asset over the VPN
  gave 1.1 MB/s this time.
- Tracked files say "the VPN" and do not name the provider. The publish
  script stops if a staged file names it.
- Open: a physical phone (the owner's iPhone first), Android, and the
  assumption that a saved page does not run on iOS. The Website field of the
  public repo is also not set (see the entry below).

## 2026-12-18: MORTAR SHELL UVS AND THE REFLECTION LAYER (WEB BUILD)

- The X-Shot and Dumbfire shell (`OBJECTS/MORTAR`) had the same stale OBJ
  export as the SpikeRoller: its `vn` lines held the UVs. The two copies of
  `actor.obj` in `shared/Resources/` are the output of `tools/wsgo2obj.py`.
  `1 - vn.y` of the earlier file is `v` of the new one for 435 of 435
  vertices.
- The material chunk (`taMg`) of SPIKEBALL, MORTAR and BOUNCEBALL has a second
  layer: the bitmap `breflection`, texture coordinate method 9
  (`WTTEXCOORDGENMETHOD_REFLECTION`) and layer type 4 (`WTLAYERTYPE_ADD`).
  `web/src/reflection_layer.gd` draws it as an additive second pass. The
  sphere map is an interpolation, because the engine code that made the
  coordinates is in `WDENGINE.dll` and nobody decoded it.
- `--uitest-shots` (`web_uitest.py --mode shots`) draws the four shell models
  in one frame, to compare them with footage.
- Not ported: the reflection layer of the cannon barrel
  (`Cannon.java:1511-1516`, method 11). The software rasterizer (`R`) does not draw the layer. The
  archived Swift build does not have it.

## 2026-12-18: THE GODOT PROJECT IS NOW web/

- `windows/` became `web/`, because the browser build is the released game.
  The host page folder `web/web/` became `web/shell/`. `package_win.sh`
  became `archive/package_win.sh`, and it continues to export the Windows
  desktop build from `web/`.
- Build: `./web/tools/package_web.sh`. Tests:
  `python3 web/tools/web_uitest.py`.

## 2026-12-18: THE BROWSER BUILD IS THE PRODUCT, NATIVE PORTS ARCHIVED

- Decision (owner, 2026-12-18): archive the macOS and Windows ports. The game
  ships as one HTML file, `dist/Cannonballs.html`. The same file is the GitHub
  Pages site and the download on the latest Release of the public repo.
- Make fixes in `web/` only. Do not port them to the Swift.
- Moves: `macos/` is now `archive/macos/`, and `tools/publish.sh` is now
  `archive/publish-native.sh`. `archive/README.md` describes them.
  `make_dmg.sh` and `package_app.sh` find the repo root two folders up. A
  clean `swift build` from `archive/macos/` passed after the move (the old
  `.build` cache held the old path, so it was deleted).
- The Godot project did not go to the archive, because the web build comes
  from it. Only the Windows desktop export stopped. `package_win.sh` still
  works and has an ARCHIVED header. (At that time the project was in
  `windows/`. A change of the same day moved it to `web/`, and the script to
  `archive/package_win.sh`: see the entry above.)
- Comments and docs that cite the Swift now say `archive/macos/...` (79
  mentions in 47 files, comments only in the code).
- `tools/publish-public.sh` no longer builds the `.dmg` and the `.zip`. It
  uploads the web file to Release `WEB_RELEASE_TAG` (default v2.0, marked
  latest), labels the native Release (`RELEASE_TAG`, v1.0) as archived one
  time, and sets the repo homepage to the Pages URL if the token permits.
- README: a "Play" section first (the page and the download), and an
  "Archived native ports" section after the build section. PIPELINE, ROADMAP,
  LEGAL, CLAUDE.md, `web/README.md` and `web/shell/README.md` agree.
- Published the same day with `printf 'y\n' | SKIP_BUILD=1
  tools/publish-public.sh`, after `web/tools/web_uitest.py` passed (17 of
  17 frames). Release v2.0 "(browser build)" is Latest and holds
  `Cannonballs.html`. v1.0 is now "(archived native builds)". A check over
  the VPN found the same sha256 (`956986f2...`, 38,660,225 bytes) for the
  Pages file, the release asset and the local `dist/Cannonballs.html`.
- Open: the homepage PATCH failed because the publish token does not have
  Administration: write. Set the Website field by hand (repo page, About), or
  add that permission to the token.
- To check a release asset, read the `digest` field from the releases API.
  Do not download the asset: github.com refused 4 connections from the VPN
  exit, then sent at approximately 110 KB/s.

## 2026-12-18: SPIKEROLLER SHOT HAD INCORRECT UVS (THE TWO PORTS)

- Fault: the SpikeRoller shot was a black ball with skull decals on all of
  its body. In the 2002 game it is a dark spiked wheel: silver rim bevels,
  silver spikes and one skull medallion on each hub (YouTube video
  `tMzccwSaeIg`, 14:12 to 14:20, the only SpikeRoller shot in the two
  archived playthroughs that we examined).
- Cause: `shared/Resources/MODELS/SPIKEBALL/actor.obj` came from an older
  OBJ export. Its `v` and `f` lines are correct, but its `vt` and `vn` lines
  hold incorrect vertex components (its `vn` lines contain the correct
  UVs). Its UVs went from -0.98 to 0.98 in u and from 0 to 1.98 in v, so the
  skull texture showed many times on the body. SPIKEBALL has no
  `skinned.json`, thus the two ports load this OBJ (`Projectile.swift`
  `decodedModel`, `projectile.gd` `_decoded_model`).
- Repair: the two copies of `actor.obj` in `shared/Resources/` are the
  output of `tools/wsgo2obj.py raw/game-media/OBJECTS/SPIKEBALL`. The `v` and
  `f` lines did not change. The new UVs put the caps on the skull medallion of
  `spikeballo.jpg`, the tread on its dark field and the spikes on its gradient
  strip. `model.json` and `actor.mtl` did not change.
- Check: `Cannonballs --model SPIKEBALL` and the weapon showcase
  (`--record Tropicali <dir> --showcase --seconds 36`, beat 8) show the wheel.
  A headless Godot load through `ModelLibrary.node_for` gives UV (0.5, 0.5)
  at the hub vertex and a white texel at a spike tip.
- Not ported: the `actor.wsad` material lists two bitmaps (`spikeballo`,
  `breflection`). Our analysis of its `taMg` chunk (no probe confirms it):
  layer 1 uses the mesh UVs with style 0, and layer 2 uses texture coordinate
  method 9 (`WTTEXCOORDGENMETHOD_REFLECTION`, a sphere map) with style 2
  (additive). That layer gives the silver highlights in the footage. The two
  ports draw layer 1 only, as for the REFLECTION layer of other models.
  (The web build got the layer the same day: see "MORTAR SHELL UVS AND THE
  REFLECTION LAYER" above.)
- Open: OBJECTS/MORTAR (the X-Shot and Dumbfire shells) has the same stale
  export: the same `v` and `f` lines as a new export, other `vt` and `vn`
  lines. The new export changes the fins and the bands. Compare it with
  footage before you replace it. (Done the same day: see "MORTAR SHELL UVS
  AND THE REFLECTION LAYER" above.)

## 2026-12-18: MINIMAP WAS UPSIDE DOWN (BOTH PORTS)

- Fault: a turn to the right in the 3D view turned the minimap arrow to the
  left. The arrow still pointed at the enemy markers.
- Cause: the port keeps world z = heightmap row. The Java world has
  Z = (Height - row) * VertexScale (`Island.java:882`, `:608`). The minimap
  code put the port's z up on the map, where the source puts Java Z up
  (`Island.java:1003`, `:1008`, `:678`). So the stain, the markers and the
  arrow were all a vertical mirror image of the 2002 map.
- Repair (`HUDScene.swift` `updateMinimap`, `hud_scene.gd` `update_minimap`
  and `update`): stain texel (16+col, 16+row) shows with row 0 at the top,
  markers are at row 16 + z/vs from the top, and the arrow angle is the Java
  SpinAngle, which is 180 - the port's spin angle, clockwise.
- Probe for the texture orientation: a cannon's marker must be on the stain
  cell that the cannon stands on. Check: the Tropicali stain now has the
  shape of `video_frames/frame_008.jpg`, `frame_014.jpg` and `frame_025.jpg`.
  The old note below about a "tuned V flip" validated against frame_008 was
  wrong.
- The 3D view, the key directions and `setBitmapOrientation` (clockwise) did
  not change. Not examined: the wind vector and the sun vector, which the
  older "known residual" note below names for the same z mirror.

## 2026-12-18: WEB BUILD IS ON GITHUB PAGES (PUBLIC ACCOUNT ONLY)

- `tools/publish-public.sh` now also pushes `dist/Cannonballs.html` as
  `index.html` to a one-commit `gh-pages` branch of the public repo, through
  the same VPN gate and with the same commit identity. It turns Pages on
  through the API when the token permits it. `SKIP_PAGES=1` leaves the page
  as it is. The private repo has no Pages site.
- The script examines the export folder for identity strings before the push,
  because the HTML file holds its payloads gzipped.
- Checked on 2026-12-18: the hosted page has the same bytes as the tested
  local file (sha256 `761de922...`).
- The publish needs the `third-party/WTExtractor` submodule on disk
  (`git submodule update --init`). A new clone does not have it.
- The README download list has a browser entry. Its link uses the name of
  the private account, and the publish script rewrites it.

## 2026-12-18: WEB BUILD DRAWS ITS OWN POINTER

- Fault, seen in Chrome on 2026-12-17: the cutlass became the system arrow
  when the mouse was near the lower edge of the page. The web build gave the
  64x64 art to the browser as a CSS cursor image
  (`Input.set_custom_mouse_cursor`). Chromium drops such an image where its
  rectangle is not fully in the visual viewport
  (`EventHandler::SelectCursor`). For this art, that is less than 62 px from
  the lower or the right edge.
- Repair: the 2002 game hides the system pointer and draws the art as a drop
  at the mouse position. `web/src/ui/mouse_pointer.gd` is a port of that
  code: `Camera.java:32-35`, `:67-73`, `:204-209`, `:360-367`,
  `WT_Stage.java:34-36`, `IO.java:499-516`. It is one sprite on canvas layer
  101, in front of the iris. `boot.gd` `_setup_pointer` selects it for the
  web build only.
- Solved convention: `WTDrop.setPosition` gives the top-left pixel of a drop
  (`Button_Flat.java:31`, `:46-51`, `:78`). The point of the blade is pixel
  (0,0) of the art. The desktop Godot build and the macOS build use a system
  cursor with the hot point (2,2), which is 2 px from that. They were not
  changed: a pointer check on the desktop needs a window on the screen.
- On the black bars adjacent to the view, the system pointer shows and the
  cutlass stays at its last position (OURS: the source has no rule for a
  mouse out of the view). The test modes (`--uitest`, `--donetest`,
  `--uitest-terrain`) have no pointer, so their frames compare with desktop
  frames as before.
- Host page (`shell.html` `PointerSync`, OURS): the page repeats the last
  mouse position to the engine when the start gate or the Help! panel goes
  away, because no mouse event arrives then. The exported `index.js` and
  tests gave three engine facts. The engine reads the mouse from
  `pointermove` on the window. It drops a move while it has the mouse out of
  the canvas (after `mouseleave`, with no button down). It gets no mouse
  event from the Help! frame.
- Tests: `web_uitest.py --mode play` compares page screenshots with the art,
  texel by texel, at each mouse position of the test. Two positions are near
  the lower edge and one is near the right edge. On the build with the CSS
  cursor, the check finds no cutlass at each position. This shows that the
  check can find the fault.
- Not done: nobody examined the pointer in a released browser with a window.
  A screenshot from a browser with no window does not show the system
  pointer.

## 2026-12-17: WEB BUILD, ONE SELF-CONTAINED HTML FILE

- `./web/tools/package_web.sh` writes `dist/Cannonballs.html` (38.7 MB,
  gitignored). It is the Godot port exported for WebGL 2 and folded into one
  file that opens from disk by double click, with no server and no network.
  One-time setup: `uv run web/tools/fetch_web_templates.py`. The build, the
  host page, the tests and the known limits are in `web/shell/README.md`.
- The 2002 applet called JavaScript in its host page (`Main.java:438`).
  `web/shell/shell.html` is that host page again, with the original function
  names `launchHelpPage` and `destroy`. The source does not show what the 2002
  page did with those calls, so the function bodies and the start gate are
  interpolations, marked OURS.
- On the web, every way out of the game goes through `boot.gd` `close()`, which
  calls the page's `destroy()` as `Main.close()` did (`Main.java:353-362`). Do
  not call `get_tree().quit()` in a web path. The engine's shutdown can spin
  in a release build when the game leaked a render instance (details in the
  README, "Engine shutdown").
- Two repairs in this change set apply to every Godot build. The software
  frame (`R`) was on canvas layer 50 and covered the HUD: it is on layer 0 now.
  The lobby's cannon preview leaked one stone base model for each visit to the
  lobby: `_set_menu_cannon_preview` frees it now.
- Tests: `python3 web/tools/web_uitest.py --mode uitest|play|quit|restart
  --browser all` (Playwright, no window, from `file://`). All four modes pass
  in Chromium, Firefox and WebKit on the final file (`restart`: the saved name
  is in the browser's storage after the browser starts again), and 24 repeat
  runs of the `uitest` mode had no stall. `godot --headless --verbose --audio-driver Dummy
  --path web -- --uitest` is a leak check with no window (see
  `web/PORTING.md`). The fixed-camera `--mode terrain` frames of three
  islands agree between WebKit and Firefox as well as two runs of one engine
  agree (numbers in the README).
- Not done: a check by a person in the released Safari and Chrome (sound by
  ear), touch input, phones. No 3D frame was compared pixel by pixel with the
  desktop Godot build, because a new desktop frame needs a window on the
  screen. A hosted copy is a public distribution of the original assets: read
  `LEGAL.md` first.
- The Windows release is older than this change set. A repackage
  (`archive/package_win.sh`) gives users the HUD layer repair and the
  leak repair. This Mac has no Windows export templates for Godot 4.8, so
  install those first.
- `shared/Resources/Resources/` is a second, byte-identical copy of the asset
  tree (449 of the 898 tracked files, 22 MB). No code reads it. The web pack
  leaves it out (`CB_EXCLUDE`). The Windows and macOS packages still carry it.
- The Stop hook in `.claude/settings.local.json` does nothing since the folder
  became `Cannonballs-Resurrection`: its command changes to the old folder
  name and exits. Commits are made by hand until it is repaired or removed.

## 2026-07-11: BOT TURN HANG (stuck on an NPC's turn)

- **Bug**: game freezes on a computer player's turn. Root cause: the macOS port
  solves a bot's target + firing solution once in `beginTurn`, so a turn that
  begins without a valid target (transient race) leaves `haveSolution == false`
  forever, `slew()` no-ops, nothing fires, and the turn never switches. The
  original `AIThink` re-acquires a target every frame (`Cannon.java:644-669`) and
  never strands.
- **Fix (fidelity-correct)**: `BotAI.think()` now mirrors the per-frame
  re-acquisition — drops an inactive target and re-solves when there is no usable
  solution. Aiming math and projectile/turn machinery were checked and are sound
  (not the cause). The original had **no** watchdog on bot turns.
- **Full writeup + the interpolation watchdog fallback** (ready if hangs persist,
  marked as interpolation since the original had none): `BOT_TURN_HANG.md`.

## 2026-07-11 (latest): WINDOWS HELP! PAGES WOULDN'T OPEN

- **Bug**: in the default single-file Windows exe, the Help! menu (Controls /
  How To Play / Tutorial) opened nothing. Root cause: `HelpViewer.present`
  (`web/src/ui/help_viewer.gd`) builds a `file://` URL and calls
  `OS.shell_open`, but the host browser can only read REAL on-disk files. In
  the single-file build the HELP pages live inside the embedded `assets.pck`
  (`Assets.root == "res://Resources"`), a virtual path with no file on disk, so
  the URL pointed at nothing. Only the DEFAULT single-file build was affected;
  the fallback folder build and macOS (WKWebView) were fine.
- **Fix**: `HelpViewer` now materializes the whole `HELP/` tree (pages
  cross-link and pull local `images/`) to `user://help` (a real writable OS
  dir) once on first use, then opens from there; folder/dev builds still open
  in place. Verified headlessly against a real mounted `assets.pck`: all
  pages + 12 images copied byte-identically, and the emitted URL correctly
  percent-encodes the space and `!` in the userdata path.
- **Not yet repackaged**: the shipped `dist/Cannonballs-Windows.zip` / GitHub
  Release still has the old exe. Re-run `archive/package_win.sh` and
  re-upload to push the fix to users.

## 2026-07-10: PACKAGED INSTALLERS + GITHUB RELEASE

- **macOS installer**: `archive/macos/tools/make_dmg.sh` builds the release binary,
  stages a self-contained `Cannonballs!.app` (via `package_app.sh`), wraps it in
  a drag-to-install `dist/Cannonballs-macOS.dmg`, AND refreshes the two installed
  copies (`~/Documents/Cannonballs`, `/Applications`) from the same staged
  bundle so the playable local copy always matches the shipped .dmg.
- **Windows package**: `archive/package_win.sh` (unchanged) exports
  `web/dist/Cannonballs/`; zipped to `dist/Cannonballs-Windows.zip`.
- **Downloads live on GitHub Releases** (tag `v1.0`, marked latest). README has
  `releases/latest/download/...` links for both. Build artifacts (`dist/`,
  `web/build/`, `web/dist/`) are now **gitignored** — binaries ship via
  Releases, never committed.
- **History cleanup**: the auto-commit hook had committed a stray 110 MB
  `web/build/Cannonballs.exe` (Godot's default export path) into 15 unpushed
  commits, which blocked every push (>100 MB GitHub limit). Purged it from those
  commits with `git filter-repo --path web/build --invert-paths`; the 72
  already-pushed commits kept their SHAs (clean fast-forward). Don't let
  `web/build/` get re-tracked.
- **Repo is PRIVATE** — the release download links only resolve for accounts with
  repo access. If public distribution is ever wanted, weigh `LEGAL.md` (Gamigo
  IP) before flipping visibility.

## 2026-07-10 (earlier): PLAYTEST ROUND 2 — fixes + unreproduced reports

- **Windows: power bar had a "chunk cut out."** The fill was drawn as two
  scaled `AtlasTexture` sprites (body u0.1..0.5 + a 12px leading cap u0.5..1.0,
  per Cannon.java:579-589), which left a 1-2px seam where the empty bar showed
  through. The decoded POWERBAR art is a uniform orange 24x24 (no distinct cap
  art), so the two tiles paint the same color — now drawn as ONE sprite of
  width `level*440`. Pixel-identical to the source's solid fill, no seam.
  Verified against the Mac reference (`hud_scene.gd:_process`).
- **Windows: Godot "debug" console window** — disabled the export console
  wrapper (`export_presets.cfg debug/export_console_wrapper=0`) so no extra
  grey console `.exe` ships alongside the game.
- **Both: results-screen "Done" hardened.** COULD NOT REPRODUCE the reported
  dead button in extensive faithful tests: Windows `--donetest` (real
  `push_input` through the GUI phase → game.click → hud.click → on_exit, with
  the REAL game_over state surfaced by the update loop) passes in the editor
  AND on the exported .exe under Wine; Mac `--gameovertest` + the uitest
  real-mouseDown both return to menu. As robustness (targets a plausible
  hit-area/coordinate mismatch on real hardware), the results screen now
  dismisses on a click ANYWHERE, plus Enter/Space/Esc
  (hud_scene.gd/game_controller.gd; HUDScene.swift). NOT a root-cause fix —
  if it persists, need the user's win/lose/forfeit path + window state.
- **Windows: "menu backdrop / grey instead of the level" on Moonlight/Old
  Gods** — COULD NOT REPRODUCE (8/8 faithful runs through the lobby preview +
  iris transition render the correct game camera). Defensive hardening: in
  `_start_game`, the game camera is now made current (`make_current()`) BEFORE
  the menu backdrop is freed — previously the backdrop was freed first, leaving
  an ordering window where its orbit camera (menu behind HUD) or no camera
  (grey) could own the viewport for a frame. Intermittent/environment-specific;
  this closes the theoretical window but was not reproduced locally.
- Diagnostic harness kept: `godot --path web -- --donetest` (parallels the
  macOS `--gameovertest`).

## 2026-07-10 (earlier): PLAYTEST FIXES — both platforms

- **Windows: name-entry Enter (and every modal button) was dead to the MOUSE.**
  Root cause: the menu hit-tests all clicks manually in
  `MenuScene._unhandled_input`, but the modal `veil`/backing/iris nodes are
  `ColorRect`s (Controls) at default `mouse_filter = STOP`, so they consumed
  the click in Godot's GUI phase before `_unhandled_input` ran (keyboard still
  worked). The probes never caught it because they call `click()` directly,
  bypassing the GUI phase. Fixed by setting `MOUSE_FILTER_IGNORE` on every
  decorative Control: the two menu veils + iris arms (menu_scene.gd), the
  standalone iris arms (iris_transition.gd), the lobby preview backing
  (boot.gd — would have killed lobby clicks too), and the software-render
  display surface (scene_rasterizer.gd — would have blocked HUD menus while
  active). Verified with a push_input() probe that drives a real click through
  the GUI phase: name-entry → settings advances.
- **Windows: Godot boot splash disabled** — `application/boot_splash/show_image
  = false` + black bg in project.godot (the 2002 game launched straight in).
- **Windows: cursor is now the cutlass** — `boot.gd:_apply_cutlass_cursor()`
  sets HUDART/pointer.png (64x64, hotspot 2,2) via
  `Input.set_custom_mouse_cursor`, matching macOS KeyView.cutlass.
- **macOS: results-screen "Done" button** — investigated; the click handler
  and routing are correct and the render loop never stalls
  (`rendersContinuously` stays true), so queued clicks always drain. A new
  regression check drives a REAL view-level mouseDown on Done through the full
  mouseDown→overlay-convert→queue→drain path (main.swift --uitest tail, snapshot
  `uitest-results-done`) and it returns to the main menu; `--gameovertest` also
  asserts `game.click` on Done fires onExit. No production change was needed —
  the back-port's results-screen rework already resolved it; the app was
  repackaged so /Applications ships it.

## The goal
A pixel-for-pixel **native macOS clone** of WildTangent's 2002 game *Cannonballs!*,
built from the original decompiled game + original assets. The clone is playable;
the last frontier is importing the original 3D **meshes** (the `.wsgo` "geom" format).

**The Fidelity Doctrine (read `CLAUDE.md`, it's binding):** to-the-pixel faithful;
the entire game comprised of original assets rendered and placed by the original
source code whenever possible. `source/*.java` is the single source of truth for
every coordinate/size/color/UV/draw-order/formula — transcribe its constants
verbatim and cite `File.java:line`. Reference footage and screenshots are a
*guide* for verification and for pinning ambiguous engine conventions, never a
data source: no coordinates measured off screenshots, no color-picking, no
eyeballed sizes or animations.

## Where things live
- `shared/Resources/` — the platform-neutral decoded asset tree consumed by ALL
  builds (moved out of the mac target 2026-07-09; export tools write here).
- `archive/macos/` — the Swift/SceneKit macOS clone (source only; run `swift build`;
  package with `archive/macos/tools/package_app.sh`). Built app also lives at
  `~/Documents/Cannonballs/Cannonballs.app` and `/Applications/Cannonballs.app`.
- `web/` — reserved for the Windows port (not started; see its README for
  what it consumes). Everything outside the build dirs is platform-neutral.
- `source/engine/native/dlls/` — **the recovered native decoder DLLs** (`actorobject.dll` etc.) + `PROVENANCE.md`. THE key artifacts.
- `format-research/` — every format finding: `WLD3_CODEC_CRACKED.md` (audio codec),
  `WSGO_GEOM_FORMAT_NOTES.md` (mesh format, incl. the full log of what failed),
  `external_research.md`, `java_decode_findings.md`, `GEOM_DECODE_SPEC.md` (mesh
  decode spec — being produced by disassembly; may be partial at commit time).
- `tools/` — working scripts (container decode, texture keying, heightmaps, disasm).
  `tools/notes-and-dead-ends/` — scripts from failed approaches, kept only so you
  recognize and avoid them.
- `decoded-assets/` — decoded original audio (29 SFX+music WAVs) and masters.
- (ephemeral) `/tmp/cb/` — the live scratch workspace: `WTExtractor/` (patched),
  `assets/120302/MEDIA/` (all extracted game assets incl. every `.wsgo`), `wtvenv/`
  (python venv with capstone/pefile/numpy/PIL), `xpdlls/`, `genesis3d/`. If `/tmp` is
  wiped, re-extract assets from `~/Documents/Cannonballs/cannonballs-setup.exe` with
  `tools/name_blocks.py`, and re-clone `github.com/diamondman/WTExtractor` + apply the
  `tools/wtextractor-v200-patch/wtextract.py`.
- (ephemeral, 10GB) `~/VMs/cannonballs-86box/xp.img` — the XP disk the DLLs came from.

## DONE and working (do not redo)
1. **Installer + assets fully extracted.** 2002 NSIS unpacked by hand (`tools/name_blocks.py`); 511 blocks named; all models/textures/audio/maps organized under `/tmp/cb/assets/120302/MEDIA`.
2. **Gameplay spec** reverse-engineered from decompiled Java (physics constants, weapons, economy, turn machine, bot AI). In the clone's code + `format-research`.
3. **Audio codec CRACKED and shipped.** `.wwv` = WLD3 container → per-file rolling-XOR (key hashed from metadata) → CAB/MSZIP → RIFF/WAVE. NOT a proprietary codec. All 29 sounds decoded and playing in the clone. Tool: `tools/wwv2wav.py` + the WTExtractor container decoder. See `WLD3_CODEC_CRACKED.md`.
4. **WTExtractor v200 patch upstreamed** — PR: github.com/diamondman/WTExtractor/pull/3 (adds older v200 header support).
5. **Textures decoded** (`.wsbm` → JPEG/PNG) and **props re-skinned + re-proportioned** with the real textures (palms=bark trunk+frond billboards, tikis, chest, etc.). Shipped in the clone.
6. **macOS clone playable**: 11 original islands (real heightmaps/textures/objects.dat), spec-exact physics, 12 weapons, 4 bot AIs, HUD, menus, original music, original SFX, camera modes, macOS menu bar with clickable controls, original app icon (the gold skull coin). Threading bug (SpriteKit HUD race) fixed via render-thread command queue; turn-freeze fixed via `rendersContinuously`.
7. **Game-over flow (victory + defeat) transcribed from source** (2026-07-09).
   Defeat: persistent "You Lose!" + 5 s wait (Packet_Manager.java:262-268) →
   spectator mode: camera view 99, "Spectator Mode"/name labels, power-bar frame
   pulled, Camera menu removed, Q leaves (Cannon.java:1480-1497, Camera.java:278-290,
   HUD.java:94-113/690-698). Match decided: success camera orbit (view 6,
   (0,10,-60) at 10°/s, Camera.java:292-342) + "You Win!"/"<name> Wins!"
   (Packet_Manager.java:416-448), 15 s destroy state (Game_Loop.java:97-106) →
   results screen. Forfeit exits via the destroy state with 5 s pre-elapsed, no
   spectating (Packet_Manager.java:242-253). Regression: `--gameovertest`
   (headless assert) and `--gameovershots` (4 PNGs); uitest results snap moved
   to the 15 s mark.

## KNOWN DEAD ENDS — do NOT repeat these
- **"XOR key" for the container** — red herring. It's per-file rolling XOR + DEFLATE; `XORBlockEncryptData.wtxt` is unrelated (player-name copy-protection).
- **Mesh `.wsgo` "geom" decode by staring at sample bytes / brute-forcing layouts.** Tried exhaustively across FOUR sessions: per-component float-header model (overfit to flat models, WRONG), 8/16-bit low/high-byte, signed-centered, bitfield sweeps, quad-planarity, mirror-symmetry, point-cloud shape scoring. All produce correct value RANGES but garbage assembly, and the arbiters can't distinguish correct from plausible-wrong without ground truth. **Do not resume this approach.** Scripts quarantined in `tools/notes-and-dead-ends/`.
- **"The vertices are spatially reordered and irreversibly lost"** — this was a WRONG conclusion. Disassembly shows `BuildVipmsFromGeoChunkIdx`: the VIPM progressive-mesh reorder happens in memory at load; the FILE stores plain triangle geometry.
- **Getting the 3D codec DLL from WebDriver 4.1 base installer** — it only ships image codecs (`wtImage*`). The 3D codec was an on-demand download (dead servers). It is NOT in the game files either. It IS on the XP image (see below).
- **Hosting the decode by re-implementing WT's COM/"Chimera" serializer framework** — heavier than just disassembling `ReadData`.

## THE MESH FORMAT IS SOLVED ✅ (2026-07-07)
The `.wsgo` "geom"/VIPM mesh format is **cracked** — arrow, cannon, chest, torch all
decode into clean coherent meshes. Full spec: `format-research/GEOM_MESH_FORMAT_SOLVED.md`;
working decoder: `tools/wsgo_decode_SOLVED.py`; proof: `format-research/CRACKED_models.png`.

**Standalone converter (2026-08-05):** `tools/wsgo2obj.py` is now a clone-and-run
CLI built on the byte-exact `parse_geom` (README has the quickstart). All 43
catalog meshes convert; OBJ pos/uv/normals verified numerically against the
shipped `skinned.json` for SHIP/LIGHTHOUSE/CHEST/HUT. Two superseded exporters
moved to `tools/notes-and-dead-ends/` (`wsgo2obj_prequant.py`,
`wsgo2obj_final_hardcoded.py`). Known issue found during this work: the LEGACY
OBJ files in `shared/Resources/MODELS/*/`*.obj came from the old heuristic
exporter, which mis-split the component blocks — their `vn` lines are actually
`(u, v, nx)` and `vt` lines `(ny, 1-nz)`. Harmless at runtime (the game
prefers `skinned.json`; the OBJ route in `ModelLibrary.swift` is a dormant
fallback), but regenerate them with `tools/wsgo2obj.py` before trusting them
for anything.

**The key (what broke 5 sessions):** 16-bit quantized values are stored **byte-planar**
(all high bytes, then all low bytes — NOT interleaved int16). `value = min +
((hi<<8)|lo)/65535·(max-min)`. Per-component block = `[f32 min][f32 max][N hi][N lo]`.
Render vert count = u32 at ViPm+8; positions at ViPm+132 (3 SoA blocks); faces = int16 tris.

**Remaining (mechanical, no more RE):** extend the decoder to also read normals + UVs
(they follow positions in the same packed `ReadPackedLVertArray2` layout: pos vec3,
normal vec3, then u/v floats at LVert +0x20/+0x24), export every model to OBJ+MTL+
textures + `model.json`, drop into `archive/macos/Sources/Cannonballs/Resources/MODELS/`,
rebuild both `.app` bundles, snapshot to confirm real meshes render.

## ACTOR MOTION + SKINNING ALSO SOLVED ✅ (2026-07-09)
The `.wsmo` motion format, the geom skeleton (bone hierarchy + inverse-bind
matrices), and per-vertex matrix-palette skin weights are all cracked and playing
in the clone: chest hops AND rattles its lid, the cannon barrel does its original
recoil squash per shot, the Moonlight lighthouse beam sweeps. Specs:
`format-research/MOTION_FORMAT.md` + the skeleton/skin section of
`GEOM_MESH_FORMAT_SOLVED.md`. Tools: `tools/wsmo_decode.py`,
`tools/wsgo_export_skinned.py`. Swift: `SkinnedModel.swift` (SCNSkinner).
Self-verify: `swift run Cannonballs --skinned CHEST 0.63 out.png`.
The full ViPm vertex layout (incl. per-vertex COLOR — real data on HUT/
LIGHTHOUSE/TAILS etc., constant white elsewhere) is now byte-exact; the old
OBJ exporter's "unknown extra array" mystery is resolved.

--- (historical record of how we got here, below) ---

**Breakthrough that led here:** the native decoder `source/engine/native/dlls/actorobject.dll` was
extracted from the XP image and **retains C++ symbols**. It's a WildTangent fork of
**Genesis3D** (open source — cloned at `/tmp/cb/genesis3d`, `RealityFactory/Genesis3D`).

**The "geom" container header is FULLY resolved** (see `format-research/GEOM_DECODE_SPEC.md`
+ `readdata.txt`): magic `"geom"`, version (≤4), chunk count A, material-name count B,
material count C, A×64B bone matrices, B named materials, A chunk headers, C materials,
then a per-material **VIPM build loop**.

**The actual vertex/face/uv/normal data** for each material is read by a single call:
`@VIPM_CreateFromFile@4` — which is **NOT in actorobject.dll**. It lives in
**`source/engine/native/dlls/WDENGINE.dll`** (708KB, recovered from the XP image, has symbols).

**THE FINAL STEP (all artifacts now in hand — just disassemble + reimplement):**
1. Disassemble `@VIPM_CreateFromFile@4` at **RVA 0x6db55** in `WDENGINE.dll`
   (ImageBase **0x66200000**). Use `/tmp/cb/wtvenv/bin/python` (capstone+pefile) or `tools/wtdis.py`.
2. It reads the mesh via **`@geVFileUtil_ReadFloatArray16@24` / `_2@16` / `_LZ@24` /
   `_LZ2@16`** — WildTangent's **16-bit quantized float array** readers (`_LZ*` =
   LZ-compressed). Disassemble those too for the exact dequant (bit width, min/max
   scaling, and the LZ scheme). This is where the real vertex/normal/uv layout lives.
   Cross-check element order with the getters `@VIPM_GetTriList@12`,
   `@VIPM_GetVertexBuffer@4`, `@VIPM_GetNormals@4`.
3. Reimplement in Python **from the disassembly** → decode each `.wsgo` (container-decode
   first via WTExtractor) → export OBJ+MTL+textures + `model.json` → drop into
   `archive/macos/Sources/Cannonballs/Resources/MODELS/<NAME>/` (the `ModelLibrary.swift`
   importer already reads that schema) → `swift build` → rebuild both `.app` bundles.
4. Validate by rendering a model FILLED (torch/cannon must look like a torch/cannon,
   not spiky noise). Read your own PNGs.

**DO NOT** go back to guessing byte layouts from sample `.wsgo` data — the answer is
fully determined by `VIPM_CreateFromFile` + the `ReadFloatArray16*` primitives, which
are all present in `source/engine/native/dlls/WDENGINE.dll` with symbols. Reference:
Genesis3D `Actor/body.c` (conceptual only; VIPM was WT's proprietary addition).

## 2026-07-09 (latest): REFERENCES ACQUIRED, RETRO PLAN FULLY EXECUTED ✅
Original reference material now lives in format-research/originals/ (60 frames
from the original gameplay video + the 800x600 screenshot). It drove: lobby
corrections (Add AI Player dropdowns ~176px, preview over the lobby ART, panel
width), two-tone bot chat, v1.869 version string. The playtest retro plan is
complete: model audit re-export (10 props + SHIP/MAST/TAILS + all 11 DEBRIS
pieces through the solved pipeline; debris tumbles on prop destruction per
Chunk_Object.java), widget-complete UI transcription for every screen
(UI_TRANSCRIPTION.md), evidence-level annotations (V)/(S) in the matrix, and
an honest approximations table. Preview crash fixed (scene swaps on main,
retint-only color changes). Bot names roll randomly from the roster at
assignment like Network.java:204.

## 2026-07-09 (later): FIDELITY MATRIX FULLY BURNED DOWN ✅
Every row in FIDELITY_MATRIX.md is now ✅ or a justified n/a. The final sweep
added: ALL remaining particle classes (CHUNKS debris, STAR, Sparkle, Ray,
Shockwave, SmokeColumn, FireTrail embers, the full teleport composition, real
30-puff SMOKEPUFF clouds), GRIT terrain detail layer, SHADOW blob patches (and
shadow-mapping OFF - the 2002 engine had none), decorations terrain-follow,
the REAL decoded ARROW weathervane mesh, SPLAT purple bake + quake rays for
crater weapons, all five SKY actors as camera-following skyboxes WITH the
horizon-island billboards/moon/stars, lens-flare terrain occlusion, cannon
REFLECTION env layer, the bot two-phase LOS trick + exact weapon cascade, and
the dumbfire smoke+fireball trail. WT logo intro = n/a by choice (third-party
branding). New exporters: tools/export_skies.py; extended export_fx_sprites.py.

## 2026-07-09 BURN-DOWN: sprites, dressing, small items, deep cuts ALL LANDED
Beyond motion/skinning, this session shipped: original sprite-sheet particles
(EXPLOSION1/SMOKEPUFF/COIN/SPLASH/SPLASHRING via FXSprites.swift with decompiled
physics), world dressing (32-frame WATERANIMATION cycle, shoreline shimmer
planes, wind-driven CLOUDSHADOW shader layer, SCORCH crater bake, 6-element lens
flare), the iris-wipe screen transition (decoded MENUS/TRANSITION disc), verbatim
bot chat tables (BotChat.swift), line-level bot AI fixes, LIGHTBEAM prop fixed to
its animated additive build, and rasterizer hardening (skips add-blend). THUMP is
confirmed dead code in the original; HOURGLASS is load-wait-only (n/a). Chest
scale fixed to native (the x7 was a long-standing bug). FIDELITY_MATRIX.md is
current — remaining ~/✗ rows are the queue (CHUNKS/SHOCKWAVE/SPARKLE/STAR/RAY
sprites, SPLAT paint, horizon-island billboards, blob shadows, GRIT layer,
LOS two-phase bot trick, WT logo intro).

## 2026-07-09 (evening): OVERLAY ALPHA BUG ROOT-CAUSED + game-over + real minimap
Three playtest complaints fixed:
1. **"Gap" between skull medallion and angle bar** was NOT a layout bug (clone
   coordinates were already pixel-identical to HUD.java) — SceneKit's
   overlaySKScene sRGB-DECODES the texture alpha channel, which erased the bars'
   translucent black interiors (alpha 148-238 rendered near-invisible), so the
   pitch/power bars drew as hollow gold frames. Measured model:
   out = enc(dec(dst)·(1−dec(a))). Fix: HUDArt.overlayAlphaCompensate stores
   a' = enc(1−(1−a)^2.2) at sheet load; verified against an SKView reference
   render within ~3/255. Gotchas hit: must take the CGImage from the bitmap REP
   (cgImage(forProposedRect:) returns 2x on retina) and wrap output in an
   explicit NSBitmapImageRep (NSImage(cgImage:) misreports pixelsWide as 2x).
2. **Game over**: forfeit now force-eliminates (Cannon.java:1099 bl flag); local
   elimination mid-game shows the big "You Lose!" banner (Packet_Manager.java:262);
   win banner is "You Win!" when the local player survives (Packet_Manager.java:432).
   uitest now exercises forfeit → banner → auto results.
3. **Minimap**: island is now the original rust-brown mottled stain (Island.java:262
   verbatim: (139,55,24)±20 noise, (20,20,20) shore ring, elevation-faded alpha,
   sourceAtop so the torn parchment edge masks it), 15px MAPBITS X sprites
   (red=cannons, gold=chests) replace bezier X's, arrow at native 15x36, world→map
   mapping fixed to the Java (16+x/vs, 16+z/vs) with correct V flip (was mirrored,
   19px inset, green ground-texture underlay). Orientation verified against
   original video frame_008 (Tropicali stain lobes match).

## 2026-07-09 (night): PLAYTEST BATCH 2 — chat, menus, barrels, controls
Eight-item playtest round, all landed:
1. **TNT barrel** re-exported through the solved pipeline (it had slipped the
   model audit and still used the corrupted heuristic OBJ). Added to
   tools/export_props_solved.py SPECS; skinned.json now wins in Props.node().
   Scaled bbox height = 9.0 exactly (prop.dat).
2. **Chat wrap** — Text.java wordWrap implemented pixel-accurate (charWidths
   * 0.75 advance, 250px column, char-split for over-wide words).
3. **Chat typing** — 'C' opens the entry line ("SAY : " + blinking 0x7F block
   cursor at 14,587, Chat.java semantics: Enter posts, backspace, 750px cap;
   Esc cancels; controls disabled while chatting). Posts as blue name + white
   text like bot lines.
4. **Fade-up game messages** — HUD.java queue verbatim: spawn (400,300), rise
   20 px/s, linear fade over 100 px, 6 in flight, next spawns when all have
   risen ≥24px, 18-deep queue. flashMessage() no longer writes to the chat.
5. **Help! menu** — Controls / How To Play / Tutorial per HUD.java:1071,
   opening the ORIGINAL HTML pages (rescued from /tmp/cb into
   Resources/HELP/, 25 files incl. tutorial1-5 + screenshots) in the browser
   (Main.launchHelpPage equivalent).
6. **Options menu** — Shadows : / Sound : / Music : per Main.getSettings, with
   the original rules (Music row hidden while Sound off; Sound off forces
   Music off). Audio got didSet observers (the old toggles never touched the
   playing music player — that's why they "did nothing"). Shadows toggles all
   "blob-shadow" nodes + gates creation (FXSprites.shadowsEnabled). All three
   persist in UserDefaults (opt.shadows/opt.sound/opt.music).
7. **Left/right aim inverted** — fixed in Cannon.spinInput (left = +spin =
   CCW = screen-left; bots unaffected, they write spinAngle directly).
8. uitest extended: wrapped chat line, live entry line with fabricated key
   events, Options + Help dropdown snaps, forfeit → banner → results flow.

## 2026-07-09 (late night): X-Shot + horizon-cloud clipping
1. **X-Shot** now flies nose-first (it shares Dumbfire's mortar-shell orientation
   from the normalized trajectory — the clone only oriented Dumbfire, so the
   shell tumbled in its authored pose) and sputters the original 30% smoke /
   40% mini-fireball trail (updateXShot:70-79). Impact X-carve was already
   faithful. Difference between the two (for the record): X-Shot is ballistic
   (gravity+wind) and carves the ±45° X grooves + line kills; Dumbfire is a
   NO-GRAVITY straight rocket with a 7 s fuse and a plain crater.
2. **Horizon clipping ROOT-CAUSED**: the sky-actor island billboards used an
   alpha-test discard shader modifier; SceneKit routes such materials through a
   depth prepass that writes the FULL quad rect (ignoring writesToDepthBuffer=
   false), so the map's SMOKEPUFF cloud decorations behind them were clipped
   into hard-edged rectangles ("islands cut off at the top"). Fix: plain .aOne
   alpha blend on sky billboard parts (SkyActor.swift) — matches the 2002
   alpha-blended rendering. Bisected with the new CB_HIDE=<node,names> env var
   on --snapshot, which also grew real --cam x,y,z / --look x,y,z flags.

## 2026-07-09 (latest): REPO PREPPED FOR THE WINDOWS BUILD
- **`shared/Resources/` is the asset tree now** (moved from
  archive/macos/Sources/Cannonballs/Resources — platform-neutral, consumed by all
  builds). The export tools (export_props_solved / export_fx_sprites /
  export_skies / gen_sfx / key_textures) write there.
- **SPM no longer bundles resources** (it copies directory symlinks as broken
  links, so the symlink trick failed). Assets.swift resolves the tree at
  runtime: packaged .app → Contents/Resources/Resources; dev `swift run` →
  walks up to shared/Resources (bonus: dev builds read assets live, no rebuild
  after asset edits). `archive/macos/tools/package_app.sh` assembles the .app (binary +
  rsync of shared/Resources + icns + codesign) — the old
  CannonballsMac_Cannonballs.bundle is gone.
- **`web/` reserved** with a README mapping what a port consumes and the
  macOS-learned rendering gotchas. Repo docs (README/PIPELINE/ROADMAP) updated
  to describe the two-build layout; monorepo decision recorded in ROADMAP.
- `archive/macos/Cannonballs.icns` moved out of the shared tree (mac packaging asset);
  gen_sfx.py consolidated to tools/ (duplicate removed);
  empty archive/macos/Resources_original_audio removed.

## 2026-07-09 (later night): PLAYTEST BATCH 3 — native scale, foliage, collision
Nine-item playtest round, all landed:
1. **Props render at NATIVE scale, period.** Prop.java:388 uses the 1-arg
   Media_Object_Actor ctor (finalscale -1 → setAbsoluteScale never runs); the
   scaled 4-arg ctor is dead code game-wide. The old model.json "scale"
   (prop.dat HEIGHT ÷ corrupted-legacy-OBJ height) was fabricated and is now
   dead: LIGHTHOUSE was 5.69x oversize, SHIP 0.32x (tiny), BRIDGE 2.03x,
   LIGHTBEAM's hard-coded 0.835 gone, debris offsets unscaled. prop.dat
   RADIUS/HEIGHT are collision-cylinder data only (Prop.java:308).
2. **Five props re-exported through the solved pipeline** (they still used the
   corrupted heuristic OBJs — TNT's old failure mode): OBELISK (Pyramids),
   MOUNDBEAM (the "binoculars" warp on Old Gods + Ziggurat), FIREHEAD
   (Crossbones), HUT, TORCH. DEBRIS texture dirs that were empty are filled.
3. **Decorations are real actors now** (Particle_Object_Decoration.java:24):
   BRUSH2 purple fern mesh, PALM2/brush1 = the GREEN bush (was entirely
   missing — every ground decoration collapsed into the purple billboard),
   TAILS tail1/2/3 cattails. Scale per :26 setAbsoluteScale(sx, sy, sx);
   water decorations pin Y=0.0 (:50). Purple IS the original color (ferno
   texture; frames 026/033 confirm).
4. **Projectiles collide with WTCOLLIDEABLE prop MESHES** (Weapon.java:1029-
   1040, the sweep that runs before every proximity test): the Nightbridge
   deck now blocks shots. Standable decks (code 5) per weapon: cannonball/
   X-Shot/Dumbfire burst (Explosion1 + 4 smoke + 3 embers, no crater), Bouncer
   bounces on the deck via the mask-8 ray, Spike Roller rolls across it, TNT
   plants on the terrain below (packet 21 + ONGROUND), crater balls splat 20
   chunks and keep flying, teleport fires on deck contact. Non-standable
   collideables (code 4) hide the shot + per-weapon splat/burst. The
   destructible-prop proximity cylinder now requires Destructible
   (Prop.java:304). Molehill's raise-suppression is the mask-8 standable
   probe (Weapon.java:590), not any-prop proximity.
5. **prop.dat <FIRE> implemented** (Prop.java:501-512, :628): persistent fire
   SmokeColumn at the prop-local offset, dies with the prop — TORCH/
   TORCHBEARER/FIREHEAD keep their flames now that the real meshes win.
6. **Procedural sun/moon spheres deleted** (World.swift): the original's only
   celestial visuals are the sky actor's authored parts (NIGHT `moon`
   billboard) + the lens flare on HasSun maps. The old world-anchored moon
   ball parallaxed across the camera-following horizon islands and painted
   over them (the reported Moonlight bug).
7. **Sky actor**: follows the camera's FULL position incl. Y (Camera.java:
   583-586), and parts layer by authored wsgo order (renderingOrder -300+i)
   instead of a shared order.
8. **Help! renders in-app** (HelpViewer.swift, WKWebView over the game view,
   800px column, Esc/click-out closes; file links stay in-panel, http goes to
   the browser). The original called the host page's JS
   (Main.java:248 launchHelpPage) — game and help shared one window in 2002.
9. Verified: --snapshot renders of Moonlight/Old Gods/Ziggurat/Pyramids/
   Crossbones/Overboard/Nightbridge/Tropicali + FIREHEAD/OBELISK/MOUND
   close-ups; full --uitest pass; release app repackaged.
   **PROBE RESOLVED (same session): the objects.dat z convention.**
   objects.dat coordinates are heightmap-ROW space for EVERY tag.
   Island.java:879-927 flips them ALL (Height - z) into world space — PROP,
   PROPPOS, DECORATION, DECORATIONWATER, CLOUD, FIREFLY alike — and
   getTerrainHeight flips world z straight back into row space
   (f2 = Width*VertexScale - f2), so the two flips cancel: file z IS the
   heightmap row. The clone keeps terrain and objects in file-row space with
   NO flips, which is equivalent; its old <FIREFLY> (grid - z) was a double
   flip mirroring fireflies across the map — removed. Also: VOLCANO's
   objects.dat <FIRE> lines are dead data (no <FIRE> handler in Island.java's
   objects.dat parser; only Prop.java:501 reads <FIRE>, from prop.dat) — the
   clone's invented flame handler for them is deleted.
   **Known residual from the probe:** the clone's world is a z-MIRROR of the
   original's internal world coordinates (self-consistent, invisible for
   object placement). World-anchored externals could betray it: the maplist
   sun vector (lens-flare bearing) and any world-fixed sky yaw are used
   unmirrored, so the sun's bearing relative to island features may be
   z-mirrored vs the original. To check: find a reference frame with the
   lens flare AND a recognizable island silhouette and compare bearings. If
   confirmed, EITHER mirror the sun vector's z at load (small fix) OR move
   the whole world to Java coordinates (flip terrain rows + transcribe all
   placements verbatim; then the minimap's tuned V flip likely comes OFF —
   re-validate against frame_008).

## 2026-07-09 (post-midnight): MOUNDBEAM RENDERS AS LIGHT — gMat render style solved
MOUNDBEAM (Old Gods + Ziggurat) was falling through to the generic lit-opaque
skinned path and rendering like a structure. Root cause found in the original
data: the `.wsad` actor container carries a per-material `taMg` ("gMat") chunk
with a **render style** word — LIGHTBEAM and MOUND/beam both carry style **2**
(and beam.wsad adds emissive 255,255,255), every opaque structure checked
(mound, PALM2, TORCH) carries 0. LIGHTBEAM's indisputable visual outcome pins
style 2 = additive light. Full chunk layout + observed table in
`format-research/GEOM_MESH_FORMAT_SOLVED.md`. Clone-side: Props.swift now
routes MOUNDBEAM through the same additive treatment as LIGHTBEAM (shared
`applyBeamLightMaterials`); the software rasterizer already skips add-blend
materials so it stays consistent. The mesh is the mound's TWIN EYE-BEAMS
(the old "binoculars" export), bright green at the eyes fading to black —
additive turns the black tail fully transparent. Verified with
`--snapshot "Old Gods"` front/back + Ziggurat shots
(`archive/macos/snapshots/uitest-moundbeam-*.png`): eyes blaze green from the front,
plain stone mound from behind. `moundillum` (mound's second material,
style 5) remains unpinned — likely the glow overlay on the stone eyes/runes;
worth a look if the mound face seems too flat vs footage.

## 2026-07-10: WINDOWS PORT LANDED — full Godot 4 clone, Wine-verified

The Windows build went from "reserved folder" to a complete feature-matched
port in one day. **Godot 4.7 + GDScript + `gl_compatibility`** (decision
rationale + the full SceneKit→Godot convention map: `web/PORTING.md`).
Every Swift file ported file-for-file with the Java citations carried
verbatim; `web/README.md` has the file map.

- **Everything runs**: menu flow → lobby (spinning tinted cannon preview) →
  iris → full game (terrain deformation, all 12 weapons' Java resolution
  ladders, 4 bot AIs, chest, props/collision, FX, audio) → game-over
  (forfeit/spectator/success orbit) → results → menu. The `--uitest` harness
  ports the macOS sequence 1:1 and writes 17 snapshots
  (`web/snapshots/`), visually diffed against `archive/macos/snapshots/`.
- **Software rasterizer ported** (soft_raster/scene_rasterizer/raster_demo;
  ~1.4 s/frame in GDScript — easter-egg cadence, algorithm untouched).
- **The exported .exe runs the full game under Wine Staging**, completing the
  entire uitest sequence (17/17 snapshots, zero script errors). Package with
  `archive/package_win.sh` (headless export + real Resources copy into
  `web/dist/`).
- Dev loop: `godot --path web` to run; `-- --uitest` full sequence;
  `-- --uitest-terrain --map=N` terrain-only; parse gate
  `godot --headless --path web --script tools/check_parse.gd`;
  menu-only probe `tools/menu_probe.gd`.
- **JAVA-FIDELITY DIVIDEND (back-port to macOS pending, task tracked): the
  port audit found ~40 places the Swift deviates from the decompiled Java.**
  Biggest: Projectile hit-code ladder (Weapon.java:1026-1095 — chest/prop
  kills gated on PROJECTILEIMPACT, crater weapons detonate on proximity,
  supercrater has NO explosion), chunk sheet indexing transposed (dirt
  debris invisible on macOS!), bot tilt clamp mirrored, shoreline/firefly/
  water-scroll parameters. Grep `"Java outranks"` / `"Java wins"` in
  web/src to enumerate all.
- Known cosmetic follow-ups: power-bar body/cap ~2px seam (atlas edge
  bleed), Your Turn banner visibility in the game-over frame (compare
  archive/macos/snapshots/gameover-lose.png), renderer teardown warnings at quit
  (leaked GLES instances — free order in boot teardown), REFLECTION env-map
  layer + per-material ambient knob unported (need a ShaderMaterial).

## 2026-07-10 (later): JAVA-FIDELITY BACK-PORT TO macOS — DONE

All ~57 corrections from the Windows-port audit are now in the Swift too
(FXSprites/Particles: 8; Props/WorldDressing/World: 7; HUDScene: 12;
Projectile/Cannon/BotAI: 30, incl. the full Weapon.java:1026-1095 hit-code
ladder restructure and shooter attribution plumbed through GameController
for the bot-retaliation rule). Every fix was independently re-verified
against the cited source/*.java before applying; deliberate clone-side
retentions (roller 25 s failsafe, pivot offsets) were kept. Verified with
swift build + full --uitest (17/17) + --gameovertest + Moonlight firefly/
shoreline snapshots; release rebuilt and /Applications repackaged.

Two candidates flagged during the pass, NOT yet applied on either platform:
- Water bob: Island.java:332 bobs `0.5 + SinTable[3]*0.5` (0..1 at 1.0/s);
  both clones keep a 0.05→0.55 easeInEaseOut 2.6 s approximation.
- TurnArrow (HUD.java:284-288, :1112): the bobbing pointer beside the turn
  list exists in the Java and the Godot port but was never built in the
  Swift HUD.

## How to build/run the clone
```
cd macos && swift build && swift run          # windowed app (assets read live
                                              # from ../shared/Resources)
swift run Cannonballs --snapshot "Skull Isle" out.png  # offscreen render
./tools/package_app.sh                        # assemble/refresh Cannonballs.app

godot --path web                          # the Windows-port clone, native
archive/package_win.sh                  # export + package web/dist/
```
Arrow keys aim, Space charges/fires, +/- weapons, V camera, C chat, Esc menu.
