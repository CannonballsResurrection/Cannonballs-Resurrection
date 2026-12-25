#!/usr/bin/env python3
"""Run the Web build in real browser engines and collect evidence.

    python3 web/tools/web_uitest.py                       # dist/Cannonballs.html, Chromium, uitest
    python3 web/tools/web_uitest.py --browser all         # Chromium, Firefox and WebKit
    python3 web/tools/web_uitest.py --mode play           # real input, audio, Help! panel
    python3 web/tools/web_uitest.py --mode play --viewport 1280x720
    python3 web/tools/web_uitest.py --mode quit           # Quit puts the page back at the start gate
    python3 web/tools/web_uitest.py --mode restart        # the saved name after a browser restart
    python3 web/tools/web_uitest.py --mode terrain --maps 0,1   # one 3D frame per map, fixed camera
    python3 web/tools/web_uitest.py --mode offline        # the "Download for offline play" link, over http
    python3 web/tools/web_uitest.py --mode touch          # a phone: fingers and the page's keyboard input
    python3 web/tools/web_uitest.py --mode ios            # Safari of the iPhone Simulator (Xcode), no window
    python3 web/tools/web_uitest.py --mode twice          # double clicks and double keys on each transition
    python3 web/tools/web_uitest.py --mode seat           # bin/cannonballs-seat at a bot's cannon
    python3 web/tools/web_uitest.py --url http://127.0.0.1:8000/index.html   # a hosted folder build

Modes:

  uitest  opens the page with `#--uitest --seed=1`, so boot.gd runs the same
          snapshot sequence as the desktop builds (main.swift:289-430). The
          frames go to web/snapshots/web-<browser>/uitest-*.png. Compare
          them with a desktop run through tools/compare_frames.py.
  play    starts the game with no arguments and plays through the menus with
          real mouse clicks at the uitest's own click points and real key
          events. It then checks what the uitest cannot reach: the start gate,
          the audio signal, the cutlass pointer that the game draws (compared
          with the pointer art, texel by texel, also at the lower and the
          right edge of the view), the 'R' software rasterizer on the main
          thread, and each Help! entry in the host page's panel.
          Page screenshots go to web/snapshots/web-<browser>/play-*.png.
  quit    starts the game, saves a new player name through the name popup,
          clicks Quit on the main menu, and expects the host page back at its
          start gate (shell.html `destroy`) with that name in the browser's
          storage.
  restart saves a new player name in a browser with a new profile folder,
          stops that browser with no Quit click, and starts it again with the
          same profile. It expects the name in the browser's storage. For a
          local file it also reports if a renamed copy and a copy in another
          folder see the same saved files, which shows how the browser keys
          the storage of a file:// page. The name popup of the restarted game
          goes to web/snapshots/web-<browser>/restart-name.png.
  terrain opens the page with `#--uitest-terrain --map=N` for each map of
          --maps (default: all 11). boot.gd draws that island from one fixed
          camera and takes a frame after 30 game frames: uitest-terrain-*.png.
          This is the frame to compare when a renderer setting changes.
  shots   opens the page with `#--uitest-shots --map=N` for the first map of
          --maps. boot.gd draws the shell models (SpikeRoller, X-Shot,
          Dumbfire, Bouncer) over that map's sky and takes one frame:
          uitest-shots.png. Compare it with footage of the 2002 game.
  offline serves the file from this machine as the index page of a site, the
          way GitHub Pages serves it, and checks the "Download for offline
          play" link of shell.html: where it shows (on the start gate, and
          in a black bar beside or below the view while the game runs, never
          on the view), that a click saves the same bytes as
          Cannonballs.html and does not start the game, and where it does
          not show (a file:// copy, a test run, iOS, a phone in a match).
          Screenshots: offline-*.png.
  touch   opens the page with `#--probe` in a browser that has a touch
          screen (default window: 844x390, a phone on its side), and uses
          the game with fingers only: taps through the menus, a tap on the
          Name line and on the chat line (the page's text input must get the
          focus there, which is what opens a phone's keyboard), text from
          that input, a keyboard that covers the lower part of the page
          (the canvas must move the text line above it), drags and taps on
          the island (the arrow keys and the space bar), two fingers, the
          HUD's menus, and a finger that scrolls a Help! page. `--probe`
          lets the harness read what the game made of each input (boot.gd
          `_probe`). Chromium gets real touch events through the DevTools
          protocol. Firefox and WebKit get real taps and, for a drag,
          touch events that the page makes. No desktop browser has an
          on-screen keyboard, so a real phone must show that part.
          Screenshots: touch-*.png.
  twice   opens the page with `#--probe` and gives each input that starts an
          iris transition two or three times: Enter on the name popup, Begin
          The Game!, and Esc in the match. The game must make one match and
          one menu, and must take input again when the iris is open.
          Screenshots: twice-*.png.
  ios     opens the page in the Safari of an iPhone Simulator (Xcode's
          `simctl`, no window on the Mac): the released Safari of iOS, where
          Playwright's WebKit is a desktop build. `simctl` cannot tap, so
          this mode serves a copy of the page with a driver script in it.
          The driver makes the touch events, reads the game through
          `--probe`, and reports to this tool, which takes the screenshots.
          The run goes from the start gate through the Your Name line and a
          match to the results screen. Three limits: the touch events come
          from a script, so the run does not show what Safari does for a
          finger, and the mode does not read the audio state (a browser
          starts audio only for a real input). (Safari opened its
          keyboard for the script's taps on the text lines in the runs of
          2026-12-18: see ios-name.png and ios-chat.png.) The Simulator
          stays upright. It has the memory of the Mac, so it tells nothing
          about a phone with less. `--device` names the Simulator device.
          Screenshots: web/snapshots/ios-simulator/.

The page loads from file:// by default, which is how a double click opens it.
The browsers run with no window.

A page whose main thread stops answering is a FAIL with a stall report: the
last console lines, the memory pressure of this machine, the busiest browser
processes, and where the busiest one spends its time (macOS `sample`: native
frames, which tell the browser's own code from compiled page code). With
--debugger, Chromium also gives the JavaScript and WebAssembly stack
(DevTools protocol `Debugger.pause`). That option makes V8 run WebAssembly in
its baseline tier, so the game runs slower: use it to examine a stall, not
for a normal run.

Needs Playwright with its browsers:  pip install playwright && playwright install
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import io
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

PROJECT_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = PROJECT_DIR.parent
ENGINES = ("chromium", "firefox", "webkit")

# boot.gd _run_uitest, in order
FRAMES = ("menu", "name", "iris-close", "transition", "settings", "lobby", "lobbyopen",
          "lobbyready", "lobbycolor", "game", "game2", "software", "chat", "options",
          "help", "gameover", "results")

# Where the harness aims the pointer, in the game's 800x600 space with y down.
# Read from uitest frames (uitest-help.png, uitest-menu.png). Only this
# harness uses them: no game code does.
HELP_TITLE = (315, 11)
HELP_ROWS = ((385, 47, "controls"), (385, 79, "howtoplay"), (385, 111, "tutorial"))
MAIN_MENU_QUIT = (17, 11)
HUD_CHAT_POINT = (60, 540)   # inside the chat panel (uitest-game.png)

# Console errors that are not defects of the build.
KNOWN_NOISE = (
    # Godot asks for a service worker registration (its PWA update check) and a
    # file:// page has none. Nothing depends on the answer.
    "Failed to get a ServiceWorkerRegistration",
)

# Runs before the page's own scripts. It records each AudioContext the page
# makes and taps everything that connects to the context's output, so the run
# can report the context state ("running", or "suspended" when the browser
# holds audio back) and the signal level that reaches the output.
AUDIO_PROBE = """
(() => {
  const Base = window.AudioContext;
  if (!Base) return;
  const connect = AudioNode.prototype.connect;
  window.__audio = [];
  window.AudioContext = class extends Base {
    constructor(...args) {
      super(...args);
      const tap = this.createAnalyser();
      tap.fftSize = 2048;
      const mute = this.createGain();     // keeps the tap in the rendered graph
      mute.gain.value = 0;
      connect.call(tap, mute);
      connect.call(mute, this.destination);
      window.__audio.push({ ctx: this, tap });
    }
  };
  AudioNode.prototype.connect = function (target, ...rest) {
    const result = connect.call(this, target, ...rest);
    const entry = window.__audio.find((e) => e.ctx.destination === target);
    if (entry) connect.call(this, entry.tap);
    return result;
  };
  window.__audioLevel = () => window.__audio.map(({ ctx, tap }) => {
    const data = new Float32Array(tap.fftSize);
    tap.getFloatTimeDomainData(data);
    let sum = 0;
    for (const v of data) sum += v * v;
    return { state: ctx.state, rms: Math.sqrt(sum / data.length) };
  });
})();
"""

# Godot keeps user:// (player.cfg, options.cfg, career.cfg) in the IndexedDB
# database "/userfs" (Emscripten IDBFS, object store FILE_DATA). This reads
# the files that the browser holds for the page: path -> text.
SAVED_FILES = """async () => new Promise((resolve) => {
  const open = indexedDB.open('/userfs');
  open.onerror = () => resolve({ error: String(open.error) });
  open.onsuccess = () => {
    const db = open.result;
    if (!db.objectStoreNames.contains('FILE_DATA')) {
      db.close();
      resolve({ files: {} });
      return;
    }
    const store = db.transaction('FILE_DATA').objectStore('FILE_DATA');
    const files = {};
    const cursor = store.openCursor();
    cursor.onsuccess = () => {
      const at = cursor.result;
      if (!at) { db.close(); resolve({ files }); return; }
      const contents = at.value && at.value.contents;
      files[at.key] = contents ? new TextDecoder().decode(contents) : null;   // null: a folder
      at.continue();
    };
    cursor.onerror = () => { db.close(); resolve({ error: String(cursor.error) }); };
  };
})"""

# The HUD's menu bar, in the game's 800x600 space with y down. A probe
# region for this harness only, read from uitest-game.png.
MENU_BAR_STRIP = (4, 4, 330, 24)

# The pointer art (MENUS/POINTER). The game draws it with its top-left pixel
# on the mouse (src/ui/mouse_pointer.gd).
POINTER_ART = REPO_DIR / "shared" / "Resources" / "HUDART" / "pointer.png"
# A channel of a page pixel can be this far (of 255) from the art's color.
POINTER_TOLERANCE = 12
CANVAS_CURSOR = "getComputedStyle(document.getElementById('canvas')).cursor"
_pointer_texels: list[tuple[int, int, tuple[int, int, int]]] | None = None


def pointer_texels() -> list[tuple[int, int, tuple[int, int, int]]] | None:
    """(x, y, color) of each texel of the pointer art whose 3x3 neighbors are
    all opaque. A frame shows the art's own color there: no blend with the
    scene and no edge. None when Pillow is not installed."""
    global _pointer_texels
    if _pointer_texels is None:
        try:
            from PIL import Image
        except ImportError:
            return None
        with Image.open(POINTER_ART) as art:
            rgba = art.convert("RGBA")
            px = rgba.load()
            _pointer_texels = [
                (x, y, px[x, y][:3])
                for y in range(1, rgba.height - 1) for x in range(1, rgba.width - 1)
                if all(px[x + i, y + j][3] == 255 for i in (-1, 0, 1) for j in (-1, 0, 1))]
    return _pointer_texels

VERBOSE = False
DEBUGGER = False

# A page that does not answer for this long has stalled. The longest normal
# task on the main thread is a map load, a small number of seconds.
STALL_SECONDS = 45
# The engine start (wasm start, first shader links, first frame) has its own limit.
START_SECONDS = 180
# No harness step for this long means a Playwright call itself hangs.
WATCHDOG_SECONDS = 300


def browser_processes() -> list[tuple[float, int, str, str]]:
    """(CPU %, resident MB, pid, role) of each Playwright browser process, busiest first."""
    rows = []
    try:
        ps = subprocess.run(["ps", "-Ao", "pid=,pcpu=,rss=,command="], capture_output=True, text=True, timeout=5).stdout
        for row in ps.splitlines():
            parts = row.split(None, 3)
            if len(parts) == 4 and "ms-playwright" in parts[3]:
                role = next((a.split("=", 1)[1] for a in parts[3].split() if a.startswith("--type=")), "")
                if not role:
                    role = "content" if "-contentproc" in parts[3] else Path(parts[3].split(" -")[0]).name
                rows.append((float(parts[1]), int(parts[2]) // 1024, parts[0], role))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return sorted(rows, reverse=True)


def sample_busiest() -> str:
    """Top-of-stack counts of the busiest browser process over 2 s (macOS `sample`)."""
    rows = browser_processes()
    if not rows:
        return ""
    _, _, pid, role = rows[0]
    try:
        text = subprocess.run(["sample", pid, "2", "-mayDie"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("Sort by top of stack")), None)
    if start is None:
        return f"    sample of pid {pid} ({role}) gave no stack summary"
    top = []
    for line in lines[start + 1:]:
        if line.startswith("Binary Images") or len(top) == 12:
            break
        if line.strip():
            top.append(line.strip())
    return "\n".join([f"    sample of pid {pid} ({role}), top of stack, 2 s:"] + ["      " + line[:150] for line in top])


def machine_state() -> str:
    """Memory pressure of this machine and the busiest browser processes."""
    lines = []
    try:
        swap = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True, timeout=5).stdout.strip()
        level = subprocess.run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
                               capture_output=True, text=True, timeout=5).stdout.strip()
        names = {"1": "normal", "2": "warning", "4": "critical"}
        lines.append(f"memory pressure {names.get(level, level or '?')}, swap {' '.join(swap.split())}")
    except (OSError, subprocess.SubprocessError):
        pass   # not macOS
    for cpu, rss, pid, role in browser_processes()[:4]:
        lines.append(f"pid {pid} {role}: {cpu:.0f}% CPU, {rss} MB resident")
    return "\n".join("    " + line for line in lines)


class Watchdog:
    """Ends the tool when a Playwright call hangs (its calls have no time
    limit when the page's main thread is busy)."""

    def __init__(self) -> None:
        self.beat = time.time()
        self.what = "start"
        self.run: Run | None = None
        threading.Thread(target=self._watch, daemon=True).start()

    def step(self, what: str) -> None:
        self.beat = time.time()
        self.what = what

    def _watch(self) -> None:
        while True:
            time.sleep(5)
            if time.time() - self.beat > WATCHDOG_SECONDS:
                print(f"  WATCHDOG: no harness step for {WATCHDOG_SECONDS} s (last step: {self.what}).")
                if self.run is not None:
                    self.run.print_tail()
                print(machine_state())
                print(sample_busiest(), flush=True)
                os._exit(3)


WATCHDOG = Watchdog()


def strip_difference(a: Path, b: Path, box: tuple[int, int, int, int]) -> float | None:
    """Mean absolute difference (0-255) of one region of two screenshots.
    None when Pillow is not installed."""
    try:
        from PIL import Image, ImageChops, ImageStat
    except ImportError:
        return None
    with Image.open(a) as ia, Image.open(b) as ib:
        diff = ImageChops.difference(ia.convert("RGB").crop(box), ib.convert("RGB").crop(box))
        return sum(ImageStat.Stat(diff).mean) / 3


# WebGL 2 with no window: ANGLE on the software rasterizer. The autoplay flag
# restores the policy of a desktop Chrome (the headless default lets audio
# start with no input, which would hide a start-gate defect).
CHROMIUM_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                 "--autoplay-policy=document-user-activation-required"]


def launch(playwright, engine: str):
    if engine == "chromium":
        return playwright.chromium.launch(args=CHROMIUM_ARGS)
    return getattr(playwright, engine).launch()


class Profile:
    """A browser that keeps its profile in a folder (a Playwright persistent
    context), so a second launch reads what the first one left on disk. It has
    the new_page(viewport=...) call that Run uses."""

    def __init__(self, playwright, engine: str, folder: Path, viewport: tuple[int, int]):
        options: dict = {"viewport": {"width": viewport[0], "height": viewport[1]}}
        if engine == "chromium":
            options["args"] = CHROMIUM_ARGS
        self.context = getattr(playwright, engine).launch_persistent_context(str(folder), **options)

    def new_page(self, viewport: dict | None = None):   # the context has the viewport
        return self.context.new_page()

    def close(self) -> None:
        self.context.close()


class Run:
    """One page, its console, and input mapped from the game's 800x600 space."""

    def __init__(self, browser, url: str, viewport: tuple[int, int], out: Path, engine: str,
                 context: dict | None = None, init: str | None = None):
        self.out = out
        self.engine = engine
        self.cdp = None
        self.paused: dict = {}
        self.stalled = False
        self.logs: list[str] = []
        self.times: list[float] = []
        self.width, self.height = viewport
        # The game pixel under the mouse as the game derives it, after a
        # click or a move of this run. None: the mouse is over a letterbox
        # bar, or the position is not known.
        self.mouse: tuple[int, int] | None = None
        self.page = browser.new_page(viewport={"width": self.width, "height": self.height}, **(context or {}))
        self.page.add_init_script(AUDIO_PROBE)
        if init:
            self.page.add_init_script(init)
        self.t0 = time.time()
        WATCHDOG.run = self
        WATCHDOG.step("open the page")
        self.page.on("console", lambda m: self._record(f"[{m.type}] {m.text}"))
        self.page.on("pageerror", lambda e: self._record(f"[pageerror] {e}"))
        if DEBUGGER and engine == "chromium":
            # Debugger.pause reaches a busy thread only when the Debugger
            # domain is on before the thread becomes busy.
            self.cdp = self.page.context.new_cdp_session(self.page)
            self.cdp.on("Debugger.paused", self._on_paused)
            self.cdp.send("Debugger.enable")
        self.page.goto(url)
        self.wait_gate()

    def _on_paused(self, event: dict) -> None:
        if self.stalled:
            self.paused.update(event)
        else:
            self.cdp.send("Debugger.resume")   # a pause that the harness did not ask for

    def _record(self, line: str) -> None:
        self.logs.append(line)
        self.times.append(time.time() - self.t0)
        if VERBOSE:
            print(f"  {time.time() - self.t0:6.1f} {line[:240]}", flush=True)

    def print_tail(self, count: int = 6) -> None:
        print(f"    {time.time() - self.t0:.1f} s after the page opened; last console lines:")
        for when, line in list(zip(self.times, self.logs))[-count:]:
            print(f"    {when:7.1f} {line[:200]}")

    def stall_report(self) -> None:
        """What the page and the machine do while the page does not answer."""
        self.stalled = True
        self.print_tail()
        print(machine_state())
        print(sample_busiest(), flush=True)
        if self.cdp is None:
            if self.engine == "chromium":
                print("    (run again with --debugger for the JavaScript and WebAssembly stack)")
            return
        try:
            self.cdp.send("Debugger.pause")
            for _ in range(40):
                if self.paused:
                    break
                self.page.wait_for_timeout(250)   # a timer in Playwright; it also delivers events
        except Exception as err:  # noqa: BLE001
            print(f"    DevTools pause failed: {str(err)[:200]}")
        frames = self.paused.get("callFrames", [])
        print(f"    DevTools pause: {len(frames)} stack frames" + ("" if frames else " (the thread did not stop)"))
        for frame in frames[:30]:
            where = frame.get("location", {})
            print(f"      {frame.get('functionName') or '<anonymous>'}  "
                  f"({(frame.get('url') or '')[-40:]}:{where.get('lineNumber')}:{where.get('columnNumber')})")

    def wait_gate(self) -> None:
        self.page.wait_for_selector("#gate.ready", timeout=180_000)
        print(f"  gate ready {time.time() - self.t0:.1f} s after the page opened: "
              f"{self.page.inner_text('#gate-text')!r}")

    def start_game(self) -> float:
        """The first input: click the start gate, then wait until the gate
        goes away (shell.html removes it when the engine has drawn its first
        frame). Returns the seconds that took."""
        WATCHDOG.step("click the start gate")
        t0 = time.time()
        px, py = self.at_page(self.width // 2, self.height // 2)   # the gate fills the page
        try:
            self.page.click("#gate", position={"x": px, "y": py}, no_wait_after=True, timeout=10_000)
        except PlaywrightTimeout:
            pass   # the click went in; the engine start keeps the page's main thread busy
        WATCHDOG.step("wait for the first frame")
        self.page.wait_for_selector("#gate", state="hidden", timeout=START_SECONDS * 1000)
        seconds = time.time() - t0
        print(f"  first frame {seconds:.1f} s after the start input")
        return seconds

    def view(self) -> tuple[float, float, float]:
        """Scale, left and top of the game's 800x600 view in the page
        (project.godot: stretch mode canvas_items, aspect keep)."""
        scale = min(self.width / 800, self.height / 600)
        return scale, (self.width - 800 * scale) / 2, (self.height - 600 * scale) / 2

    def to_page(self, x: float, y_down: float) -> tuple[float, float]:
        scale, left, top = self.view()
        return left + x * scale, top + y_down * scale

    def whole_view(self) -> bool:
        """True when the edges of the view are on whole page pixels and the
        scale is 1 or more. Only then does each texel of 2D art have a page
        pixel that this harness can name (800x600 and 1280x720 are such
        sizes)."""
        scale, left, top = self.view()
        return scale >= 1 and all(abs(v - round(v)) < 1e-6 for v in (left, top, 800 * scale, 600 * scale))

    def at_page(self, px: int, py: int) -> tuple[int, int]:
        """Record the game pixel of a whole page pixel, with the rule of
        mouse_pointer.gd `_input` (its PIXEL_GUARD is the 0.001)."""
        scale, left, top = self.view()
        x = math.floor((px - left) / scale + 0.001)
        y = math.floor((py - top) / scale + 0.001)
        self.mouse = (x, y) if 0 <= x < 800 and 0 <= y < 600 else None
        return px, py

    def aim(self, x: float, y_down: float) -> tuple[int, int]:
        """The first whole page pixel at or after a game position. Whole
        pixels, because Firefox and WebKit cut the fraction of a mouse
        position and Chromium keeps it."""
        scale, left, top = self.view()
        return self.at_page(math.ceil(left + x * scale - 1e-6), math.ceil(top + y_down * scale - 1e-6))

    def click(self, x: float, y_down: float, wait: float = 0.0) -> None:
        WATCHDOG.step(f"click at {x:.0f},{y_down:.0f}")
        self.page.mouse.click(*self.aim(x, y_down))
        time.sleep(wait)

    def move(self, x: float, y_down: float, wait: float = 0.0) -> None:
        WATCHDOG.step(f"move to {x:.0f},{y_down:.0f}")
        self.page.mouse.move(*self.aim(x, y_down))
        time.sleep(wait)

    def click_page(self, px: int, py: int, wait: float = 0.0) -> None:
        """A click at a page pixel: for the host page's own controls."""
        WATCHDOG.step(f"click at page pixel {px},{py}")
        self.page.mouse.click(*self.at_page(px, py))
        time.sleep(wait)

    def move_page(self, px: int, py: int, wait: float = 0.0) -> None:
        WATCHDOG.step(f"move to page pixel {px},{py}")
        self.page.mouse.move(*self.at_page(px, py))
        time.sleep(wait)

    def pointer_drawn(self, png: bytes, at: tuple[int, int], dim: float = 1.0) -> tuple[int, int] | None:
        """(texels that match, texels compared) of the pointer art in a page
        screenshot, for the art drawn with its top-left pixel on game pixel
        `at`. Texels past the right or the lower edge of the view are not
        compared: the view cuts the art there. `dim` is for a pointer under
        the Help! panel's backdrop. None when this run cannot compare pixels
        (no Pillow, or see whole_view)."""
        texels = pointer_texels()
        if texels is None or not self.whole_view():
            return None
        from PIL import Image
        scale, left, top = self.view()
        good = seen = 0
        with Image.open(io.BytesIO(png)) as shot:
            rgb = shot.convert("RGB")
            px = rgb.load()
            ratio = rgb.width / self.width   # device pixels for each page pixel
            for tx, ty, color in texels:
                gx, gy = at[0] + tx + 0.5, at[1] + ty + 0.5   # the texel's center
                if gx >= 800 or gy >= 600:
                    continue
                found = px[int((left + gx * scale) * ratio), int((top + gy * scale) * ratio)]
                seen += 1
                good += all(abs(a - b * dim) <= POINTER_TOLERANCE for a, b in zip(found, color))
        return good, seen

    def click_up(self, x: float, y_up: float, wait: float = 0.0) -> None:
        """A uitest click point: SpriteKit y-up space (boot.gd _run_uitest)."""
        self.click(x, 600 - y_up, wait)

    def tap(self, x: float, y_down: float, wait: float = 0.0) -> None:
        """One finger, down and up, at a game position (a browser with a
        touch screen: the `has_touch` context option)."""
        WATCHDOG.step(f"tap at {x:.0f},{y_down:.0f}")
        self.page.touchscreen.tap(*self.to_page(x, y_down))
        time.sleep(wait)

    def probe(self) -> dict:
        """The game's state, for a page opened with `#--probe` (boot.gd `_probe`)."""
        return json.loads(self.ev("(CannonballsHost.probe(), CannonballsHost.probeResult)"))

    def wait_probe(self, good, seconds: float) -> dict:
        """The first state that `good` accepts, or the last one read."""
        end = time.time() + seconds
        while True:
            state = self.probe()
            if good(state) or time.time() > end:
                return state
            time.sleep(0.2)

    def shot(self, name: str) -> None:
        WATCHDOG.step(f"screenshot {name}")
        self.page.screenshot(path=self.out / f"{name}.png")

    def answers(self) -> bool:
        """False, with a stall report, when the page's main thread stays busy
        for STALL_SECONDS and cannot run a script. (page.evaluate has no time
        limit, so ask this first.)"""
        WATCHDOG.step("ask the page for an answer")
        try:
            self.page.wait_for_function("true", timeout=STALL_SECONDS * 1000)
            return True
        except Exception:  # noqa: BLE001
            print(f"  STALL: the page did not answer for {STALL_SECONDS} s (its main thread is busy).")
            self.stall_report()
            return False

    def ev(self, expression: str):
        """page.evaluate for a page that can stall."""
        if not self.answers():
            raise RuntimeError("the page stopped answering")
        WATCHDOG.step("evaluate")
        return self.page.evaluate(expression)

    def audio(self) -> list[dict]:
        """Context state and the highest output level seen in 1 s."""
        best: list[dict] = []
        if not self.answers():
            raise RuntimeError("the page stopped answering")
        for _ in range(10):
            now = self.page.evaluate("window.__audioLevel ? window.__audioLevel() : []")
            if not best:
                best = now
            for b, n in zip(best, now):
                b["state"] = n["state"]
                b["rms"] = max(b["rms"], n["rms"])
            time.sleep(0.1)
        return [{"state": b["state"], "rms": round(b["rms"], 4)} for b in best]

    def wait_log(self, text: str, seconds: float) -> str | None:
        end = time.time() + seconds
        seen = len(self.logs)
        while time.time() < end:
            for line in self.logs[seen:]:
                if text in line:
                    return line
            seen = len(self.logs)
            WATCHDOG.step(f"wait for the console line {text!r}")
            self.page.wait_for_timeout(200)
        return None

    def clean(self) -> bool:
        """Print console errors. True when there are none."""
        bad = [line for line in self.logs if line.startswith(("[error]", "[pageerror]"))
               and not any(n in line for n in KNOWN_NOISE)]
        for line in bad[:12]:
            print("  " + line[:300])
        if len(bad) > 12:
            print(f"  ... and {len(bad) - 12} more console errors")
        return not bad


def run_uitest(browser, url: str, out: Path, viewport, args: str, engine: str) -> bool:
    run = Run(browser, f"{url}#{args}", viewport, out, engine)
    run.shot("page-gate")
    t0 = time.time()
    run.start_game()
    code = None
    while time.time() - t0 < 240:
        time.sleep(2)
        if not run.answers():
            return False
        code = run.page.evaluate("CannonballsHost.exitCode")
        if code is not None:
            break
    frames = run.page.evaluate("CannonballsHost.snapshots")
    for name, png in frames.items():
        (out / f"uitest-{name}.png").write_bytes(base64.b64decode(png))
    missing = [f for f in FRAMES if f not in frames]
    print(f"  uitest: {time.time() - t0:.1f} s, exit code {code}, {len(frames)} of {len(FRAMES)} frames in {out}"
          + (f", missing {missing}" if missing else ""))
    for line in run.logs:
        if "softraster frame" in line:
            print("  " + line)
    # After the last frame the game closes through the host page (boot.gd
    # `close()`), and the engine does not shut down. A "leaked at exit" report
    # in the console thus shows that some path still quits the engine.
    clean = run.clean()
    return code == 0 and not missing and clean


def run_play(browser, url: str, out: Path, viewport, engine: str) -> bool:
    run = Run(browser, url, viewport, out, engine)
    page = run.page
    ok = True

    def check(passed: bool, text: str) -> None:
        nonlocal ok
        print(f"  {'ok  ' if passed else 'FAIL'} {text}")
        ok = ok and passed

    def panel_open() -> bool:
        return run.ev("document.getElementById('help').classList.contains('open')")

    def pointer(text: str, png: bytes | None = None) -> None:
        """The cutlass that the game draws is the one pointer at the mouse
        position of this run, and the system pointer is hidden there. Over a
        letterbox bar the system pointer shows. The CSS property alone is no
        evidence: Chromium gives a `url()` cursor back as the computed style
        also where it shows its arrow in place of the image."""
        style = run.ev(CANVAS_CURSOR)
        if run.mouse is None:
            check(style != "none", f"pointer {text}: the system pointer shows over a letterbox bar (canvas cursor: {style})")
            return
        result = run.pointer_drawn(png if png is not None else page.screenshot(), run.mouse)
        if result is None:
            check(style == "none", f"pointer {text}: the system pointer is hidden (canvas cursor: {style}). "
                                   "Pixels not compared: no Pillow, or the view is not on whole page pixels")
            return
        good, seen = result
        check(style == "none" and seen > 0 and good >= 0.98 * seen,
              f"pointer {text}: {good} of {seen} texels of the cutlass art are at {run.mouse} (canvas cursor: {style})")

    silent = run.audio()
    check(not silent, f"no audio context exists before the first input: {silent}")
    run.start_game()                          # the first input: the engine starts here
    time.sleep(4.0)
    level = run.audio()
    check(bool(level) and level[0]["state"] == "running" and level[0]["rms"] > 0.001,
          f"title track reaches the output 4 s after the first frame: {level}")
    run.shot("play-menu")
    menu = (out / "play-menu.png").read_bytes()
    # shell.html PointerSync: the game has the position of the start click
    pointer("at the start click, with no move after it", menu)
    away = run.pointer_drawn(menu, (run.mouse[0] + 90, run.mouse[1] + 40))
    if away is not None:
        check(away[0] <= 0.1 * away[1], f"pointer comparison finds no cutlass 90 px from the mouse ({away[0]} of {away[1]} texels)")
    # 48 px above the lower edge is where a 64x64 CSS cursor became the arrow.
    for text, x, y in (("on the menu", 120, 80), ("48 px above the lower edge", 400, 552),
                       ("10 px above the lower edge", 400, 590), ("10 px from the right edge", 790, 300)):
        run.move(x, y, 0.4)
        if y == 590:
            run.shot("play-pointer-edge")
            pointer(text, (out / "play-pointer-edge.png").read_bytes())
        else:
            pointer(text)
    _, left, top = run.view()
    if left >= 8 or top >= 8:
        inside = run.mouse
        if left >= 8:
            run.move_page(int(left / 2), run.height // 2, 0.4)
        else:
            run.move_page(run.width // 2, int(top / 2), 0.4)
        bar = page.screenshot()
        pointer("over a bar", bar)
        stays = run.pointer_drawn(bar, inside)
        if stays is not None:
            check(stays[0] >= 0.98 * stays[1], f"pointer over a bar: the cutlass keeps its last position {inside} "
                                               f"({stays[0]} of {stays[1]} art texels)")
        run.move(300, 200, 0.4)
        pointer("back in the view")
    run.click_up(400, 180, 0.8)               # Single Player -> Your Name popup
    page.keyboard.type("Tester", delay=40)    # real key events into the name field
    time.sleep(0.3)
    run.shot("play-name")
    run.click_up(527, 188, 4.0)               # Enter -> New Game Settings (iris)
    run.shot("play-settings")
    run.click_up(527, 188, 1.5)               # Create -> lobby
    run.click_up(200, 456, 0.5)               # slot 1 AI dropdown
    run.click_up(200, 329, 0.4)               # "Thinker"
    run.shot("play-lobby")
    run.click_up(610, 248, 6.0)               # Begin The Game!
    run.shot("play-game")
    level = run.audio()
    check(bool(level) and level[0]["rms"] > 0.001, f"in-game audio reaches the output: {level}")

    page.keyboard.press("r")                  # 'R' = software rasterizer (boot.gd)
    line = run.wait_log("softraster frame", 30)
    time.sleep(0.5)
    run.shot("play-software")
    check(line is not None, f"software rasterizer finished a frame on the main thread: {(line or '')[6:]}")
    pointer("over the software frame", (out / "play-software.png").read_bytes())
    # The retro frame goes under the HUD (HUDScene.swift rasterBG, zPosition
    # -1000), so the menu bar must look the same with the mode on and off.
    x0, y0 = run.to_page(MENU_BAR_STRIP[0], MENU_BAR_STRIP[1])
    x1, y1 = run.to_page(MENU_BAR_STRIP[2], MENU_BAR_STRIP[3])
    bar = strip_difference(out / "play-game.png", out / "play-software.png", (round(x0), round(y0), round(x1), round(y1)))
    if bar is not None:
        check(bar < 6.0, f"the HUD menu bar is drawn over the software frame (difference {bar:.1f} of 255)")
    page.keyboard.press("r")
    time.sleep(0.5)
    run.move(*HUD_CHAT_POINT, 0.4)
    pointer("in the game, over the HUD")

    for x, y, label in HELP_ROWS:
        # The in-game menus unroll on rollover (hud_scene.gd hover(),
        # Button_3DMenu.checkBounds). A click on the title would roll the
        # menu back in, so the pointer moves there and then clicks a row.
        run.move(*HELP_TITLE, 0.5)
        if label == "controls":
            run.shot("play-help-menu")
        run.click(x, y)
        try:
            page.wait_for_function("document.getElementById('help').classList.contains('open')", timeout=5000)
            time.sleep(1.2)
            frame = page.query_selector("#help-page").content_frame()
            info = frame.evaluate("""() => ({
                title: document.title, mode: document.compatMode,
                scrollTop: document.scrollingElement.scrollTop, images: document.images.length,
                broken: Array.from(document.images).filter((i) => !i.naturalWidth).length,
                body: getComputedStyle(document.body).backgroundColor })""")
            run.shot(f"play-help-{label}")
            check(info["broken"] == 0 and info["images"] > 0 and info["mode"] == "BackCompat",
                  f"Help! {label}: {info}")
            if label == "howtoplay":
                check(info["scrollTop"] > 0, "gettingstarted.htm opened at its #playing anchor")
            if label == "tutorial":
                # the tutorial's own controls: the rollover script, then the "next" arrow
                frame.hover('a[href="tutorial2.htm"] img')
                time.sleep(0.3)
                over = frame.evaluate("document.images['arrows_02'].src.slice(0, 5)")
                frame.click('a[href="tutorial2.htm"]')
                time.sleep(1.2)
                frame = page.query_selector("#help-page").content_frame()
                nxt = frame.evaluate("""({ width: document.images[0].naturalWidth,
                    page: document.body.innerText.trim().slice(-3) })""")
                run.shot("play-help-tutorial2")
                check(over == "data:" and nxt["width"] == 800 and nxt["page"] == "2/5",
                      f"tutorial rollover image loads ({over}) and the arrow opens the next page: {nxt}")
            if label == "controls":
                # The game's pointer stays where it is while the panel has
                # the mouse. Seen where the dimmed view shows beside the
                # help column (shell.html #help-column: 800 px at most).
                scale, left, _ = run.view()
                beside = (run.width - min(run.width - 40, 800)) / 2 - left
                if beside >= 60 * scale + 8 and run.whole_view() and pointer_texels() is not None:
                    veil = run.ev("parseFloat(getComputedStyle(document.getElementById('help')).backgroundColor.split(',')[3])")
                    run.move(4, 300, 0.5)
                    under = run.pointer_drawn(page.screenshot(), run.mouse, dim=1 - veil)
                    check(under[0] <= 0.1 * under[1], "Help! open: the game's pointer does not follow the mouse under the "
                                                      f"backdrop ({under[0]} of {under[1]} dimmed art texels at the mouse)")
                box = page.query_selector("#help-close").bounding_box()
                run.click_page(int(box["x"] + box["width"] / 2), int(box["y"] + box["height"] / 2))   # the Close button
                how = "Close button"
            elif label == "howtoplay":
                frame.press("body", "Escape")             # Esc with the focus inside the page
                how = "Esc inside the page"
            else:
                run.click_page(8, run.height // 2)        # a click on the dimmed backdrop
                how = "click on the backdrop"
            time.sleep(0.4)
            check(not panel_open(), f"Help! {label}: the panel closes by {how}")
            # shell.html PointerSync: no mouse event follows the close
            pointer(f"after Help! {label} closes, with no move")
        except Exception as err:  # noqa: BLE001 - report, then try the next row
            check(False, f"Help! {label}: {str(err)[:300]}")
            page.evaluate("HelpPanel.dismiss()")
    run.shot("play-after-help")
    # Information only: a browser can refuse storage to a file:// page, and
    # the game then runs with the name and options of a first start.
    try:
        saved = run.ev(SAVED_FILES)
        files = [f for f in saved.get("files", {}) if f.endswith(".cfg")]
        print(f"  info saved in the browser's storage: {files if 'files' in saved else saved}")
    except Exception as err:  # noqa: BLE001
        print(f"  info the browser's storage did not answer: {str(err)[:160]}")
    return run.clean() and ok


def run_terrain(browser, url: str, out: Path, viewport, engine: str, maps: list[int],
                flag: str = "--uitest-terrain") -> bool:
    good = True
    for index in maps:
        run = Run(browser, f"{url}#{flag} --map={index} --seed=1", viewport, out, engine)
        t0 = time.time()
        run.start_game()
        code = None
        while time.time() - t0 < 120:
            time.sleep(1)
            if not run.answers():
                return False
            code = run.page.evaluate("CannonballsHost.exitCode")
            if code is not None:
                break
        frames = run.page.evaluate("CannonballsHost.snapshots")
        for name, png in frames.items():
            (out / f"uitest-{name}.png").write_bytes(base64.b64decode(png))
        print(f"  map {index}: exit code {code}, frame {sorted(frames)}")
        good = run.clean() and good and code == 0 and len(frames) == 1
        run.page.close()
    return good


def run_twice(browser, url: str, out: Path, viewport, engine: str) -> bool:
    """Input during a transition does nothing (Menu_Manager.java:67-84,
    131-148). Before 2026-12-25 a second click on Begin The Game! started a
    second match, and both drew their HUD."""
    run = Run(browser, url + "#--probe", viewport, out, engine)
    page = run.page
    ok = True

    def check(passed: bool, text: str) -> None:
        nonlocal ok
        print(f"  {'ok  ' if passed else 'FAIL'} {text}")
        ok = ok and passed

    def settled() -> dict:
        time.sleep(0.5)
        return run.wait_probe(lambda s: not s.get("iris"), 20)

    run.start_game()
    time.sleep(1.0)
    run.click_up(400, 180, 0.8)               # Single Player -> Your Name popup
    page.keyboard.type("Tester", delay=40)
    for _ in range(3):
        page.keyboard.press("Enter")          # -> New Game Settings (iris)
        time.sleep(0.2)
    time.sleep(3.5)
    state = settled()
    check(state.get("screen") == "SETTINGS", f"Enter three times on the name opens the settings: {state.get('screen')}")
    run.click_up(527, 188, 1.5)               # Create -> lobby
    run.click_up(200, 456, 0.5)               # slot 1 AI dropdown
    run.click_up(200, 329, 0.4)               # "Thinker"
    run.click_up(610, 248, 0.25)              # Begin The Game!
    run.click_up(610, 248, 0.25)
    page.keyboard.press("Enter")
    time.sleep(4.0)
    state = settled()
    run.shot("twice-game")
    check(state["mode"] == "game" and state.get("screens") == 1,
          f"two clicks and Enter on Begin The Game! start one match: {state.get('screens')} screen(s)")
    page.keyboard.press("c")
    time.sleep(0.4)
    check(run.probe().get("chatting") is True, "the match takes a key when the iris is open")
    page.keyboard.press("Escape")             # closes the chat line
    time.sleep(0.4)
    for _ in range(3):
        page.keyboard.press("Escape")         # leaves the match (iris)
        time.sleep(0.2)
    time.sleep(3.0)
    state = settled()
    run.shot("twice-menu")
    check(state["mode"] == "menu" and state.get("screens") == 1,
          f"Esc three times opens one menu: {state.get('screens')} screen(s)")
    run.click_up(400, 180, 0.8)
    check(run.probe().get("screen") == "NAME_ENTRY", "the menu takes a click when the iris is open")
    return run.clean() and ok


def run_quit(browser, url: str, out: Path, viewport, engine: str) -> bool:
    run = Run(browser, url, viewport, out, engine)
    run.start_game()
    time.sleep(4.0)
    # A name that no earlier run can have left in the browser's storage.
    name = f"Q{int(time.time()) % 100000:05d}"
    run.click_up(400, 180, 0.8)               # Single Player -> Your Name popup
    run.page.keyboard.type(name, delay=40)
    time.sleep(0.3)
    run.click_up(527, 188, 4.0)               # Enter: the game writes player.cfg (iris)
    run.click_up(273, 188, 0.8)               # Cancel -> main menu
    t_quit = time.time()
    with run.page.expect_navigation(timeout=30_000):
        run.click(*MAIN_MENU_QUIT)            # Quit on the main menu
    run.t0 = time.time()
    run.wait_gate()
    run.shot("quit-gate")
    print(f"  ok   Quit loaded the host page again ({run.t0 - t_quit:.1f} s) and it waits at the start gate")
    # The engine's shutdown (and its last save) does not run on this path, so
    # the name must be in the storage by the engine's usual save.
    saved = run.ev(SAVED_FILES)
    config = next((text for path, text in saved.get("files", {}).items()
                   if path.endswith("/player.cfg")), None)
    kept = config is not None and name in config
    print(f"  {'ok  ' if kept else 'FAIL'} the name {name!r} from before Quit is in the browser's storage: "
          f"{(config or str(saved))[:80]!r}")
    return kept and run.clean()


def run_restart(playwright, url: str, local: Path | None, out: Path, viewport, engine: str) -> bool:
    with tempfile.TemporaryDirectory(prefix="cannonballs-restart-") as tmp:
        work = Path(tmp)
        others: list[tuple[str, str]] = []
        if local is not None:
            # The run uses a copy of the file, so that a second copy can have
            # the same folder and another name with no write next to the build.
            first = work / "a" / local.name
            renamed = work / "a" / f"copy-{local.name}"
            moved = work / "b" / local.name
            for copy in (first, renamed, moved):
                copy.parent.mkdir(exist_ok=True)
                shutil.copyfile(local, copy)
            url = first.as_uri()
            others = [("a renamed copy in the same folder", renamed.as_uri()),
                      ("a copy in another folder", moved.as_uri())]
        folder = work / "profile"
        # A name that no earlier run can have left in the browser's storage.
        name = f"R{int(time.time()) % 100000:05d}"

        def player_config(run: Run) -> str:
            saved = run.ev(SAVED_FILES)
            return next((text for path, text in saved.get("files", {}).items()
                         if path.endswith("/player.cfg")), None) or str(saved)

        profile = Profile(playwright, engine, folder, viewport)
        try:
            run = Run(profile, url, viewport, out, engine)
            run.start_game()
            time.sleep(4.0)
            run.click_up(400, 180, 0.8)               # Single Player -> Your Name popup
            run.page.keyboard.type(name, delay=40)
            time.sleep(0.3)
            run.click_up(527, 188, 4.0)               # Enter: the game writes player.cfg (iris)
            written = name in player_config(run)
            print(f"  {'ok  ' if written else 'FAIL'} the game saved the name {name!r}")
            good = run.clean() and written
        finally:
            profile.close()                           # the browser stops, with no Quit click

        profile = Profile(playwright, engine, folder, viewport)
        try:
            run = Run(profile, url, viewport, out, engine)
            config = player_config(run)
            kept = name in config
            print(f"  {'ok  ' if kept else 'FAIL'} after the restart the name is in the browser's storage: {config[:80]!r}")
            # Information only: browsers key the storage of a file:// page in different ways.
            for label, other_url in others:
                other = Run(profile, other_url, viewport, out, engine)
                print(f"  info {label} {'sees' if name in player_config(other) else 'does not see'} the saved files")
                other.page.close()
            WATCHDOG.run = run
            # For a person: the name popup of the restarted game shows the name.
            run.page.bring_to_front()
            run.start_game()
            time.sleep(4.0)
            run.click_up(400, 180, 1.2)               # Single Player -> Your Name popup
            run.shot("restart-name")
            return good and kept and run.clean()
        finally:
            profile.close()


class PageServer:
    """The build as the index page of a site on this machine, the way GitHub
    Pages serves it: the address ends with a folder and names no file."""

    PREFIX = "/Cannonballs-Resurrection/"

    def __init__(self, html: Path, insert: str = "", on_report=None):
        """`insert` goes in before the end of the page body (the ios mode's
        driver). `on_report` gets each JSON object that the page posts to
        /report, and the page gets its answer after `on_report` comes back."""
        data = html.read_bytes()
        if insert:
            at = data.rfind(b"</body>")
            data = data[:at] + insert.encode() + data[at:]
        prefix = self.PREFIX
        # The other files of the site (web/tools/make_site.py): the service
        # worker, the manifest, the icons, and version.json for this page.
        extras = {item.name: item.read_bytes() for item in (REPO_DIR / "pages").iterdir() if item.is_file()}
        extras["version.json"] = json.dumps({"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}).encode()
        kinds = {"js": "text/javascript", "json": "application/json", "webmanifest": "application/manifest+json",
                 "png": "image/png", "jpg": "image/jpeg"}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                path = self.path.split("?")[0]
                if path == "/favicon.ico":
                    self.send_response(204)
                    self.end_headers()
                    return
                name = path[len(prefix):] if path.startswith(prefix) else None
                if name in extras:
                    body, kind = extras[name], kinds.get(name.rsplit(".", 1)[-1], "application/octet-stream")
                elif path in (prefix, prefix + "index.html"):
                    body, kind = data, "text/html; charset=utf-8"
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass   # the browser closed the page before the end of the file

            def do_POST(self) -> None:
                if self.path != "/report" or on_report is None:
                    self.send_error(404)
                    return
                body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                try:
                    on_report(json.loads(body))
                except ValueError:
                    pass   # not JSON: no report
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *args) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}{prefix}"
        self.sha256 = hashlib.sha256(data).hexdigest()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


# A phone: a touch screen. With touch on, Chromium reports a coarse pointer
# that cannot hover, as a phone does, and shell.html reads that (TOUCH_FIRST).
# The second one has two device pixels for each page pixel, as phones do. The
# long run of the touch mode uses the first: Chromium draws with software
# here, and with four times the pixels it makes 7 frames per second. Each
# DevTools touch call waits for a frame, and a tap of three calls is then too
# slow to be a tap.
PHONE = {"has_touch": True}
PHONE_2X = {"has_touch": True, "device_scale_factor": 2}
# The game takes a press of up to 0.6 s for a tap (touch_controls.gd
# TAP_SECONDS). A touch sequence that this harness needs more time to send
# than this is no tap, and the game is right to do nothing for it.
TAP_LIMIT = 0.5
IPHONE_AGENT = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 "
                "(KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1")
TOUCH_FIRST = "matchMedia('(hover: none) and (pointer: coarse)').matches"
ACTIVE = "document.activeElement ? document.activeElement.id : ''"

# Window sizes for the download link while the game runs, and if the link
# must show there. 800x600 and 1024x768 have the shape of the view (no bar),
# and the 80 px bars of 960x600 have no room for the words.
LINK_SIZES = ((1280, 720, True), (1600, 900, True), (800, 600, False), (1024, 768, False),
              (800, 700, True), (960, 600, False))

# Runs before the page's own scripts. No desktop browser has an on-screen
# keyboard, so this gives the page a visual viewport that the test can make
# shorter, as a phone's keyboard does: window.__keyboard(height in page pixels).
FAKE_KEYBOARD = """
(() => {
  const fake = new EventTarget();
  let keyboard = 0;
  for (const [name, read] of Object.entries({
    width: () => window.innerWidth, height: () => window.innerHeight - keyboard,
    offsetTop: () => 0, offsetLeft: () => 0, pageTop: () => 0, pageLeft: () => 0, scale: () => 1,
  })) {
    Object.defineProperty(fake, name, { get: read });
  }
  Object.defineProperty(window, 'visualViewport', { get: () => fake, configurable: true });
  window.__keyboard = (height) => {
    keyboard = height;
    fake.dispatchEvent(new Event('resize'));
  };
})();
"""

# Touch events that the page makes, for the engines that this harness cannot
# give a real drag (see Fingers). Desktop WebKit has no Touch constructor
# ("Illegal constructor"), so the event is a plain Event with the three touch
# lists that the engine and shell.html read.
PAGE_TOUCH = """([kind, down, changed]) => {
  const canvas = document.getElementById('canvas');
  const touch = (p) => ({ identifier: p.id, target: canvas, clientX: p.x, clientY: p.y,
                          pageX: p.x, pageY: p.y, screenX: p.x, screenY: p.y });
  const touches = down.map(touch);
  const event = new Event(kind, { bubbles: true, cancelable: true, composed: true });
  Object.defineProperties(event, {
    touches: { value: touches }, targetTouches: { value: touches }, changedTouches: { value: changed.map(touch) },
  });
  canvas.dispatchEvent(event);
}"""


class Fingers:
    """Touch sequences that Playwright's touchscreen.tap cannot make: a drag,
    and two fingers. Chromium gets real touch events (DevTools protocol
    Input.dispatchTouchEvent), with the pointer events that a browser derives
    from them. Firefox and WebKit have no such call, so there the page
    dispatches touch events on the canvas: the engine's handlers get the same
    data, but the browser derives nothing from those."""

    def __init__(self, run: Run):
        self.run = run
        self.down_at: dict[int, tuple[float, float]] = {}
        self.cdp = run.page.context.new_cdp_session(run.page) if run.engine == "chromium" else None

    def _send(self, kind: str, changed: list[int], gone: dict[int, tuple[float, float]] | None = None) -> None:
        WATCHDOG.step(f"touch {kind}")
        points = [{"x": x, "y": y, "id": i} for i, (x, y) in self.down_at.items()]
        if self.cdp is not None:
            # touchStart and touchMove name each finger that is down. touchEnd
            # names the fingers that go up (measured with Chromium 1.60's
            # build: a touchEnd that names finger 0 lifts finger 0).
            listed = [{"x": gone[i][0], "y": gone[i][1], "id": i} for i in changed] if gone else points
            self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": listed})
        else:
            where = {**self.down_at, **(gone or {})}
            self.run.page.evaluate(PAGE_TOUCH, [kind.lower(), points,
                                                [{"x": where[i][0], "y": where[i][1], "id": i} for i in changed]])

    def down_page(self, finger: int, px: float, py: float) -> None:
        self.down_at[finger] = (px, py)
        self._send("touchStart", [finger])

    def move_page(self, finger: int, px: float, py: float) -> None:
        self.down_at[finger] = (px, py)
        self._send("touchMove", [finger])

    def down(self, finger: int, x: float, y_down: float) -> None:
        self.down_page(finger, *self.run.to_page(x, y_down))

    def move(self, finger: int, x: float, y_down: float, wait: float = 0.05) -> None:
        self.move_page(finger, *self.run.to_page(x, y_down))
        time.sleep(wait)

    def up(self, finger: int) -> None:
        gone = {finger: self.down_at.pop(finger)}
        self._send("touchEnd", [finger], gone)


def run_offline(browser, html: Path, out: Path, engine: str) -> bool:
    site = PageServer(html)
    ok = True

    def check(passed: bool, text: str) -> None:
        nonlocal ok
        print(f"  {'ok  ' if passed else 'FAIL'} {text}")
        ok = ok and passed

    def shown(run: Run) -> bool:
        return run.page.is_visible("#offline")

    try:
        run = Run(browser, site.url, (1280, 720), out, engine)
        page = run.page
        link = page.locator("#offline")

        def download(action) -> tuple[str, str]:
            WATCHDOG.step("download")
            with page.expect_download(timeout=120_000) as got:
                action()
            item = got.value
            return item.suggested_filename, hashlib.sha256(Path(item.path()).read_bytes()).hexdigest()

        def same(got: tuple[str, str]) -> bool:
            return got == ("Cannonballs.html", site.sha256)

        def waits() -> bool:
            """The page is at its start gate and the engine did not start."""
            return (page.is_visible("#gate") and page.inner_text("#gate-text") == "Click to play"
                    and not run.audio())

        box = link.bounding_box() if shown(run) else None
        words = page.locator("#gate-text").bounding_box()
        check(box is not None and link.inner_text() == "Download for offline play"
              and link.get_attribute("download") == "Cannonballs.html"
              and link.get_attribute("href") == site.url,
              f"over http the start gate has the link, and it points at the page itself: {box}")
        if box is None:
            return False
        check(box["y"] > words["y"] + words["height"] and box["y"] + box["height"] <= run.height
              and abs(box["x"] + box["width"] / 2 - run.width / 2) <= 1,
              "the link is at the bottom of the gate, in the center, below the gate text")
        run.shot("offline-gate")
        got = download(lambda: page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2))
        check(same(got), f"a click saves {got[0]!r}, {'the same bytes as' if got[1] == site.sha256 else 'NOT the bytes of'} the file")
        check(waits(), "the click on the link did not start the game")
        page.focus("#offline")
        got = download(lambda: page.keyboard.press("Enter"))
        check(same(got) and waits(), "Enter on the link saves the file and does not start the game")
        page.evaluate("document.activeElement.blur()")

        run.start_game()
        time.sleep(2.0)
        for width, height, expect in LINK_SIZES:
            WATCHDOG.step(f"window {width}x{height}")
            page.set_viewport_size({"width": width, "height": height})
            run.width, run.height = width, height
            time.sleep(0.8)
            box = link.bounding_box() if shown(run) else None
            scale, left, top = run.view()
            apart = box is None or (
                box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= width and box["y"] + box["height"] <= height
                and (box["x"] >= left + 800 * scale or box["y"] >= top + 600 * scale))
            where = "not shown" if box is None else (
                f"{box['width']:.0f}x{box['height']:.0f} at {box['x']:.0f},{box['y']:.0f}")
            check(apart and (box is not None) == expect,
                  f"game in a {width}x{height} window (bars {left:.0f} px beside, {top:.0f} px below): link {where}"
                  + ("" if apart else ", ON THE VIEW") + ("" if (box is not None) == expect else f", expected shown={expect}"))
            if (width, height) in ((1280, 720), (800, 700)):
                run.shot(f"offline-game-{width}x{height}")
        page.set_viewport_size({"width": 1280, "height": 720})
        run.width, run.height = 1280, 720
        time.sleep(0.8)
        box = link.bounding_box()
        got = download(lambda: page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2))
        active = run.ev(ACTIVE)
        check(same(got) and active == "canvas" and run.answers(),
              f"a click on the link in a match saves the file, and the game keeps the keyboard (focus: {active!r})")
        ok = run.clean() and ok
        page.close()

        # Where the link does not show.
        for text, url, options in (
                ("a copy opened from disk", html.as_uri(), {}),
                ("a test run (#--probe)", site.url + "#--probe", {}),
                ("an iPhone", site.url,
                 {"user_agent": IPHONE_AGENT, **PHONE_2X})):
            other = Run(browser, url, (1280, 720), out, engine, context=options)
            check(not shown(other), f"no link for {text}")
            other.page.close()

        # A phone that is not an iPhone: the gate has the link, a match does not.
        phone = Run(browser, site.url, (844, 390), out, engine, context=PHONE_2X)
        first = phone.ev(TOUCH_FIRST)
        check(shown(phone), "a phone has the link on its start gate")
        phone.shot("offline-phone-gate")
        phone.start_game()
        time.sleep(1.0)
        if first:
            check(not shown(phone), "a phone has no link in a match (a thumb rests on the bars)")
        else:
            print(f"  info this {engine} does not report a touch-first device with has_touch, "
                  f"so the link stays in its bar: shown={shown(phone)}")
        ok = phone.clean() and ok
        phone.page.close()
        return ok
    finally:
        site.close()


class SiteServer:
    """The folder that web/tools/make_site.py writes, served as GitHub Pages
    serves it. `down` cuts each connection (no network). `hold` keeps each
    answer for version.json until it is clear, so a test can put an input
    before the worker's check. `build(n)` gives the site a new page."""

    PREFIX = "/Cannonballs-Resurrection/"

    def __init__(self, html: Path):
        from make_site import make_site
        self.folder = Path(tempfile.mkdtemp(prefix="cannonballs-site-"))
        self.root = self.folder / self.PREFIX.strip("/")
        make_site(html, self.root)
        self.original = (self.root / "index.html").read_bytes()
        self.down = False
        self.hold = threading.Event()
        self.hold.set()
        self.hits: dict[str, int] = {}
        site = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                path = self.path.split("?")[0]
                name = path[len(site.PREFIX):] if path.startswith(site.PREFIX) else None
                if site.down:
                    self.connection.close()
                    return
                if name == "":
                    name = "index.html"
                file = site.root / name if name and "/" not in name else None
                if file is None or not file.is_file():
                    self.send_error(404)
                    return
                site.hits[name] = site.hits.get(name, 0) + 1
                if name == "version.json":
                    site.hold.wait(120)
                data = file.read_bytes()
                kind = {"html": "text/html; charset=utf-8", "js": "text/javascript", "json": "application/json",
                        "webmanifest": "application/manifest+json", "png": "image/png", "jpg": "image/jpeg"}
                self.send_response(200)
                self.send_header("Content-Type", kind.get(name.rsplit(".", 1)[-1], "application/octet-stream"))
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "max-age=600")   # GitHub Pages sends this
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}{self.PREFIX}"

    def page_bytes(self, number: int) -> bytes:
        at = self.original.rfind(b"</body>")
        mark = f"<script>window.PWA_TEST_BUILD = {number};</script>".encode()
        return self.original[:at] + mark + self.original[at:]

    def build(self, number: int, page: bool = True, version: bool = True) -> str:
        """Puts build `number` on the site. `page=False`: only version.json
        changes, the state of a host in the middle of a deploy."""
        data = self.page_bytes(number)
        digest = hashlib.sha256(data).hexdigest()
        if page:
            (self.root / "index.html").write_bytes(data)
        if version:
            (self.root / "version.json").write_text(json.dumps({"sha256": digest, "bytes": len(data)}))
        return digest

    def close(self) -> None:
        self.hold.set()
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.folder, ignore_errors=True)


HELD_VERSION = """async () => {
    const hit = await (await caches.open('cannonballs')).match(new URL('version.json', location.href.split('#')[0].split('?')[0]).href);
    return hit ? (await hit.json()).sha256 : null;
}"""


def run_pwa(browser, html: Path, out: Path, engine: str) -> bool:
    """The installed app: the worker holds the page, a start needs no
    network, and a new build of the site arrives by itself."""
    site = SiteServer(html)
    ok = True

    def check(passed: bool, text: str) -> None:
        nonlocal ok
        print(f"  {'ok  ' if passed else 'FAIL'} {text}")
        ok = ok and passed

    def at_gate(page, seconds: float = 180) -> bool:
        try:
            page.wait_for_selector("#gate.ready", timeout=seconds * 1000)
            return True
        except PlaywrightTimeout:
            return False

    def held(page, want: str | None, seconds: float = 120) -> str | None:
        """The hash of the page in the worker's cache, after a wait for `want`."""
        end = time.monotonic() + seconds
        got = None
        while time.monotonic() < end:
            try:
                got = page.evaluate(HELD_VERSION)
            except Exception:  # noqa: BLE001 - the page loads again in the middle of the wait
                got = None
            if want is None or got == want:
                break
            page.wait_for_timeout(500)
        return got

    def build_of(page, want, seconds: float = 120):
        end = time.monotonic() + seconds
        got = "?"
        while time.monotonic() < end:
            try:
                got = page.evaluate("window.PWA_TEST_BUILD === undefined ? null : window.PWA_TEST_BUILD")
            except Exception:  # noqa: BLE001
                got = "?"
            if got == want:
                break
            page.wait_for_timeout(500)
        return got

    context = browser.new_context(viewport={"width": 1280, "height": 720}, service_workers="allow")
    try:
        WATCHDOG.step("pwa first visit")
        first = hashlib.sha256(site.original).hexdigest()
        page = context.new_page()
        page.goto(site.url)
        check(at_gate(page), "the first visit gets to the start gate")
        got = held(page, first)
        check(got == first, f"the worker holds the page of version.json ({str(got)[:12]})")
        manifest = page.evaluate("""async () => {
            const link = document.querySelector('link[rel=manifest]');
            if (!link) { return null; }
            const data = await (await fetch(link.href)).json();
            const icons = [];
            for (const icon of data.icons) {
                const answer = await fetch(new URL(icon.src, link.href));
                icons.push([icon.sizes, icon.purpose, answer.status, answer.headers.get('content-type')]);
            }
            return {name: data.name, display: data.display, start: data.start_url, icons: icons};
        }""")
        check(bool(manifest) and manifest["name"] == "Cannonballs!" and manifest["display"] == "standalone"
              and len(manifest["icons"]) == 3 and all(i[2] == 200 and i[3] == "image/png" for i in manifest["icons"]),
              f"the page names a manifest, and the site has its icons: {manifest}")

        # The note. A headless browser offers no install dialog, so the test
        # sends the page the event that a browser sends with its offer.
        if engine == "webkit":
            # Playwright's WebKit says it is Safari on a Mac, which has a menu command.
            text = page.inner_text("#install") if page.is_visible("#install") else ""
            check(text == "To install as an app: File, then Add to Dock. The app plays offline and updates itself.",
                  f"Safari on a Mac gets the menu command: {text!r}")
        else:
            check(not page.is_visible("#install"), "no install note before the browser offers an install")
        page.evaluate("window.dispatchEvent(new Event('beforeinstallprompt'))")
        note = page.locator("#install").bounding_box() if page.is_visible("#install") else None
        link = page.locator("#offline").bounding_box()
        words = page.locator("#load").bounding_box() or page.locator("#gate-text").bounding_box()
        text = page.inner_text("#install") if note else ""
        check(note is not None and text == "Install as an app: The app plays offline and updates itself."
              and note["y"] + note["height"] <= link["y"] and note["y"] > words["y"] + words["height"]
              and abs(note["x"] + note["width"] / 2 - 640) <= 1,
              f"with an offer the note shows above the download link, in the center: {text!r} {note}")
        page.screenshot(path=str(out / "pwa-gate-note.png"))

        WATCHDOG.step("pwa no network")
        site.down = True
        page.reload()
        check(at_gate(page), "with no network the page loads from the worker's cache")
        page.click("#gate")
        try:
            page.wait_for_selector("#gate", state="hidden", timeout=START_SECONDS * 1000)
            started = True
        except PlaywrightTimeout:
            started = False
        check(started, "with no network the game starts")
        check(not page.is_visible("#install"), "no install note in a match")
        site.down = False

        WATCHDOG.step("pwa update at the gate")
        second = site.build(2)
        page.goto(site.url)
        got = build_of(page, 2)
        check(got == 2 and held(page, second) == second,
              f"a new build on the site: the page at its gate loads again by itself into it (build {got})")
        check(at_gate(page), "the new build gets to the start gate")

        WATCHDOG.step("pwa update in a match")
        third = site.build(3)
        site.hold.clear()                      # the worker's check waits
        page.goto(site.url)
        check(at_gate(page) and build_of(page, 2, 5) == 2, "the next start shows the held build with no wait for the site")
        page.click("#gate")
        page.wait_for_selector("#gate", state="hidden", timeout=START_SECONDS * 1000)
        page.evaluate("window.PWA_SAME_PAGE = true")
        site.hold.set()
        got = held(page, third)
        page.wait_for_timeout(3000)
        same = page.evaluate("window.PWA_SAME_PAGE === true && window.PWA_TEST_BUILD === 2")
        check(got == third and same, "a new build during a match: the worker gets it and the match continues")
        page.goto(site.url)
        check(build_of(page, 3, 30) == 3, "the start after that match gets the new build")
        at_gate(page)

        WATCHDOG.step("pwa bad deploy")
        hits = site.hits.get("index.html", 0)
        site.build(4, page=False)              # version.json of build 4, page of build 3
        page.goto(site.url)
        at_gate(page)
        end = time.monotonic() + 60
        while time.monotonic() < end and site.hits.get("index.html", 0) < hits + 2:
            page.wait_for_timeout(500)         # the worker asks two times: its HTTP cache, then the network
        page.wait_for_timeout(3000)
        got = held(page, None)
        check(got == third and build_of(page, 3, 2) == 3,
              f"a version.json with no page of that hash: the worker keeps its build ({str(got)[:12]})")
        fourth = site.build(4)
        page.goto(site.url)
        check(build_of(page, 4) == 4 and held(page, fourth) == fourth, "the deploy is complete: the page gets build 4")
        page.close()

        # The words for a browser with no install dialog.
        phone = browser.new_context(viewport={"width": 844, "height": 390}, service_workers="allow",
                                    user_agent=IPHONE_AGENT, **PHONE_2X)
        other = phone.new_page()
        other.goto(site.url)
        at_gate(other)
        try:
            other.wait_for_selector("#install", state="visible", timeout=120_000)
            text = other.inner_text("#install")
        except PlaywrightTimeout:
            text = ""
        box = other.locator("#install").bounding_box() if text else None
        words = other.locator("#gate-touch").bounding_box() or other.locator("#gate-text").bounding_box()
        check(text == "To install as an app: Share, then Add to Home Screen. The app plays offline and updates itself."
              and not other.is_visible("#offline") and box["y"] + box["height"] <= 390
              and (words is None or box["y"] >= words["y"] + words["height"]),
              f"an iPhone gets the menu command, below the gate text: {text!r} {box}")
        other.screenshot(path=str(out / "pwa-gate-iphone.png"))
        phone.close()

        # No worker and no note where the page is not the hosted single file.
        disk = browser.new_context(viewport={"width": 1280, "height": 720})
        other = disk.new_page()
        other.goto(html.as_uri())
        at_gate(other)
        check(other.evaluate("document.querySelector('link[rel=manifest]') === null") and not other.is_visible("#install"),
              "a copy opened from disk has no manifest link and no note")
        disk.close()
        return ok
    finally:
        context.close()
        site.close()


def run_touch(browser, url: str, out: Path, viewport, engine: str) -> bool:
    phone = dict(PHONE)
    if engine != "firefox":
        phone["is_mobile"] = True   # Firefox has no such option
    run = Run(browser, f"{url}#--probe", viewport, out, engine, context=phone, init=FAKE_KEYBOARD)
    page = run.page
    fingers = Fingers(run)
    ok = True

    def check(passed: bool, text: str) -> None:
        nonlocal ok
        print(f"  {'ok  ' if passed else 'FAIL'} {text}")
        ok = ok and passed

    def active() -> str:
        return run.ev(ACTIVE)

    def typed() -> str:
        return run.ev("document.getElementById('keys').value")

    def up() -> float:
        """Page pixels that the canvas is above its place."""
        return -run.ev("document.getElementById('canvas').getBoundingClientRect().top")

    def cannon() -> dict:
        return run.probe()["cannon"]

    def as_tap(sequence, what: str) -> None:
        """Sends a touch sequence that must be a tap. The time that this
        harness needs is never less than the time that the game measures. A
        trial that was too slow to be a tap is void (the game does nothing for
        such a press), and the sequence runs again."""
        for _ in range(6):
            t0 = time.time()
            sequence()
            took = time.time() - t0
            if took <= TAP_LIMIT:
                return
            print(f"  info {what}: the harness needed {took:.2f} s, which is no tap. Again.")
            time.sleep(0.6)
        check(False, f"{what}: this machine is too slow to send a tap through the DevTools protocol")

    def start(a_run: Run) -> None:
        WATCHDOG.step("tap the start gate")
        t0 = time.time()
        a_run.page.touchscreen.tap(a_run.width / 2, a_run.height / 2)
        WATCHDOG.step("wait for the first frame")
        a_run.page.wait_for_selector("#gate", state="hidden", timeout=START_SECONDS * 1000)
        print(f"  first frame {time.time() - t0:.1f} s after the tap")

    # ---- the start gate
    first = run.ev(TOUCH_FIRST)
    if engine == "chromium":
        check(first, "the browser reports a touch-first device: (hover: none) and (pointer: coarse)")
    else:
        print(f"  info touch-first device, as this {engine} reports it: {first}")
    words = page.inner_text("#gate-text")
    hint = page.inner_text("#gate-touch") if page.is_visible("#gate-touch") else ""
    check(words == ("Tap to play" if first else "Click to play") and bool(hint) == first,
          f"the gate says {words!r}" + (f" and gives the touch controls: {hint!r}" if hint else ""))
    run.shot("touch-gate")
    start(run)
    time.sleep(3.0)
    level = run.audio()
    check(bool(level) and level[0]["state"] == "running", f"the tap on the gate lets the audio start: {level}")
    state = run.probe()
    check(state["mode"] == "menu" and state.get("screen") == "MAIN", f"the game is at its main menu: {state}")
    check(state["pointer"] is False, "no cutlass shows before a mouse moves")

    # ---- the Your Name line and the keyboard
    run.tap(400, 420)                         # Single Player
    state = run.wait_probe(lambda s: s.get("screen") == "NAME_ENTRY", 5)
    check(state.get("screen") == "NAME_ENTRY", "a tap on Single Player opens the Your Name popup")
    check(active() != "keys", f"no text input has the focus before a tap on the Name line (focus: {active()!r})")
    run.tap(440, 290, 0.3)                    # the Name line
    check(active() == "keys", "a tap on the Name line gives the focus to the page's text input "
                              "(this is what opens the keyboard of a phone)")
    check(typed() == state.get("name", ""), f"the input holds the name that the game has: {typed()!r}")
    for _ in state.get("name", ""):
        page.keyboard.press("Backspace")
    page.keyboard.type("Ada 9!", delay=30)     # key events, and an `input` event for each
    time.sleep(0.2)
    name = run.probe()["name"]
    check(name == "Ada9" and typed() == "Ada9",
          f"typed 'Ada 9!': the game keeps its own rule (letters and digits) and the input follows: {name!r}, {typed()!r}")
    page.keyboard.insert_text("Bo")            # text with no key event, as a keyboard that composes words gives it
    time.sleep(0.2)
    name = run.probe()["name"]
    check(name == "Ada9Bo", f"text that arrives with no key event reaches the game: {name!r}")
    page.keyboard.insert_text("x" * 20)
    time.sleep(0.2)
    name = run.probe()["name"]
    check(len(name) == 12 and typed() == name, f"the game stops the name at 12 characters and the input follows: {name!r}")
    for _ in range(6):
        page.keyboard.press("Backspace")
    time.sleep(0.2)
    name = run.probe()["name"]
    check(name == "Ada9Bo", f"Backspace removes characters from the game's name: {name!r}")
    keyboard = int(run.height * 0.55)          # a phone's keyboard covers approximately this much
    run.ev(f"window.__keyboard({keyboard})")
    time.sleep(0.3)
    scale, _, top = run.view()
    line = top - up() + (271 + 38) * scale     # touch_controls.gd NAME_LINE, lower edge
    check(up() > 0 and line <= run.height - keyboard + 0.5,
          f"keyboard of {keyboard} px: the canvas moves up {up():.0f} px and the Name line ends at "
          f"{line:.0f} px, above the keyboard at {run.height - keyboard} px")
    run.shot("touch-name-keyboard")
    page.keyboard.press("Enter")               # the keyboard's own Enter key
    time.sleep(0.3)
    check(active() == "canvas" and up() == 0, f"Enter gives the focus back to the game and the canvas goes back "
                                              f"(focus: {active()!r}, canvas up {up():.0f} px)")
    run.ev("window.__keyboard(0)")
    state = run.wait_probe(lambda s: s.get("screen") == "SETTINGS", 8)
    check(state.get("screen") == "SETTINGS" and state.get("name") == "Ada9Bo",
          f"Enter confirms the name: {state.get('screen')}, {state.get('name')!r}")

    # ---- into a match
    run.wait_probe(lambda s: not s["iris"], 8)   # no input until the iris is open
    run.tap(527, 412)                          # Create
    state = run.wait_probe(lambda s: s.get("screen") == "LOBBY", 6)
    check(state.get("screen") == "LOBBY", "a tap on Create opens the lobby")
    run.tap(610, 352)                          # Begin The Game!
    state = run.wait_probe(lambda s: s["mode"] == "game" and "cannon" in s, 20)
    check(state["mode"] == "game" and "cannon" in state, "a tap on Begin The Game! starts a match")
    if "cannon" not in state:
        return False
    time.sleep(5.0)                            # the iris opens on the island
    state = run.probe()
    print(f"  info the game draws {state['fps']:.0f} frames per second in this browser")
    # The game draws the first turn at random (game_controller.gd _init). The
    # power bar runs only in the player's turn, so the run waits for it.
    t0 = time.time()
    state = run.wait_probe(lambda s: "cannon" in s and s["turn"] == s["cannon"]["index"]
                           and not s["cannon"]["fired"], 150)
    check("cannon" in state and state["turn"] == state["cannon"]["index"],
          f"it is the player's turn ({time.time() - t0:.0f} s after the match came up)")
    if "cannon" not in state:
        return False
    run.shot("touch-game")

    # ---- the chat line
    run.tap(60, 587)                           # "Press 'C' to Chat"
    state = run.wait_probe(lambda s: s.get("chatting"), 3)
    check(bool(state.get("chatting")) and active() == "keys",
          f"a tap on the chat hint is the 'C' key, and the text input has the focus (focus: {active()!r})")
    page.keyboard.type("ahoy there", delay=30)
    time.sleep(0.2)
    state = run.probe()
    check(state["chat"] == "ahoy there", f"typed text is in the game's chat line: {state['chat']!r}")
    run.ev(f"window.__keyboard({keyboard})")
    time.sleep(0.3)
    scale, _, top = run.view()
    line = top - up() + 600 * scale
    check(up() > 0 and line <= run.height - keyboard + 0.5,
          f"keyboard of {keyboard} px: the chat line ends at {line:.0f} px, above the keyboard at {run.height - keyboard} px")
    run.shot("touch-chat-keyboard")
    lines = state["chat_lines"]
    page.keyboard.press("Enter")
    time.sleep(0.3)
    state = run.probe()
    check(not state["chatting"] and state["chat_lines"] == lines + 1 and active() == "canvas" and up() == 0,
          f"Enter sends the line and closes the keyboard (chatting {state['chatting']}, lines {lines} -> "
          f"{state['chat_lines']}, focus {active()!r})")
    run.ev("window.__keyboard(0)")
    run.tap(60, 587)
    state = run.wait_probe(lambda s: s.get("chatting"), 3)
    page.keyboard.type("x", delay=30)
    run.tap(450, 250, 0.4)                     # the island: the entry ends, as at Esc
    state = run.probe()
    check(not state["chatting"] and not state["cannon"]["power_on"] and active() == "canvas",
          f"a touch on the island ends the chat entry and does not fire (chatting {state['chatting']}, "
          f"power bar {state['cannon']['power_on']}, focus {active()!r})")

    # ---- the island: arrow keys and the space bar
    run.tap(120, 450, 0.4)                     # the chat panel, on no control
    run.tap(400, 60, 0.4)                      # the power bar
    check(not cannon()["power_on"], "a tap on the HUD that hits no control does not start the power bar")
    # A tap that the HUD takes is no tap on the island, also where the open
    # list or the open menu is above the island. The turn is the player's, so
    # a space bar would show: the tap after the drags is the positive control.
    run.tap(677, 69, 0.4)                      # the weapon button
    opened = run.probe()["weapons_open"]
    run.tap(677, 133, 0.4)                     # the second row of the list, above the island
    state = run.probe()
    check(opened and not state["weapons_open"], "taps open the weapon list and pick a row")
    check(not state["cannon"]["power_on"], "the tap on a row of the weapon list does not start the power bar")
    run.tap(100, 11, 0.4)                      # Options
    state = run.probe()
    check(state["menu"] == "Options", f"a tap on a menu title opens that menu: {state['menu']!r}")
    run.shot("touch-options")
    run.tap(450, 300, 0.4)                     # the island: the menu closes, and that is all
    state = run.probe()
    check(state["menu"] is None, "a tap outside the open menu closes it")
    check(not state["cannon"]["power_on"], "the tap that closes a menu does not start the power bar")
    before = cannon()
    fingers.down(0, 400, 330)
    fingers.move(0, 460, 333)
    fingers.move(0, 520, 336)
    time.sleep(0.8)
    held = cannon()
    fingers.up(0)
    time.sleep(0.4)
    after = cannon()
    check(held["keys"] == [False, True, False, False] and after["keys"] == [False] * 4
          and after["spin"] != before["spin"] and after["tilt"] == before["tilt"],
          f"a drag to the right holds the right arrow and no other key: keys {held['keys']}, "
          f"spin {before['spin']:.2f} -> {after['spin']:.2f}; all keys are up after the finger")
    fingers.down(0, 400, 330)
    fingers.move(0, 400, 280)
    fingers.move(0, 403, 230)
    time.sleep(0.8)
    held = cannon()
    fingers.move(0, 500, 240)
    time.sleep(0.2)
    both = cannon()
    fingers.move(0, 404, 333)                  # back near the first point
    time.sleep(0.2)
    home = cannon()
    fingers.up(0)
    time.sleep(0.4)
    last = cannon()
    check(held["keys"] == [False, False, True, False] and held["tilt"] != after["tilt"],
          f"a drag up holds the up arrow: keys {held['keys']}, tilt {after['tilt']:.3f} -> {held['tilt']:.3f}")
    check(both["keys"] == [False, True, True, False], f"a drag up and to the right holds both arrows: {both['keys']}")
    check(home["keys"] == [False] * 4 and not last["power_on"],
          f"a finger that comes back to its first point lets go of the keys, and its lift is not a tap: {home['keys']}")

    def tap_that_moves() -> None:
        fingers.down(0, 430, 300)
        fingers.move(0, 436, 303, 0.0)         # a finger is never at rest: 6 view pixels
        fingers.up(0)

    as_tap(tap_that_moves, "tap with a small move")
    time.sleep(0.3)
    check(cannon()["power_on"], "a tap on the island is the space bar, also when the finger moves a little: "
                                "the power bar runs")
    fingers.down(0, 450, 420)
    fingers.move(0, 400, 420)
    fingers.move(0, 350, 420)
    time.sleep(0.3)
    held = cannon()

    # A slow tap of a second finger while the first one aims. `before` is the
    # bar a moment before the finger goes down.
    before = held
    for _ in range(6):
        before = cannon()
        t0 = time.time()
        fingers.down(1, 620, 420)
        time.sleep(0.2)                        # the bar moves 0.1 in this time at full frame rate
        fingers.up(1)
        took = time.time() - t0
        if took <= TAP_LIMIT:
            break
        print(f"  info tap of a second finger: the harness needed {took:.2f} s, which is no tap. Again.")
        time.sleep(0.6)
    time.sleep(0.4)
    shot = cannon()
    fingers.up(0)
    # The bar goes up to 1 and then down, so the two directions give two limits.
    drift = abs(shot["last_power"] - before["power"])
    check(drift < 0.10,
          f"a tap fires with the power that the bar showed when the finger went down: "
          f"{before['power']:.3f} before the tap, the shot used {shot['last_power']:.3f}")
    check(held["keys"] == [True, False, False, False] and held["power_on"]
          and not shot["power_on"] and shot["fired"],
          f"with one finger on the left arrow, a tap of a second finger fires: keys {held['keys']}, "
          f"power bar {held['power_on']} -> {shot['power_on']}, fired {shot['fired']}")
    run.shot("touch-fired")

    # ---- the Help! panel
    run.tap(HELP_TITLE[0], HELP_TITLE[1], 0.4)
    run.tap(HELP_ROWS[0][0], HELP_ROWS[0][1], 1.0)
    is_open = run.ev("document.getElementById('help').classList.contains('open')")
    note = page.inner_text("#help-touch") if page.is_visible("#help-touch") else ""
    check(is_open and bool(note) == first, "taps on Help! and Controls open the Help! panel"
                                           + (f", with the touch controls above the page: {note!r}" if note else ""))
    run.shot("touch-help")
    if is_open and fingers.cdp is not None:
        frame = page.query_selector("#help-page").content_frame()
        y0 = frame.evaluate("window.scrollY")
        fingers.down_page(0, run.width / 2, run.height * 0.8)
        for step in range(1, 9):
            fingers.move_page(0, run.width / 2, run.height * (0.8 - 0.07 * step))
            time.sleep(0.03)
        fingers.up(0)
        time.sleep(0.6)
        y1 = frame.evaluate("window.scrollY")
        check(y1 > y0, f"a finger scrolls the Help! page: scrollY {y0:.0f} -> {y1:.0f}")
    if is_open:
        box = page.locator("#help-close").bounding_box()
        page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        time.sleep(0.5)
        check(not run.ev("document.getElementById('help').classList.contains('open')"),
              "a tap on Close closes the Help! panel")

    # ---- the cutlass is for a mouse
    check(run.probe()["pointer"] is False, "after all these touches no cutlass shows")
    run.ev("window.__mouseMoves = 0; window.addEventListener('pointermove', "
           "(e) => { if (e.pointerType === 'mouse') { window.__mouseMoves += 1; } }, true)")
    page.mouse.move(*run.to_page(300, 300))
    time.sleep(0.3)
    with_mouse = run.probe()["pointer"]
    run.tap(120, 450, 0.3)
    if run.ev("window.__mouseMoves"):
        check(with_mouse is True and run.probe()["pointer"] is False,
              "a mouse that moves brings the cutlass back, and the next touch puts it away")
    else:
        # Playwright's Firefox, with touch on, gives a mouse move as `mousemove`
        # only. The engine reads the mouse from `pointermove`, so the game got
        # no mouse and there is nothing to compare.
        print(f"  info this {engine} sent no pointermove for the harness's mouse move: the cutlass check did not run")

    # ---- the end of a match: Quit, the results screen, the menu
    run.tap(30, 11, 0.4)                       # Quit
    opened = run.probe()["menu"]
    run.tap(80, 46, 0.4)                       # its one row: Forfeit Game
    check(opened == "Quit", f"a tap on Quit opens its menu: {opened!r}")
    state = run.wait_probe(lambda s: s.get("results") is True, 45)
    check(state.get("results") is True, "after Forfeit Game the results screen comes")
    run.shot("touch-results")
    run.tap(400, 575, 0.4)                     # Done
    state = run.wait_probe(lambda s: s["mode"] == "menu", 10)
    check(state["mode"] == "menu", f"a tap on Done leaves the results screen: the game is at its {state['mode']}")
    ok = run.clean() and ok
    page.close()

    # ---- the same phone, upright
    phone.update(PHONE_2X)
    tall = Run(browser, f"{url}#--probe", (viewport[1], viewport[0]), out, engine, context=phone)
    turn = tall.page.is_visible("#gate-turn")
    check(turn == first, "upright, the gate asks for a turn of the screen" if turn
          else f"upright, the gate has no line about a turn of the screen (touch-first: {first})")
    tall.shot("touch-upright-gate")
    start(tall)
    time.sleep(3.0)
    tall.tap(400, 420)
    state = tall.wait_probe(lambda s: s.get("screen") == "NAME_ENTRY", 5)
    check(state.get("screen") == "NAME_ENTRY", "upright, a tap lands on the button under the finger")
    tall.shot("touch-upright-name")
    ok = tall.clean() and ok
    tall.page.close()
    return ok


# ---- Safari of the iPhone Simulator

# The driver that the ios mode puts into its copy of the page. It is not part
# of the build. Each `post` waits for the answer of this tool, so a screenshot
# is on disk before the driver goes on.
IOS_DRIVER = r"""
<script>
(async function () {
	const canvas = document.getElementById('canvas');
	const gate = document.getElementById('gate');
	const keys = document.getElementById('keys');
	const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
	const post = (body) => fetch('/report', { method: 'POST', body: JSON.stringify(body) }).then((r) => r.text(), () => '');
	const info = (text) => post({ info: text });
	const check = (ok, text) => post({ check: text, ok: Boolean(ok) });
	const shot = (name) => post({ shot: name });
	window.addEventListener('error', (e) => { post({ error: `${e.message} (line ${e.lineno})` }); });
	window.addEventListener('unhandledrejection', (e) => { post({ error: `rejection: ${e.reason}` }); });

	function probe() {
		window.CannonballsHost.probe();
		return JSON.parse(window.CannonballsHost.probeResult);
	}
	/** The first value of `read` that is not false, or null after `seconds`. */
	async function until(read, seconds) {
		const end = Date.now() + seconds * 1000;
		for (;;) {
			let value = null;
			try {
				value = read();
			} catch (err) {
				value = null; // the game has no probe before its first frame
			}
			if (value) {
				return value;
			}
			if (Date.now() > end) {
				return null;
			}
			await sleep(200);
		}
	}
	const state = (good, seconds) => until(() => { const s = probe(); return good(s) ? s : null; }, seconds);

	/** A point of the game's 800x600 view, in page pixels. */
	function toPage(x, y) {
		const box = canvas.getBoundingClientRect();
		const scale = Math.min(box.width / 800, box.height / 600);
		return {
			x: box.left + (box.width - 800 * scale) / 2 + x * scale,
			y: box.top + (box.height - 600 * scale) / 2 + y * scale,
		};
	}
	const down = new Map(); // finger -> page point
	function touch(kind, id, point) {
		const make = (finger, p) => ({ identifier: finger, target: canvas, clientX: p.x, clientY: p.y,
			pageX: p.x, pageY: p.y, screenX: p.x, screenY: p.y });
		const touches = Array.from(down, ([finger, p]) => make(finger, p));
		const event = new Event(kind, { bubbles: true, cancelable: true, composed: true });
		Object.defineProperties(event, {
			touches: { value: touches }, targetTouches: { value: touches },
			changedTouches: { value: [make(id, point)] },
		});
		canvas.dispatchEvent(event);
	}
	function fingerDown(id, x, y) {
		down.set(id, toPage(x, y));
		touch('touchstart', id, down.get(id));
	}
	function fingerMove(id, x, y) {
		down.set(id, toPage(x, y));
		touch('touchmove', id, down.get(id));
	}
	function fingerUp(id) {
		const point = down.get(id);
		down.delete(id);
		touch('touchend', id, point);
	}
	async function tap(x, y, wait) {
		fingerDown(0, x, y);
		await sleep(60);
		fingerUp(0);
		await sleep(wait || 400);
	}
	function type(text) {
		keys.value = text;
		keys.dispatchEvent(new Event('input', { bubbles: true }));
	}
	function enter() {
		keys.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
	}

	async function run() {
		// ---- the start gate
		const ready = await until(() => gate.classList.contains('ready'), 180);
		await info(`user agent: ${navigator.userAgent}`);
		await info(`page ${window.innerWidth}x${window.innerHeight}, ${window.devicePixelRatio} device pixels for each page pixel, `
			+ `${navigator.maxTouchPoints} touch points`);
		await check(ready, `the page reaches its start gate (${(performance.now() / 1000).toFixed(1)} s after it opened)`);
		if (!ready) {
			return;
		}
		const words = document.getElementById('gate-text').textContent;
		await check(window.matchMedia('(hover: none) and (pointer: coarse)').matches,
			'Safari reports a touch-first device: (hover: none) and (pointer: coarse)');
		await check(words === 'Tap to play' && !document.getElementById('gate-touch').hidden,
			`the gate says '${words}' and gives the touch controls`);
		await check(document.getElementById('offline').hidden, 'the gate has no download link');
		await shot('ios-gate');

		// ---- the start. A script's click starts the engine. A browser
		// starts audio only for a real input, and this run does not read
		// the audio state.
		const t0 = performance.now();
		gate.click();
		const started = await until(() => gate.style.display === 'none', 240);
		await check(started, `the engine draws its first frame (${((performance.now() - t0) / 1000).toFixed(1)} s after the start)`);
		if (!started) {
			await shot('ios-no-start');
			return;
		}
		await sleep(3000);
		let s = await state((p) => p.mode === 'menu' && p.screen === 'MAIN', 10);
		await check(s, 'the game is at its main menu');
		if (!s) {
			await shot('ios-no-menu');
			return;
		}
		await info(`the menu draws ${Math.round(s.fps)} frames per second`);
		await check(s.pointer === false, 'no cutlass shows');
		await shot('ios-menu');

		// ---- the Your Name line
		await tap(400, 420);
		s = await state((p) => p.screen === 'NAME_ENTRY', 6);
		await check(s, 'a tap on Single Player opens the Your Name popup');
		await tap(440, 290, 300);
		await info(`after the tap on the Name line the focus is on '${document.activeElement && document.activeElement.id}' `
			+ `(a script's tap: Safari decides if a text input can take the focus from it)`);
		type('Sim7');
		await sleep(300);
		s = probe();
		await check(s.name === 'Sim7', `text from the page's input is the game's name: '${s.name}'`);
		// 0.3 s after the text, a screenshot showed no keyboard and an empty
		// line. After 1.5 s it shows the two.
		await sleep(1500);
		await shot('ios-name');
		enter();
		s = await state((p) => p.screen === 'SETTINGS' && !p.iris, 12);   // no input until the iris is open
		await check(s && s.name === 'Sim7', 'Enter confirms the name');

		// ---- into a match
		await sleep(1500);
		await tap(527, 412);
		s = await state((p) => p.screen === 'LOBBY', 6);
		await check(s, 'a tap on Create opens the lobby');
		await tap(610, 352);
		s = await state((p) => p.mode === 'game' && p.cannon, 30);
		await check(s, 'a tap on Begin The Game! starts a match');
		if (!s) {
			await shot('ios-no-match');
			return;
		}
		await sleep(5000);
		await info(`a match draws ${Math.round(probe().fps)} frames per second`);
		await shot('ios-game');
		s = await state((p) => p.cannon && p.turn === p.cannon.index && !p.cannon.fired, 150);
		await check(s, "it is the player's turn");
		if (!s) {
			return;
		}

		// ---- the island
		const before = probe().cannon;
		fingerDown(0, 400, 330);
		await sleep(60);
		fingerMove(0, 460, 333);
		await sleep(60);
		fingerMove(0, 520, 336);
		await sleep(800);
		const held = probe().cannon;
		fingerUp(0);
		await sleep(400);
		const after = probe().cannon;
		await check(held.keys.join() === 'false,true,false,false' && after.keys.every((key) => !key) && after.spin !== before.spin,
			`a drag to the right holds the right arrow and no other key: keys ${held.keys}, `
			+ `spin ${before.spin.toFixed(2)} -> ${after.spin.toFixed(2)}`);
		await tap(430, 300);
		s = probe();
		await check(s.cannon.power_on, 'a tap on the island starts the power bar');
		await shot('ios-power');
		await tap(430, 300);
		s = probe();
		await check(!s.cannon.power_on && s.cannon.fired, 'the next tap fires');

		// ---- the chat line
		const lines = probe().chat_lines;
		await tap(60, 587, 300);
		s = probe();
		await check(s.chatting, "a tap on the chat hint is the 'C' key");
		type('ahoy');
		await sleep(300);
		s = probe();
		await check(s.chat === 'ahoy', `text from the page's input is in the chat line: '${s.chat}'`);
		await sleep(500);
		await shot('ios-chat');
		enter();
		await sleep(400);
		s = probe();
		await check(!s.chatting && s.chat_lines === lines + 1, 'Enter sends the line');

		// ---- the end of a match
		await tap(30, 11);
		await tap(80, 46);
		s = await state((p) => p.results, 45);
		await check(s, 'Quit and Forfeit Game bring the results screen');
		await shot('ios-results');
		await tap(400, 575);
		s = await state((p) => p.mode === 'menu', 10);
		await check(s, 'a tap on Done leaves the results screen');
	}

	try {
		await run();
	} catch (err) {
		await post({ error: `driver: ${err && err.stack ? err.stack : err}` });
	}
	await post({ done: true });
}());
</script>
"""

IOS_SECONDS = 720   # for the full run: the Simulator can be slow to start, and a bot can have the first turn


SEAT_TEST_PORT = 5067   # not the port of a server that a person plays on (5066)


def run_seat(browser, html: Path, out: Path, viewport, engine: str) -> bool:
    """bin/cannonballs-seat holds the seat of a bot (src/remote_seat.gd). The
    page comes from the tool's own server, with a person at seat 0 (this
    harness, with real keys) and the tool at seat 1."""
    tool = REPO_DIR / "bin" / "cannonballs-seat"
    port = SEAT_TEST_PORT
    ok = True

    def check(passed: bool, text: str) -> None:
        nonlocal ok
        print(f"  {'ok  ' if passed else 'FAIL'} {text}")
        ok = ok and passed

    with tempfile.TemporaryDirectory(prefix="cannonballs-seat-") as cache:
        env = dict(os.environ, CANNONBALLS_SEAT_CACHE=cache)

        def seat(*args: str, seconds: float = 150) -> dict:
            WATCHDOG.step(f"cannonballs-seat {' '.join(args)}")
            done = subprocess.run([str(tool), "--port", str(port), "--json", *args], capture_output=True,
                                  text=True, env=env, timeout=seconds, check=False)
            try:
                return json.loads(done.stdout)
            except ValueError:
                return {"ok": False, "why": (done.stderr or done.stdout).strip()[-300:]}

        def until(test, seconds: float, step: float = 0.5) -> dict:
            end = time.time() + seconds
            reply = seat("status")
            while time.time() < end and not test(reply):
                time.sleep(step)
                reply = seat("status")
            return reply

        server = subprocess.Popen([str(tool), "--port", str(port), "serve", "--html", str(html)],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        try:
            check(until(lambda r: r.get("ok"), 30).get("ok", False), "the server answers on its control channel")
            run = Run(browser, f"http://127.0.0.1:{port}/#--seat%20--probe", viewport, out, engine)
            page = run.page

            def fire_as_person() -> None:
                page.keyboard.press("Space")      # the power bar starts
                time.sleep(0.6)
                page.keyboard.press("Space")      # fire

            check(not seat("status").get("page"), "no socket before the first input: the engine has not started")
            run.start_game()
            reply = until(lambda r: r.get("page") and r["state"].get("mode") == "menu", 20)
            check(reply.get("page", False) and reply["state"].get("mode") == "menu",
                  f"the page opens the seat socket and reports the menus: {reply.get('state')}")
            refused = run.ev(f"""new Promise((done) => {{
                const socket = new WebSocket('ws://127.0.0.1:{port}/control');
                socket.onopen = () => done('open');
                socket.onerror = () => done('refused');
                setTimeout(() => done('no answer'), 5000);
            }})""")
            check(refused == "refused", f"a web page cannot open the control channel: {refused}")

            reply = seat("join", "--name", "Crew`<b>Mate")
            check(reply.get("ok", False) and reply.get("joined"), "join in the menus is held for the next match")
            second = seat("join", "--name", "Second", "--keep-name")
            check(second.get("ok", False) and bool(second.get("token")), "a second claim gets its own token")
            check(not seat("join", "--name", "Second").get("ok"), "a taken claim name is refused without its token")
            run.click_up(400, 180, 0.8)               # Single Player -> Your Name popup
            page.keyboard.type("Tester", delay=40)
            time.sleep(0.3)
            run.click_up(527, 188, 4.0)               # Enter -> New Game Settings (iris)
            run.click_up(527, 188, 1.5)               # Create -> lobby
            run.click_up(200, 456, 0.5)               # slot 1 AI dropdown
            run.click_up(200, 329, 0.4)               # "Thinker"
            run.click_up(200, 424, 0.5)               # slot 2 AI dropdown (menu_scene.gd: rows 32 px apart)
            run.click_up(200, 297, 0.4)               # "Thinker"
            run.click_up(610, 248, 6.0)               # Begin The Game!
            reply = until(lambda r: r["state"].get("mode") == "game", 20)
            other = seat("--token", second["token"], "status")
            held = other["state"].get("players", [{}, {}, {}])
            check(other["state"].get("seat") == 2 and held[2].get("remote") is True
                  and held[2].get("name") not in ("Second", "Crew<b>Mate"),
                  f"the keep-name claim holds seat 2 with its lobby name: seat {other['state'].get('seat')}, "
                  f"name {held[2].get('name') if len(held) > 2 else None!r}")
            check(seat("status")["state"].get("seat") == -1, "with two claims, a command with no token holds no seat")
            seat("--token", second["token"], "leave")
            reply = seat("status")
            state = reply["state"]
            players = state.get("players", [{}, {}])
            check(state.get("mode") == "game" and state.get("seat") == 1,
                  f"the match starts with the tool at seat 1: seat {state.get('seat')}")
            check(players[1].get("name") == "Crew<b>Mate" and players[1].get("remote") is True
                  and players[1].get("bot") == 3,
                  f"the held cannon has the cleaned name and stays a bot cannon: {players[1].get('name')!r}, "
                  f"bot {players[1].get('bot')}, remote {players[1].get('remote')}")
            check(players[0].get("bot") == 0 and players[0].get("name") == "Tester", "seat 0 is the person")
            run.shot("seat-game")

            # The first turn is random. The person fires until the seat has the turn.
            mark = reply["seq"]
            for _ in range(4):
                reply = seat("wait", "--timeout", "25", "--since", str(mark))
                if reply.get("reason") == "turn":
                    break
                if reply["state"].get("turn") == 0 and not reply["state"].get("waiting"):
                    fire_as_person()
            check(reply.get("reason") == "turn" and reply.get("can_fire"), f"wait ends when the seat can fire: {reply.get('reason')}")

            # A Thinker fires 2 to 6 s into its turn (bot_ai.gd begin_turn).
            time.sleep(9.0)
            reply = seat("status")
            me = reply["state"]["players"][1]
            check(reply.get("can_fire", False) and not me["fired"] and not reply["state"]["shots"],
                  "the bot of a held seat does not fire in 9 s of its turn")

            person = reply["state"]["players"][0]
            dx, dz = person["at"][0] - me["at"][0], person["at"][2] - me["at"][2]
            az = math.degrees(math.atan2(dx, dz)) % 360
            dist = math.hypot(dx, dz)
            power = min(1.0, max(0.0, math.sqrt(32 * dist) / 100 - 0.5))   # flat ground, no wind, 45 degrees
            shot = seat("shoot", "--az", f"{az:.2f}", "--elev", "45", "--power", f"{power:.3f}")
            fired, impact = shot.get("fired") or {}, shot.get("impact")
            check(shot.get("ok", False) and abs(fired.get("az", -1) - round(az, 2)) < 0.02
                  and abs(fired.get("elev", 0) - 45) < 0.02 and abs(fired.get("power", -1) - round(power, 3)) < 0.002,
                  f"the shot leaves at the asked angles and power: {fired.get('az')} / {fired.get('elev')} / {fired.get('power')} "
                  f"for {az:.2f} / 45 / {power:.3f}")
            if impact:
                reach = math.hypot(impact["at"][0] - me["at"][0], impact["at"][2] - me["at"][2])
                print(f"  note the shot ended {reach:.0f} units out, the person is {dist:.0f} units out "
                      f"(wind {shot['state']['wind']['mph']:.0f} mph)")
            check(impact is not None and impact.get("seat") == 1, "the result of the shot comes back")
            # The turn order is 1, 2, 0: when the bot at seat 2 is next, its turn comes before the person's.
            reply = until(lambda r: r["state"].get("turn") == 0 or r["state"].get("over"), 45)
            check(reply["state"].get("turn") == 0 or reply["state"].get("over"), f"the turn passes to the person after the shot (turn {reply['state'].get('turn')})")

            if not reply["state"].get("over"):
                refusal = seat("shoot", "--az", f"{az:.2f}", "--elev", "45", "--power", "0.5")
                check(not refusal.get("ok") and "Defensive" in str(refusal.get("why")),
                      f"an offensive shot off the turn is refused: {refusal.get('why')}")
                lines = run.probe().get("chat_lines", 0)
                mark = seat("status")["seq"]
                seat("say", "hello from the seat")
                time.sleep(1.0)
                texts = [e.get("text") for e in seat("status", "--since", str(mark)).get("events", []) if e.get("e") == "chat"]
                check(run.probe().get("chat_lines", 0) == lines + 1 and texts == ["Crew<b>Mate: hello from the seat"],
                      f"a chat line from the seat is in the game's chat: {texts}")
                run.shot("seat-chat")

                reply = seat("leave")
                players = reply["state"]["players"]
                check(reply["state"].get("seat") == -1 and players[1]["remote"] is False and players[1]["name"] != "Crew<b>Mate",
                      f"leave gives the seat back to its bot, with the bot's name: {players[1]['name']!r}")
                mark = reply["seq"]
                reply = until(lambda r: r["state"].get("turn") == 0 and not r["state"].get("waiting"), 20)
                fire_as_person()

                def bot_shot(r: dict) -> bool:
                    return any(e.get("e") == "impact" and e.get("seat") == 1 for e in seat("status", "--since", str(mark)).get("events", []))

                until(lambda r: bot_shot(r) or r["state"].get("over"), 40, 1.0)
                state = seat("status")["state"]
                check(bot_shot({}) or state.get("over"), "the bot of the released seat fires on its turn (the control for the 9 s check)")
                if not state.get("over"):
                    reply = seat("join", "--name", "Crew")
                    players = reply["state"]["players"]
                    check(reply["state"].get("seat") == 1 and players[1]["name"] == "Crew" and players[1]["remote"],
                          "join in a match takes the seat at once")
            else:
                print("  note the first shot ended the match: the later checks did not run")
            profile = subprocess.run([str(tool), "--port", str(port), "profile", "--az", "0"], capture_output=True,
                                     text=True, env=env, timeout=30, check=False).stdout
            check("dist:height" in profile or seat("status")["state"].get("seat", -1) < 0, "the terrain comes back for a ground profile")
            state = seat("status")["state"]
            if state.get("seat", -1) >= 0 and not state.get("over"):
                # off the seat's own turn, so a spent shot cannot refuse it
                until(lambda r: r["state"].get("turn") != state["seat"] or r["state"].get("over"), 40, 1.0)
                mark = seat("status").get("seq", 0)
                fired = seat("shoot", "--weapon", "tower", "--az", "0", "--elev", "0", "--power", "0", seconds=60)
                if "Object" in str(fired.get("why", "")):
                    print("  note an object stood over the cannon: the tower check did not run")
                else:
                    time.sleep(1.0)
                    reply = seat("status", "--since", str(mark))
                    towers = [e for e in reply.get("events", []) if e.get("e") == "tower"]
                    # The minimap X of a cannon that teleports off its turn moves at once.
                    def mark_gap() -> tuple[float, list]:
                        probe = run.probe()
                        key = str(state["seat"])
                        mark, spot = probe.get("marks", {}).get(key), probe.get("spots", {}).get(key)
                        if not mark or not spot:
                            return -1.0, [mark, spot]
                        return math.hypot(mark[0] - spot[0], mark[1] - spot[1]), spot
                    before = mark_gap()
                    jump = seat("shoot", "--weapon", "teleport", "--az", "0", "--elev", "0", "--power", "0", seconds=60)
                    time.sleep(1.0)
                    after = mark_gap()
                    moved = (before[0] >= 0 and after[0] >= 0
                             and math.hypot(after[1][0] - before[1][0], after[1][1] - before[1][1]) >= 100)
                    check(jump.get("ok", False) and moved and after[0] < 0.01,
                          f"the minimap X follows an off-turn teleport (moved {moved}, gap {after[0]:.2f}, "
                          f"shoot: {jump.get('why') or 'ok'})")
                    check(bool(towers) and towers[0].get("seat") == state["seat"] and towers[0].get("radius") == 30,
                          f"a tower sends a tower event with its seat and radius (shoot: {fired.get('why') or 'ok'})")
            # A page that goes away gives the state "offline".
            page.close()
            reply = until(lambda r: not r.get("page"), 10)
            check(not reply.get("page"), "the server sees that the page left")
        finally:
            try:
                subprocess.run([str(tool), "--port", str(port), "stop"], capture_output=True, env=env, timeout=20, check=False)
            except subprocess.TimeoutExpired:
                pass
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
            log = server.stdout.read().decode(errors="replace") if server.stdout else ""
            if not ok or VERBOSE:
                print("  server log:\n    " + "\n    ".join(log.strip().splitlines()[-40:]))
    return ok


def simctl(*args: str, seconds: float = 300) -> subprocess.CompletedProcess:
    return subprocess.run(["xcrun", "simctl", *args], capture_output=True, text=True, timeout=seconds, check=False)


def run_ios(html: Path, out: Path, device: str) -> bool:
    """The page in the Safari of an iPhone Simulator. See the module text."""
    WATCHDOG.step("find the Simulator device")
    listing = simctl("list", "devices", "available", "-j", seconds=60)
    if listing.returncode != 0:
        print(f"  FAILED: xcrun simctl gave no device list (is Xcode here?): {listing.stderr.strip()[:200]}")
        return False
    found = [(runtime.rsplit(".", 1)[-1], d) for runtime, group in json.loads(listing.stdout)["devices"].items()
             for d in group if device in (d["udid"], d["name"])]
    if not found:
        print(f"  FAILED: no Simulator device has the name or the id {device!r} (xcrun simctl list devices available)")
        return False
    runtime, chosen = found[-1]
    udid = chosen["udid"]
    was_booted = chosen["state"] == "Booted"
    print(f"  device: {chosen['name']} ({runtime}), {'in use' if was_booted else 'not in use: this run starts and stops it'}")

    reports: queue.Queue = queue.Queue()

    def on_report(report: dict) -> None:
        if "shot" in report:
            simctl("io", udid, "screenshot", str(out / f"{report['shot']}.png"), seconds=60)
        reports.put(report)

    site = PageServer(html, insert=IOS_DRIVER, on_report=on_report)
    ok = True
    done = False
    try:
        if not was_booted:
            WATCHDOG.step("start the Simulator device")
            simctl("boot", udid)
            simctl("bootstatus", udid, "-b")
        WATCHDOG.step("open the page in Safari")
        # A new address for each run: Safari keeps a page that it has open.
        opened = simctl("openurl", udid, f"{site.url}?run={int(time.time())}#--probe", seconds=120)
        if opened.returncode != 0:
            print(f"  FAILED: simctl openurl: {opened.stderr.strip()[:200]}")
            return False
        end = time.time() + IOS_SECONDS
        while time.time() < end and not done:
            WATCHDOG.step("wait for the report of the page")
            try:
                report = reports.get(timeout=1)
            except queue.Empty:
                continue
            if "check" in report:
                print(f"  {'ok  ' if report['ok'] else 'FAIL'} {report['check']}", flush=True)
                ok = ok and report["ok"]
            elif "info" in report:
                print(f"  info {report['info']}", flush=True)
            elif "error" in report:
                print(f"  FAIL page error: {report['error'][:400]}", flush=True)
                ok = False
            done = bool(report.get("done"))
        if not done:
            simctl("io", udid, "screenshot", str(out / "ios-no-report.png"), seconds=60)
            print(f"  FAIL the page sent no end report in {IOS_SECONDS} s (screenshot: ios-no-report.png)")
            ok = False
    finally:
        site.close()
        WATCHDOG.step("stop Safari")
        if was_booted:
            simctl("terminate", udid, "com.apple.mobilesafari", seconds=60)
        else:
            simctl("shutdown", udid, seconds=120)
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("html", nargs="?", default=str(REPO_DIR / "dist" / "Cannonballs.html"))
    ap.add_argument("--url", help="test this URL instead of a local file")
    ap.add_argument("--browser", default="chromium", choices=ENGINES + ("all",))
    ap.add_argument("--mode", default="uitest",
                    choices=("uitest", "play", "quit", "restart", "terrain", "shots", "offline", "touch", "pwa", "ios", "seat", "twice"))
    ap.add_argument("--device", default="iPhone 17", help="ios mode: the name or the id of the Simulator device")
    ap.add_argument("--maps", default="0,1,2,3,4,5,6,7,8,9,10", help="map numbers for terrain mode")
    ap.add_argument("--args", default="--uitest --seed=1", help="game arguments for uitest mode")
    ap.add_argument("--viewport", help="browser window size, WIDTHxHEIGHT (default 800x600; touch mode 844x390)")
    ap.add_argument("--out", help="output folder (default web/snapshots/web-<browser>)")
    ap.add_argument("-v", "--verbose", action="store_true", help="print the page console as it arrives")
    ap.add_argument("--debugger", action="store_true",
                    help="Chromium: turn the debugger on, so a stall report has the JavaScript stack (slower)")
    opts = ap.parse_args()
    global VERBOSE, DEBUGGER
    VERBOSE = opts.verbose
    DEBUGGER = opts.debugger

    url = opts.url or Path(opts.html).resolve().as_uri()
    local = None if opts.url else Path(opts.html).resolve()
    if opts.mode in ("offline", "pwa", "ios", "seat") and local is None:
        ap.error(f"{opts.mode} mode serves the local file itself: give the file, not --url")
    if opts.mode == "ios":
        out = Path(opts.out) if opts.out else PROJECT_DIR / "snapshots" / "ios-simulator"
        out.mkdir(parents=True, exist_ok=True)
        print(f"== ios: Safari of the iPhone Simulator, {local}")
        print(machine_state().split("\n")[0])
        good = run_ios(local, out, opts.device)
        print(f"== ios: {'PASS' if good else 'FAIL'}")
        return 0 if good else 1
    size = opts.viewport or ("844x390" if opts.mode == "touch" else "800x600")
    viewport = tuple(int(v) for v in size.lower().split("x"))
    engines = ENGINES if opts.browser == "all" else (opts.browser,)
    failed = []
    with sync_playwright() as playwright:
        for engine in engines:
            out = Path(opts.out) if opts.out else PROJECT_DIR / "snapshots" / f"web-{engine}"
            out.mkdir(parents=True, exist_ok=True)
            print(f"== {engine}: {opts.mode} of {url}")
            print(machine_state().split("\n")[0])
            WATCHDOG.step(f"launch {engine}")
            # The restart mode starts its own browsers, with a profile folder.
            browser = None if opts.mode == "restart" else launch(playwright, engine)
            try:
                if opts.mode == "restart":
                    good = run_restart(playwright, url, local, out, viewport, engine)
                elif opts.mode == "uitest":
                    good = run_uitest(browser, url, out, viewport, opts.args, engine)
                elif opts.mode == "play":
                    good = run_play(browser, url, out, viewport, engine)
                elif opts.mode == "terrain":
                    good = run_terrain(browser, url, out, viewport, engine, [int(m) for m in opts.maps.split(",")])
                elif opts.mode == "shots":
                    good = run_terrain(browser, url, out, viewport, engine,
                                       [int(opts.maps.split(",")[0])], flag="--uitest-shots")
                elif opts.mode == "offline":
                    good = run_offline(browser, local, out, engine)
                elif opts.mode == "pwa":
                    good = run_pwa(browser, local, out, engine)
                elif opts.mode == "seat":
                    good = run_seat(browser, local, out, viewport, engine)
                elif opts.mode == "twice":
                    good = run_twice(browser, url, out, viewport, engine)
                elif opts.mode == "touch":
                    good = run_touch(browser, url, out, viewport, engine)
                else:
                    good = run_quit(browser, url, out, viewport, engine)
            except Exception as err:  # noqa: BLE001 - one engine's failure must not stop the others
                print(f"  FAILED: {str(err)[:400]}")
                good = False
            finally:
                if browser is not None:
                    browser.close()
            print(f"== {engine}: {'PASS' if good else 'FAIL'}")
            if not good:
                failed.append(engine)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
