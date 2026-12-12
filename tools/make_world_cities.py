"""Генератор справочника городов мира: data/cities_world.json.

Источник — GeoNames cities15000 (города с населением свыше 15 000),
лицензия CC-BY 4.0 (https://www.geonames.org/, требуется атрибуция —
см. THIRD_PARTY_NOTICES.md). Скачивается один раз, результат лежит в
репозитории: приложение работает без интернета (принцип проекта).

    .venv\\Scripts\\python.exe tools\\make_world_cities.py
    .venv\\Scripts\\python.exe tools\\make_world_cities.py --download

Чем отличается от make_cities.py (Россия): там источник — ФИАС+Википедия
с русскими названиями и выверенными поясами. Здесь — мировой охват:
названия локальные (GeoNames), пояс считается из IANA-часового пояса
города. Россию из датасета ИСКЛЮЧАЕМ: cities.json уже покрывает 1090
российских городов (это суперсет геонеймовской России) с выверенными
поясами, а дубли латиницей («Moscow» рядом с «Москва») только засоряют
datalist. Порядок важности в place.ALL_CITIES: курируемая таблица важнее
датасета, датасет важнее мира.

Пояс хранится целым числом: приложение приводит UTC к int (profile.py),
половинные поясы (Индия +5:30) округляются — это ограничение всей модели,
а не только этого справочника.
"""
from __future__ import annotations

import io
import json
import math
import os
import sys
import urllib.request
import zipfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(ROOT, "data")
SRC = os.path.join(DATA, "_tmp", "cities15000.zip")
OUT = os.path.join(DATA, "cities_world.json")
URL = "https://download.geonames.org/export/dump/cities15000.zip"


def download() -> None:
    os.makedirs(os.path.dirname(SRC), exist_ok=True)
    print(f"скачиваю {URL}")
    urllib.request.urlretrieve(URL, SRC)
    print(f"сохранено: {SRC} ({os.path.getsize(SRC)} байт)")


def _std_offset_hours(tz_name: str, lon: float) -> int:
    """Целый UTC-сдвиг из IANA-пояса; при неудаче — грубо по долготе.

    Берём стандартное (не летнее) смещение: из января и июля выбираемое
    меньшее — летнее время всегда больше стандартного, поэтому min даёт
    именно стандартный пояс в обоих полушариях.
    """
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(tz_name)
        jan = datetime(2026, 1, 15, 12, tzinfo=tz).utcoffset()
        jul = datetime(2026, 7, 15, 12, tzinfo=tz).utcoffset()
        std = min(jan, jul)
        hours = std.total_seconds() / 3600.0
    except Exception:
        # Нет tzdata или пояс неизвестен: оценка по долготе (15° = час).
        hours = lon / 15.0
    # Округление «половина вверх»: +5:30 → 6 (без banker's rounding).
    return int(math.floor(hours + 0.5))


def build() -> dict:
    zpath = SRC
    if not os.path.isfile(zpath):
        download()
    cities: dict[str, dict] = {}
    skipped = 0
    with zipfile.ZipFile(zpath) as z:
        inner = z.namelist()[0]
        with z.open(inner) as f:
            text = io.TextIOWrapper(f, encoding="utf-8")
            text.readline()  # пропуск заголовка (его в GeoNames нет, но на всякий)
            for line in text:
                p = line.rstrip("\n").split("\t")
                if len(p) < 18:
                    skipped += 1
                    continue
                name = (p[1] or "").strip()
                try:
                    lat = float(p[4])
                    lon = float(p[5])
                except ValueError:
                    skipped += 1
                    continue
                cc = (p[8] or "").strip().upper()
                # Россию покрывает cities.json (ФИАС+Википедия): там 1090
                # городов с выверенными поясами и русскими названиями — это
                # суперсет геонеймовской России (1086, латиницей). Дубликаты
                # только засоряют datalist, поэтому исключаем.
                if cc == "RU":
                    skipped += 1
                    continue
                try:
                    pop = int(p[14] or 0)
                except ValueError:
                    pop = 0
                tz = (p[17] or "").strip()

                # Населённые пункты без координат или названия не нужны.
                if not name or (lat == 0 and lon == 0):
                    skipped += 1
                    continue

                utc = _std_offset_hours(tz, lon)
                row = {
                    "lat": round(lat, 4),
                    "lon": round(lon, 4),
                    "utc": utc,
                    "country": cc,
                    "pop": pop,
                }
                # Дубли имён: оставляем город с большим населением.
                prev = cities.get(name)
                if prev and prev["pop"] >= pop:
                    continue
                cities[name] = row
    print(f"городов: {len(cities)}, пропущено строк: {skipped}")
    # Сортировка по населению: datalist и витрина удобнее от крупных к мелким.
    ordered = dict(sorted(cities.items(), key=lambda kv: -kv[1]["pop"]))
    return ordered


def main() -> None:
    if "--download" in sys.argv and os.path.isfile(SRC):
        os.remove(SRC)  # принудительно перекачать
    cities = build()
    os.makedirs(DATA, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(cities, f, ensure_ascii=False, separators=(",", ":"))
    print(f"записано: {OUT} ({os.path.getsize(OUT)} байт)")


if __name__ == "__main__":
    main()