"""Проверка переключения таблиц эфемерид.

1. Внутри 1800-2050 должен работать ровно прежний набор (таблица 1).
2. На границе 2050 обе таблицы обязаны совпадать в пределах заявленной
   точности — иначе переход дал бы скачок в картинке.
3. За границей (2100, 2500, 3000) координаты обязаны оставаться физичными.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import space

FAIL = []


def check(label, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'}  {label}" + (f": {detail}" if detail else ""))
    if not cond:
        FAIL.append(label)


def jd_of(y, m, d):
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return (d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400
            - 32045 - 0.5)


def geo(key, jd, force2=False):
    """Геоцентрическая долгота с принудительным выбором таблицы."""
    T = (jd - 2451545.0) / 36525.0
    if force2:
        eel, erate, emx = space.TABLE2["earth"]
    else:
        eel, erate, emx = space._pick("earth", space.EARTH_EL, space.EARTH_RATE, T)
    ex, ey, ez = space.helio_xyz(eel, erate, T, emx)
    for p in space.PLANETS:
        if p["key"] != key:
            continue
        if force2 and key in space.TABLE2:
            pel, prate, pmx = space.TABLE2[key]
        else:
            pel, prate, pmx = space._pick(key, p["el"], p["rate"], T)
        px, py, pz = space.helio_xyz(pel, prate, T, pmx)
        dx, dy, dz = px - ex, py - ey, pz - ez
        lon = math.degrees(math.atan2(dy, dx)) % 360
        lat = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        return lon, lat, dist
    return None


def diff_deg(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


print("=== 1. Внутри 1800-2050 работает таблица 1 ===")
for y in (1900, 1950, 2000, 2026):
    jd = jd_of(y, 1, 1)
    T = (jd - 2451545.0) / 36525.0
    for key in ("mercury", "venus", "earth", "mars", "jupiter", "neptune"):
        p = {q["key"]: q for q in space.PLANETS}.get(key)
        if p is None:
            el, rate, mx = space._pick("earth", space.EARTH_EL, space.EARTH_RATE, T)
        else:
            el, rate, mx = space._pick(key, p["el"], p["rate"], T)
        if mx is not None:
            check(f"{y} {key}: взята таблица 1", False, "подсунута таблица 2")
print("  (молчание выше = везде таблица 1)")

print("\n=== 2. На границе 2050 таблицы сходятся ===")
jd = jd_of(2050, 1, 1)
for key in ("mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune"):
    a = geo(key, jd, force2=False)
    b = geo(key, jd, force2=True)
    d = diff_deg(a[0], b[0])
    check(f"{key}: расхождение таблиц {d:.3f}°", d < 0.6, f"долгота {a[0]:.2f} / {b[0]:.2f}")

print("\n=== 3. За границей координаты физичны ===")
for y in (2100, 2300, 2500, 3000):
    jd = jd_of(y, 6, 15)
    ok_all = True
    detail = []
    for key in ("mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune"):
        lon, lat, dist = geo(key, jd)
        if key == "mercury":
            ok = 0.3 < dist < 1.5
        elif key == "venus":
            ok = 0.2 < dist < 1.8
        elif key == "mars":
            ok = 0.35 < dist < 2.7
        elif key == "jupiter":
            ok = 3.9 < dist < 6.5
        elif key == "saturn":
            ok = 7.9 < dist < 11.1
        elif key == "uranus":
            ok = 17.2 < dist < 21.2
        else:
            ok = 28.7 < dist < 31.4
        ok_all = ok_all and ok and -8 < lat < 8
        detail.append(f"{key[:3]} {dist:.2f}")
    check(f"{y}: расстояния в норме", ok_all, " ".join(detail))

print("\n=== 4. Плутон не сломан (у него нет второй таблицы) ===")
p = {q["key"]: q for q in space.PLANETS}["pluto"]
for y in (2026, 2500):
    jd = jd_of(y, 1, 1)
    T = (jd - 2451545.0) / 36525.0
    el, rate, mx = space._pick("pluto", p["el"], p["rate"], T)
    x, y_, z = space.helio_xyz(el, rate, T, mx)
    d = math.sqrt(x * x + y_ * y_ + z * z)
    check(f"{y}: Плутон на месте ({d:.1f} а.е.)", 29 < d < 50)

print("\n=== 5. Прежние даты не сдвинулись (сверка с версией из git) ===")
import importlib.util
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
try:
    src = subprocess.run(["git", "show", "HEAD:core/space.py"], cwd=root,
                         capture_output=True, check=True).stdout.decode("utf-8")
except Exception as exc:                      # нет git — пропускаем мягко
    print(f"  пропущено: не удалось взять HEAD ({exc})")
    src = None

if src:
    tmp = Path(tempfile.mkdtemp()) / "space_orig.py"
    tmp.write_text(src, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("space_orig", tmp)
    orig = importlib.util.module_from_spec(spec)
    sys.modules["space_orig"] = orig
    spec.loader.exec_module(orig)

    def geo_orig(key, jd):
        T = (jd - 2451545.0) / 36525.0
        ex, ey, ez = orig.helio_xyz(orig.EARTH_EL, orig.EARTH_RATE, T)
        for p in orig.PLANETS:
            if p["key"] != key:
                continue
            px, py, pz = orig.helio_xyz(p["el"], p["rate"], T)
            dx, dy, dz = px - ex, py - ey, pz - ez
            return math.degrees(math.atan2(dy, dx)) % 360
        return None

    for y in (1900, 1950, 2000, 2026, 2049):
        jd = jd_of(y, 3, 15)
        worst = 0.0
        for key in ("mercury", "venus", "mars", "jupiter", "saturn",
                    "uranus", "neptune"):
            d = diff_deg(geo(key, jd)[0], geo_orig(key, jd))
            worst = max(worst, d)
        check(f"{y}: максимум расхождения {worst:.6f}°", worst < 1e-9)
    try:
        tmp.unlink()
        tmp.parent.rmdir()
    except OSError:
        pass

print()
if FAIL:
    print(f"ПРОВАЛЕНО: {len(FAIL)}")
    for f in FAIL:
        print("  -", f)
    sys.exit(1)
print("все проверки пройдены")
