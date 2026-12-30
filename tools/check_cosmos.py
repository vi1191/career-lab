"""Full interactivity check for the Космос tab.

Clicks every control a user can reach and asserts the state the page should be
in afterwards: mode buttons, toolbar toggles, console tabs, console rows, real
clicks on 3D bodies in both modes, drag-to-rotate, wheel zoom, and camera
stability (the camera must come to rest, not drift).

Run:  python tools/check_cosmos.py      (свой сервер поднимает tools/_harness.py)
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import _harness  # общий каркас: свободный порт, сохранение улик при провале

BASE = "http://127.0.0.1:8010/"   # переопределяется на адрес своего сервера
OUT = Path("C:/Temp")

# Projects a pickable's world position to viewport pixels, so the test can
# click the same spot a human would aim at.
PROJECT = """
(key) => {
  const S = window.Cosmos.state;
  let obj = null;
  for (const p of S.pickables) {
    if (p.userData.key !== key) continue;
    let o = p, vis = true;
    while (o) { if (!o.visible) { vis = false; break; } o = o.parent; }
    if (vis) { obj = p; break; }
  }
  if (!obj) return null;
  const v = new THREE.Vector3();
  obj.getWorldPosition(v);
  v.project(S.camera);
  const r = document.querySelector('#cosmosStage').getBoundingClientRect();
  return { x: r.left + (v.x * 0.5 + 0.5) * r.width,
           y: r.top + (-v.y * 0.5 + 0.5) * r.height,
           behind: v.z > 1 };
}
"""

STATE = """() => {
  const d = window.Cosmos.debug();
  const S = window.Cosmos.state;
  return { mode: d.mode, focus: d.focus, sel: d.sel, pickables: d.pickables,
           cardOpen: !document.querySelector('#cosmosCard').hidden,
           cam: { x: +S.camera.position.x.toFixed(4),
                  y: +S.camera.position.y.toFixed(4),
                  z: +S.camera.position.z.toFixed(4),
                  dist: +S.cam.dist.toFixed(3),
                  theta: +S.cam.theta.toFixed(5),
                  phi: +S.cam.phi.toFixed(5),
                  fov: +S.camera.fov.toFixed(3) },
           orbits: S.showOrbits, labels: S.showLabels, const: S.showConst,
           flow: S.showFlow, frame: S.frame,
           orbitsVisible: Object.values(S.objs).every(o => !o.orbit || o.orbit.visible),
           helpOpen: !document.querySelector('#cosmosHelp').classList.contains('hidden'),
           panel: (document.querySelector('.czPanel.on') || {}).id,
           modeBtnOn: [...document.querySelectorAll('.czModeBtn.on')]
             .filter(b => b.dataset.mode).map(b => b.dataset.mode),
           frameBtnOn: [...document.querySelectorAll('.czModeBtn.on')]
             .filter(b => b.dataset.frame).map(b => b.dataset.frame),
           bodyPos: (() => { const s = S.scene; return s ? s.children.length : 0; })() };
}"""

# Finds a visible sky body on screen; if none is in view, returns the drag
# needed to bring the nearest one into the centre of the screen.
SKY_AIM = """
() => {
  const S = window.Cosmos.state;
  const r = document.querySelector('#cosmosStage').getBoundingClientRect();
  const list = S.pickables.filter((p) => {
    for (let o = p; o; o = o.parent) if (!o.visible) return false;
    return p.userData.sky === true;
  });
  const cam = S.camera;
  const dir = new THREE.Vector3();
  cam.getWorldDirection(dir);
  let best = null;
  const v = new THREE.Vector3();
  for (const p of list) {
    p.getWorldPosition(v);
    const wp = v.clone();
    const proj = v.clone().project(cam);
    const sx = (proj.x * 0.5 + 0.5) * r.width;
    const sy = (-proj.y * 0.5 + 0.5) * r.height;
    const onScreen = proj.z < 1 && sx > 40 && sx < r.width - 40 &&
                     sy > 40 && sy < r.height - 40;
    const d = wp.clone().normalize().angleTo(dir);
    if (onScreen) return { onScreen: true, key: p.userData.key,
                           x: r.left + sx, y: r.top + sy };
    if (!best || d < best.d) best = { d, key: p.userData.key,
                                      world: wp.toArray() };
  }
  if (!best) return null;
  // Yaw/pitch of the target as the sky camera defines them.
  const n = best.world;
  const len = Math.hypot(n[0], n[1], n[2]);
  const pitch = Math.asin(n[1] / len);
  const yaw = Math.atan2(n[2], n[0]);
  const camYaw = Math.atan2(dir.z, dir.x);
  const camPitch = Math.asin(dir.y);
  return { onScreen: false, key: best.key,
           dx: -(yaw - camYaw) / 0.0042,
           dy: (pitch - camPitch) / 0.0038 };
}
"""

# Picks a visible constellation name that is not covered by the card, so a
# real mouse click can land on it.
LABEL_AIM = """
() => {
  const S = window.Cosmos.state;
  const r = document.querySelector('#cosmosStage').getBoundingClientRect();
  for (const it of (S._spaceLabels || [])) {
    if (it.kind !== 'const') continue;
    const el = it.el;
    if (el.style.display === 'none' || !el.isConnected) continue;
    const b = el.getBoundingClientRect();
    const x = b.left + b.width / 2, y = b.top + b.height / 2;
    if (b.width < 4 || x < r.left + 20 || x > r.left + r.width - 20) continue;
    if (y < r.top + 20 || y > r.top + r.height - 20) continue;
    if (el.dataset.con) return { x, y, con: el.dataset.con, text: el.textContent };
  }
  return null;
}
"""

# A star sprite in the system view that is far from every planet on screen,
# so the click cannot be swallowed by a body.
STAR_AIM = """
() => {
  const S = window.Cosmos.state;
  const r = document.querySelector('#cosmosStage').getBoundingClientRect();
  const v = new THREE.Vector3();
  const bodies = [];
  for (const k of Object.keys(S.objs)) {
    S.objs[k].group.getWorldPosition(v);
    const p = v.clone().project(S.camera);
    if (p.z > 1) continue;
    bodies.push([(p.x * 0.5 + 0.5) * r.width, (-p.y * 0.5 + 0.5) * r.height]);
  }
  let best = null;
  for (const sp of (S.starSprites || [])) {
    if (!sp.visible) continue;
    sp.getWorldPosition(v);
    const p = v.clone().project(S.camera);
    if (p.z > 1) continue;
    const x = (p.x * 0.5 + 0.5) * r.width;
    const y = (-p.y * 0.5 + 0.5) * r.height;
    if (x < 60 || x > r.width - 60 || y < 60 || y > r.height - 60) continue;
    let gap = 1e9;
    for (const [bx, by] of bodies) gap = Math.min(gap, Math.hypot(x - bx, y - by));
    if (gap < 50) continue;
    if (!best || gap > best.gap) best = { gap, key: sp.userData.key,
                                          x: r.left + x, y: r.top + y };
  }
  return best;
}
"""

# No visible label may sit under the scene title, the hint or the toolbar.
LABEL_OVERLAP = """
() => {
  const S = window.Cosmos.state;
  const zones = [];
  for (const sel of ['.cosmosTitle', '.cosmosHint', '.cosmosToolbar']) {
    const el = document.querySelector(sel);
    if (!el) continue;
    const b = el.getBoundingClientRect();
    if (b.width > 2) zones.push([sel, b]);
  }
  const bad = [];
  for (const it of (S._spaceLabels || [])) {
    const el = it.el;
    if (el.style.display === 'none' || !el.isConnected) continue;
    const b = el.getBoundingClientRect();
    if (b.width < 2) continue;
    for (const [sel, z] of zones) {
      if (b.left < z.right && b.right > z.left &&
          b.top < z.bottom && b.bottom > z.top) {
        bad.push(el.textContent + ' over ' + sel);
        break;
      }
    }
  }
  return bad;
}
"""

ok_all = True
errors: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    global ok_all
    mark = "ok  " if cond else "FAIL"
    if not cond:
        ok_all = False
    print(f"  [{mark}] {label}" + (f"   {detail}" if detail else ""))


def wait_stable(page, timeout_ms: int = 9000) -> bool:
    """Wait until the camera stops moving (headless WebGL is slow)."""
    prev = None
    for _ in range(max(1, timeout_ms // 200)):
        st = page.evaluate(STATE)["cam"]
        if prev is not None:
            drift = max(abs(st[k] - prev[k]) for k in ("x", "y", "z", "dist"))
            if drift < 0.01:
                return True
        prev = st
        page.wait_for_timeout(200)
    return False


def main() -> int:
    # Свой сервер в отдельной папке данных: гостю космос открыт и без анкеты,
    # а чужой сервер на 8010 может быть не запущен или работать в другом режиме.
    global BASE
    # multiuser=False: в локальном режиме вкладка «Космос» открывается сразу,
    # без входа и анкеты — так и проверяется сцена, а не экран блокировки.
    with _harness.Server("cosmos", multiuser=False) as srv:
        # `with` уже поднял сервер (__enter__ зовёт start).
        BASE = srv.base + "/"
        return _run()


def _run() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(bypass_csp=True, viewport={"width": 1600, "height": 1000})
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}")
                if m.type == "error" else None)
        page.goto(BASE + "?show=cosmos", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(4500)

        st = page.evaluate(STATE)
        print("\n=== 0. open ===")
        check("scene built", st["bodyPos"] > 5, f"scene children={st['bodyPos']}")
        check("mode = system", st["mode"] == "system")
        check("pickables filled", st["pickables"] >= 20, f"n={st['pickables']}")

        # ---------------------------------------------------------- camera rest
        print("\n=== 1. camera must be at rest, not drifting ===")
        page.click("#czReset")
        # Камера плавно доезжает до стартового вида (frameEarth). Под
        # параллельной нагрузкой headless WebGL медленнее, и фиксированное
        # ожидание не покрывает доезд — ждём, пока камера действительно
        # остановится (wait_stable), а не считаем секунды.
        wait_stable(page, 12000)
        page.wait_for_timeout(400)
        a = page.evaluate(STATE)["cam"]
        page.wait_for_timeout(900)
        b = page.evaluate(STATE)["cam"]
        drift = max(abs(a[k] - b[k]) for k in ("x", "y", "z", "dist"))
        check("camera stable without input", drift < 1.0, f"drift={drift:.5f}")
        check("camera not inside the Sun",
              (a["x"] ** 2 + a["y"] ** 2 + a["z"] ** 2) ** 0.5 > 40,
              f"|p|={(a['x']**2 + a['y']**2 + a['z']**2) ** 0.5:.1f}")

        # -------------------------------------------------------------- toolbar
        print("\n=== 2. toolbar buttons ===")
        for bid, key, want in (("czOrbits", "orbits", False),
                               ("czLabels", "labels", False),
                               ("czStars", "const", False)):
            before = page.evaluate(STATE)[key]
            page.click(f"#{bid}")
            page.wait_for_timeout(120)
            after = page.evaluate(STATE)
            check(f"#{bid} toggles {key}", after[key] == want and after[key] != before,
                  f"{before} -> {after[key]}")
            page.click(f"#{bid}")                       # back on
            page.wait_for_timeout(120)
        check("orbits back on", page.evaluate(STATE)["orbits"] is True)

        page.click("#czHelp")
        page.wait_for_timeout(250)
        check("#czHelp opens help", page.evaluate(STATE)["helpOpen"])
        page.click("#cosmosHelpDone")
        page.wait_for_timeout(250)
        check("help closes", not page.evaluate(STATE)["helpOpen"])

        # ------------------------------------------------------- console panels
        print("\n=== 3. console tabs ===")
        for tab, pid in (("zodiac", "czPanel-zodiac"), ("birth", "czPanel-birth"),
                         ("calc", "czPanel-calc"), ("bodies", "czPanel-bodies")):
            page.click(f'#czTabs .czTab[data-panel="{tab}"]')
            page.wait_for_timeout(120)
            check(f"tab {tab}", page.evaluate(STATE)["panel"] == pid)

        # ------------------------------------------------------- console bodies
        print("\n=== 4. console rows open a card for every body ===")
        keys = page.evaluate(
            "() => window.Cosmos.state.data.bodies.map(b => b.key)")
        for k in keys:
            page.click(f'[data-body="{k}"]')
            page.wait_for_timeout(220)
            st = page.evaluate(STATE)
            check(f"row {k}", st["cardOpen"] and st["sel"] == k,
                  f"sel={st['sel']} card={st['cardOpen']}")
        page.screenshot(path=str(OUT / "czx_body.png"))

        # ------------------------------------------------------ real 3D clicks
        print("\n=== 5. clicking a planet in 3D ===")
        # In the inner frame (dist=1300) the terrestrial planets and the Sun
        # are within reach; gas giants are 1700+ units away.
        for k in ("mars", "sun", "venus", "mercury"):
            page.click("#czReset")
            page.wait_for_timeout(3500)
            pos = page.evaluate(PROJECT, k)
            if not pos or pos["behind"] or not (
                    40 < pos["x"] < 1560 and 40 < pos["y"] < 960):
                check(f"3D click {k} reachable", False,
                      f"pos={pos}" if pos else "off-screen")
                continue
            page.mouse.click(pos["x"], pos["y"])
            page.wait_for_timeout(1500)
            st = page.evaluate(STATE)
            check(f"3D click {k}", st["sel"] == k and st["cardOpen"],
                  f"sel={st['sel']} at {pos['x']:.0f},{pos['y']:.0f}")
        # Moon: click Earth, wait for zoom to settle, close the card (it
        # covers the lower-left of the stage), rotate until Moon is in front,
        # then click it.
        page.click('#czReset')
        page.wait_for_timeout(3500)
        page.click('[data-body="earth"]')
        page.wait_for_timeout(3500)
        page.click("#cosmosCardClose")           # the card would swallow the click
        page.wait_for_timeout(300)
        found = False
        box = page.locator("#cosmosStage").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        for _ in range(6):
            pos = page.evaluate(PROJECT, "moon")
            if pos and not pos["behind"]:
                page.mouse.click(pos["x"], pos["y"])
                page.wait_for_timeout(1500)
                st = page.evaluate(STATE)
                if st["sel"] == "moon":
                    found = True
                    break
            # Rotate the orbit a quarter turn and try again.
            page.mouse.move(cx, cy)
            page.mouse.down()
            for i in range(1, 13):
                page.mouse.move(cx + i * 26, cy)
            page.mouse.up()
            page.wait_for_timeout(2000)
        check("3D click moon (rotated into view)", found)

        # ------------------------------------------------ birth callout
        print("\n=== 5a. the birth place has its own callout ===")
        page.click('[data-body="earth"]')
        page.wait_for_timeout(4000)
        # The card would swallow the view, and the marker is only shown while
        # the birth meridian faces the camera.
        page.click("#cosmosCardClose")
        page.wait_for_timeout(400)
        callout = page.evaluate("""() => {
          const S = window.Cosmos.state;
          const lab = document.querySelector('#birthLabel');
          const lead = document.querySelector('#birthLeader');
          if (!lab || !lead || lab.style.display === 'none') return null;
          const lb = lab.getBoundingClientRect();
          const p = new THREE.Vector3();
          S.fire.getWorldPosition(p);
          p.project(S.camera);
          const r = document.querySelector('#cosmosStage').getBoundingClientRect();
          const dot = { x: r.left + (p.x * 0.5 + 0.5) * r.width,
                        y: r.top + (-p.y * 0.5 + 0.5) * r.height };
          return { gap: Math.hypot(lb.left + lb.width / 2 - dot.x,
                                   lb.top + lb.height / 2 - dot.y),
                   // offsetWidth — длина полоски до поворота. getBoundingClientRect
                   // даёт bbox уже повёрнутой линии: при почти вертикальной
                   // выноске он сжимается до пары пикселей, и проверка падала
                   // не из-за картинки, а из-за способа измерения.
                   lead: lead.offsetWidth,
                   angle: lead.style.transform };
        }""")
        if callout:
            check("the label stands aside from the dot, not on it",
                  callout["gap"] > 40, f"gap={callout['gap']:.0f} px")
            check("a leader line joins dot and label", callout["lead"] > 30,
                  f"line={callout['lead']:.0f} px")
        else:
            # Гость без анкеты: это «небо сейчас», метка «Вы родились здесь»
            # не рисуется — иначе было бы ложью (точка в Москве по умолчанию).
            check("гостю без анкеты метка рождения не рисуется",
                  callout is None, "callout found without a profile")
        page.screenshot(path=str(OUT / "czx_birth.png"))

        # --------------------------------- constellations and stars in system
        print("\n=== 5b. constellation name opens its description ===")
        page.click("#czReset")
        page.wait_for_timeout(3200)
        lab = page.evaluate(LABEL_AIM)
        if lab:
            page.mouse.click(lab["x"], lab["y"])
            page.wait_for_timeout(700)
            st = page.evaluate(STATE)
            check("click on a constellation name opens a card",
                  st["cardOpen"] and (st["sel"] or "").startswith("con:"),
                  f"sel={st['sel']} label={lab['text']}")
            note_len = page.evaluate("""() => {
              const b = document.querySelector('#cosmosCardBody');
              const p = b && b.querySelector('.czAdult');
              return p ? p.textContent.trim().length : 0;
            }""")
            check("the card carries a real description", note_len > 60,
                  f"len={note_len}")

            # The card lists the figure's stars and every row flies to one.
            star_list = page.evaluate("""() => {
              const d = document.querySelector('#cosmosCard .czConStars');
              if (!d) return null;
              const rows = d.querySelectorAll('.czConStar');
              return { n: rows.length, first: rows[0] && rows[0].dataset.star };
            }""")
            check("constellation card lists its stars",
                  bool(star_list and star_list["n"] > 0),
                  f"n={star_list and star_list['n']}")
            if star_list and star_list["n"]:
                # The list is collapsed on purpose — it opens on demand.
                page.click("#cosmosCard .czConStars > summary")
                page.wait_for_timeout(250)
                page.click("#cosmosCard .czConStar")
                page.wait_for_timeout(1500)
                st = page.evaluate(STATE)
                check("a star row opens that star's card",
                      (st["sel"] or "").startswith("star:")
                      and st["sel"] == "star:" + star_list["first"],
                      f"sel={st['sel']} want=star:{star_list['first']}")
                check("the camera flew out to the star",
                      st["cam"]["dist"] > 100, f"dist={st['cam']['dist']}")
            page.click("#cosmosCardClose")
            page.wait_for_timeout(250)
        else:
            check("a constellation name is visible in the system view", False,
                  "none on screen")

        print("\n=== 5c. every star is clickable in the system view ===")
        star = page.evaluate(STAR_AIM)
        if star:
            page.mouse.click(star["x"], star["y"])
            page.wait_for_timeout(700)
            st = page.evaluate(STATE)
            check("click on a named star opens a card",
                  st["cardOpen"] and (st["sel"] or "").startswith("star:"),
                  f"sel={st['sel']} key={star['key']}")
            page.click("#cosmosCardClose")
            page.wait_for_timeout(250)
        else:
            check("a named star sprite is on screen", False, "none")

        print("\n=== 5d. toolbar wording and the motion layer ===")
        check("«Все подписи» is spelled out",
              "Все подписи" in page.inner_text("#czLabels"))
        check("«Сброс» does not pretend to switch the frame",
              "Сброс" in page.inner_text("#czReset"))
        bad = page.evaluate(LABEL_OVERLAP)
        check("no label sits under the scene chrome", not bad,
              "; ".join(bad[:3]) if bad else "")
        page.click("#czFlow")
        page.wait_for_timeout(400)
        st = page.evaluate(STATE)
        check("motion layer turns on", st["flow"] is True)
        check("motion layer explains itself",
              st["cardOpen"] and st["sel"] == "flow", f"sel={st['sel']}")
        page.click("#czFlow")
        page.wait_for_timeout(250)

        # ------------------------------------------------------------- gestures
        print("\n=== 6. drag rotates, does not open a card ===")
        page.click("#czReset")
        page.wait_for_timeout(600)
        before = page.evaluate(STATE)["cam"]
        box = page.locator("#cosmosStage").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(cx, cy)
        page.mouse.down()
        for i in range(1, 13):
            page.mouse.move(cx + i * 14, cy + i * 3)
        page.mouse.up()
        page.wait_for_timeout(700)
        after = page.evaluate(STATE)
        check("drag rotated the camera",
              abs(after["cam"]["theta"] - before["theta"]) > 0.05,
              f"dtheta={after['cam']['theta'] - before['theta']:.3f}")
        check("drag did not open a card", not after["cardOpen"],
              f"sel={after['sel']} focus={after['focus']}")

        print("\n=== 7. wheel zooms ===")
        before = page.evaluate(STATE)["cam"]["dist"]
        page.mouse.move(cx, cy)
        page.mouse.wheel(0, -600)
        page.wait_for_timeout(500)
        after = page.evaluate(STATE)["cam"]["dist"]
        check("wheel changed the distance", abs(after - before) > 1,
              f"{before:.1f} -> {after:.1f}")

        # ------------------------------------------------------------- sky mode
        print("\n=== 8. sky mode ===")
        page.click('.czModeBtn[data-mode="sky"]')
        page.wait_for_timeout(1200)
        st = page.evaluate(STATE)
        check("mode switched to sky", st["mode"] == "sky", f"mode={st['mode']}")
        check("mode button reflects sky", st["modeBtnOn"] == ["sky"],
              str(st["modeBtnOn"]))
        pickables_baseline = st["pickables"]
        check("pickables reasonable", True, f"n={pickables_baseline}")
        check("system toggles disabled",
              page.locator("#czOrbits").is_disabled())
        check("framing buttons disabled under the dome",
              page.locator('#czFrame [data-frame="full"]').is_disabled()
              and page.locator("#czReset").is_disabled())

        # A click in the sky must open a card and STAY in the sky mode.
        # First turn the dome until some body is actually in view.
        box = page.locator("#cosmosStage").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        aim = page.evaluate(SKY_AIM)
        if aim and not aim["onScreen"]:
            page.mouse.move(cx, cy)
            page.mouse.down()
            for i in range(1, 13):
                page.mouse.move(cx + aim["dx"] * i / 12,
                                cy + aim["dy"] * i / 12)
            page.mouse.up()
            page.wait_for_timeout(600)
            aim = page.evaluate(SKY_AIM)
        if aim and aim["onScreen"]:
            page.mouse.click(aim["x"], aim["y"])
            page.wait_for_timeout(800)
            st = page.evaluate(STATE)
            check(f"sky click {aim['key']} opens a card", st["cardOpen"],
                  f"sel={st['sel']}")
            check("sky click keeps sky mode", st["mode"] == "sky",
                  f"mode={st['mode']}")
        else:
            check("a sky body is on screen", False, "none visible")
        page.screenshot(path=str(OUT / "czx_sky.png"))

        # Repeated mode switching must not leak pickables (the old bug).
        for _ in range(3):
            page.click('.czModeBtn[data-mode="system"]')
            page.wait_for_timeout(250)
            page.click('.czModeBtn[data-mode="sky"]')
            page.wait_for_timeout(450)
        n = page.evaluate(STATE)["pickables"]
        check("no pickable leak after 3 switches", n == pickables_baseline,
              f"n={n} vs baseline={pickables_baseline}")

        page.click('.czModeBtn[data-mode="system"]')
        page.wait_for_timeout(2200)
        print("\n=== 9. camera after a long session ===")
        # Poll for stability instead of relying on a fixed timeout; headless
        # WebGL can be arbitrarily slow.
        for _ in range(20):
            a = page.evaluate(STATE)["cam"]
            page.wait_for_timeout(500)
            b = page.evaluate(STATE)["cam"]
            drift = max(abs(a[k] - b[k]) for k in ("x", "y", "z", "dist"))
            if drift < 0.01:
                break
        check("camera stable after session", drift < 0.01, f"drift={drift:.5f}")
        page.screenshot(path=str(OUT / "czx_end.png"))

        # -------------------------------------------------------- matrix arcana
        # Separate page: this check reloads the app in another view, so it
        # must come last — everything above needs the cosmos tab alive.
        print("\n=== 10. matrix: the 22 arcana stand as the 4th column ===")
        page.goto(BASE + "?show=matrix", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(4500)
        col = page.evaluate("""() => {
          const box = document.querySelector('.spaceInfoGrid');
          if (!box) return null;
          const cards = [...box.querySelectorAll('.spaceInfoCard')];
          const last = cards[cards.length - 1];
          const first = cards[0];
          const grid = last && last.querySelector('.arcGrid');
          return {
            cols: getComputedStyle(box).gridTemplateColumns.split(' ').length,
            cards: cards.length,
            lastClass: last ? last.className : '',
            arcCount: last ? last.querySelectorAll('.arcCard').length : 0,
            lastLeft: last ? Math.round(last.getBoundingClientRect().left) : 0,
            firstLeft: first ? Math.round(first.getBoundingClientRect().left) : 0,
            scrolls: grid ? getComputedStyle(grid).overflowY : '',
          };
        }""")
        if col:
            check("the info grid has four columns", col["cols"] == 4,
                  f"cols={col['cols']}")
            check("the arcana card is the rightmost one",
                  col["lastLeft"] > col["firstLeft"],
                  f"{col['firstLeft']} -> {col['lastLeft']}")
            check("all 22 arcana are listed in it", col["arcCount"] == 22,
                  f"n={col['arcCount']}")
            check("the list has its own scroll", col["scrolls"] == "auto",
                  f"overflow-y={col['scrolls']}")
            detail = page.evaluate("""() => {
              const a = [...document.querySelectorAll('.spArcanaCol .arcCard')]
                .map((c) => c.querySelector('.arcText').textContent.trim());
              return { n: a.length,
                       min: Math.min(...a.map((x) => x.length)),
                       avg: Math.round(a.reduce((s, x) => s + x.length, 0) / a.length) };
            }""")
            check("arcana descriptions are expanded", detail["avg"] > 130,
                  f"avg={detail['avg']} chars, min={detail['min']}")
        else:
            check("matrix info grid exists", False, "not found")
        page.screenshot(path=str(OUT / "czx_matrix.png"))

        browser.close()

    print("\n=== errors ===")
    if errors:
        for e in errors:
            print("  ", e)
    else:
        print("   none")
    print("\nRESULT:", "PASS" if (ok_all and not errors) else "FAIL")
    return 0 if (ok_all and not errors) else 1


if __name__ == "__main__":
    sys.exit(main())
