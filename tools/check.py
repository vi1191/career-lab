"""Headless browser harness for Career Lab.

Why this exists: the app is a canvas-driven UI, so a DOM dump proves almost
nothing — a canvas full of nothing looks identical to a canvas full of stars in
the HTML. This harness drives a real browser, collects the errors the page
raises, performs the gestures a user performs (drag, wheel, click) and hands
the resulting pixels to tools/vision.py.

Requires the dev extras only (see requirements-dev.txt):
    .venv\\Scripts\\python.exe -m pip install -r requirements-dev.txt
    .venv\\Scripts\\python.exe -m playwright install chromium

Usage:
    python tools/check.py tabs                 every tab, errors only
    python tools/check.py scene                the three zoom levels
    python tools/check.py interact             click/wheel/checkbox behaviour
    python tools/check.py shot --zoom system   one screenshot, then exit
    python tools/check.py tabs --headed        watch it in a real window
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Error as PWError, Page, sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHOTS = HERE / "shots"
PORT = 8010
BASE = f"http://127.0.0.1:{PORT}"

# The app reads these before first paint; without them every run starts on the
# default profile and with the first-visit overlay covering the canvas.
SEED = {
    "careerlab.profile": "aleksey-1989-11-18",
    "careerlab.spaceIntro": "1",
    "careerlab.portraitTests": "0",
}

VIEWS = ["portrait", "matrix", "space", "professions", "forecast", "profile"]


# ------------------------------------------------------------------ server


def port_open(port: int = PORT) -> bool:
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def ensure_server(logfile: Path | None = None) -> subprocess.Popen | None:
    """Start the app if it is not already up, so a check run is reproducible.

    The real app opens a browser tab on start; for checks that is noise, so we
    launch the same module with the browser step skipped via env.
    """
    if port_open():
        return None
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(logfile or (HERE / "server.log"), "a", encoding="utf-8")
    proc = subprocess.Popen(
        [str(py), str(ROOT / "app.py"), "--no-browser"],
        cwd=str(ROOT),
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    for _ in range(60):
        if port_open():
            return proc
        time.sleep(0.25)
    raise RuntimeError(f"server did not open port {PORT}")


# ------------------------------------------------------------------ harness


@dataclass
class Harness:
    """One browser page plus everything that went wrong while using it."""

    headless: bool = True
    viewport: dict[str, int] = field(default_factory=lambda: {"width": 1280, "height": 820})
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    _pw: Any = None
    _ctx: BrowserContext | None = None
    page: Page | None = None
    _proc: subprocess.Popen | None = None

    def __enter__(self) -> "Harness":
        self._proc = ensure_server()
        self._pw = sync_playwright().start()
        self._ctx = self._pw.chromium.launch(
            headless=self.headless,
            args=["--disable-gpu", "--no-sandbox", "--force-color-profile=srgb"],
        ).new_context(viewport=self.viewport, device_scale_factor=1)
        # localStorage has to be seeded before the app script runs.
        self._ctx.add_init_script(
            "for (const [k, v] of Object.entries(%s)) localStorage.setItem(k, v);"
            % json.dumps(SEED)
        )
        self.page = self._ctx.new_page()
        self.page.on("console", self._on_console)
        self.page.on("pageerror", lambda e: self.errors.append(f"pageerror: {e}"))
        self.page.on(
            "requestfailed",
            lambda r: self.errors.append(f"requestfailed: {r.url} {r.failure}"),
        )
        return self

    def __exit__(self, *exc: Any) -> None:
        try:
            if self._ctx:
                self._ctx.close()
        finally:
            if self._pw:
                self._pw.stop()
            if self._proc:
                self._proc.terminate()

    def _on_console(self, msg: Any) -> None:
        line = f"console.{msg.type}: {msg.text}"
        if msg.type == "error":
            self.errors.append(line)
        elif msg.type == "warning":
            self.warnings.append(line)

    # -- navigation

    def open(self, path: str = "/", *, wait_for: str | None = None) -> "Harness":
        assert self.page
        self.page.goto(BASE + path, wait_until="load", timeout=30_000)
        self.page.wait_for_load_state("networkidle", timeout=20_000)
        if wait_for:
            self.page.wait_for_selector(wait_for, timeout=20_000)
        # Two frames: the scene draws on requestAnimationFrame, not on load.
        self.settle()
        return self

    def settle(self, frames: int = 3, ms: int = 120) -> None:
        assert self.page
        for _ in range(frames):
            self.page.wait_for_timeout(ms)

    # -- gestures (the point of the whole harness)

    def click(self, selector: str) -> "Harness":
        assert self.page
        self.page.click(selector, timeout=10_000)
        self.settle()
        return self

    def drag(self, x: int, y: int, dx: int, dy: int, steps: int = 12) -> "Harness":
        """Press-move-release inside the canvas: the orbit gesture."""
        assert self.page
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x + dx, y + dy, steps=steps)
        self.page.mouse.up()
        self.settle()
        return self

    def wheel(self, x: int, y: int, dy: int, notches: int = 1) -> "Harness":
        assert self.page
        self.page.mouse.move(x, y)
        for _ in range(notches):
            self.page.mouse.wheel(0, dy)
        self.settle()
        return self

    def click_at(self, x: float, y: float) -> "Harness":
        """Click canvas coordinates, the way a user aims at a planet."""
        assert self.page
        self.page.mouse.click(x, y)
        self.settle()
        return self

    def set_checkbox(self, key: str, on: bool) -> "Harness":
        assert self.page
        box = self.page.locator(f'#spaceTools input[data-show="{key}"]')
        if box.count() == 0:
            self.errors.append(f"set_checkbox: no checkbox data-show={key}")
            return self
        if box.first.is_checked() != on:
            box.first.click()
        self.settle()
        return self

    # -- inspection

    def js(self, expr: str) -> Any:
        assert self.page
        return self.page.evaluate(expr)

    def state(self) -> dict[str, Any]:
        """Read the live scene through Space.debug(), not through the DOM."""
        return self.js(
            "() => window.Space && window.Space.debug ? window.Space.debug() : null"
        ) or {}

    def shot(self, name: str, selector: str | None = None) -> Path | None:
        assert self.page
        SHOTS.mkdir(parents=True, exist_ok=True)
        out = SHOTS / f"{name}.png"
        try:
            if selector:
                self.page.locator(selector).first.screenshot(path=str(out))
            else:
                self.page.screenshot(path=str(out))
        except PWError as e:
            self.errors.append(f"shot {name}: {e}")
            return None
        return out

    def canvas_box(self) -> dict[str, float] | None:
        return self.js(
            "() => { const c = document.querySelector('#spaceCanvas');"
            " if (!c) return null; const r = c.getBoundingClientRect();"
            " return {x: r.x, y: r.y, w: r.width, h: r.height}; }"
        )


# ------------------------------------------------------------------ checks


def report(h: Harness, title: str) -> int:
    print(f"\n=== {title} ===")
    if h.warnings:
        print(f"  warnings ({len(h.warnings)}):")
        for w in sorted(set(h.warnings))[:8]:
            print(f"    ~ {w[:200]}")
    if h.errors:
        print(f"  ERRORS ({len(h.errors)}):")
        for e in sorted(set(h.errors))[:20]:
            print(f"    ! {e[:300]}")
        return 1
    print("  clean: no console errors, no page errors, no failed requests")
    return 0


def check_tabs(headless: bool) -> int:
    code = 0
    with Harness(headless=headless) as h:
        for view in VIEWS:
            before = len(h.errors)
            h.open(f"/?show={view}", wait_for="#app, .view:not(.hidden)")
            title = h.js(
                "() => { const v = document.querySelector('.view:not(.hidden)');"
                " return v ? v.id : 'none'; }"
            )
            nodes = h.js(
                "() => document.querySelectorAll('.view:not(.hidden) *').length"
            )
            status = "FAIL" if len(h.errors) > before else "ok"
            print(f"  {status:4}  {view:12} -> {title} ({nodes} nodes)")
            if status == "FAIL":
                code = 1
        code |= report(h, "tabs")
    return code


def check_scene(headless: bool) -> int:
    """Screenshots at each zoom level plus what the scene reports about itself."""
    with Harness(headless=headless) as h:
        h.open("/?show=space", wait_for="#spaceTools")
        box = h.canvas_box() or {}
        cx, cy = int(box.get("x", 0) + box.get("w", 0) / 2), int(
            box.get("y", 0) + box.get("h", 0) / 2
        )
        print(f"canvas {box.get('w'):g}x{box.get('h'):g} at"
              f" ({box.get('x'):g},{box.get('y'):g})")

        for zoom in ("earth", "sky", "system"):
            h.open(f"/?show=space&spaceZoom={zoom}", wait_for="#spaceTools")
            st = h.state()
            out = h.shot(f"scene_{zoom}", "#spaceStage")
            print(f"  {zoom:7} dist={st.get('dist')} picks={st.get('picks')}"
                  f" on={st.get('layersOn')} -> {out.name if out else 'NO SHOT'}")

        # The wheel has to change distance; if it does not, navigation is dead.
        h.open("/?show=space", wait_for="#spaceTools")
        d0 = h.state().get("dist")
        h.wheel(cx, cy, -400, notches=4)
        d_in = h.state().get("dist")
        h.wheel(cx, cy, 400, notches=4)
        d_out = h.state().get("dist")
        print(f"  wheel: {d0} -> in {d_in} -> out {d_out}")

        # Surface maps must have loaded (13 bodies + extras).
        maps = h.state().get("maps", {})
        ready, total = maps.get("ready", 0), maps.get("total", 0)
        print(f"  maps: {ready}/{total} loaded")

        # Drag has to rotate the camera, not scroll the page.
        b0 = h.state().get("basis")
        h.drag(cx, cy, 160, -60)
        b1 = h.state().get("basis")
        print(f"  drag rotated camera: {b0 != b1}")

        # A layer switch has to reach the canvas.
        h.set_checkbox("planets", True).set_checkbox("orbits", True)
        st = h.state()
        print(f"  after enabling system layers: picks={st.get('picks')}")
        h.shot("scene_all_layers", "#spaceStage")

        # Middle zoom: this is where a planet has to look like a world and not
        # like a coloured pixel, so it gets its own screenshot.
        h.js("() => { Space.state.cam.dist = 0.72; Space.state.dirty = true; }")
        time.sleep(0.35)
        st = h.state()
        print(f"  close     dist={st.get('dist')} picks={st.get('picks')}")
        h.shot("scene_close", "#spaceStage")

        # Frame pacing, measured the way the user feels it: inside the browser's
        # own animation loop while the camera is dragged. Calling Space.draw()
        # from a tight loop instead measures how fast the GPU command queue can
        # be stuffed before Chromium blocks on it — one 400 ms frame showed up
        # that way with 0 ms attributed to every stage of the scene, so it says
        # nothing about what is on screen.
        ms = h.js("""async () => {
          const s = Space.state;
          s.cam.dist = 0.72;
          const run = (drag) => new Promise((res) => {
            const dts = [];
            let prev = 0, i = 0;
            const tick = (t) => {
              if (prev) dts.push(t - prev);
              prev = t;
              if (drag) s.cam.b.fwd[0] += 0.006;
              s.dirty = true;
              if (++i < 70) requestAnimationFrame(tick);
              else {
                dts.shift();               // the first delta has no baseline
                dts.sort((a, b) => a - b);
                res({p50: dts[Math.floor(dts.length / 2)],
                     p95: dts[Math.floor(dts.length * 0.95)],
                     worst: dts[dts.length - 1]});
              }
            };
            requestAnimationFrame(tick);
          });
          await run(false);
          const before = Space.debug().perf;
          const turn = await run(true);
          const after = Space.debug().perf;
          return {turn, spent: {
            sphere: after.sphere - before.sphere,
            glow: after.glow - before.glow,
            globe: after.globe - before.globe,
            stars: after.stars - before.stars}};
        }""")
        if ms:
            g = ms["turn"]
            print(f"  frame turn: p50={g['p50']:.1f}ms p95={g['p95']:.1f}ms"
                  f" worst={g['worst']:.1f}ms")
            d = ms["spent"]
            print(f"  spent in it: sphere={d['sphere']:.0f}ms"
                  f" glow={d['glow']:.0f}ms globe={d['globe']:.0f}ms"
                  f" stars={d['stars']:.0f}ms")
        return report(h, "scene")


def check_interact(headless: bool) -> int:
    """Every control in the toolbar, clicked for real."""
    with Harness(headless=headless) as h:
        h.open("/?show=space", wait_for="#spaceTools")

        names = h.js(
            "() => [...document.querySelectorAll('#spaceTools [data-preset]')]"
            ".map(b => b.textContent)"
        )
        print(f"  presets: {names}")
        for i, name in enumerate(names or []):
            before = len(h.errors)
            h.click(f'#spaceTools [data-preset="{i}"]')
            on = h.state().get("layersOn") or []
            flag = "FAIL" if len(h.errors) > before else "ok"
            print(f"    {flag:4} {name:20} layers on: {len(on)}")

        boxes = h.js(
            "() => [...document.querySelectorAll('#spaceTools input[data-show]')]"
            ".map(c => c.dataset.show)"
        )
        print(f"  layer checkboxes: {len(boxes or [])}")
        for key in boxes or []:
            before = len(h.errors)
            h.set_checkbox(key, False)
            off = key not in (h.state().get("layersOn") or [])
            h.set_checkbox(key, True)
            on = key in (h.state().get("layersOn") or [])
            flag = "FAIL" if (len(h.errors) > before or not (off and on)) else "ok"
            print(f"    {flag:4} {key}")

        # Clicking a body must open the popup: aim at whatever is clickable.
        hit = h.js(
            "() => { const d = window.Space && window.Space.debug"
            " ? window.Space.debug() : null; const p = d && d.pickables;"
            " return p && p.length ? p[0] : null; }"
        )
        if hit:
            # picks are stored in canvas space; the mouse wants page space
            box = h.canvas_box() or {"x": 0, "y": 0}
            h.click_at(box["x"] + hit["x"], box["y"] + hit["y"])
            pop = h.js(
                "() => { const e = document.querySelector('#spacePop');"
                " return e && !e.classList.contains('hidden') ? e.textContent.slice(0,60) : null; }"
            )
            print(f"  popup after click: {pop!r}")
        else:
            print("  popup: nothing clickable found")

        # Help modal: open, check content, close.
        h.click("#spaceHelpBtn")
        body = h.js(
            "() => { const e = document.querySelector('#spaceHelp');"
            " return e && !e.classList.contains('hidden')"
            " ? document.querySelector('#spaceHelpBody').textContent.length : 0; }"
        )
        print(f"  help modal chars: {body}")
        # Whole page: the modal is position:fixed above a backdrop, and asking
        # Playwright for the element itself makes it wait for "stability" of an
        # element it considers invisible.
        h.shot("help_modal")
        h.page.keyboard.press("Escape")
        h.settle()
        closed = h.js(
            "() => document.querySelector('#spaceHelp').classList.contains('hidden')"
        )
        print(f"  help closes on Esc: {closed}")
        return report(h, "interact")


def check_shot(headless: bool, zoom: str, full: bool) -> int:
    with Harness(headless=headless) as h:
        h.open(f"/?show=space&spaceZoom={zoom}", wait_for="#spaceTools")
        out = h.shot(f"single_{zoom}", None if full else "#spaceStage")
        print(f"  {out}")
        return report(h, f"shot {zoom}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Career Lab headless checks")
    ap.add_argument("cmd", choices=["tabs", "scene", "interact", "shot"])
    ap.add_argument("--headed", action="store_true", help="show the browser")
    ap.add_argument("--zoom", default="sky", choices=["earth", "sky", "system"])
    ap.add_argument("--full", action="store_true", help="whole page, not the stage")
    a = ap.parse_args()
    try:
        if a.cmd == "tabs":
            return check_tabs(not a.headed)
        if a.cmd == "scene":
            return check_scene(not a.headed)
        if a.cmd == "interact":
            return check_interact(not a.headed)
        return check_shot(not a.headed, a.zoom, a.full)
    except Exception as e:  # noqa: BLE001 - a harness must report, not traceback
        print(f"HARNESS FAILED: {type(e).__name__}: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
