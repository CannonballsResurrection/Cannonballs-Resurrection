# Cannonballs! web build

This is how the game ships. The Godot project in `windows/` exports for WebGL 2
and WebAssembly, and one script folds that export into a single file,
`dist/Cannonballs.html` (38.7 MB). A double click opens it in a browser. A server and a network are not
necessary. The file holds the engine, the scripts, the art, the sound and the
Help! pages.

## Build

```sh
uv run windows/tools/fetch_web_templates.py   # one time: the Godot Web export templates (20 MB)
./windows/tools/package_web.sh                # writes dist/Cannonballs.html
```

`package_web.sh` does three steps:

1. `tools/pack_assets.gd` puts `shared/Resources` raw into `assets.pck`, the
   same step as the archived Windows package. It does not include
   `shared/Resources/Resources`, a second copy of the asset tree that no code
   reads.
2. Godot exports the `Web` preset (`export_presets.cfg`) with the host page
   `web/shell.html`. The result is the folder `windows/build/web`: `index.html`,
   `index.js`, `index.wasm`, `index.pck` and two audio worklets.
3. `tools/inline_web.py` folds that folder into one `.html`.

`dist/` and `windows/build/` are in `.gitignore`. The export folder is the same
game as the single file, and a web server can supply it with no change. Read
`LEGAL.md` before you put it on a public server: a public page distributes the
assets of the 2002 game.

`CB_WEB_OUT=<path>` changes the output file. `GODOT=<path>` selects a Godot
binary. The Web templates must be those of that Godot version.

## How the single file works

A page that a browser opens from `file://` cannot fetch the files next to it.
`inline_web.py` thus puts each file of the export into the page.

| File | How the page holds it |
| --- | --- |
| `index.js` (the engine loader) | an inline `<script>` |
| `index.wasm`, `index.pck` | gzip, then base64 text in `<script type="application/octet-stream">` blocks |
| the two audio worklets | base64 text blocks |
| the icons | `data:` URLs |

The host page answers the engine from those blocks:

- `fetch()` for the `.wasm` gets a stream: base64 to bytes, then
  `DecompressionStream('gzip')`.
- The pack goes to `engine.preloadFile()` as an `ArrayBuffer`.
- `audioWorklet.addModule()` gets a `data:` URL. Chromium and WebKit refuse a
  `blob:` URL as a worklet module on a `file://` page.

The page reads each of the two large blocks one time and then removes it.
Thus the base64 text does not stay in memory next to the decoded bytes.
`inline_web.py` encodes the files and edits no content. The same export gives
the same file.

The export uses Godot's no-thread template. A `file://` page is not
cross-origin isolated, so it has no `SharedArrayBuffer`, and the thread
template cannot start there.

## The host page

The 2002 game was an applet in a host web page, and it called JavaScript
functions of that page: `HostPage = JSObject.getWindow(applet)` at
`Main.java:438`. No copy of that page exists. `web/shell.html` is the host
page again. It has the function names of the 2002 page for the two calls that
this port makes.

| Call in the 2002 game | Source | Body in `shell.html` |
| --- | --- | --- |
| `launchHelpPage(page)` | `Main.java:248-253`, callers at `HUD.java:960-967` | Shows the bundled Help! page in a panel above the game. The panel is a port of `HelpViewer.swift` from the macOS build. |
| `destroy()` | `Main.java:353-362` | Puts the start gate above the game. After 250 ms, the page loads again. |

The source gives the names and the arguments of these calls. It does not show
what the 2002 page did with them. Each function body is thus an interpolation,
and its comment says so.

The start gate has no 2002 counterpart. A browser keeps audio off until the
page gets a click or a key, and the game plays the title track from its first
frame. The engine thus starts at the first input. The gate shows `Loading...`,
then `Click to play`, then `Starting...` until the engine has drawn its first
frame. The type is the type of the Help! pages of the 2002 game (`verdana`,
12 px, from `HELP/*.htm`). The gate is an interpolation, and a change of its
look has no effect on the game.

`CannonballsHost` in the page is plumbing for the port: test frames, the exit
code of a test run, and the Help! files that the game sends to the page.

The `og:` and `twitter:` tags at the top of the page give the hosted copy a
link preview in chat apps. They must stay near the top, because a chat app
reads only the first part of a page. `pages/preview.jpg` (at the repo root, out of the Godot project so that no export packs it) is the `--uitest` menu
frame of the web build, scaled to 840x630 and centered on a black 1200x630
image. `tools/publish-public.sh` copies it next to `index.html`.

`PointerSync` in the page is plumbing for the pointer that the game draws (see
"Pointer"). The game moves its cutlass at each mouse event. No event arrives
when the start gate or the Help! panel goes away above a mouse that does not
move. The page thus keeps the last mouse position and sends it to the engine
at those two moments. The Help! pages report the mouse position to the page,
because a page gets no mouse event from a frame that it contains. While the
panel is open, it keeps mouse moves from the game below it.

## Where the web build is different from the desktop builds

| Area | Web build | Where |
| --- | --- | --- |
| Close | `close()` calls the page's `destroy()`, as `Main.close()` did. The engine's own shutdown does not run. | `src/boot.gd` |
| Help! | The game sends the HELP tree to the page one time, then calls `launchHelpPage`. The Windows build opens the pages in the system browser. | `src/ui/help_viewer.gd` |
| Software rasterizer (`R`) | The build has no threads. The main thread fills the 640x480 frame for 16 ms of each game frame (`SLICE_USEC`). The result is the same picture as the one-pass frame, byte for byte. | `src/scene_rasterizer.gd`, `src/soft_raster.gd` |
| Light limit | `rendering/limits/opengl/max_renderable_lights.web=2`. The default is 32. See "Firefox on macOS". | `project.godot` |
| Saved files | `user://` (name, options, career record) is in the browser's IndexedDB, database `/userfs`. Each browser profile has its own copy. | engine |
| Pointer | The game draws the cutlass at the mouse position and hides the system pointer, as the 2002 game did. The desktop builds give the art to the system as a cursor image. See "Pointer". | `src/ui/mouse_pointer.gd` |
| Arguments | The URL fragment: `Cannonballs.html#--uitest --seed=1`. | `web/shell.html` |
| Test frames | `--uitest` frames go to `CannonballsHost.snapshot` in the page, because a page has no folder to write to. | `src/boot.gd` |

The same change set also moved the software frame from canvas layer 50 to
layer 0 for all platforms. Layer 50 put the frame above the HUD.

### Pointer

The first web build gave the cutlass art to the browser as a CSS cursor image.
Chromium shows such an image only while the full image is in the visual
viewport. If a part of the image rectangle is out of the visual viewport,
Chromium shows its arrow. That rule is in `EventHandler::SelectCursor`
(`third_party/blink/renderer/core/input/event_handler.cc`). The rule has no
lower limit for the dimensions of the image. This project did not examine the
rules of Firefox and Safari. The art is 64x64 and the point of the blade is
its top-left pixel. The cutlass thus became the arrow when the mouse was less
than 62 px from the lower or the right edge of the page.

The 2002 game does not give its art to the system. It hides the system
pointer (`Main.java:189`, `WT_Stage.java:34-36`). It draws the art as a drop
and moves that drop at each mouse event (`Camera.java:67-73` and `:360-367`,
`IO.java:499-516`). `src/ui/mouse_pointer.gd` is a port of that code, and the
web build uses it. The view cuts the cutlass at its edges, as it cuts each
sprite. On the black bars adjacent to the view, the system pointer shows and
the cutlass stays at its last position.

The top-left pixel of the art is on the mouse. `Button_Flat.java` shows that
`WTDrop.setPosition` gives the top-left corner of a drop (lines 31, 46-51 and
78). The desktop builds use a hot point of (2,2), which is 2 px from that.

## Tests

`tools/web_uitest.py` runs the file in the Chromium, Firefox and WebKit builds
of Playwright, with no window, from `file://`.

```sh
python3 windows/tools/web_uitest.py --browser all                # the --uitest sequence, 17 frames
python3 windows/tools/web_uitest.py --mode play --browser all    # mouse and key input, audio, 'R', Help!
python3 windows/tools/web_uitest.py --mode quit --browser all    # Quit, reload, saved name
python3 windows/tools/web_uitest.py --mode restart --browser all # saved name after the browser starts again
python3 windows/tools/web_uitest.py --mode terrain --maps 0,1    # one fixed-camera frame for each map
python3 windows/tools/compare_frames.py A B                      # two frame folders, with contact sheets
godot --headless --audio-driver Dummy --path windows --script tools/raster_slice_check.gd
```

- `uitest` runs the snapshot sequence of the desktop builds
  (`main.swift:289-430`) and puts the frames in
  `windows/snapshots/web-<browser>/`.
- `play` sends mouse and key input through the browser. It makes sure that no
  audio context exists before the first input. It then examines the audio
  level at the output, the pointer, the software frame below the HUD, and the
  images of each Help! entry.
- The pointer check of `play` compares page screenshots with the pointer art,
  texel by texel, at each of these mouse positions:
  - the start click, with no move after it
  - a point on the menu
  - 48 px and 10 px above the lower edge of the view
  - 10 px from the right edge of the view
  - a point on the software frame and a point on the HUD
  - the mouse position when each Help! panel closes, with no move after it

  It also makes sure that the canvas hides the system pointer in the view and
  shows it on a bar. A control position 90 px from the mouse must show no
  cutlass. On the build with the CSS cursor, the check fails at each position.
- `quit` saves a new player name, clicks Quit, and reads the name from the
  browser's storage after the reload.
- `restart` saves a new player name in a browser with a new profile folder,
  stops that browser, and starts it again with the same profile. It expects
  the name in the browser's storage. It also reports if a renamed copy and a
  moved copy of the file see the same saved files.
- `terrain` draws each island from one fixed camera. Use it with
  `compare_frames.py` when a renderer setting changes. The snapshot comes
  after 30 game frames, and the water uses elapsed time (`world.gd` `update`).
  Thus compare engines that draw at the same speed, or read the contact sheet.
- If a page does not answer for 45 s, the run stops with a stall report: the
  last console lines, the memory pressure, and a `sample` of the browser
  process that uses the most CPU.
- `raster_slice_check.gd` compares the sliced frame with the one-pass frame
  for two maps and two cameras. A control frame without one draw call must be
  different. This shows that the check can find a difference.

### Results (2026-12-18)

Measured on an 8 GB M1 MacBook Air, Godot 4.8, from `file://`, with no window.

| Check | Chromium | Firefox | WebKit |
| --- | --- | --- | --- |
| `uitest`: 17 of 17 frames, no console error | pass | pass | pass |
| `play`: gate, audio, pointer, `R`, three Help! entries | pass | pass | pass |
| `play` in a 1280x720 window | pass | pass | pass |
| `quit`: reload, and the saved name is in storage | pass | pass | pass |
| `restart`: the browser starts again, and the saved name is in storage | pass | pass | pass |
| Page open to `Click to play` | 0.1 to 0.5 s | 1.3 to 1.9 s | 0.3 to 0.6 s |
| Click to first frame | 4.5 to 5.2 s | 7.2 to 7.9 s | 1.5 to 1.7 s |
| One software frame (`R`), fill time | 1.1 to 2.0 s | 10.8 to 11.6 s | 1.2 to 1.5 s |

Chromium ran WebGL on SwiftShader, a software renderer. Its start time thus
tells nothing about a Chrome with a GPU.

The export folder also passes from a local web server
(`--url http://127.0.0.1:8765/index.html`): `quit` in the three engines and
`play` in Chromium.

The 2D screens of the web frames agree with the frames of the desktop Godot
build in `windows/build/snapshots` (July 2026). The mean difference is 0.00 to
0.55 of 255 for the menu, the name popup, the settings, the transition and
the results. The frames with the 3D world are different between two runs,
because spawn places, turn sequence and wind are random.

The test modes draw no pointer. In each engine, those five 2D frames are the
same, pixel for pixel, before and after the pointer change of 2026-12-18.
The `terrain` numbers below are from 2026-12-17.

The `terrain` frames of three islands (maps 0, 3 and 7) show how the 3D
picture agrees between the engines. WebKit and Firefox draw on the GPU of the
M1, and the mean difference between them is 0.15 to 0.53 of 255. Between two
runs in Chromium it is 0.11 to 0.34. Between Chromium on SwiftShader and each
GPU engine it is 1.3 to 3.5. Between two different islands it is 66 to 68.

The SwiftShader difference is in the parts that use elapsed time: the water
with its shore lines, and the animated sprites. SwiftShader needs more seconds
for the 30 frames before the snapshot, so its water is at a different time. In
patches of two islands with no water, palm or sprite, the largest difference
is 4 of 255.

On the desktop, `raster_slice_check.gd` reports that the sliced frame and the
one-pass frame are the same for all four scenes. The leak check (`PORTING.md`)
reports only audio stream objects.

## Known limits

### Firefox on macOS

Firefox uses Apple's OpenGL shader compiler, and the link time of that
compiler increases with the length of the engine's light arrays. With the
default of 32 lights, the first frame came 49 to 55 s after the click. With 2
it comes after 8 s. Each map has one sun and no omni or spot light, so the
value 2 changes no picture. The frames of all 11 maps were compared for the
two values. They showed only the differences that two runs of one build also
show (animated water and sprites).

### Software rasterizer speed

One 640x480 frame is complete after 1 to 3 s in Chromium and WebKit, and after
11 to 13 s in Firefox. On the desktop it is complete after approximately 1 s,
on a second thread. The game continues to run and to get input while a frame
fills.

### Engine shutdown

The web build does not run the engine's shutdown code. In approximately 20
runs of the `uitest` mode, the page stopped answering two times when the game
stopped through `get_tree().quit()`. One CPU core was at 100 %. It occurred
one time in Chromium and one time in Firefox. In Firefox, the last console
line was the engine's report of one leaked `RendererSceneCull::Instance`.

It is very possible that the cause has these two parts:

1. The port leaked one cannon model for each visit to the lobby. `boot.gd`
   moved the stand and the platform of a new cannon into the lobby preview.
   The stone base and its parent node stayed out of the scene tree. Swift's
   ARC releases such a node. A Godot node lives until something frees it.
   This is repaired: `_set_menu_cannon_preview` frees the node.
2. At exit, the engine destroys the render objects that a game leaked
   (`core/templates/rid_owner.h:429-441`), meshes and materials first. In a
   release build, a destroyed mesh does not unlink the instances that use it.
   That code in `Dependency::~Dependency()` is in an `#ifdef DEBUG_ENABLED`
   block (`servers/rendering/storage/utilities.cpp:53-62`). The engine
   destroys the leaked instance after that, and the `DependencyTracker` of
   the instance then reads freed memory. The result is not defined, and it
   can be a loop that does not end.

The release template has no symbols, so no debugger showed the loop itself.
Three items point to this cause: the position of the last console line, the
engine source (Godot 4.8), and the leak report of a desktop run with no
window. That report had the cannon model before the repair and does not have
it after.

The web build has two protections. The leak is gone. The game also closes
through the host page, as the 2002 game did, and the reload removes the
engine. With the close path alone (before the leak repair), the `uitest`
sequence ran 24 times with no stall: 12 times in Firefox, 8 in Chromium and 4
in WebKit.

### Saved files

The game saves three files: `player.cfg` (name and cannon color),
`options.cfg` and `career.cfg`. In the three test engines, the files are
there after the browser stops and starts again. A new profile has no files.
Each `file://` page of one profile sees the same files. Thus a renamed or
moved copy of `Cannonballs.html` continues with the same name. The released
browsers were not tested, and it is possible that they keep the files for
each file path.

The engine starts the save to IndexedDB one frame after a file write, and
`destroy()` waits 250 ms before the reload. No path of the game writes a file
and closes in the same frame. If a subsequent change adds such a path, it is
possible that the browser does not keep that save.

A browser can refuse storage to a `file://` page. The game then starts with
the name and options of a first start each time. The three test engines kept
the files.

### Pointer

The game draws the cutlass one time for each frame. The cutlass thus follows
the hand one frame or more late, as it did in 2002. A system pointer does not
wait for a frame.

If the game starts from the keyboard and the page got no mouse event, the
cutlass is at the top-left corner of the view. The 2002 game puts it there
before the first mouse event (`Camera.java:34-35`). It goes to the mouse at
the first move.

### Not tested

- Touch input, phones and tablets.
- The released Safari and Chrome with a hardware GPU and speakers. All checks
  ran in Playwright's engine builds with no window (Chromium on SwiftShader).
- The pointer in a browser with a window. A screenshot from a browser with no
  window does not show the system pointer. The checks thus show that the game
  draws the cutlass and that the canvas style hides the system pointer. They
  do not show the screen of a released Chrome.
- A 3D frame of the web build compared pixel by pixel with the desktop Godot
  build. The desktop frames of July 2026 come from a different random game,
  and a new desktop frame needs a window on the screen. The web engines agree
  with each other (see "Results").

### Console lines that are not defects

`Failed to get a ServiceWorkerRegistration` occurs on a `file://` page. The
engine asks for an installed web app and the page has none.
