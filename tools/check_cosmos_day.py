"""Проверка неба в Космосе: день/ночь в точке рождения и настоящий ход вращения.

Два бага, которые здесь ловятся:

1. Терминатор уезжал: декоративное ускорение суток (оборот за 40 с)
   накладывалось поверх калибровки по эфемеридам, и через пару минут просмотра
   на месте московского дня была ночь.
2. Смена дня: планеты должны вставать на место выбранного дня.

Запуск:  python tools/check_cosmos_day.py   (сервер должен стоять на 8010)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playwright.sync_api import sync_playwright  # noqa: E402

BASE = "http://127.0.0.1:8010/?show=cosmos"
PROFILE = "valeriy-1991-04-11"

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

        # --- 1. 14:00 в Москве — это день ---------------------------------
        day = page.evaluate(DAY_PROBE)
        check("точка рождения найдена", day is not None)
        if day:
            check("14:00: на месте рождения день", day["dot"] > 0.05,
                  f"высота Солнца {day['altDeg']}°")

        # --- 2. вращение настоящее, а не ускоренное ------------------------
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

        # --- 3. любой день ------------------------------------------------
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

    print()
    if fails:
        print("ПРОВАЛЕНО:", ", ".join(fails))
        return 1
    print("Все проверки пройдены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
