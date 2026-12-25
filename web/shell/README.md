# Cannonballs! web build

This is how the game ships. The Godot project in `web/` exports for WebGL 2
and WebAssembly, and one script folds that export into a single file,
`dist/Cannonballs.html` (38.7 MB). A double click opens it in a browser. A server and a network are not
necessary. The file holds the engine, the scripts, the art, the sound and the
Help! pages.

## Build

```sh
uv run web/tools/fetch_web_templates.py   # one time: the Godot Web export templates (20 MB)
./web/tools/package_web.sh                # writes dist/Cannonballs.html
```

`package_web.sh` does three steps:

1. `tools/pack_assets.gd` puts `shared/Resources` raw into `assets.pck`, the
   same step as the archived Windows package. It does not include
   `shared/Resources/Resources`, a second copy of the asset tree that no code
   reads.
2. Godot exports the `Web` preset (`export_presets.cfg`) with the host page
   `shell/shell.html`. The result is the folder `web/build/web`: `index.html`,
   `index.js`, `index.wasm`, `index.pck` and two audio worklets.
3. `tools/inline_web.py` folds that folder into one `.html`.

`dist/` and `web/build/` are in `.gitignore`. The export folder is the same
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

`inline_web.py` cuts the base64 text of each file into blocks of 262,144
characters (149 blocks for this build). The page reads each block one time
and then removes it. Thus the base64 text does not stay in memory next to the
decoded bytes.

### Load progress

The start gate shows the words "This is a large file, so it may take a few
moments to load." and a bar. The bar shows measured progress in two steps:

- `Loading... N%`: the part of the page that the browser has received. The
  packer writes the length of each file into a table before the blocks. The
  browser's parser adds each block to the document when its last byte has
  arrived, and a timer counts those blocks 10 times a second. A block is
  0.7% of the page.
- `Unpacking... N%`: the bytes that came out of the gzip stream of the
  engine and the pack, of the sizes in the same table.

A hosted folder build has no blocks. There the bar shows the engine's own
download count. After the click the gate shows `Starting...` with no bar,
because the engine reports no progress for that step.
`inline_web.py` encodes the files and edits no content. The same export gives
the same file.

The export uses Godot's no-thread template. A `file://` page is not
cross-origin isolated, so it has no `SharedArrayBuffer`, and the thread
template cannot start there.

## The host page

The 2002 game was an applet in a host web page, and it called JavaScript
functions of that page: `HostPage = JSObject.getWindow(applet)` at
`Main.java:438`. No copy of that page exists. `shell/shell.html` is the host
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
frame. On a phone or a tablet the second text is `Tap to play`, and two lines
below it give the touch controls. The type is the type of the Help! pages of
the 2002 game (`verdana`, 12 px, from `HELP/*.htm`). The gate is an
interpolation, and a change of its look has no effect on the game.

`OfflineCopy` in the page is the link `Download for offline play`. It has no
2002 counterpart. The hosted page is the full game. Thus the link points at
the page's own address, and its `download` attribute tells the browser to
save the page as `Cannonballs.html`. The link shows in these places:

- Before the game starts: at the bottom of the start gate, in the center.
- While the game runs: at the lower right of a black bar adjacent to or
  below the 800x600 view, and only when that bar has room for it. A window
  with the shape of the view has no bar, and the link then does not show.
  The link does not show on the view.
- On a phone or a tablet: on the start gate only. A thumb rests on the bars
  in a match.

The link does not show in a copy that opens from disk, in the export folder
build and in a run with arguments. It also does not show on iOS or iPadOS
(see "Known limits").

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
| Arguments | The URL fragment: `Cannonballs.html#--uitest --seed=1`. | `shell/shell.html` |
| Touch | A finger gives the game's click, the arrow keys and the space bar, and the page opens the on-screen keyboard for the two text lines. See "Touch screens". | `src/touch_controls.gd`, `shell/shell.html` |
| Test state | `--probe` lets a test read the state of the game through `CannonballsHost.probe()`, in a run with no test sequence. | `src/boot.gd` |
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

## Touch screens

The 2002 game has a mouse and a keyboard and no touch code. On a touch screen
a finger does what the mouse and the keys do. The screen gets no new control
and the HUD does not change. Nothing in this section is a port.

| Finger | What the game gets | Where |
| --- | --- | --- |
| Tap on a button, a menu or a list | The game's mouse click. The engine makes it from the first finger on the screen (`emulate_mouse_from_touch`, on by default). | `src/ui/menu_scene.gd`, `src/ui/hud_scene.gd` |
| Drag on the island | The arrow keys of the drag direction, held while the finger is more than 14 page pixels from the point where it went down. The cannon turns and tilts at the game's own key rates. A drag that is not fully straight holds one key. | `src/touch_controls.gd` |
| Tap on the island | The space bar: one tap starts the power bar and the next tap fires. A touch longer than 0.6 s is no tap. | `src/touch_controls.gd` |
| Tap of a second finger while the first one aims | The space bar | `src/touch_controls.gd` |
| Tap on the Your Name line or on the chat line | The on-screen keyboard. A tap on `Press 'C' to Chat` is the `C` key. | `shell/shell.html` `TextEntry` |
| Tap on the island while the chat line is open | `Esc` for the chat line. The cannon does not fire. | `src/touch_controls.gd` |

The island is the view without the HUD. The band above y 90 (menu bar, power
bar, weapon button), the chat panel and the chat line are not island. A tap
there that hits no control does nothing: the controls are small on a phone,
and a tap that misses one must not fire the cannon. A tap that a menu or the
HUD uses is also no tap on the island. An example is a tap on a row of the
open weapon list. The black bars adjacent to the view count as island.

`touch_controls.gd` sends each key through the entry points that a key of a
hardware keyboard uses: `GameController.key_down`, `key_up` and
`MenuScene.key_down`.

The cutlass is for a mouse. On a touch screen it shows after a hardware
mouse moves, and the next touch hides it (`src/ui/mouse_pointer.gd`).

The start gate and the Help! panel give the touch controls in words, because
the 2002 help pages give the keys only. They do this on a device that has a
finger as its primary pointer, a pointer that cannot hover (`(hover: none)
and (pointer: coarse)`). A laptop with a touch screen keeps `Click to play`,
and its touch screen has the same controls.

### On-screen keyboard

A browser shows its keyboard only while a text input has the focus, and a
phone opens it only for a focus that comes from a tap. The game draws its two
text lines itself. The page thus has one text input that nobody sees
(`#keys`), and `TextEntry` connects it to the game:

1. `touch_controls.gd` tells the page where the game's text line is
   (`CannonballsHost.setTextField`).
2. A tap on that position gives the focus to the input. The page does this
   in the handler of the `touchend` event.
3. At each change of the input, the game gets the full text. It types the
   difference with its own key events: Backspace back to the first different
   character, then the new characters. The rules of the line continue to
   apply (a name: letters and digits, 12 at most). The game sends back the
   text that it accepted, and the input then has that text.
4. The Enter key of the keyboard is the game's Enter key. A touch that is
   not on the text line closes the keyboard.

The keyboard covers the lower part of the page, and the page does not become
smaller (`window.visualViewport` does). While the keyboard is open, the page
moves the canvas up until the text line is above the keyboard. The engine
reads touch positions against the box of the canvas, so they stay correct.

WebKit opens the keyboard for a focus that occurs while it dispatches a touch
event. `WebPage::dispatchTouchEvent` sets `m_userIsInteracting`, and
`-[WKContentView _elementDidFocus:userIsInteracting:...]` shows the input
view when that flag is set (`WebPage.cpp` and `WKContentViewInteraction.mm`
in the WebKit source, read on 2026-12-18).

## The installed app

The hosted site is a folder, and `tools/make_site.py` writes it:
`index.html` (the build), `version.json` (the SHA-256 and the size of the
build), and the files of `pages/`: the service worker `sw.js`, the manifest,
four icons made from `AppIcon_1024.png`, and the preview picture.

A browser can install the page as an app. The app starts with no network and
gets each new build of the site by itself.

- The worker holds one copy of the page in the browser's cache. A start
  takes the page from the cache and does not wait for the network.
- At each start the worker reads `version.json` from the site. If the hash
  is not that of its copy, it downloads the new page. It stores a page only
  when the SHA-256 of the bytes is the hash in `version.json`. A host can
  give the earlier page with a new `version.json` for some minutes after a
  deploy, and that pair does not stay.
- The page asks the worker if the cache has a different build from the one
  on the screen. If it has, and the page shows its start gate with no input
  yet, the page loads again. A match in progress continues, and the next
  start gets the new build.
- With no network the check stops, and the next start does it again.

The start gate has a note above the download link. In a browser that offers
its install dialog to the page (Chrome, Edge, Chrome on Android) the note is
"Install as an app: The app plays offline and updates itself.", and the first
three words open the dialog. On iOS, iPadOS and Safari on a Mac the note
names the menu command. A browser that cannot install a page shows no note.
The installed app, a match, a copy from disk and a test run show no note.

The page adds the manifest link and registers the worker from its script, and
only for a hosted single-file build. A copy that opens from disk thus asks
for no file.

## Tests

`tools/web_uitest.py` runs the file in the Chromium, Firefox and WebKit builds
of Playwright, with no window, from `file://`.

```sh
python3 web/tools/web_uitest.py --browser all                # the --uitest sequence, 17 frames
python3 web/tools/web_uitest.py --mode play --browser all    # mouse and key input, audio, 'R', Help!
python3 web/tools/web_uitest.py --mode quit --browser all    # Quit, reload, saved name
python3 web/tools/web_uitest.py --mode restart --browser all # saved name after the browser starts again
python3 web/tools/web_uitest.py --mode terrain --maps 0,1    # one fixed-camera frame for each map
python3 web/tools/web_uitest.py --mode touch --browser all   # a phone on its side: fingers and the two text lines
python3 web/tools/web_uitest.py --mode offline --browser all # the download link, from a web server on this machine
python3 web/tools/web_uitest.py --mode pwa --browser all     # the service worker: no network, a new build, a bad deploy
python3 web/tools/web_uitest.py --mode ios                   # Safari of the iPhone Simulator (needs Xcode)
python3 web/tools/compare_frames.py A B                      # two frame folders, with contact sheets
godot --headless --audio-driver Dummy --path web --script tools/raster_slice_check.gd
```

- `uitest` runs the snapshot sequence of the desktop builds
  (`main.swift:289-430`) and puts the frames in
  `web/snapshots/web-<browser>/`.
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
- `touch` opens the file in an 844x390 page with a touch screen and the
  argument `--probe`, and uses the game with fingers only. `--probe` lets the
  test read what the game made of each input (`boot.gd` `_probe`). The run
  goes through the start gate, the Your Name line, a match and the chat
  line. It then does drags and taps on the island and a tap of a second
  finger. It ends with the menus, the weapon list, the Help! panel and the
  results screen. For the keyboard, the test makes `window.visualViewport`
  shorter, and the text line must then be above that limit. Chromium gets
  touch events that the browser makes (DevTools protocol). Firefox and WebKit
  get taps that the browser makes and, for a drag, touch events that the
  page makes.
- Three checks of `touch` have a control in the same run. A tap on a row of
  the open weapon list must not start the power bar, and a tap that closes a
  menu must not start it. A tap at the same point with no menu open must
  start it. A touch sequence that the harness sent too slowly to be a tap is
  void and runs again.
- `offline` serves the file from this machine as the index page of a site, as
  GitHub Pages does. It reads the position of the link in six window sizes.
  It saves the file through the link, with a click and with the Enter key.
  It compares the SHA-256 of the saved file with the build. The link must
  not start the game, and the keyboard input must stay with a match. The
  link must not show in a copy from disk, in a run with arguments, on an
  iPhone and in a match on a phone.
- `pwa` serves the folder of `make_site.py` from this machine. It checks
  that the worker holds the page of `version.json` and that the site has the
  manifest and its icons. It cuts the server's connections and loads the
  page again, then starts the game. It puts a new build on the site three
  times: with the page at its gate (the page must load again into the new
  build), in a match (the match must continue), and with a `version.json`
  that has no page of its hash (the worker must keep its build). A browser
  with no window offers no install dialog, so the mode sends the page the
  event of that offer and reads the note.
- `ios` opens the page in the Safari of an iPhone Simulator through
  `xcrun simctl`, with no window on the Mac. `simctl` cannot tap. The mode
  thus serves a copy of the page that contains a driver script. The driver
  makes the touch events, reads the game through `--probe` and reports to
  the tool. The tool takes the screenshots
  (`web/snapshots/ios-simulator/`). The run goes from the start gate through
  the Your Name line and a match to the results screen.
- If a page does not answer for 45 s, the run stops with a stall report: the
  last console lines, the memory pressure, and a `sample` of the browser
  process that uses the most CPU.
- `raster_slice_check.gd` compares the sliced frame with the one-pass frame
  for two maps and two cameras. A control frame without one draw call must be
  different. This shows that the check can find a difference.

### Results (2026-12-18)

Measured on an 8 GB M1 MacBook Air, Godot 4.8, with no window. The page came
from `file://`, and for `offline` from a web server on the same machine. Each
row is from the last build of that day, in one sequence of 21 browser runs.

| Check | Chromium | Firefox | WebKit |
| --- | --- | --- | --- |
| `uitest`: 17 of 17 frames, no console error | pass | pass | pass |
| `play`: gate, audio, pointer, `R`, three Help! entries | pass | pass | pass |
| `play` in a 1280x720 window | pass | pass | pass |
| `quit`: reload, and the saved name is in storage | pass | pass | pass |
| `restart`: the browser starts again, and the saved name is in storage | pass | pass | pass |
| `touch`: a phone on its side, fingers only | pass, 46 checks | pass, 43 checks | pass, 44 checks |
| `offline`: the download link, 17 checks | pass | pass | pass |
| Page open to `Click to play` | 0.1 to 0.5 s | 1.3 to 1.8 s | 0.4 to 0.7 s |
| Click to first frame | 4.1 to 5.2 s, and one start of 7.4 s | 7.4 to 8.6 s | 1.5 to 1.7 s |
| One software frame (`R`), fill time | 1.2 and 1.9 s | 7.1 and 11.3 s | 1.6 and 1.8 s |

Later the same day, build `d0ba781d...` (38,715,120 bytes: the load bar,
the installed app, the turn fix and the short chat panel) passed `uitest`,
`play`, `quit`, `touch`, `offline` and `pwa` in the three engines. `pwa` has
17 checks. With that page served at 3 MB/s, the bar was 1.7% behind the
bytes that the server had sent at most, was never ahead, and never went
back, in each engine. `Unpacking...` showed only at 100% in the samples
(4 each second): the step is shorter than a sample. The time rows below are
from the earlier build.

The time rows have 16 page loads, 10 game starts and 2 software frames for
each engine. The Chromium start of 7.4 s was the first browser run after the
run in the iPhone Simulator.

Chromium ran WebGL on SwiftShader, a software renderer. Its start time thus
tells nothing about a Chrome with a GPU. In `touch` it drew 37 frames per
second at 844x390, and Firefox and WebKit drew 60.

The `touch` run has a different number of checks in each engine:

- Two checks run only in Chromium. One is the scroll of a Help! page with a
  finger, which needs the touch events of the DevTools protocol. The other is
  the device type that the browser reports. Firefox and WebKit also reported
  a touch-first device, and the run records their answer as information.
- In Firefox, the check of the cutlass after a mouse move did not run.
  Playwright's Firefox with a touch screen sends that mouse move with no
  `pointermove` event, and the engine reads the mouse from `pointermove`.
  The pointer checks of `play` pass in Firefox.

`ios` passed three times in the Safari of an iPhone 17 Simulator (iOS 26.5),
upright. The last run, with 21 checks, used the same build as the table. The
first frame came 1.9 s after the start in that run and 10.6 s in the first
run of the day. The menu drew 17 to 44 frames per second and a match 32 to
46. The Simulator uses the CPU, the GPU and the memory of the Mac, so these
numbers tell nothing about a phone.

The export folder also passes from a local web server
(`--url http://127.0.0.1:8765/index.html`): `quit` in the three engines and
`play` in Chromium. Its start gate has no download link.

The 2D screens of the web frames agree with the frames of the desktop Godot
build in `web/build/snapshots` (July 2026). The mean difference is 0.01 to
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

### Touch screens

- The HUD keeps its 2002 dimensions. A menu title and a row of a list are
  28 px high in the 800x600 view. That is approximately 18 page pixels on a
  phone on its side and 14 on an upright phone. Taps operate them, but they
  are small.
- The engine makes a mouse click only for the first finger on the screen.
  While one finger aims, a second finger can fire, and it cannot push a
  button.
- The keyboard of a phone on its side covers more than half of the page. The
  canvas moves up to show the text line, and the top of the view is out of
  the page until the keyboard closes.
- The `R` key (software rasterizer) has no touch input. The menus and the
  weapon list do the work of `V`, `=`, `-`, `Q` and `Esc`.
- The download link does not show on iOS and iPadOS. Safari there puts a
  saved page in the Files app and opens no page from disk. That the preview
  of the Files app cannot run the game is an assumption. No test examined it.

### Not tested

- A physical phone or tablet. The `touch` mode ran in desktop engine builds
  with the touch screen that the test tool supplies. The `ios` mode ran in
  the Safari of the iPhone Simulator, upright, with touch events from a
  script. These items are thus open:
  - A finger on glass: the 14 px dead zone, the 0.6 s tap limit and the
    small controls of the HUD.
  - The keyboard for a finger. In the Simulator, Safari opened its keyboard
    for the script's taps on the two text lines. The keyboard had the Enter
    key that each line asks for, and the chat line stayed above it
    (`ios-name.png`, `ios-chat.png`). The WebKit source says that the tap of
    a finger opens it too (see "On-screen keyboard"). No Android keyboard
    was seen.
  - Audio after a tap on a phone. The `ios` driver starts the game from a
    script, and a browser starts audio only after an input from a person.
    The mode does not read the audio state.
  - Memory. The page is 39 MB of text, and the Simulator has the memory of
    the Mac.
  - A phone on its side in Safari, with Safari's own bars.
  - Android: Chrome and Firefox there, and a saved `Cannonballs.html` that
    opens from the storage of the phone.
- The install itself. No test opened the install dialog of a browser or put
  the app on a Home Screen or a Dock. The `pwa` mode shows that the worker
  holds and replaces the page in Playwright's three engines. It does not
  show how much storage a phone gives the page (39 MB), or that the worker
  completes a download on a slow line before the browser stops it.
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

`A bad HTTP response code (404) was received when fetching the script` occurs
in Chromium when a web server has the single file and no `sw.js`. The page
then has no worker and no install note, and the game runs.

## A seat for an outside program

OURS: the 2002 game put a person at each cannon through its lobby network,
and that network is gone. The page argument `--seat` lets one program on the
same computer hold the seat of a bot.

    bin/cannonballs-seat start            # serves dist/Cannonballs.html, prints the page address
    bin/cannonballs-seat join --name Crew # the first bot seat, in this match and each next one
    bin/cannonballs-seat wait             # until the seat can fire, a person chats, or the match ends
    bin/cannonballs-seat shoot --az 214 --elev 45 --power 0.4 --weapon crater
    bin/cannonballs-seat leave            # the bot takes the seat again
    bin/cannonballs-seat stop

- The server listens on 127.0.0.1 port 5066 only. It serves the build as an
  installable page whose manifest starts with `#--seat`, so the installed
  app of that address always has the seat socket.
- `src/remote_seat.gd` is the page end. It opens `ws://<page address>/seat`.
  A page without the argument has no such node and opens no socket.
- The program does what a player at a cannon can do, with the same refusals
  as the space bar: one shot on its turn, defensive items off its turn, and
  no weapon over its gold. It reads what a player sees: the cannons, the
  wind, the chests, the shots, the chat and the ground.
- The held cannon stays a bot cannon, so the keys of the person at the page
  never drive it. Its bot makes no decision and writes no chat line.
- If the socket closes, the bot takes the seat again.
- Several programs can hold seats at once. Each `join` returns a token, and
  each later command takes it (`--token`, or `CANNONBALLS_SEAT_TOKEN`). A
  program without the token of a claim cannot act for that claim.
  `join --keep-name` keeps the name that the lobby gave the cannon, and the
  claim name then only identifies the claim.
- The control channel (`/control`) refuses a connection that has an Origin
  header. A browser sends that header with each WebSocket, so a web page
  cannot drive the seat.
- Test: `python3 web/tools/web_uitest.py --mode seat` (24 checks, Chromium,
  port 5067). Firefox and WebKit were not run in this mode.
- Not tested: the hosted https page with a loopback socket.
