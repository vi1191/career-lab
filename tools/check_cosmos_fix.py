"""Проверка правок вкладки «Космос».

Что проверяется:
  * страница открывается без ошибок в консоли;
  * метка «вы родились здесь» меньше половины видимого диаметра Земли;
  * названия звёзд и созвездий не рисуются поверх диска планеты;
  * слой «Движение» включается, строит следы по настоящим орбитам и
    уводит камеру так, чтобы пружинки помещались в кадр;
  * карточка закрывается крестиком и после прокрутки крестик на месте.

Запуск:  .venv\\Scripts\\python.exe tools\\check_cosmos_fix.py
Сервер поднимается сам на 8019 в отдельной папке данных.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request as request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"
DATA = ROOT / "_check_cosmos_data"
SHOTS = ROOT / "tools" / "shots"

FAILED: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    mark = "ok  " if cond else "FAIL"
    print(f"  {mark}  {label}" + (f": {detail}" if detail else ""))
    if not cond:
        FAILED.append(label)


def wait_up(timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with request.urlopen(BASE + "/api/auth/me", timeout=1.5) as r:
                r.read()
                return True
        except Exception:
            time.sleep(0.25)
    return False


STATE = """() => {
  const S = window.Cosmos.state;
  const out = {ok: true};
  const earth = S.objs && S.objs.earth;
  out.hasFire = !!S.fire;
  out.earthRadius = earth ? earth.radius : null;
  out.fireScale = S.fire ? +S.fire.scale.x.toFixed(4) : null;
  out.fireRatio = (S.fire && earth) ? +(S.fire.scale.x / earth.radius).toFixed(3) : null;
  out.flowVisible = !!(S.flowGroup && S.flowGroup.visible);
  out.flowChildren = S.flowGroup ? S.flowGroup.children.length : 0;
  out.flowHasRunner = !!S.flowMarker;
  out.flowEarthPoints = S.flowEarthPts ? S.flowEarthPts.length : 0;
  out.flowTube = S.flowGroup
    ? S.flowGroup.children.filter((o) => o.geometry && o.geometry.type === "TubeGeometry").length
    : 0;
  out.camDist = +S.camera.position.distanceTo(new THREE.Vector3(0,0,0)).toFixed(0);
  out.nightSide = !!S.nightSide;
  return out;
}"""

# Сколько подписей звёзд/созвездий попадает внутрь видимого диска планеты.
OVERLAP = """() => {
  const S = window.Cosmos.state;
  const stage = document.querySelector('#cosmosStage');
  const w = stage.clientWidth, h = stage.clientHeight;
  const tanHalf = Math.tan(S.camera.fov * Math.PI / 360);
  const bad = [];
  const discs = [];
  for (const key of Object.keys(S.objs)) {
    const o = S.objs[key];
    if (!o || !o.group || !o.radius) continue;
    const p = new THREE.Vector3();
    o.group.getWorldPosition(p);
    const d = p.distanceTo(S.camera.position);
    if (d < 1e-6) continue;
    const v = p.clone().project(S.camera);
    if (v.z > 1) continue;
    const rpx = o.radius * 1.1 * h / (2 * d * tanHalf);
    if (rpx < 6) continue;
    discs.push({key, x: (v.x*0.5+0.5)*w, y: (-v.y*0.5+0.5)*h, r: rpx});
  }
  for (const it of (S._spaceLabels || [])) {
    if (it.el.style.display === 'none') continue;
    const r = it.el.getBoundingClientRect();
    const sr = stage.getBoundingClientRect();
    const cx = r.left - sr.left + r.width/2, cy = r.top - sr.top + r.height/2;
    for (const p of discs) {
      if ((cx-p.x)**2 + (cy-p.y)**2 < (p.r*0.92)**2) {
        bad.push({label: it.el.textContent, planet: p.key,
                  d: Math.round(Math.hypot(cx-p.x, cy-p.y)), r: Math.round(p.r)});
      }
    }
  }
  return {discs: discs.length, bad};
}"""

# Геометрия крестика: он должен стоять в углу карточки и не уезжать при прокрутке.
CLOSE_BTN = """() => {
  const card = document.querySelector('#cosmosCard');
  const btn = document.querySelector('#cosmosCardClose');
  const body = document.querySelector('#cosmosCardBody');
  if (!card || !btn) return {ok: false};
  const cr = card.getBoundingClientRect();
  const br = btn.getBoundingClientRect();
  const before = {x: Math.round(br.x), y: Math.round(br.y)};
  if (body) body.scrollTop = body.scrollHeight;
  const br2 = btn.getBoundingClientRect();
  const after = {x: Math.round(br2.x), y: Math.round(br2.y)};
  return {
    ok: true,
    insideCard: br.left >= cr.left && br.right <= cr.right
                && br.top >= cr.top && br.bottom <= cr.bottom,
    fromRight: Math.round(cr.right - br.right),
    fromTop: Math.round(br.top - cr.top),
    scrolled: body ? body.scrollTop : 0,
    moved: before.x !== after.x || before.y !== after.y,
    size: [Math.round(br.width), Math.round(br.height)],
  };
}"""


def main() -> int:
    DATA.mkdir(exist_ok=True)
    # Копируем профили в изолированную папку данных, чтобы тест не трогал
    # реальную базу и не зависел от неё.
    import shutil
    for f in ("profiles", "admin.json", "admin_secret"):
        src = ROOT / "data" / f
        if src.exists():
            dst = DATA / f
            if src.is_dir():
                shutil.copytree(src, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(src, dst)
    SHOTS.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({
        "KL_PORT": str(PORT),
        "KL_DATA_DIR": str(DATA),
        "PYTHONIOENCODING": "utf-8",
    })
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    proc = subprocess.Popen(
        [str(py), str(ROOT / "app.py"), "--no-browser"],
        cwd=str(ROOT), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace")

    try:
        if not wait_up():
            print("сервер не поднялся")
            return 1

        from playwright.sync_api import sync_playwright

        errors: list[str] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--disable-gpu", "--no-sandbox"])
            ctx = browser.new_context(bypass_csp=True, viewport={"width": 1360, "height": 860},
                                      device_scale_factor=1)
            # Seeded профиль с данными для вкладки Космос.
            ctx.add_init_script(
                "localStorage.setItem('careerlab.profile', 'aleksey-1989-11-18');"
                "localStorage.setItem('careerlab.portraitTests', '0');"
            )
            page = ctx.new_page()
            page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}")
                    if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))

            print("=== загрузка ===")
            page.goto(BASE + "/?show=cosmos", wait_until="domcontentloaded",
                      timeout=30_000)
            page.wait_for_selector("#cosmosStage canvas", timeout=25_000)
            page.wait_for_timeout(2500)
            check("сцена открылась без ошибок", not errors, "; ".join(errors[:3]))

            st = page.evaluate(STATE)
            check("метка рождения есть", st["hasFire"])
            check("ночных огней больше нет", not st["nightSide"])

            print("=== метка рождения вблизи Земли ===")
            # Приближаемся к Земле: только там метка вообще обязана быть
            # различима, и только там её размер имеет смысл сравнивать.
            page.evaluate("""() => {
              const S = window.Cosmos.state;
              const p = new THREE.Vector3();
              S.objs.earth.group.getWorldPosition(p);
              S.cam.target.copy(p);
              S.focus = 'earth';
              S.fitDist = true;
            }""")
            page.wait_for_timeout(2200)
            st = page.evaluate(STATE)
            check("метка меньше половины диаметра Земли",
                  (st["fireRatio"] or 9) <= 0.7,
                  f"доля радиуса Земли: {st['fireRatio']}")
            check("метка всё-таки видна (не схлопнулась в ноль)",
                  (st["fireScale"] or 0) > 0.01,
                  f"масштаб: {st['fireScale']}")
            page.screenshot(path=str(SHOTS / "czfix_fire.png"))

            print("=== подписи не просвечивают через планеты ===")
            ov = page.evaluate(OVERLAP)
            check("в кадре есть крупные диски планет", ov["discs"] > 0,
                  str(ov["discs"]))
            check("ни одна подпись не лежит на планете", not ov["bad"],
                  str(ov["bad"][:4]))

            # Возврат к общему виду: слой «Движение» сам отодвигает камеру,
            # и с активной привязкой к планете он этого не сделает.
            page.evaluate("""() => {
              const S = window.Cosmos.state;
              S.focus = null; S.fitDist = false;
              S.cam.target.set(0, 0, 0);
            }""")
            page.wait_for_timeout(400)

            print("=== слой «Движение» ===")
            page.click("#czFlow")
            page.wait_for_timeout(1500)
            st2 = page.evaluate(STATE)
            check("слой включён", st2["flowVisible"])
            check("следы построены", st2["flowChildren"] >= 6,
                  f"объектов: {st2['flowChildren']}")
            check("след Земли посчитан", st2["flowEarthPoints"] > 100,
                  f"точек: {st2['flowEarthPoints']}")
            check("анимации белого шарика нет", not st2["flowHasRunner"])
            # Трубы больше нет: раньше у Земли был TubeGeometry — широкая
            # лента, которая перекрывала следы остальных планет.
            check("трубы следа нет", st2["flowTube"] == 0,
                  f"труб: {st2['flowTube']}")
            check("камера отодвинута под размер следа", st2["camDist"] >= 6000,
                  f"расстояние: {st2['camDist']}")
            page.screenshot(path=str(SHOTS / "czfix_flow.png"))

            print("=== карточка и крестик ===")
            cb = page.evaluate(CLOSE_BTN)
            check("крестик внутри карточки", cb.get("insideCard"))
            check("крестик в правом верхнем углу",
                  cb.get("fromRight", 99) < 20 and cb.get("fromTop", 99) < 20,
                  f"справа {cb.get('fromRight')} px, сверху {cb.get('fromTop')} px")
            check("крестик не уезжает при прокрутке", not cb.get("moved"),
                  f"прокручено {cb.get('scrolled')} px")
            check("крестик квадратный", cb.get("size", [0, 0])[0] == cb.get("size", [0, 0])[1],
                  str(cb.get("size")))

            page.click("#cosmosCardClose")
            page.wait_for_timeout(400)
            hidden = page.evaluate("() => document.querySelector('#cosmosCard').hidden")
            check("крестик закрывает карточку", hidden)

            check("ошибок за весь прогон нет", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()

    print()
    if FAILED:
        print(f"провалено: {len(FAILED)} — {', '.join(FAILED)}")
        return 1
    print("все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
