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
    python tools/check.py matrix               the wheel: sectors, selection, cost
    python tools/check.py interact             toolbar, sector click, idle redraw
    python tools/check.py children             10 kids: formula, server, wheel, bars
    python tools/check.py tabs --headed        watch it in a real window
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request as request
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Error as PWError, Page, sync_playwright

# Консоль Windows по умолчанию cp1251: кириллица и эмодзи в отчёте роняли
# набор с UnicodeEncodeError раньше, чем он доходил до конца. Оба потока —
# на UTF-8. То же делает `tools/_harness.py` для остальных наборов.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHOTS = HERE / "shots"
# Свой порт и своя папка данных: проверка не должна зависеть от того, что
# уже запущено на 8010. Раньше, если рядом стоял мультипользовательский
# сервер, все вкладки после «Профиля» показывали пустой экран — тест ловил
# не ошибку приложения, а чужой режим.
PORT = 8012
BASE = f"http://127.0.0.1:{PORT}"

# The app reads these before first paint; without them every run starts on the
# default profile and with the first-visit overlay covering the canvas.
SEED = {
    "careerlab.profile": "aleksey-1989-11-18",
}
# Вкладки приложения. «Тесты» здесь нет: прохождение переехало в «Портрет»,
# вкладки с таким именем больше нет — ?show=tests возвращает «Профиль».
VIEWS = ["profile", "portrait", "professions", "people", "matrix", "cosmos"]

_DATA_DIR: Path | None = None


# ------------------------------------------------------------------ server


def port_open(port: int = PORT) -> bool:
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _seed_data() -> Path:
    """Копия анкет во временной папке: проверка не трогает рабочую базу."""
    global _DATA_DIR
    if _DATA_DIR and Path(_DATA_DIR).exists():
        return Path(_DATA_DIR)
    d = Path(tempfile.mkdtemp(prefix="careerlab_check_"))
    for name in ("profiles", "index.json"):
        src = ROOT / "data" / name
        if not src.exists():
            continue
        dst = d / name
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    _DATA_DIR = d
    return d


def ensure_server(logfile: Path | None = None) -> subprocess.Popen | None:
    """Start the app on our own port with a copy of the data.

    The real app opens a browser tab on start; for checks that is noise, so we
    launch the same module with the browser step skipped via env.
    """
    if port_open():
        return None
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(logfile or (HERE / "server.log"), "a", encoding="utf-8")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=str(_seed_data()),
               PYTHONIOENCODING="utf-8")
    # Локальный режим: иначе гость не видит анкет и вкладки пустые.
    env.pop("KL_MULTIUSER", None)
    proc = subprocess.Popen(
        [str(py), str(ROOT / "app.py"), "--no-browser"],
        cwd=str(ROOT),
        env=env,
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
        ).new_context(bypass_csp=True, viewport=self.viewport, device_scale_factor=1)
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

    def use_profile(self, pid: str) -> "Harness":
        """Open the app as another profile.

        The seed init script runs on every navigation, so setting localStorage
        from the page would be undone on the next goto. A second init script is
        added after it and therefore wins.
        """
        assert self._ctx
        self._ctx.add_init_script(
            "localStorage.setItem('careerlab.profile', %s);" % json.dumps(pid)
        )
        return self

    def open(self, path: str = "/", *, wait_for: str | None = None) -> "Harness":
        assert self.page
        self.page.goto(BASE + path, wait_until="load", timeout=30_000)
        # Страница «Космос» крутит 3D на всех ядрах: в headless Chrome поток
        # отрисовки не успевает разослать DevTools-события о завершении
        # запросов, и networkidle не наступает НИКОГДА — даже для запросов,
        # которые сервер закрыл миллисекундой раньше. Для этой вкладки ждём
        # DOM, а готовность сцены проверяем ожиданием элемента.
        if "show=cosmos" in path:
            self.page.wait_for_load_state("domcontentloaded", timeout=30_000)
        else:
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

    # -- inspection

    def js(self, expr: str) -> Any:
        assert self.page
        return self.page.evaluate(expr)

    def state(self) -> dict[str, Any]:
        """Read the live wheel through Matrix.debug(), not through the DOM."""
        return self.js(
            "() => window.Matrix && window.Matrix.debug ? window.Matrix.debug() : null"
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
            # Console errors alone are not enough: clicking a tab that no longer
            # exists throws nothing and shows the previous view, so the row used
            # to print "ok" while the tab was gone. The visible view has to be
            # the one that was asked for.
            bad = len(h.errors) > before or title != f"view-{view}"
            status = "FAIL" if bad else "ok"
            print(f"  {status:4}  {view:12} -> {title} ({nodes} nodes)")
            if bad:
                if title != f"view-{view}":
                    h.errors.append(f"?show={view} showed {title}")
                code = 1
        code |= report(h, "tabs")
    return code


def check_matrix(headless: bool) -> int:
    """The wheel: what it draws, what it reports about itself, what it costs."""
    with Harness(headless=headless) as h:
        h.open("/?show=matrix", wait_for="#spaceTools")
        box = h.canvas_box() or {}
        print(f"canvas {box.get('w'):g}x{box.get('h'):g} at"
              f" ({box.get('x'):g},{box.get('y'):g})")

        # A screenshot of an empty canvas proves nothing, so wait for sectors.
        st: dict[str, Any] = {}
        for _ in range(40):
            st = h.state()
            if st.get("ready"):
                break
            time.sleep(0.25)
        print(f"  ready={st.get('ready')} arcana={st.get('arcana')}"
              f" points={st.get('points')}"
              f" sectors={len(st.get('sectors') or [])}"
              f" steps={st.get('steps')}")
        out = h.shot("matrix_full", "#spaceStage")
        print(f"  shot -> {out.name if out else 'NO SHOT'}")

        # The header has to describe the wheel the way the code computes it.
        hud = h.js("() => document.querySelector('#spaceHud').textContent") or ""
        print(f"  hud: {hud!r}")

        # Clicking a sector is the only way to read a card, so the hit test has
        # to agree with what was drawn. debug() reports the drawn positions.
        sectors = st.get("sectors") or []
        if sectors:
            s0 = sectors[0]
            h.click_at(box.get("x", 0) + s0["x"], box.get("y", 0) + s0["y"])
            st2 = h.state()
            info = h.js(
                "() => { const e = document.querySelector('#spaceInfo');"
                " return e && !e.classList.contains('hidden')"
                " ? e.textContent.slice(0, 70) : null; }"
            )
            print(f"  click sector {s0['arc']}: selected={st2.get('selected')}"
                  f" info={info!r}")
            if st2.get("selected") != s0["arc"]:
                h.errors.append(
                    f"click on the drawn position of arcana {s0['arc']} "
                    f"selected {st2.get('selected')}"
                )
        else:
            h.errors.append("debug() reported no sectors to click")

        h.click("#spaceReset")
        h.settle()
        print(f"  after reset: selected={h.state().get('selected')}")

        # Frame cost, measured the way the user feels it: inside the browser's
        # own animation loop. Calling draw() from a tight loop instead measures
        # how fast the GPU command queue can be stuffed before Chromium blocks
        # on it — that is how one frame once read 400 ms while every stage of
        # the scene reported 0 ms.
        ms = h.js("""async () => {
          const run = () => new Promise((res) => {
            const dts = [];
            let prev = 0, i = 0;
            const tick = (t) => {
              if (prev) dts.push(t - prev);
              prev = t;
              Matrix.state.dirty = true;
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
          return run();
        }""")
        if ms:
            print(f"  redraw every frame: p50={ms['p50']:.1f}ms p95={ms['p95']:.1f}ms"
                  f" worst={ms['worst']:.1f}ms")
        return report(h, "matrix")


def check_interact(headless: bool) -> int:
    """Every control the wheel offers, clicked for real."""
    with Harness(headless=headless) as h:
        h.open("/?show=matrix", wait_for="#spaceTools")
        st = h.state()
        for _ in range(40):
            if st.get("ready"):
                break
            time.sleep(0.25)
            st = h.state()

        names = h.js(
            "() => [...document.querySelectorAll('#spaceTools button')]"
            ".map(b => b.textContent.trim())"
        )
        print(f"  toolbar: {names}")

        # A click has to land on the sector it was aimed at, and every sector
        # the wheel drew is clickable whether or not a point sits in it.
        box = h.canvas_box() or {"x": 0, "y": 0}
        for s0 in (st.get("sectors") or [])[::5]:
            before = len(h.errors)
            h.click_at(box["x"] + s0["x"], box["y"] + s0["y"])
            got = h.state().get("selected")
            info = h.js(
                "() => { const e = document.querySelector('#spaceInfo');"
                " return e && !e.classList.contains('hidden')"
                " ? e.textContent.slice(0, 48) : null; }"
            )
            flag = "FAIL" if (len(h.errors) > before or got != s0["arc"]) else "ok"
            print(f"    {flag:4} arcana {s0['arc']:2} -> selected={got} {info!r}")

        h.click("#spaceReset")
        h.settle()
        sel = h.state().get("selected")
        print(f"  reset clears selection: {sel is None} (got {sel})")
        if sel is not None:
            h.errors.append(f"reset left selection={sel}")

        # The wheel is a still picture: left alone, it must not redraw itself.
        d0 = h.state().get("draws")
        time.sleep(1.0)
        d1 = h.state().get("draws")
        if d0 is None or d1 is None:
            h.errors.append(f"debug() stopped reporting 'draws' ({d0} -> {d1})")
        else:
            print(f"  redraws while idle: {d1 - d0} (draws {d0} -> {d1})")
            if d1 != d0:
                h.errors.append(f"idle wheel redrew {d1 - d0} times in one second")

        # Help modal: open, check content, close.
        h.click("#spaceHelpBtn")
        body = h.js(
            "() => { const e = document.querySelector('#spaceHelp');"
            " return e && !e.classList.contains('hidden')"
            " ? document.querySelector('#spaceHelpBody').textContent.length : 0; }"
        )
        print(f"  help modal chars: {body}")
        if not body:
            h.errors.append("help modal opened empty")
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


# ------------------------------------------------------------------ children
#
# Ten children — the ages the app is actually used for. Chosen so the fold rule
# is exercised from every side: a day above 22 (26, 23, 29, 30, 31), a leap
# day, months that fold (11, 12), births at 00:05 and 23:15, and cities from
# Kaliningrad to Vladivostok. Coordinates and UTC offsets are passed in, so the
# check never reaches the network and never asks Nominatim about a city.
CHILDREN = [
    # name,      date,        time,   place,             lat,      lon, utc, gender
    ("Артём",   "2015-03-04", "07:40", "Москва",          55.7558, 37.6173, 3, "male"),
    ("София",   "2013-11-26", "23:15", "Санкт-Петербург", 59.9369, 30.3133, 3, "female"),
    ("Марк",    "2020-02-29", "00:05", "Казань",          55.7964, 49.1085, 3, "male"),
    ("Вера",    "2011-09-30", "12:00", "Новосибирск",     55.0084, 82.9357, 7, "female"),
    ("Тимофей", "2009-12-31", "03:30", "Екатеринбург",    56.8389, 60.6057, 5, "male"),
    ("Полина",  "2018-07-08", "18:20", "Калининград",     54.7104, 20.4687, 2, "female"),
    ("Иван",    "2008-01-23", "09:10", "Нижний Новгород", 56.2965, 43.9361, 4, "male"),
    ("Алиса",   "2016-05-22", "14:45", "Самара",          53.1959, 50.1000, 4, "female"),
    ("Глеб",    "2012-10-11", "21:50", "Ростов-на-Дону",  47.2357, 39.7015, 3, "male"),
    ("Ульяна",  "2019-06-17", "06:25", "Владивосток",     43.1155, 131.8855, 10, "female"),
]


def fold(n: int) -> int:
    """The rule as the README states it, written out here on purpose.

    Re-implementing it instead of importing core.birth is the point: if the
    server, the wheel and this function ever disagree, one of the three is
    wrong and the check says so. A mistake in the rule itself would of course
    agree with itself everywhere — that part is settled by the README and the
    worked example, not by this file.
    """
    n = abs(int(n))
    while n > 22:
        n = sum(int(c) for c in str(n))
    return n or 22


def expect_matrix(y: int, m: int, d: int) -> dict[str, Any]:
    """Every matrix number for a birth date, from the ten formulas."""
    day, month, year = fold(d), fold(m), fold(y)
    karma = fold(day + month + year)
    center = fold(day + month + year + karma)
    comfort = fold(day + month + year + karma + center)
    career = fold(day + year)
    money = fold(fold(month + year) + center)
    father_male = fold(day + month)
    return {
        "day": day, "month": month, "year": year, "karma": karma,
        "center": center, "comfort": comfort, "career": career, "money": money,
        "talents": [day, fold(day + comfort)],
        "ancestral": {
            "father_male": father_male,
            "mother_male": fold(money + center),
            "father_female": money,
            "mother_female": fold(father_male + center),
        },
    }


def api(method: str, path: str, body: dict | None = None) -> Any:
    """One call to the local server, no third-party HTTP client."""
    data = None
    req = request.Request(BASE + path, method=method)
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        req.add_header("Content-Type", "application/json")
    with request.urlopen(req, data, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def check_step(step: dict, raw: dict) -> str | None:
    """Verify one 'how it is computed' line against its own arithmetic.

    A step reads "день + месяц + год = 18 + 11 + 9 = 38" with the fold chain
    "38 → 3+8 = 11" and the value 11. Four things have to hold: the sum printed
    in the expression really adds up, every arrow really sums the digits of the
    number before it, the chain ends at the value shown, and that value is the
    number the wheel was drawn from.
    """
    key, value = step.get("key"), step.get("value")
    expr, chain = str(step.get("expression") or ""), str(step.get("fold") or "")

    # "совпадает с точкой «Деньги»" — no arithmetic of its own, but the value
    # still has to be the value of the point it says it repeats.
    nums = re.findall(r"\d+", expr)
    if not nums:
        other = re.search(r"«(.+?)»", expr)
        want = {"Деньги": raw.get("money"), "Центр": raw.get("center")}.get(
            other.group(1) if other else "")
        if want is None or value != want:
            return f"{key}: «{expr}» but value={value}, point says {want}"
        return None

    # Every "a + b = N" written in the expression has to be true as written.
    sums = re.findall(r"(\d+(?:\s*\+\s*\d+)+)\s*=\s*(\d+)", expr)
    for add, result in sums:
        addends = [int(x) for x in re.findall(r"\d+", add)]
        if sum(addends) != int(result):
            return f"{key}: «{expr}» — {addends} is not {result}"
    if sums:
        source = int(sums[-1][1])
    else:
        source = int(nums[-1])

    # Each "→" segment is "<digits> = <sum>"; the first one is the bare number.
    prev = None
    for part in chain.split("→"):
        found = [int(x) for x in re.findall(r"\d+", part)]
        if not found:
            return f"{key}: empty fold segment in «{chain}»"
        head, tail = found[:-1], found[-1]
        if head and head != [int(c) for c in str(prev)]:
            return f"{key}: «{part.strip()}» does not add the digits of {prev}"
        if head and sum(head) != tail:
            return f"{key}: {'+'.join(map(str, head))} is not {tail}"
        if prev is not None and prev <= 22:
            return f"{key}: folds {prev}, which is already a card"
        prev = tail
    if prev != value:
        return f"{key}: chain «{chain}» ends at {prev}, value says {value}"
    if value != fold(source):
        return f"{key}: fold({source}) = {fold(source)}, value says {value}"

    # and the value has to be the number the wheel is drawn from
    flat = dict(raw)
    flat.update(raw.get("ancestral") or {})
    if isinstance(raw.get("talents"), list):
        flat["talent0"] = raw["talents"][0]
        flat["talent1"] = raw["talents"][1]
    base = key.split("_")[0] if key.startswith("talent") else key
    if base in flat and flat[base] != value:
        return f"{key}: step says {value}, matrix.raw says {flat[base]}"
    return None


def check_children(headless: bool = True) -> int:
    """Ten children through the whole chain: formula, server, wheel, bars.

    Nothing here imports the calculation modules. The expected numbers are
    recomputed from the rule the README states and compared against what the
    API returns, what the step-by-step panel claims, and which sectors the
    canvas lights up.
    """
    errors: list[str] = []
    created: list[str] = []
    made: list[tuple[str, str, str]] = []
    # The API part runs before any browser exists, so the server has to be
    # raised here rather than by Harness.__enter__.
    server = ensure_server()
    print(f"{'ребёнок':9} {'дата':11} {'возраст':7} матрица  шаги  "
          f"профессии (min..max)")
    try:
        for name, iso, hhmm, place, lat, lon, utc, gender in CHILDREN:
            y, m, d = (int(x) for x in iso.split("-"))
            want = expect_matrix(y, m, d)

            prof = api("POST", "/api/profiles", {
                "name": name, "date": iso, "time": hhmm, "place": place,
                "lat": lat, "lon": lon, "utc": utc, "gender": gender,
            })
            pid = prof.get("id") or ""
            created.append(pid)
            made.append((name, iso, pid))

            sc = api("GET", f"/api/profiles/{pid}/space")
            raw = (sc.get("matrix") or {}).get("raw") or {}

            bad = [f"{k}: server {raw.get(k)!r}, expected {v!r}"
                   for k, v in want.items() if raw.get(k) != v]
            # the wheel and the panel must be built from the same numbers
            if (sc.get("profile") or {}).get("date") != iso:
                bad.append(f"space.profile.date = {sc.get('profile', {}).get('date')}")

            step_bad = [msg for msg in (check_step(s, raw)
                                        for s in sc.get("matrix_steps") or [])
                        if msg]

            # Весь каталог, а не срез: разброс ниже меряется от последней
            # строки списка, и при limit=700 низ отрезался на середине —
            # у одного ребёнка получалось 48..84 при реальных 7..84, и
            # порог ловил не шкалу, а обрезку.
            match = api("GET", f"/api/professions/match?profile={pid}&limit=1300")
            scores = [x["score"] for x in match.get("matches") or []]
            total = match.get("total")
            prof_bad: list[str] = []
            if len(scores) < 100:
                prof_bad.append(f"only {len(scores)} of {total} professions came back")
            if scores != sorted(scores, reverse=True):
                prof_bad.append("scores not sorted")
            if scores and scores[0] <= scores[-1]:
                prof_bad.append(f"flat scores {scores[0]}")
            # Шкала должна что-то различать. Раньше у всех профессий было
            # 58..85 %, то есть «подходит всё»: минимум не опускался ниже 60.
            # Теперь сравнение идёт с усреднённым профилем каталога, и низ
            # обязан быть заметно ниже верха.
            if scores and scores[0] - scores[-1] < 40:
                prof_bad.append(f"too narrow {scores[-1]}..{scores[0]}")
            if scores and scores[-1] >= 60:
                prof_bad.append(f"bottom never below 60 ({scores[-1]})")

            age = (date.today() - date(y, m, d)).days // 365
            flag = "" if not (bad or step_bad or prof_bad) else "  FAIL"
            print(f"{name:9} {iso} {age:>4} г   "
                  f"{'ok' if not bad else 'ОШИБКА':7} {len(step_bad):>4}  "
                  f"{len(scores):>3} проф  {min(scores):>3}..{max(scores):>3}"
                  f"{flag}")
            for line in bad + step_bad + prof_bad:
                errors.append(f"{name}: {line}")

        # The wheel has to light up exactly the arcana the arithmetic produced,
        # and the professions tab has to draw bars that match their numbers.
        with Harness(headless=headless) as h:
            for name, iso, pid in made:
                h.use_profile(pid)
                h.open("/?show=matrix", wait_for="#spaceTools")
                st = h.state()
                for _ in range(30):
                    if st.get("ready"):
                        break
                    time.sleep(0.25)
                    st = h.state()
                expected = expect_matrix(*map(int, iso.split("-")))
                want = set()
                for v in expected.values():
                    if isinstance(v, list):
                        want.update(x for x in v if isinstance(x, int))
                    elif isinstance(v, dict):
                        want.update(x for x in v.values() if isinstance(x, int))
                    else:
                        want.add(v)
                active = set(st.get("active") or [])
                if active != want:
                    errors.append(f"{name}: wheel lights {sorted(active)}, "
                                  f"the numbers say {sorted(want)}")
                else:
                    print(f"  wheel {name:9} lights {len(active)} of 22 sectors"
                          f"  {sorted(active)}")

            # Bar widths: the strip has to be as long as the percent it labels.
            name, iso, pid = made[0]
            h.use_profile(pid)
            h.open("/?show=professions", wait_for="#profTop .profMatch")
            bars = h.js("""
            () => {
              const cards = [...document.querySelectorAll('.profMatch')];
              const bad = [];
              let lowest = null;
              for (const c of cards) {
                // Числа в списке нет (П9 — словесная метка), но процент есть
                // в подсказке карточки: полоса обязана быть его длиной.
                const m = /: (\\d+) %/.exec(c.getAttribute('title') || '');
                const score = m ? parseInt(m[1]) : null;
                const bar = parseFloat(c.querySelector('.profBar i').style.width);
                if (score === null || Math.abs(score - bar) > 0.5) bad.push({score, bar});
                if (score !== null && (lowest === null || score < lowest)) lowest = score;
              }
              return {total: cards.length, bad, lowest};
            }""")
            print(f"  profession bars: {bars['total']} cards, "
                  f"weakest {bars['lowest']}%, "
                  f"{len(bars.get('bad') or [])} not matching their number")
            for bb in (bars.get("bad") or [])[:5]:
                errors.append(f"profession bar says {bb['bar']}%, label says "
                              f"{bb['score']}%")

            # Карточка профессии: соседние профессии с навыками в дереве
            # роста (дерево грузится лениво, по раскрытию <details>).
            # Уровня входа (Job Zone) в карточке нет — это не наша мера (П15).
            h.click(".profMatch")
            # Карточка грузится лениво: заголовок и «загружаю детали…»
            # появляются сразу, дерево — после ответа /api/professions/compare.
            h.page.wait_for_selector("#profModalBody .profTree", timeout=15_000)
            h.click("#profModalBody .profTree > summary")
            h.page.wait_for_selector("#profModalBody .ptreeChip", timeout=15_000)
            h.settle()
            modal = h.js("""
            () => {
              const body = document.querySelector('#profModalBody');
              const caps = [...body.querySelectorAll('.ptreeCap')].map((c) => c.textContent.trim());
              const chips = [...body.querySelectorAll('.ptreeChip')].map((c) => c.textContent.trim());
              return {
                name: (body.querySelector('.profModalTitle') || {}).textContent || '',
                meta: [...body.querySelectorAll('.profModalMeta .chip')].map((c) => c.textContent.trim()),
                caps,
                chips,
                barePercent: chips.some((c) => /(^|\\s)(0%|undefined|NaN)/.test(c)),
              };
            }""")
            print(f"  profession card: {modal['name']}, groups {modal['caps']}")
            joined = " ".join(modal["meta"])
            if any(word in joined for word in
                       ("подготовки", "учёбы", "образования", "лицензией")):
                errors.append(f"profession card still shows entry level: {modal['meta']}")
            if modal["barePercent"]:
                errors.append(f"growth tree shows a bare 0%/undefined on a chip: {modal['chips'][:3]}")
            if not modal["caps"]:
                errors.append("growth tree has no groups (neighbours, skills)")

        return report_errors(errors, "children")
    finally:
        for pid in created:
            try:
                api("DELETE", f"/api/profiles/{pid}")
            except Exception as e:  # noqa: BLE001 - cleanup must not mask results
                print(f"  cleanup {pid}: {e}")
        if server:
            server.terminate()


def report_errors(errors: list[str], title: str) -> int:
    print(f"\n=== {title} ===")
    for e in errors:
        print(f"  ! {e}")
    if errors:
        print(f"{len(errors)} problems")
        return 1
    print("clean")
    return 0


def check_speed(headless: bool = True) -> int:
    """Speed budget for the API the profile tab hammers.

    The portrait and typology are cached by (profile, updated_at, version),
    so the second call must be visibly cheaper than the first. The budget is
    generous on purpose: it catches a regression (a cache that stopped
    working, a formula that became quadratic), not micro-differences.
    """
    first_budget = 1500  # ms, cold: profile + portrait built from scratch
    repeat_budget = 400  # ms, warm: served from the in-memory cache
    code = 0
    with Harness(headless=headless) as h:
        try:
            pid = (api("GET", "/api/profiles") or [{}])[0].get("id") or ""
        except Exception:
            pid = ""
        if not pid:
            # No saved profile in this data dir: seed nothing, just report.
            print("  skip  speed: no profile")
            return 0
        for name, path, budget in (
            ("portrait (cold)", f"/api/profiles/{pid}/portrait?tests=1",
             first_budget),
            ("portrait (warm)", f"/api/profiles/{pid}/portrait?tests=1",
             repeat_budget),
            ("typology (cold)", f"/api/profiles/{pid}/typology", first_budget),
            ("typology (warm)", f"/api/profiles/{pid}/typology", repeat_budget),
            # Космос: эфемериды на дату — самый тяжёлый расчёт вкладки.
            # Холодный считается с нуля, тёплый берётся из кэша.
            ("cosmos (cold)", f"/api/cosmos?profile={pid}", first_budget),
            ("cosmos (warm)", f"/api/cosmos?profile={pid}", repeat_budget),
        ):
            started = time.time()
            api("GET", path)
            ms = (time.time() - started) * 1000
            bad = ms > budget
            print(f"  {'FAIL' if bad else 'ok':4}  {name:16} {ms:7.0f} ms"
                  f"  (бюджет {budget} ms)")
            if bad:
                h.errors.append(f"{name}: {ms:.0f} ms > {budget} ms")
                code = 1

        # ETag: повторный запрос с If-None-Match обязан получить 304.
        # Иначе «кэш» просто держит ответ в памяти, а тело всё равно едет
        # по сети — выигрыша нет.
        path = f"/api/profiles/{pid}/portrait?tests=1"
        with request.urlopen(request.Request(BASE + path), timeout=30) as r:
            etag = r.headers.get("ETag") or ""
        got = 200
        if etag:
            try:
                with request.urlopen(request.Request(
                        BASE + path,
                        headers={"If-None-Match": etag}), timeout=30) as r2:
                    got = r2.status
            except request.HTTPError as exc:
                got = exc.code
        print(f"  {'ok' if got == 304 else 'FAIL':4}  etag 304"
              f"  (получено {got}, etag {etag or 'нет'})")
        if got != 304:
            h.errors.append(f"etag: ожидали 304, получили {got}")
            code = 1
        code |= report(h, "speed")
    return code


def main() -> int:
    ap = argparse.ArgumentParser(description="Career Lab headless checks")
    ap.add_argument("cmd",
                    choices=["tabs", "matrix", "interact", "children", "speed"])
    ap.add_argument("--headed", action="store_true", help="show the browser")
    a = ap.parse_args()
    try:
        if a.cmd == "tabs":
            return check_tabs(not a.headed)
        if a.cmd == "matrix":
            return check_matrix(not a.headed)
        if a.cmd == "children":
            return check_children(not a.headed)
        if a.cmd == "speed":
            return check_speed(not a.headed)
        return check_interact(not a.headed)
    except Exception as e:  # noqa: BLE001 - a harness must report, not traceback
        print(f"HARNESS FAILED: {type(e).__name__}: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
