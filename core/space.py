"""Space layer: real ephemerides for the Space tab.

Planets use the JPL "approximate positions" Keplerian elements
(Standish, 1800-2050, accuracy ~1' for the inner planets and ~few
arcminutes for the outer ones). The Moon uses Meeus' low-precision
series (a few arcminutes). The Sun reuses the existing formula.

Everything is computed locally from the birth date/time/place:
no network, no external ephemeris files.
"""
from __future__ import annotations

import math
from datetime import date, datetime

from core.birth import (julian_day, gmst_deg, sun_longitude, moon_longitude,
                        angles, sign_of, matrix_of_destiny, arcana, ZODIAC,
                        matrix_steps)
from core.glossary import ARCANA as ARCANA_FULL, MATRIX_POINTS

D2R = math.pi / 180.0
R2D = 180.0 / math.pi
TAU = math.pi * 2.0
EPS = 23.4392911

ZODIAC_SIGNS = [
    ("Овен", "♈", "#ff8a5c"), ("Телец", "♉", "#7dd3a0"),
    ("Близнецы", "♊", "#7dd3fc"), ("Рак", "♋", "#60a5fa"),
    ("Лев", "♌", "#fb923c"), ("Дева", "♍", "#86efac"),
    ("Весы", "♎", "#a5b4fc"), ("Скорпион", "♏", "#818cf8"),
    ("Стрелец", "♐", "#fbbf24"), ("Козерог", "♑", "#94a3b8"),
    ("Водолей", "♒", "#67e8f9"), ("Рыбы", "♓", "#93c5fd"),
]

# key, ru, symbol, colour, display size, orbital period (years),
# JPL elements: a, e, I, L, long.peri, long.node
# and their rates per Julian century.
PLANETS = [
    {
        "key": "mercury", "ru": "Меркурий", "symbol": "☿", "color": "#cbd5e1",
        "size": 0.38, "period": 0.2408,
        "el": (0.38709927, 0.20563593, 7.00497902, 252.25032350,
               77.45779628, 48.33076593),
        "rate": (0.00000037, 0.00001906, -0.00594749, 149472.67411175,
                 0.16047689, -0.12534081),
    },
    {
        "key": "venus", "ru": "Венера", "symbol": "♀", "color": "#fde68a",
        "size": 0.95, "period": 0.6152,
        "el": (0.72333566, 0.00677672, 3.39467605, 181.97909950,
               131.60246718, 76.67984255),
        "rate": (0.00000390, -0.00004107, -0.00078890, 58517.81538729,
                 0.00268329, -0.27769418),
    },
    {
        "key": "mars", "ru": "Марс", "symbol": "♂", "color": "#f87171",
        "size": 0.53, "period": 1.8808,
        "el": (1.52371034, 0.09339410, 1.84969142, -4.55343205,
               -23.94362959, 49.55953891),
        "rate": (0.00001847, 0.00007882, -0.00813131, 19140.30268499,
                 0.44441088, -0.29257343),
    },
    {
        "key": "jupiter", "ru": "Юпитер", "symbol": "♃", "color": "#fdba74",
        "size": 2.5, "period": 11.862,
        "el": (5.20288700, 0.04838624, 1.30439695, 34.39644051,
               14.72847983, 100.47390909),
        "rate": (-0.00011607, -0.00013253, -0.00183714, 3034.74612775,
                 0.21252668, 0.20469106),
    },
    {
        "key": "saturn", "ru": "Сатурн", "symbol": "♄", "color": "#fcd34d",
        "size": 2.1, "period": 29.457,
        "el": (9.53667594, 0.05386179, 2.48599187, 49.95424423,
               92.59887831, 113.66242448),
        "rate": (-0.00125060, -0.00050991, 0.00193609, 1222.49362201,
                 -0.41897216, -0.28867794),
    },
    {
        "key": "uranus", "ru": "Уран", "symbol": "♅", "color": "#a5f3fc",
        "size": 1.6, "period": 84.011,
        "el": (19.18916464, 0.04725744, 0.77263783, 313.23810451,
               170.95427630, 74.01692503),
        "rate": (-0.00196176, -0.00004397, -0.00242939, 428.48202785,
                 0.40805281, 0.04240589),
    },
    {
        "key": "neptune", "ru": "Нептун", "symbol": "♆", "color": "#93c5fd",
        "size": 1.55, "period": 164.79,
        "el": (30.06992276, 0.00859048, 1.77004347, -55.12002969,
               44.96476227, 131.78422574),
        "rate": (0.00026291, 0.00005105, 0.00035372, 218.45945325,
                 -0.32241464, -0.00508664),
    },
    {
        "key": "pluto", "ru": "Плутон", "symbol": "♇", "color": "#d8b4fe",
        "size": 0.3, "period": 247.94,
        "el": (39.48211675, 0.24882730, 17.14001206, 238.92903833,
               224.06891629, 110.30393684),
        "rate": (-0.00031596, 0.00005170, 0.00004818, 145.20780515,
                 -0.04062942, -0.01183482),
    },
]

EARTH_EL = (1.00000261, 0.01671123, -0.00001531, 100.46457166,
            102.93768193, 0.0)
EARTH_RATE = (0.00000562, -0.00004392, -0.01294668, 35999.37244981,
              0.32327364, 0.0)


# ------------------------------------------------------------ maths

def _norm360(x: float) -> float:
    return x % 360.0


def _wrap180(x: float) -> float:
    return ((x + 180.0) % 360.0) - 180.0


def _elements(el, rate, T: float):
    a = el[0] + rate[0] * T
    e = el[1] + rate[1] * T
    inc = el[2] + rate[2] * T
    L = el[3] + rate[3] * T
    peri = el[4] + rate[4] * T
    node = el[5] + rate[5] * T
    return a, e, inc, L, peri, node


def _kepler(M: float, e: float) -> float:
    """Solve E - e sin E = M (radians) by Newton's method."""
    E = M if e < 0.8 else math.pi
    for _ in range(12):
        f = E - e * math.sin(E) - M
        d = 1.0 - e * math.cos(E)
        E -= f / d
        if abs(f) < 1e-10:
            break
    return E


def helio_xyz(el, rate, T: float):
    """Heliocentric ecliptic rectangular coordinates, AU."""
    a, e, inc, L, peri, node = _elements(el, rate, T)
    M = math.radians(_norm360(L - peri))
    w = math.radians(_wrap180(peri - node))
    om = math.radians(node)
    i = math.radians(inc)
    E = _kepler(M, e)
    xp = a * (math.cos(E) - e)
    yp = a * math.sqrt(max(0.0, 1.0 - e * e)) * math.sin(E)
    cw, sw = math.cos(w), math.sin(w)
    co, so = math.cos(om), math.sin(om)
    ci, si = math.cos(i), math.sin(i)
    x = (cw * co - sw * so * ci) * xp + (-sw * co - cw * so * ci) * yp
    y = (cw * so + sw * co * ci) * xp + (-sw * so + cw * co * ci) * yp
    z = (sw * si) * xp + (cw * si) * yp
    return x, y, z


def _geo(key: str, jd: float):
    """Geocentric ecliptic longitude/latitude/distance of a planet."""
    T = (jd - 2451545.0) / 36525.0
    ex, ey, ez = helio_xyz(EARTH_EL, EARTH_RATE, T)
    for p in PLANETS:
        if p["key"] != key:
            continue
        px, py, pz = helio_xyz(p["el"], p["rate"], T)
        dx, dy, dz = px - ex, py - ey, pz - ez
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        lon = _norm360(math.degrees(math.atan2(dy, dx)))
        lat = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
        return lon, lat, dist
    return 0.0, 0.0, 0.0


def _helio_all(jd: float):
    T = (jd - 2451545.0) / 36525.0
    out = []
    for p in PLANETS:
        x, y, z = helio_xyz(p["el"], p["rate"], T)
        a, e, inc, L, peri, node = _elements(p["el"], p["rate"], T)
        out.append({
            "key": p["key"], "ru": p["ru"], "symbol": p["symbol"],
            "color": p["color"], "size": p["size"], "period": p["period"],
            "x": round(x, 6), "y": round(y, 6), "z": round(z, 6),
            "a": round(a, 6), "e": round(e, 6), "i": round(inc, 4),
            "lon": round(_norm360(math.degrees(math.atan2(y, x))), 2),
            "dist": round(math.sqrt(x * x + y * y + z * z), 5),
            "orbit": _orbit_points(p["el"], p["rate"], T),
        })
    return out


def _orbit_points(el, rate, T: float, n: int = 140):
    """Sample one full orbit as heliocentric ecliptic points (AU)."""
    a, e, inc, L, peri, node = _elements(el, rate, T)
    w = math.radians(_wrap180(peri - node))
    om = math.radians(node)
    i = math.radians(inc)
    cw, sw = math.cos(w), math.sin(w)
    co, so = math.cos(om), math.sin(om)
    ci, si = math.cos(i), math.sin(i)
    b = a * math.sqrt(max(0.0, 1.0 - e * e))
    pts = []
    for k in range(n + 1):
        E = TAU * k / n
        xp = a * (math.cos(E) - e)
        yp = b * math.sin(E)
        x = (cw * co - sw * so * ci) * xp + (-sw * co - cw * so * ci) * yp
        y = (cw * so + sw * co * ci) * xp + (-sw * so + cw * co * ci) * yp
        z = (sw * si) * xp + (cw * si) * yp
        pts.append([round(x, 5), round(y, 5), round(z, 5)])
    return pts


def _moon(jd: float):
    """Moon longitude/latitude/distance (Meeus, low precision)."""
    d = jd - 2451545.0
    L = 218.316 + 13.176396 * d
    M = math.radians(134.963 + 13.064993 * d)
    F = math.radians(93.272 + 13.229350 * d)
    lon = _norm360(L + 6.289 * math.sin(M))
    lat = 5.128 * math.sin(F)
    dist = 385001.0 - 20905.0 * math.cos(M)
    return lon, lat, dist


def _equatorial(lon: float, lat: float):
    """Ecliptic -> equatorial (RA/Dec) in degrees."""
    eps = math.radians(EPS)
    l = math.radians(lon)
    b = math.radians(lat)
    ra = math.atan2(math.sin(l) * math.cos(eps) - math.tan(b) * math.sin(eps),
                    math.cos(l))
    dec = math.asin(math.sin(b) * math.cos(eps)
                    + math.cos(b) * math.sin(eps) * math.sin(l))
    return _norm360(math.degrees(ra)), math.degrees(dec)


def _horizontal(ra: float, dec: float, lst: float, lat: float):
    """Equatorial -> altitude/azimuth for the observer."""
    H = math.radians(_wrap180(lst - ra))
    d = math.radians(dec)
    phi = math.radians(lat)
    alt = math.asin(math.sin(d) * math.sin(phi)
                    + math.cos(d) * math.cos(phi) * math.cos(H))
    az = math.atan2(math.sin(H),
                    math.cos(H) * math.sin(phi) - math.tan(d) * math.cos(phi))
    return math.degrees(alt), _norm360(math.degrees(az) + 180.0)


def _sign(lon: float) -> dict:
    name, deg = sign_of(lon)
    idx = ZODIAC.index(name)
    return {"sign": name, "degree": round(deg, 2),
            "symbol": ZODIAC_SIGNS[idx][1], "color": ZODIAC_SIGNS[idx][2],
            "index": idx}


def _phase(elong: float) -> tuple[str, float]:
    illum = (1.0 - math.cos(math.radians(elong))) / 2.0
    e = elong % 360.0
    if e < 22.5 or e >= 337.5:
        name = "Новолуние"
    elif e < 67.5:
        name = "Молодая растущая"
    elif e < 112.5:
        name = "Первая четверть"
    elif e < 157.5:
        name = "Растущая"
    elif e < 202.5:
        name = "Полнолуние"
    elif e < 247.5:
        name = "Убывающая"
    elif e < 292.5:
        name = "Последняя четверть"
    else:
        name = "Старая убывающая"
    return name, round(illum, 3)


# ------------------------------------------------------------ scene

def scene(prof: dict, date_iso: str | None = None,
          time_str: str | None = None,
          utc_override: float | None = None) -> dict:
    b = prof["birth"]
    d = date.fromisoformat(date_iso or b["date"])
    hh, mm = 14, 0
    src_time = time_str or b.get("time") or "14:00"
    parts = src_time.replace(":", " ").split()
    if parts:
        hh = int(parts[0])
    if len(parts) > 1:
        mm = int(parts[1])

    lat = float(b.get("lat") or 55.7558)
    lon = float(b.get("lon") or 37.6173)
    utc = float(b.get("utc") or 0)
    if utc_override is not None:
        utc = float(utc_override)

    jd = julian_day(d, hh + mm / 60.0 - utc)
    lst = _norm360(gmst_deg(jd) + lon)
    ang = angles(jd, lat, lon)

    sun_lon = sun_longitude(jd)
    sun_ra, sun_dec = _equatorial(sun_lon, 0.0)
    sun_alt, sun_az = _horizontal(sun_ra, sun_dec, lst, lat)

    moon_lon, moon_lat, moon_dist = _moon(jd)
    moon_ra, moon_dec = _equatorial(moon_lon, moon_lat)
    moon_alt, moon_az = _horizontal(moon_ra, moon_dec, lst, lat)
    phase_name, illum = _phase(_norm360(moon_lon - sun_lon))

    planets = []
    for p in PLANETS:
        plon, plat, dist = _geo(p["key"], jd)
        lon_prev, _, _ = _geo(p["key"], jd - 0.5)
        lon_next, _, _ = _geo(p["key"], jd + 0.5)
        speed = _wrap180(lon_next - lon_prev)
        ra, dec = _equatorial(plon, plat)
        alt, az = _horizontal(ra, dec, lst, lat)
        item = {
            "key": p["key"], "ru": p["ru"], "symbol": p["symbol"],
            "color": p["color"], "size": p["size"], "period": p["period"],
            "lon": round(plon, 3), "lat": round(plat, 3),
            "dist": round(dist, 4),
            "ra": round(ra, 3), "dec": round(dec, 3),
            "alt": round(alt, 2), "az": round(az, 2),
            "speed": round(speed, 4),
            "retro": speed < 0,
        }
        item.update(_sign(plon))
        planets.append(item)

    asc = {"lon": round(ang["asc"], 3)}
    asc.update(_sign(ang["asc"]))
    mc = {"lon": round(ang["mc"], 3)}
    mc.update(_sign(ang["mc"]))
    desc = {"lon": round((ang["asc"] + 180) % 360, 3)}
    desc.update(_sign((ang["asc"] + 180) % 360))
    ic = {"lon": round((ang["mc"] + 180) % 360, 3)}
    ic.update(_sign((ang["mc"] + 180) % 360))

    sun = {
        "lon": round(sun_lon, 3), "lat": 0.0, "dist": 1.0,
        "ra": round(sun_ra, 3), "dec": round(sun_dec, 3),
        "alt": round(sun_alt, 2), "az": round(sun_az, 2),
    }
    sun.update(_sign(sun_lon))

    moon = {
        "lon": round(moon_lon, 3), "lat": round(moon_lat, 3),
        "dist": round(moon_dist, 0),
        "ra": round(moon_ra, 3), "dec": round(moon_dec, 3),
        "alt": round(moon_alt, 2), "az": round(moon_az, 2),
        "phase": phase_name, "illum": illum,
    }
    moon.update(_sign(moon_lon))

    T = (jd - 2451545.0) / 36525.0
    ex, ey, ez = helio_xyz(EARTH_EL, EARTH_RATE, T)
    ea, ee, einst, EL, Eperi, Enode = _elements(EARTH_EL, EARTH_RATE, T)
    earth = {
        "key": "earth", "ru": "Земля", "symbol": "⊕", "color": "#60a5fa",
        "size": 1.0, "period": 1.0,
        "x": round(ex, 6), "y": round(ey, 6), "z": round(ez, 6),
        "a": round(ea, 6), "e": round(ee, 6), "i": round(einst, 4),
        "lon": round(_norm360(math.degrees(math.atan2(ey, ex))), 2),
        "dist": round(math.sqrt(ex * ex + ey * ey + ez * ez), 5),
        "orbit": _orbit_points(EARTH_EL, EARTH_RATE, T),
    }

    return {
        "profile": {
            "id": prof.get("id"), "name": b.get("name"),
            "date": d.isoformat(), "time": f"{hh:02d}:{mm:02d}",
            "place": b.get("place"), "lat": lat, "lon": lon, "utc": utc,
            "gender": b.get("gender"),
        },
        "jd": round(jd, 6),
        "lst": round(lst, 3),
        "obliquity": EPS,
        "sun": sun,
        "moon": moon,
        "planets": planets,
        "angles": {"asc": asc, "mc": mc, "desc": desc, "ic": ic},
        "solar": _helio_all(jd),
        "earth": earth,
        "arcana": [{**arcana(i), "full": ARCANA_FULL.get(i, "")}
                   for i in range(1, 23)],
        # Разбор «как считается» на числах этого человека + значения точек.
        "matrix_steps": matrix_steps(d),
        "matrix_points": MATRIX_POINTS,
        "zodiac": [
            {"sign": s[0], "symbol": s[1], "color": s[2],
             "start": i * 30, "end": (i + 1) * 30}
            for i, s in enumerate(ZODIAC_SIGNS)
        ],
        "matrix": prof.get("matrix") or {
            "raw": matrix_of_destiny(d),
            "labels": {},
        },
        "night": sun_alt < 0,
    }