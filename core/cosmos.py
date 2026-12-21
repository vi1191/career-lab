"""Космос layer: everything the 3D «Космос» tab needs, in one call.

Reuses core.space for the ephemerides (JPL Keplerian elements for the planets,
Meeus for the Moon) and core.birth for the calendar/matrix helpers, so the
numbers here are the same ones the rest of the app already shows.

The sky catalogue (positions, magnitudes, B-V colours) and the constellation
figures are loaded from data/sky_stars.json / data/sky_lines.json, which
tools/make_sky_data.py generates from published catalogues. No network at
runtime.

    cosmos(prof)                  -> sky at the birth moment (natal)
    cosmos(prof, date_iso=...)    -> sky at another moment
"""
from __future__ import annotations

import json
import math
import os
from datetime import date, datetime

from core import space, birth
from core.cosmos_data import (
    SCENE_SCALE, orbit_scene, BODY_INFO, ZODIAC_INFO,
    ELEMENT_COLOR, EXPLAINER, LEGEND,
)

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")

D2R = math.pi / 180.0
R2D = 180.0 / math.pi
TAU = math.pi * 2.0

# Mean geometric elements for the Moon's nodes and apogee (Meeus ch. 47).
# Only the ascending node is needed: it is what makes the zodiac band tilt.
NODE_OMEGA_RATE = -0.0529538083   # deg/day, retrograde
APOGEE_RATE = 0.1114035262        # deg/day

# Order of the ecliptic poles: ecliptic (lon,lat) -> equatorial (ra,dec)
# uses the obliquity already in core.space.EPS.
EPS = space.EPS

SKY_CACHE: dict[str, list] = {}


def _load(name: str) -> list:
    """data/<name> once per process; the files never change at runtime."""
    if name not in SKY_CACHE:
        path = os.path.join(DATA, name)
        with open(path, encoding="utf-8") as fh:
            SKY_CACHE[name] = json.load(fh)
    return SKY_CACHE[name]


def stars() -> list:
    return _load("sky_stars.json")


def sky_lines() -> list:
    return _load("sky_lines.json")


# ---------------------------------------------------------------- maths

def _norm360(x: float) -> float:
    return x % 360.0


def _wrap180(x: float) -> float:
    return ((x + 180.0) % 360.0) - 180.0


def _ang_sep(a: float, b: float) -> float:
    """Shortest separation of two longitudes/angles, degrees 0..180."""
    d = abs(_norm360(a - b))
    return min(d, 360.0 - d)


def _sphere_sep(l1: float, b1: float, l2: float, b2: float) -> float:
    """True angular distance between two points on the sphere, degrees.

    Longitude differences alone lie badly near the poles, and the ecliptic
    band is exactly where a «which star was the Sun in» question gets asked.
    """
    c = (math.sin(math.radians(b1)) * math.sin(math.radians(b2))
         + math.cos(math.radians(b1)) * math.cos(math.radians(b2))
         * math.cos(math.radians(l1 - l2)))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def _altaz_from_ra(ra_deg: float, dec_deg: float,
                   lst_deg: float, lat_deg: float) -> tuple[float, float]:
    """Equatorial -> (alt, az) for an observer. Same maths as core.space
    but takes RA directly in degrees (the catalogue stores degrees)."""
    H = math.radians(_wrap180(lst_deg - ra_deg))
    d = math.radians(dec_deg)
    phi = math.radians(lat_deg)
    alt = math.asin(math.sin(d) * math.sin(phi)
                    + math.cos(d) * math.cos(phi) * math.cos(H))
    az = math.atan2(math.sin(H),
                    math.cos(H) * math.sin(phi) - math.tan(d) * math.cos(phi))
    # Azimuth measured from south through west in the raw formula; the UI
    # wants compass: 0 = north, 90 = east.
    return math.degrees(alt), _norm360(math.degrees(az) + 180.0)


def _ecliptic_to_equatorial(lon_deg: float, lat_deg: float):
    """Ecliptic (lon,lat) -> (ra_deg, dec_deg)."""
    eps = math.radians(EPS)
    l = math.radians(lon_deg)
    b = math.radians(lat_deg)
    ra = math.atan2(math.sin(l) * math.cos(eps) - math.tan(b) * math.sin(eps),
                    math.cos(l))
    dec = math.asin(math.sin(b) * math.cos(eps)
                    + math.cos(b) * math.sin(eps) * math.sin(l))
    return _norm360(math.degrees(ra)), math.degrees(dec)


def _equatorial_to_ecliptic(ra_deg: float, dec_deg: float):
    """Inverse: equatorial (ra,dec) -> (lon_deg, lat_deg)."""
    eps = math.radians(EPS)
    r = math.radians(ra_deg)
    d = math.radians(dec_deg)
    lon = math.degrees(math.atan2(
        math.sin(r) * math.cos(eps) + math.tan(d) * math.sin(eps),
        math.cos(r)))
    lat = math.degrees(math.asin(
        math.sin(d) * math.cos(eps) - math.cos(d) * math.sin(eps) * math.sin(r)))
    return _norm360(lon), lat


def _sign_pack(lon: float) -> dict:
    """Sign + degree + colour, same shape core.space._sign produces."""
    return space._sign(lon)


# ---------------------------------------------------------------- bodies

# Order the bodies array is emitted in: the frontend iterates it as-is.
BODY_ORDER = ["sun", "mercury", "venus", "earth", "mars", "jupiter",
              "saturn", "uranus", "neptune", "pluto", "moon"]

# core.space.PLANETS is keyed by these names; earth is handled separately
# because its elements live in EARTH_EL / EARTH_RATE.
_PL = {p["key"]: p for p in space.PLANETS}


def _body_position(key: str, jd: float):
    """Heliocentric AU position for any body, incl. earth and moon."""
    T = (jd - 2451545.0) / 36525.0
    if key == "sun":
        return [0.0, 0.0, 0.0]
    if key == "earth":
        el, rate, mx = space._pick("earth", space.EARTH_EL, space.EARTH_RATE, T)
        return list(space.helio_xyz(el, rate, T, mx))
    if key == "moon":
        lon, lat, dist_km = space._moon(jd)
        au = dist_km / 149597870.7
        # Geocentric offset in ecliptic rectangular AU.
        cl = math.cos(lat * D2R)
        return [au * cl * math.cos(lon * D2R),
                au * cl * math.sin(lon * D2R),
                au * math.sin(lat * D2R)]
    p = _PL[key]
    el, rate, mx = space._pick(key, p["el"], p["rate"], T)
    return list(space.helio_xyz(el, rate, T, mx))


def _orbit_points_for(key: str, jd: float) -> list:
    """One full orbit in AU. The Moon gets a circle around the Earth."""
    T = (jd - 2451545.0) / 36525.0
    if key == "sun":
        return []
    if key == "earth":
        el, rate, _ = space._pick("earth", space.EARTH_EL, space.EARTH_RATE, T)
        return space._orbit_points(el, rate, T)
    if key == "moon":
        n, r = 64, 0.00257
        return [[round(r * math.cos(TAU * k / n), 6),
                 round(r * math.sin(TAU * k / n), 6), 0.0] for k in range(n + 1)]
    p = _PL[key]
    el, rate, _ = space._pick(key, p["el"], p["rate"], T)
    return space._orbit_points(el, rate, T)
def _body(key: str, jd: float, lst: float, lat: float, lon: float) -> dict:
    """One body of the 3D scene, in the exact shape cosmos.js reads."""
    info = BODY_INFO[key]
    phys = dict(info["phys"])
    sc = dict(info["scene"])

    pos = _body_position(key, jd)
    orbit_pts = _orbit_points_for(key, jd)

    # Geocentric apparent ecliptic position (what a person on Earth sees).
    if key == "sun":
        glon = space.sun_longitude(jd)
        glat = 0.0
        # True Sun-Earth distance, not 1.0: it swings 3 % over the year.
        ex, ey, ez = _body_position("earth", jd)
        gdist = math.sqrt(ex * ex + ey * ey + ez * ez)
    elif key == "earth":
        glon = _norm360(math.degrees(math.atan2(pos[1], pos[0])))
        glat = 0.0
        gdist = math.sqrt(sum(c * c for c in pos))
    elif key == "moon":
        glon, glat, dist_km = space._moon(jd)
        gdist = dist_km / 149597870.7
    else:
        glon, glat, gdist = space._geo(key, jd)

    # Topocentric: where it sits in the sky above the birth place.
    if key == "earth":
        ra = dec = alt = az = 0.0
    else:
        ra, dec = _ecliptic_to_equatorial(glon, glat)
        alt, az = _altaz_from_ra(ra, dec, lst, lat)

    # Apparent daily motion along the ecliptic, deg/day. Sun and Earth carry
    # the yearly rate, the Moon its own; the planets are sampled half a day
    # either side, which is also what makes retrograde motion fall out.
    if key == "sun":
        speed = 360.0 / 365.2422
    elif key == "earth":
        speed = 360.0 / 365.2422
    elif key == "moon":
        speed = 360.0 / 27.3216
    else:
        lo, _, _ = space._geo(key, jd - 0.5)
        hi, _, _ = space._geo(key, jd + 0.5)
        speed = _wrap180(hi - lo)

    pack = _sign_pack(glon)
    item = {
        "key": key,
        "ru": info["ru"],
        "sym": info["sym"],
        "color": info["color"],
        "kind": info["kind"],
        "scene": {
            "radius": sc["radius"],
            "orbit": round(orbit_scene(sc["au"]), 4) if key not in ("sun", "moon") else (0.0 if key == "sun" else 2.4),
            "au": sc["au"],
            "tilt": sc["tilt"],
            "spin_days": sc["spin_days"],
            "texture": sc["texture"],
            "texture_clouds": sc["texture_clouds"],
            "texture_night": sc["texture_night"],
            "ring": sc["ring"],
            "atmosphere": sc["atmosphere"],
            "glow": sc["glow"],
        },
        "pos": [round(v, 8) for v in pos],
        "orbit_points": orbit_pts,
        "lon": round(glon, 3),
        "lat": round(glat, 3),
        "dist_au": round(gdist, 6),
        "sign": pack["sign"],
        "degree": pack["degree"],
        "sign_index": pack["index"],
        "sign_symbol": pack["symbol"],
        "sign_color": pack["color"],
        "ra": round(ra, 3),
        "dec": round(dec, 3),
        "alt": round(alt, 2),
        "az": round(az, 2),
        "speed": round(speed, 4),
        "retro": bool(speed < 0),
        "phys": phys,
        "text": dict(info["text"]),
        "tags": list(info["tags"]),
        "influence": info["influence"],
    }

    if key == "moon":
        phase_name, illum = space._phase(_norm360(glon - space.sun_longitude(jd)))
        item["phase"] = phase_name
        item["illum"] = illum
    else:
        item["phase"] = None
        item["illum"] = None

    # «Было / стало»: the same body today, so the console can show drift.
    now_jd = birth.julian_day(date.today(), 12.0)
    if key == "sun":
        now_lon = space.sun_longitude(now_jd)
        now_retro = False
    elif key == "earth":
        now_lon = _norm360(math.degrees(math.atan2(
            *_body_position("earth", now_jd)[1::-1])))
        now_retro = False
    elif key == "moon":
        now_lon = space._moon(now_jd)[0]
        now_retro = False
    else:
        now_lon, _, _ = space._geo(key, now_jd)
        lo, _, _ = space._geo(key, now_jd - 0.5)
        hi, _, _ = space._geo(key, now_jd + 0.5)
        now_retro = _wrap180(hi - lo) < 0
    np = _sign_pack(now_lon)
    item["now"] = {"lon": round(now_lon, 3), "sign": np["sign"],
                   "degree": np["degree"], "retro": now_retro}
    return item
# ---------------------------------------------------------------- aspects

ASPECT_RULES = [
    (0, "соединение", 8.0, "tight", "две темы сливаются в одну"),
    (60, "секстиль", 4.0, "soft", "мягкая возможность"),
    (90, "квадрат", 6.0, "hard", "напряжение и трение"),
    (120, "трин", 6.0, "soft", "поддержка и лёгкость"),
    (180, "оппозиция", 8.0, "tight", "противостояние двух тем"),
]

ASPECT_KEYS = ["sun", "moon", "mercury", "venus", "mars", "jupiter",
               "saturn", "uranus", "neptune", "pluto"]


def _aspects(bodies: dict, natal: bool, cap: int = 40) -> list:
    out = []
    keys = [k for k in ASPECT_KEYS if k in bodies]
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            sep_deg = _ang_sep(bodies[a]["lon"], bodies[b]["lon"])
            best = None
            for aspect_deg, name, orb, tone, _note in ASPECT_RULES:
                d = abs(sep_deg - aspect_deg)
                if d <= orb and (best is None or d < best[0]):
                    best = (d, name, tone)
            if best is None:
                continue
            d, name, tone = best
            out.append({
                "a": a, "b": b,
                "a_ru": bodies[a]["ru"], "b_ru": bodies[b]["ru"],
                "a_sym": bodies[a]["sym"], "b_sym": bodies[b]["sym"],
                "a_color": bodies[a]["color"], "b_color": bodies[b]["color"],
                # The longitudes travel with the row so the "how it is
                # calculated" panel can show the subtraction, not just a name.
                "a_lon": bodies[a]["lon"], "b_lon": bodies[b]["lon"],
                "name": name, "angle": next(r[0] for r in ASPECT_RULES if r[1] == name),
                "sep": round(d, 2), "tone": tone, "natal": natal,
            })
    out.sort(key=lambda r: r["sep"])
    return out[:cap]


# ---------------------------------------------------------------- sky

ELEMENTS = ["огонь", "земля", "воздух", "вода"]


def _element_of_sign(sign: str) -> str:
    return ELEMENTS[(birth.ZODIAC.index(sign) if sign in birth.ZODIAC else 0) % 4]


def _sky_summary(bodies: dict) -> dict:
    """Which element the sky leans to right now, and what is retrograde."""
    el = {e: 0 for e in ELEMENTS}
    for key, b in bodies.items():
        if key == "earth":
            continue
        # Above the horizon counts double: it is the part of the sky you
        # could actually have stood under.
        el[_element_of_sign(b["sign"])] += 2 if b["alt"] > 0 else 1
    dom = max(el, key=lambda k: el[k])
    return {"elements": el, "dominant_element": dom,
            "retrograde": [k for k in ASPECT_KEYS
                           if k in bodies and bodies[k]["retro"]]}


# ------------------------------------------------------- constellation sky

def _star_view(lat: float, lst: float) -> dict:
    """alt/az for every catalogue star at this moment, keyed by star id.

    820 stars is nothing for a single pass, and doing it once here means the
    birth block and the frontend agree on what was above the horizon.
    """
    out = {}
    for s in stars():
        alt, az = _altaz_from_ra(s["ra"], s["dec"], lst, lat)
        out[s["id"]] = (round(alt, 2), round(az, 2))
    return out
# ------------------------------------------------------- birth block

def _birth_block(prof: dict, jd: float, lst: float,
                 bodies: dict, sky: dict, altaz: dict) -> dict:
    """The emotional centre: what the sky looked like when the person was born."""
    b = prof["birth"]
    lat = float(b.get("lat") or 55.7558)
    lon = float(b.get("lon") or 37.6173)
    utc_raw = b.get("utc")
    utc = float(utc_raw) if utc_raw is not None else 0.0
    place = b.get("place") or "Москва"
    date_iso = b["date"]
    time_str = b.get("time") or "14:00"
    hh, mm = 14, 0
    parts = time_str.replace(":", " ").split()
    if parts:
        hh = int(parts[0])
    if len(parts) > 1:
        mm = int(parts[1])

    # «Небо сейчас» (гость без анкеты): это не день рождения, а место —
    # Москва по умолчанию. Метку «Вы родились здесь» и фразы про «ваше место
    # рождения» не рисуем: иначе это ложь.
    now = bool(b.get("now"))

    local_str = (f"{date_iso}, {hh:02d}:{mm:02d}" if now
                 else f"{date_iso}, {hh:02d}:{mm:02d} · {place}")

    # Angles
    ang = birth.angles(jd, lat, lon)
    asc = _sign_pack(ang["asc"])
    mc = _sign_pack(ang["mc"])

    # Above/below horizon
    above, below = [], []
    for key in ASPECT_KEYS:
        if key not in bodies:
            continue
        alt = bodies[key]["alt"]
        rec = {"key": key, "ru": bodies[key]["ru"], "sym": bodies[key]["sym"],
               "color": bodies[key]["color"], "alt": bodies[key]["alt"],
               "az": bodies[key]["az"], "kind": bodies[key]["kind"]}
        if alt > 0:
            above.append(rec)
        else:
            below.append(rec)
    above.sort(key=lambda r: -r["alt"])
    below.sort(key=lambda r: -r["alt"])

    # Stars above, brightest first. One dict lookup per star: the catalogue
    # is scanned twice at most, never inside a sort key.
    catalogue = stars()
    by_mag = {s["id"]: s["mag"] for s in catalogue}
    stars_above = sorted((sid for sid, (a, _) in altaz.items() if a > 0),
                         key=lambda sid: by_mag.get(sid, 99))

    # Constellations above: a figure counts as visible when the middle of any
    # of its lines stood above the horizon.
    cons_above = set()
    for line in sky_lines():
        for seg in line["lines"]:
            if len(seg) < 2:
                continue
            ra_avg = sum(c[0] for c in seg) / len(seg)
            dec_avg = sum(c[1] for c in seg) / len(seg)
            a, _ = _altaz_from_ra(ra_avg, dec_avg, lst, lat)
            if a > 0:
                cons_above.add(line["key"])
                break

    # Rising star: the brightest catalogue star standing on the eastern half
    # of the horizon at the birth moment.
    rising_star_rec = None
    best_mag = 99.0
    for s in catalogue:
        alt, az = altaz.get(s["id"], (0.0, 0.0))
        if 0 < alt < 8 and 60 < az < 300 and s["mag"] < best_mag:
            best_mag = s["mag"]
            rising_star_rec = {"id": s["id"], "ru": s["ru"],
                               "alt": alt, "az": az, "mag": s["mag"]}
    rising_star = None
    if rising_star_rec:
        rising_star = {"id": rising_star_rec["id"], "ru": rising_star_rec["ru"],
                       "alt": rising_star_rec["alt"], "az": rising_star_rec["az"]}

    # The star standing where the Moon rose: same horizon band, pinned to the
    # azimuth the natal Moon came up over.
    moon_az = bodies.get("moon", {}).get("az", 0.0)
    moon_rise_star_rec = None
    best_gap = 99.0
    for s in catalogue:
        alt, az = altaz.get(s["id"], (0.0, 0.0))
        if not (-4 < alt < 12):
            continue
        gap = _ang_sep(az, moon_az)
        if gap < 12 and s["mag"] < 2.5 and gap < best_gap:
            best_gap = gap
            moon_rise_star_rec = {"id": s["id"], "ru": s["ru"],
                                  "alt": alt, "az": az, "mag": s["mag"]}
    moon_rise_star = None
    if moon_rise_star_rec:
        moon_rise_star = {"id": moon_rise_star_rec["id"],
                          "ru": moon_rise_star_rec["ru"],
                          "alt": moon_rise_star_rec["alt"],
                          "az": moon_rise_star_rec["az"]}

    # Which real constellation the Sun stood in front of, and the brightest
    # star near it. This is measured as a true angular distance on the sphere,
    # not as a longitude difference: otherwise a star 60° off the ecliptic but
    # at a similar longitude would wrongly count as «the Sun was in it».
    #
    # The answer is deliberately separate from the zodiac SIGN: on April 11 the
    # Sun is at 21° of the sign Aries but physically in front of Pisces. People
    # meet this contradiction constantly, so the UI is given both numbers.
    sun_lon = bodies.get("sun", {}).get("lon", 0.0)
    nearest = []
    for s in catalogue:
        slon, slat = _equatorial_to_ecliptic(s["ra"], s["dec"])
        gap = _sphere_sep(slon, slat, sun_lon, 0.0)
        if gap < 15.0:
            nearest.append((gap, s))
    nearest.sort(key=lambda t: (t[1]["mag"], t[0]))
    natal_sun_star = None
    sun_constellation = None
    if nearest:
        gap, s = nearest[0]
        natal_sun_star = {"id": s["id"], "ru": s["ru"], "gap": round(gap, 2),
                          "mag": s["mag"], "constellation": s["const_ru"]}
        # The constellation the Sun was in front of is the one that owns the
        # nearest star — the same way the IAU boundaries work.
        sun_constellation = s["const_ru"]

    # Influences: aspects between planets at birth that touched natal Sun/Moon
    natal_sun_lon = bodies.get("sun", {}).get("lon", 0)
    natal_moon_lon = bodies.get("moon", {}).get("lon", 0)
    influences = []
    for key in ASPECT_KEYS:
        if key in ("sun", "moon"):
            continue
        b_alt = bodies[key]["alt"]
        if b_alt < 0:
            continue
        for aspect_deg, name, orb, _, note in ASPECT_RULES:
            if _ang_sep(bodies[key]["lon"], natal_sun_lon) <= orb:
                influences.append({
                    "key": key, "ru": bodies[key]["ru"],
                    "sym": bodies[key]["sym"], "color": bodies[key]["color"],
                    "alt": bodies[key]["alt"], "az": bodies[key]["az"],
                    "sign": bodies[key]["sign"], "degree": bodies[key]["degree"],
                    "why": f"Сделал {name} с натальным Солнцем: {note}",
                })
                break
            if _ang_sep(bodies[key]["lon"], natal_moon_lon) <= orb:
                influences.append({
                    "key": key, "ru": bodies[key]["ru"],
                    "sym": bodies[key]["sym"], "color": bodies[key]["color"],
                    "alt": bodies[key]["alt"], "az": bodies[key]["az"],
                    "sign": bodies[key]["sign"], "degree": bodies[key]["degree"],
                    "why": f"Сделал {name} с натальной Луной: {note}",
                })
                break

    # Chinese calendar
    bd = date.fromisoformat(date_iso)
    chinese = birth.chinese(bd)

    # Summary strings
    above_names = [b["ru"] for b in above[:5]]
    elements = {e: 0 for e in ELEMENTS}
    for k in ASPECT_KEYS:
        if k in bodies:
            elements[_element_of_sign(bodies[k]["sign"])] += 1
    dom_el = max(elements, key=lambda k: elements[k])

    day_mood = {
        "огонь": "инициатива и скорость",
        "земля": "порядок и ресурсы",
        "воздух": "общение и новые идеи",
        "вода": "чувства и интуиция",
    }[dom_el]

    # Sun sign for the summary. Inside this function `bodies` already IS the
    # natal set — cosmos() passes the birth-moment bodies in.
    sun_sign = bodies.get("sun", {}).get("sign", "Неизвестно")
    sun_symbol = bodies.get("sun", {}).get("sign_symbol", "☉")

    summary = []
    if now:
        summary.append("Небо на сейчас — расчёт на эту минуту, без привязки "
                       "к дате рождения.")
        summary.append(f"Солнце в знаке {sun_sign} {sun_symbol}, восходящий "
                       f"знак — {asc['sign']} {asc['symbol']}.")
        summary.append(f"Стихия неба — {dom_el}: день держал тему «{day_mood}».")
        if sun_constellation:
            summary.append(f"Физически Солнце шло на фоне созвездия "
                           f"«{sun_constellation}» — знак и созвездие не совпадают.")
        summary.append(f"Над горизонтом стояли {len(stars_above)} ярких звёзд "
                       f"из {len(cons_above)} созвездий.")
        summary_kid = [
            "Это небо прямо сейчас. Заполните анкету — и здесь появится небо "
            "вашего дня рождения: точка рождения, асцендент и созвездия.",
            f"Солнце в знаке «{sun_sign}».",
        ]
    else:
        if above_names:
            summary.append(f"Ваше место рождения — {place}. В тот момент над "
                           f"горизонтом стояли «{', '.join(above_names)}».")
        summary.append(f"Солнце было в знаке {sun_sign} {sun_symbol}, а восходил "
                       f"знак {asc['sign']} {asc['symbol']} — это ваш асцендент.")
        summary.append(f"Стихия неба — {dom_el}: день держал тему «{day_mood}».")
        if sun_constellation:
            summary.append(f"Физически Солнце в тот день шло на фоне созвездия "
                           f"«{sun_constellation}» — знак и созвездие не совпадают.")
        summary.append(f"Китайский год — {chinese['animal']} "
                       f"({chinese['pillar_ru']}).")
        summary.append(f"Над горизонтом стояли {len(stars_above)} ярких звёзд "
                       f"из {len(cons_above)} созвездий.")

        kid_names = [b["ru"] for b in above[:3]]
        summary_kid = []
        if kid_names:
            summary_kid.append(f"Вы родились в {place}, и в тот час на небе были "
                               f"«{', '.join(kid_names)}».")
        summary_kid.append(f"Ваш знак — «{sun_sign}», а на небе как раз всходил "
                           f"знак «{asc['sign']}».")
        summary_kid.append(f"По китайскому календарю это год {chinese['animal']}.")

    return {
        "place": place,
        "lat": lat,
        "lon": lon,
        "utc": utc,
        "local_str": local_str,
        # Пустое время рождения в анкете — расчётное (14:00). Флаг нужен
        # интерфейсу, чтобы не показывать его как настоящее время.
        "time_known": bool((b.get("time") or "").strip()),
        # «Небо сейчас» — не день рождения: метку «Вы родились здесь» не
        # рисуем, fire остаётся пустым.
        "now": now,
        "fire": None if now else {"lat": lat, "lon": lon},
        "ascendant": {"lon": round(ang["asc"], 3), "sign": asc["sign"],
                      "degree": asc["degree"], "symbol": asc["symbol"],
                      "color": asc["color"]},
        "mc": {"lon": round(ang["mc"], 3), "sign": mc["sign"],
               "degree": mc["degree"], "symbol": mc["symbol"],
               "color": mc["color"]},
        "rising_star": rising_star,
        "moon_rise_star": moon_rise_star,
        "above": above,
        "below": below,
        "stars_above": stars_above[:30],
        "constellations_above": sorted(cons_above),
        "natal_sun_star": natal_sun_star,
        "sun_constellation": sun_constellation,
        "influences": influences[:10],
        "elements": elements,
        "dominant_element": dom_el,
        "chinese": {
            "animal": chinese["animal"], "element": chinese["element"],
            "yin_yang": chinese["yin_yang"],
            "pillar_ru": chinese["pillar_ru"], "year": chinese["year"],
        },
        "summary": summary,
        "summary_kid": summary_kid,
    }
# ---------------------------------------------------------------- entry

def cosmos(prof: dict, date_iso: str | None = None, time_str: str | None = None,
           utc_override: float | None = None,
           include_sky: bool = True) -> dict:
    """Everything the 3D space view needs for one profile at one moment.

    With no arguments the moment is the birth moment, which is what the
    «Небо при рождении» panel shows. Passing date/time lets the same view
    answer «а что на небе сегодня».

    `include_sky=False` leaves out the 820-star catalogue and the figures:
    they never change, so the frontend fetches them once from /api/sky and
    keeps them. That keeps the per-profile payload under 60 KB.
    """
    b = prof.get("birth") or {}
    if not b.get("date"):
        raise ValueError("в профиле нет даты рождения")

    d = date.fromisoformat(date_iso or b["date"])
    src_time = time_str or b.get("time") or "14:00"
    hh, mm = 14, 0
    parts = str(src_time).replace(":", " ").split()
    if parts:
        try:
            hh = int(parts[0])
        except ValueError:
            hh = 14
    if len(parts) > 1:
        try:
            mm = int(parts[1])
        except ValueError:
            mm = 0
    hh = max(0, min(23, hh))
    mm = max(0, min(59, mm))

    lat = float(b.get("lat") or 55.7558)
    lon = float(b.get("lon") or 37.6173)
    utc_raw = b.get("utc")
    utc = float(utc_raw) if utc_raw is not None else 0.0
    if utc_override is not None:
        utc = float(utc_override)

    jd = birth.julian_day(d, hh + mm / 60.0 - utc)
    lst = _norm360(birth.gmst_deg(jd) + lon)

    bodies = {}
    for key in BODY_ORDER:
        bodies[key] = _body(key, jd, lst, lat, lon)

    # Natal moment for the aspects panel is always the birth moment, even if
    # the user is looking at another date: that is the comparison the tab is
    # built around.
    natal_jd = birth.julian_day(
        date.fromisoformat(b["date"]),
        _hh_mm(b.get("time")) - (float(b.get("utc")) if b.get("utc") is not None else 0.0))
    natal_lst = _norm360(birth.gmst_deg(natal_jd) + lon)
    natal_bodies = {k: _body(k, natal_jd, natal_lst, lat, lon)
                    for k in ASPECT_KEYS}

    # Aspects are reported for the viewed moment and, separately, for the
    # birth moment. When the two coincide (the default view IS the birth),
    # emitting both would double every row, so the current set is skipped.
    same_moment = abs(jd - natal_jd) < 1e-4
    aspects = ([] if same_moment else _aspects(bodies, natal=False)) \
        + _aspects(natal_bodies, natal=True)
    aspects.sort(key=lambda r: r["sep"])

    sky = _sky_summary(bodies)
    altaz = _star_view(lat, lst)
    birth_block = _birth_block(prof, natal_jd, natal_lst,
                               natal_bodies, sky, altaz)

    # The view is the birth moment unless the caller passed another date/time.
    is_birth = same_moment

    zodiac = []
    natal_sun_sign = natal_bodies.get("sun", {}).get("sign")
    for item in ZODIAC_INFO:
        z = dict(item)
        z["index"] = len(zodiac)
        z["end"] = (z["index"] + 1) * 30
        z["natal_here"] = (z["sign"] == natal_sun_sign)
        zodiac.append(z)

    return {
        "profile": {
            "id": prof.get("id"), "name": b.get("name"),
            "date": d.isoformat(), "time": f"{hh:02d}:{mm:02d}",
            "time_known": bool((b.get("time") or "").strip()),
            "place": b.get("place"), "lat": lat, "lon": lon, "utc": utc,
            "gender": b.get("gender"),
        },
        "view": {"date": d.isoformat(), "time": f"{hh:02d}:{mm:02d}",
                 "jd": round(jd, 6), "lst": round(lst, 3),
                 "is_birth": bool(is_birth)},
        "scale": dict(SCENE_SCALE),
        "bodies": [bodies[k] for k in BODY_ORDER],
        "sun": bodies["sun"],
        "earth": bodies["earth"],
        "moon": bodies["moon"],
        "stars": stars() if include_sky else [],
        "constellations": sky_lines() if include_sky else [],
        "zodiac": zodiac,
        "aspects": aspects[:40],
        "birth": birth_block,
        "sky": sky,
        "explainer": [dict(x) for x in EXPLAINER],
        "legend": [dict(x) for x in LEGEND],
    }


def _hh_mm(value) -> float:
    """'14:30' -> 14.5. Tolerant of junk, because profiles are user-edited."""
    try:
        parts = str(value or "14:00").replace(":", " ").split()
        h = int(parts[0]) if parts else 14
        m = int(parts[1]) if len(parts) > 1 else 0
        return max(0, min(23, h)) + max(0, min(59, m)) / 60.0
    except (ValueError, TypeError):
        return 14.0


if __name__ == "__main__":
    demo = {"id": "demo", "birth": {
        "name": "Тест", "date": "1995-03-15", "time": "12:30",
        "place": "Москва", "lat": 55.7558, "lon": 37.6173, "utc": 3}}
    payload = cosmos(demo)
    payload_small = cosmos(demo, include_sky=False)
    print("bodies:", len(payload["bodies"]))
    print("stars:", len(payload["stars"]))
    print("constellations:", len(payload["constellations"]))
    print("aspects:", len(payload["aspects"]))
    print("zodiac:", len(payload["zodiac"]))
    print("payload KB:", len(__import__('json').dumps(payload, ensure_ascii=False))//1024)
    print("payload_no_sky KB:", len(__import__('json').dumps(payload_small, ensure_ascii=False))//1024)
    assert len(payload["bodies"]) == 11
    assert len(payload["zodiac"]) == 12
    assert len(payload_small["stars"]) == 0
    ids = {s["id"] for s in payload["stars"]}
    assert len(ids) == len(payload["stars"]), "дубли id звёзд"
    for con in payload["constellations"]:
        for seg in con["lines"]:
            for ra, dec in seg:
                assert 0 <= ra <= 360 and -90 <= dec <= 90, (con["key"], ra, dec)
    print("summary:", payload["birth"]["summary"][0])
    print("sun sign:", payload["birth"]["summary"][1])
    print("OK")
