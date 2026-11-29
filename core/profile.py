"""Profile assembly: combines birth, name, tests into a single JSON card."""
from __future__ import annotations

import json
import os
from datetime import date, datetime

from core.birth import matrix_of_destiny, celestial, ascendant_sensitivity, chinese, arcana
from core.name import build as name_build, detect_gender
from core.traits import build_traits
from core.place import CITIES, resolve, historical_utc

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(HERE), "data")
PROFILE_PATH = os.path.join(DATA_DIR, "profile.json")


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
    """Build a full profile card from raw input data.

    Accepts any name/date/place. Coordinates and the UTC offset in force
    on the birth date are resolved through core.place (local table ->
    Nominatim -> Moscow fallback).
    """
    name = data.get("name") or "Валерий"
    d = date.fromisoformat(data.get("date") or "1991-04-11")
    hh, mm = _parse_time(data.get("time") or "14:00")
    place = data.get("place") or "Москва"

    # Resolve coordinates + today's offset for the city.
    res = resolve(place,
                  lat=float(data.get("lat", 0) or 0),
                  lon=float(data.get("lon", 0) or 0),
                  utc=int(data["utc"]) if data.get("utc") not in (None, "") else None)
    lat, lon = res["lat"], res["lon"]

    # The offset that was actually in force on the birth date.
    if data.get("utc") not in (None, ""):
        utc = int(data["utc"])
        utc_note = "указан вручную"
    else:
        hist = historical_utc(place, d, base=res["utc"])
        utc, utc_note = hist["utc"], hist["note"]

    # Layers
    mat = matrix_of_destiny(d)
    sky = celestial(d, hh, mm, utc, lat, lon)
    sky_sens = ascendant_sensitivity(d, hh, mm, utc, lat, lon)
    ch = chinese(d)
    nm = name_build(name)
    gender = (data.get("gender") or nm.get("gender") or "male").lower()
    if gender not in ("male", "female"):
        gender = nm.get("gender") or "male"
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
            "utc_note": utc_note,
            "place_source": res["source"],
            "gender": gender,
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
