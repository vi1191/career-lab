"""Geocoding for vacancy addresses.

hh.ru hides exact office coordinates until you apply, so addresses look like
"Москва", "Москва, р-н Пресненский" or "Зеленоград, р-н Савёлки".

Resolution order:
  1. local cache (data/geo_cache.json)
  2. known city centre (core.profile.CITIES)
  3. Nominatim / OpenStreetMap for districts and streets

Nominatim is free but asks for <=1 request per second, so calls are spaced
and cached forever — addresses do not move.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request

from core.profile import CITIES

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
CACHE_FILE = os.path.join(DATA, "geo_cache.json")

_last_call = 0.0
MIN_INTERVAL = 1.1          # Nominatim usage policy
_NOMINATIM_TIMEOUT = 6      # секунд: офлайн не должен вешать поток
_offline_until = 0.0
_OFFLINE_COOLDOWN = 300     # не дёргать сервер 5 минут после сбоя


# ------------------------------------------------------------------- cache

def _load() -> dict:
    if not os.path.isfile(CACHE_FILE):
        return {}
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(cache: dict) -> None:
    os.makedirs(DATA, exist_ok=True)
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
    except Exception:
        pass


# ---------------------------------------------------------------- nominatim

def _nominatim(query: str) -> tuple[float, float] | None:
    global _last_call, _offline_until
    if time.time() < _offline_until:
        return None
    wait = MIN_INTERVAL - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()

    params = urllib.parse.urlencode({
        "q": query, "format": "json", "limit": 1,
        "accept-language": "ru", "countrycodes": "ru",
    })
    req = urllib.request.Request(
        "https://nominatim.openstreetmap.org/search?" + params,
        headers={"User-Agent": "CareerLab/1.0 (local career app)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=_NOMINATIM_TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8"))
        if data:
            return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception:
        # Сеть недоступна: замораживаем обращения на cooldown.
        _offline_until = time.time() + _OFFLINE_COOLDOWN
    return None


# ------------------------------------------------------------------ helpers

_RE_CITY = re.compile(r"^([А-ЯЁA-Z][\w\-. ]+?)(?:,|$)")


def _city_centre(address: str) -> tuple[float, float] | None:
    """Fallback: coordinates of the city named in the address."""
    for city, (lat, lon, _utc) in CITIES.items():
        if city.lower() in address.lower():
            return lat, lon
    m = _RE_CITY.match(address.strip())
    if m:
        name = m.group(1).strip()
        for city, (lat, lon, _utc) in CITIES.items():
            if city.lower() == name.lower():
                return lat, lon
    return None


def _normalise(address: str) -> str:
    """Turn hh.ru address into something Nominatim understands."""
    a = address.strip()
    a = a.replace("р-н ", "район ")
    a = re.sub(r"\s*\(.*?\)\s*", " ", a)        # drop metro hints in brackets
    a = re.sub(r"\s+", " ", a).strip(" ,")
    return a


# ------------------------------------------------------------------- public

def geocode(address: str, city_hint: str = "") -> dict:
    """Return {lat, lon, precision, query} for an hh.ru address string.

    precision: 'exact' (district/street), 'city' (city centre), 'none'.
    """
    raw = (address or "").strip()
    if not raw:
        return {"lat": None, "lon": None, "precision": "none", "query": ""}

    key = raw.lower()
    cache = _load()
    if key in cache:
        return cache[key]

    query = _normalise(raw)
    result: dict

    # "Москва" alone — city centre, no network call
    exact_city = next((c for c in CITIES if c.lower() == query.lower()), None)
    if exact_city:
        lat, lon, _ = CITIES[exact_city]
        result = {"lat": lat, "lon": lon, "precision": "city", "query": query}
    else:
        coords = _nominatim(query)
        if coords:
            result = {"lat": coords[0], "lon": coords[1],
                      "precision": "exact", "query": query}
        else:
            centre = _city_centre(query) or (_city_centre(city_hint) if city_hint else None)
            if centre:
                result = {"lat": centre[0], "lon": centre[1],
                          "precision": "city", "query": query}
            else:
                result = {"lat": None, "lon": None, "precision": "none", "query": query}

    cache[key] = result
    _save(cache)
    return result


def geocode_many(vacancies: list[dict], city_hint: str = "") -> list[dict]:
    """Attach 'geo' to each vacancy in place. Returns the same list."""
    for v in vacancies:
        v["geo"] = geocode(v.get("address", ""), city_hint)
    return vacancies
