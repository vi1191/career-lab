"""Генератор расширенного справочника городов: data/cities.json.

Источник — открытый датасет arbaev/russia-cities (ФИАС + Википедия,
лицензия датасета свободная): 1109 городов России с координатами,
поясом и населением. Скачивается один раз, результат лежит в репозитории
— приложение работает без интернета (принцип проекта).

Запуск:
    .venv\\Scripts\\python.exe tools\\make_cities.py
    .venv\\Scripts\\python.exe tools\\make_cities.py --download   # обновить источник

Города с одинаковым названием (Благовещенск Амурской и Башкирской
областей, два Кирова и т.п.) — в словаре остаётся один: с большим
населением. Точный город для редких случаев добирает Nominatim.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(ROOT, "data")
SRC = os.path.join(DATA, "_tmp", "russia-cities.json")
OUT = os.path.join(DATA, "cities.json")
URL = ("https://raw.githubusercontent.com/arbaev/russia-cities/master/"
       "russia-cities.json")


def download() -> None:
    os.makedirs(os.path.dirname(SRC), exist_ok=True)
    print(f"скачиваю {URL}")
    urllib.request.urlretrieve(URL, SRC)
    print(f"сохранено: {SRC} ({os.path.getsize(SRC)} байт)")


def parse_offset(value: str) -> int | None:
    """«UTC+05:00» -> 5. Половинных поясов у городов РФ нет, но на всякий."""
    m = re.match(r"UTC([+-])(\d{2}):?(\d{2})?", value or "")
    if not m:
        return None
    hours = int(m.group(2))
    minutes = int(m.group(3) or 0)
    offset = hours + (1 if minutes >= 30 else 0)
    return -offset if m.group(1) == "-" else offset


def build() -> dict:
    with open(SRC, encoding="utf-8") as f:
        rows = json.load(f)
    cities: dict[str, dict] = {}
    skipped = 0
    for row in rows:
        name = (row.get("name") or "").strip()
        coords = row.get("coords") or {}
        lat, lon = coords.get("lat"), coords.get("lon")
        utc = parse_offset((row.get("timezone") or {}).get("utcOffset", ""))
        if not name or lat is None or lon is None or utc is None:
            skipped += 1
            continue
        pop = int(row.get("population") or 0)
        prev = cities.get(name)
        # Дубли: оставляем город с большим населением — он вероятнее
        # имеет в виду человек, введший просто «Благовещенск».
        if prev and prev["pop"] >= pop:
            continue
        cities[name] = {
            "lat": round(float(lat), 4),
            "lon": round(float(lon), 4),
            "utc": utc,
            "region": (row.get("region") or {}).get("name") or "",
            "pop": pop,
        }
    print(f"городов: {len(cities)}, пропущено строк: {skipped}")
    return dict(sorted(cities.items(), key=lambda kv: -kv[1]["pop"]))


def main() -> None:
    if "--download" not in sys.argv or not os.path.isfile(SRC):
        download()
    cities = build()
    os.makedirs(DATA, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(cities, f, ensure_ascii=False, indent=0)
    print(f"записано: {OUT} ({os.path.getsize(OUT)} байт)")


if __name__ == "__main__":
    main()