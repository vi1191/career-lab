"""Проверка неба в Космосе: день/ночь в точке рождения и настоящий ход вращения.

Два бага, которые здесь ловятся:

1. Терминатор уезжал: декоративное ускорение суток (оборот за 40 с)
   накладывалось поверх калибровки по эфемеридам, и через пару минут просмотра
   на месте московского дня была ночь.
2. Смена дня: планеты должны вставать на место выбранного дня.

Запуск:  .venv\\Scripts\\python.exe tools\\check_cosmos_day.py
Сервер поднимается сам на отдельном порту в отдельной папке данных.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}/?show=cosmos"
PROFILE = "valeriy-1991-04-11"


def start_server():
    """Поднять сервер с копией профилей.

    Режим один, локальный: в мультипользовательском гость не видит анкет
    вовсе (сервер отвечает 401), и список людей на вкладке «Космос» остаётся
    пустым. Тест проверяет небо, а не права доступа, поэтому берёт локальный
    режим с копией настоящих анкет — и не зависит от чужого сервера на 8010.
    """
    data_dir = tempfile.mkdtemp(prefix="careerlab_cosmos_")
    src = ROOT / "data"
    for name in ("profiles", "index.json"):
        s = src / name
        if not s.exists():
            continue
        d = Path(data_dir) / name
        if s.is_dir():
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               PYTHONIOENCODING="utf-8")
    env.pop("KL_MULTIUSER", None)
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(Path(data_dir) / "server.log", "w", encoding="utf-8")
    proc = subprocess.Popen([str(py), str(ROOT / "app.py"), "--no-browser"],
                            cwd=str(ROOT), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    for _ in range(80):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/auth/me",
                                   timeout=2).read()
            return proc, data_dir
        except Exception:
            time.sleep(0.25)
    proc.terminate()
    raise RuntimeError("сервер не поднялся")

# Мировое положение точки рождения относительно центра Земли и направление на
# Солнце: их скалярное произведение > 0 означает «точка освещена», то есть день.
DAY_PROBE = """
() => {
  const S = window.Cosmos.state;
  const THREE = window.THREE;
  const earth = S.objs.earth, sun = S.objs.sun, fire = S.fire;
  if (!earth || !sun || !fire) return null;
  const ew = earth.mesh.getWorldPosition(new THREE.Vector3());
  const sw = sun.mesh.getWorldPosition(new THREE.Vector3());
  const fw = fire.getWorldPosition(new THREE.Vector3());
  const toSun = sw.clone().sub(ew).normalize();
  const toPt = fw.clone().sub(ew).normalize();
  const dot = toSun.dot(toPt);
  return { dot: +dot.toFixed(4),
           altDeg: +(Math.asin(Math.max(-1, Math.min(1, dot))) * 180 / Math.PI).toFixed(2) };
}
"""

# Угол между двумя ориентациями Земли: ловит ускоренное вращение.
SPIN_PROBE = """
() => {
  const S = window.Cosmos.state;
  const q = S.objs.earth.mesh.quaternion;
  return { x: q.x, y: q.y, z: q.z, w: q.w, clock: S.clock,
           calibratedAt: S.objs.earth.calibratedAt };
}
"""

SET_DATE = """
(a) => {
  document.querySelector('#czDate').value = a.d;
  document.querySelector('#czTime').value = a.t;
  document.querySelector('#czDateGo').click();
}
"""


def qangle(a: dict, b: dict) -> float:
    import math
    dot = abs(a["x"] * b["x"] + a["y"] * b["y"] + a["z"] * b["z"] + a["w"] * b["w"])
    dot = min(1.0, dot)
    return 2 * math.degrees(math.acos(dot))


def main() -> int:
    fails: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("  ok   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not ok:
            fails.append(name)

    proc, data_dir = start_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(bypass_csp=True, viewport={"width": 1400, "height": 900})
            page.goto(BASE, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(3000)

            page.select_option("#who", PROFILE)
            page.wait_for_function(
                "() => { const S = window.Cosmos && window.Cosmos.state;"
                " return S && S.data && S.data.profile && S.data.profile.id === '%s'"
                " && S.objs && S.objs.earth && S.fire; }" % PROFILE, timeout=60000)
            page.wait_for_timeout(2500)

            # --- 1. 14:00 в Москве — это день -----------------------------
            day = page.evaluate(DAY_PROBE)
            check("точка рождения найдена", day is not None)
            if day:
                check("14:00: на месте рождения день", day["dot"] > 0.05,
                      f"высота Солнца {day['altDeg']}°")

            # --- 2. вращение настоящее, а не ускоренное -------------------
            q0 = page.evaluate(SPIN_PROBE)
            page.wait_for_timeout(6000)
            q1 = page.evaluate(SPIN_PROBE)
            turned = qangle(q0, q1)
            # 6 с реального времени = 0.025° собственного вращения Земли.
            # Старый баг давал бы 54°.
            check("ход вращения Земли настоящий", turned < 1.0,
                  f"за 6 с шар повернулся на {turned:.3f}°")
            check("калибровка не переписывается на каждом кадре",
                  q0["calibratedAt"] == q1["calibratedAt"],
                  f"calibratedAt {q0['calibratedAt']} -> {q1['calibratedAt']}")

            # --- 3. любой день -------------------------------------------
            page.evaluate(SET_DATE, {"d": "2030-08-15", "t": "09:30"})
            page.wait_for_function(
                "() => { const S = window.Cosmos && window.Cosmos.state;"
                " return S && S.data && S.data.view && S.data.view.date === '2030-08-15'"
                " && S.objs && S.objs.earth && S.fire; }", timeout=60000)
            page.wait_for_timeout(2000)
            v = page.evaluate("() => window.Cosmos.state.data.view")
            check("дата неба поменялась", v["date"] == "2030-08-15", str(v))
            check("время неба поменялось", v["time"] == "09:30", str(v))
            check("это больше не момент рождения", v["is_birth"] is False)
            when = page.evaluate("() => document.querySelector('#cosmosWhen').textContent")
            check("подпись заголовка показывает новый день", "2030" in when, when)

            # Юпитер 15.08.2030 и 11.04.1991 физически в разных местах неба.
            lon_new = page.evaluate(
                "() => window.Cosmos.state.data.bodies.find(b => b.key==='jupiter').lon")
            page.evaluate(SET_DATE, {"d": "1991-04-11", "t": "14:00"})
            page.wait_for_function(
                "() => { const S = window.Cosmos && window.Cosmos.state;"
                " return S && S.data && S.data.view && S.data.view.is_birth; }", timeout=60000)
            page.wait_for_timeout(1500)
            lon_old = page.evaluate(
                "() => window.Cosmos.state.data.bodies.find(b => b.key==='jupiter').lon")
            check("планеты встали на другое место", abs(lon_new - lon_old) > 5,
                  f"Юпитер {lon_old:.1f}° -> {lon_new:.1f}°")

            day2 = page.evaluate(DAY_PROBE)
            check("возврат к рождению снова день", day2 and day2["dot"] > 0.05,
                  str(day2))

            page.screenshot(path="C:/Temp/cz_day_check.png")
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        _harness.cleanup(fails, data_dir,
                         os.path.join(data_dir, "server.log"))

    print()
    if fails:
        print("ПРОВАЛЕНО:", ", ".join(fails))
        return 1
    print("Все проверки пройдены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
