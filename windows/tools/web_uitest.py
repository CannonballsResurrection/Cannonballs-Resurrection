#!/usr/bin/env python3
"""Run the Web build in real browser engines and collect evidence.

    python3 windows/tools/web_uitest.py                       # dist/Cannonballs.html, Chromium, uitest
    python3 windows/tools/web_uitest.py --browser all         # Chromium, Firefox and WebKit
    python3 windows/tools/web_uitest.py --mode play           # real input, audio, Help! panel
    python3 windows/tools/web_uitest.py --mode play --viewport 1280x720
    python3 windows/tools/web_uitest.py --mode quit           # Quit puts the page back at the start gate
    python3 windows/tools/web_uitest.py --mode restart        # the saved name after a browser restart
    python3 windows/tools/web_uitest.py --mode terrain --maps 0,1   # one 3D frame per map, fixed camera
    python3 windows/tools/web_uitest.py --url http://127.0.0.1:8000/index.html   # a hosted folder build

Modes:

  uitest  opens the page with `#--uitest --seed=1`, so boot.gd runs the same
          snapshot sequence as the desktop builds (main.swift:289-430). The
          frames go to windows/snapshots/web-<browser>/uitest-*.png. Compare
          them with a desktop run through tools/compare_frames.py.
  play    starts the game with no arguments and plays through the menus with
          real mouse clicks at the uitest's own click points and real key
          events. It then checks what the uitest cannot reach: the start gate,
          the audio signal, the cutlass pointer that the game draws (compared
          with the pointer art, texel by texel, also at the lower and the
          right edge of the view), the 'R' software rasterizer on the main
          thread, and each Help! entry in the host page's panel.
          Page screenshots go to windows/snapshots/web-<browser>/play-*.png.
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
          goes to windows/snapshots/web-<browser>/restart-name.png.
  terrain opens the page with `#--uitest-terrain --map=N` for each map of
          --maps (default: all 11). boot.gd draws that island from one fixed
          camera and takes a frame after 30 game frames: uitest-terrain-*.png.
          This is the frame to compare when a renderer setting changes.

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
import io
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

WINDOWS_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = WINDOWS_DIR.parent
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

    def __init__(self, browser, url: str, viewport: tuple[int, int], out: Path, engine: str):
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
        self.page = browser.new_page(viewport={"width": self.width, "height": self.height})
        self.page.add_init_script(AUDIO_PROBE)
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


def run_terrain(browser, url: str, out: Path, viewport, engine: str, maps: list[int]) -> bool:
    good = True
    for index in maps:
        run = Run(browser, f"{url}#--uitest-terrain --map={index} --seed=1", viewport, out, engine)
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("html", nargs="?", default=str(REPO_DIR / "dist" / "Cannonballs.html"))
    ap.add_argument("--url", help="test this URL instead of a local file")
    ap.add_argument("--browser", default="chromium", choices=ENGINES + ("all",))
    ap.add_argument("--mode", default="uitest", choices=("uitest", "play", "quit", "restart", "terrain"))
    ap.add_argument("--maps", default="0,1,2,3,4,5,6,7,8,9,10", help="map numbers for terrain mode")
    ap.add_argument("--args", default="--uitest --seed=1", help="game arguments for uitest mode")
    ap.add_argument("--viewport", default="800x600", help="browser window size, WIDTHxHEIGHT")
    ap.add_argument("--out", help="output folder (default windows/snapshots/web-<browser>)")
    ap.add_argument("-v", "--verbose", action="store_true", help="print the page console as it arrives")
    ap.add_argument("--debugger", action="store_true",
                    help="Chromium: turn the debugger on, so a stall report has the JavaScript stack (slower)")
    opts = ap.parse_args()
    global VERBOSE, DEBUGGER
    VERBOSE = opts.verbose
    DEBUGGER = opts.debugger

    url = opts.url or Path(opts.html).resolve().as_uri()
    local = None if opts.url else Path(opts.html).resolve()
    viewport = tuple(int(v) for v in opts.viewport.lower().split("x"))
    engines = ENGINES if opts.browser == "all" else (opts.browser,)
    failed = []
    with sync_playwright() as playwright:
        for engine in engines:
            out = Path(opts.out) if opts.out else WINDOWS_DIR / "snapshots" / f"web-{engine}"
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
