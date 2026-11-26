"""Profile assembly: combines birth, name, tests into a single JSON card."""
from __future__ import annotations

import json
import os
from datetime import date, datetime

from core.birth import matrix_of_destiny, celestial, ascendant_sensitivity, chinese, arcana
from core.name import build as name_build
from core.traits import build_traits

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(HERE), "data")
PROFILE_PATH = os.path.join(DATA_DIR, "profile.json")

# Known Russian/cities coordinates and UTC offset on the date of birth.
CITIES = {
    "Москва":      (55.7558, 37.6173, 3),
    "Санкт-Петербург": (59.9343, 30.3351, 3),
    "Новосибирск":  (55.0084, 82.9357, 7),
    "Екатеринбург": (56.8389, 60.6057, 5),
    "Казань":       (55.7963, 49.1088, 3),
    "Нижний Новгород": (56.3269, 44.0059, 3),
    "Челябинск":    (55.1644, 61.4368, 5),
    "Самара":       (53.1959, 50.1002, 4),
    "Омск":         (54.9885, 73.3242, 6),
    "Ростов-на-Дону": (47.2357, 39.7015, 3),
    "Уфа":          (54.7388, 55.9721, 5),
    "Красноярск":   (56.0153, 92.8932, 7),
    "Воронеж":      (51.6720, 39.1843, 3),
    "Пермь":        (58.0105, 56.2502, 5),
    "Волгоград":    (48.7080, 44.5133, 3),
    "Краснодар":    (45.0355, 38.9753, 3),
    "Саратов":      (51.5336, 46.0343, 4),
    "Тюмень":       (57.1522, 65.5272, 5),
    "Тольятти":     (53.5303, 49.3461, 4),
    "Ижевск":       (56.8527, 53.2115, 4),
    "Барнаул":      (53.3548, 83.7698, 7),
    "Иркутск":      (52.2870, 104.3050, 8),
    "Хабаровск":    (48.4827, 135.0838, 10),
    "Владивосток":  (43.1155, 131.8855, 10),
    "Ярославль":    (57.6261, 39.8845, 3),
    "Махачкала":    (42.9764, 47.5024, 3),
    "Томск":        (56.4846, 84.9476, 7),
    "Оренбург":     (51.7682, 55.0969, 5),
    "Кемерово":     (55.3547, 86.0873, 7),
    "Рязань":       (54.6269, 39.6916, 3),
    "Астрахань":    (46.3497, 48.0408, 4),
    "Набережные Челны": (55.7436, 52.3958, 3),
    "Пенза":        (53.1950, 45.0183, 3),
    "Липецк":       (52.6031, 39.5708, 3),
    "Киров":        (58.6036, 49.6680, 3),
    "Тула":         (54.1961, 37.6182, 3),
    "Калининград":  (54.7104, 20.4522, 2),
    "Минск":        (53.9006, 27.5590, 3),
    "Киев":         (50.4501, 30.5234, 3),
    "Алматы":       (43.2220, 76.8512, 6),
    "Тбилиси":      (41.7151, 44.8271, 4),
    "Ереван":       (40.1792, 44.4991, 4),
}


def _get_city(name: str) -> tuple[float, float, int]:
    for city, (lat, lon, utc) in CITIES.items():
        if name.lower().strip() == city.lower():
            return lat, lon, utc
    return 55.7558, 37.6173, 3  # default Moscow


def _parse_time(s: str) -> tuple[int, int]:
    parts = s.replace(":", " ").replace(";", " ").split()
    hh = int(parts[0]) if len(parts) > 0 else 14
    mm = int(parts[1]) if len(parts) > 1 else 0
    return hh, mm


def _default_profile() -> dict:
    return {
        "name": "Валерий",
        "date": "1991-04-11",
        "time": "14:00",
        "place": "Москва",
        "lat": 55.7558,
        "lon": 37.6173,
        "utc": 3,
        "bac": {
            "red_leader": 31.69,
            "blue_analyst": 32.24,
            "green_partner": 36.07,
        },
    }


def build(data: dict) -> dict:
    """Build a full profile card from raw input data."""
    name = data.get("name") or "Валерий"
    d = date.fromisoformat(data.get("date") or "1991-04-11")
    hh, mm = _parse_time(data.get("time") or "14:00")
    place = data.get("place") or "Москва"

    lat = float(data.get("lat", 0))
    lon = float(data.get("lon", 0))
    utc = int(data.get("utc", 3))

    if lat == 0 or lon == 0:
        lat, lon, utc = _get_city(place)
        if utc == 3:
            utc = int(data.get("utc", utc))

    # Layers
    mat = matrix_of_destiny(d)
    sky = celestial(d, hh, mm, utc, lat, lon)
    sky_sens = ascendant_sensitivity(d, hh, mm, utc, lat, lon)
    ch = chinese(d)
    nm = name_build(name)
    bac = data.get("bac")
    tests = data.get("tests") or {}

    # Traits: two versions — with and without tests
    traits = build_traits(mat, sky, ch, nm, bac, tests) if tests else None
    traits_base = build_traits(mat, sky, ch, nm, bac)

    # Confidence
    confidence = traits.get("confidence", traits_base["confidence"]) if traits else traits_base["confidence"]

    # Top 5 axes
    axes_for_top = traits["axes"] if traits else traits_base["axes"]
    top = [{"axis": a["axis"], "label": a["label"], "value": a["mean"],
            "agreement": a["agreement"]} for a in axes_for_top[:5]]

    # Verdict
    if confidence >= 70:
        verdict = "высокая согласованность — данные подтверждают друг друга"
    elif confidence >= 50:
        verdict = "средняя согласованность — есть зоны неопределённости"
    else:
        verdict = "низкая согласованность — слои расходятся, данные противоречивы"

    # Label each matrix number with arcana
    mat_labels = {}
    for k in ("day", "month", "year", "karma", "center", "comfort", "career", "money"):
        mat_labels[k] = arcana(mat[k])
    mat_labels["talents"] = [arcana(t) for t in mat["talents"]]
    for ak, av in mat["ancestral"].items():
        mat_labels[ak] = arcana(av)

    return {
        "birth": {
            "name": name,
            "date": d.isoformat(),
            "time": f"{hh:02d}:{mm:02d}",
            "place": place,
            "lat": lat, "lon": lon, "utc": utc,
        },
        "matrix": {"raw": mat, "labels": mat_labels},
        "sky": sky,
        "sky_sensitivity": sky_sens,
        "chinese": ch,
        "name": nm,
        "tests": tests,
        "traits_base": traits_base,
        "traits": traits or traits_base,
        "confidence": confidence,
        "verdict": verdict,
        "top_axes": top,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
    }


def save(prof: dict):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(PROFILE_PATH, "w", encoding="utf-8") as f:
        json.dump(prof, f, ensure_ascii=False, indent=2)


def load() -> dict:
    if os.path.isfile(PROFILE_PATH):
        with open(PROFILE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return build(_default_profile())


def save_default():
    """Save the built-in default so the app always has a starting point."""
    save(build(_default_profile()))
