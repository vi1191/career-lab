"""Birth layer: matrix of destiny, sky positions, Chinese calendar.

Every value is computed from the birth date, time and place.
Nothing is read from external files, so any date works, not just one.
"""
from __future__ import annotations

import math
from datetime import date

from core.symbols import ARCANA as _ARCANA_SYMBOLS

ZODIAC = ["Овен", "Телец", "Близнецы", "Рак", "Лев", "Дева",
          "Весы", "Скорпион", "Стрелец", "Козерог", "Водолей", "Рыбы"]

ANIMALS = ["Крыса", "Бык", "Тигр", "Кролик", "Дракон", "Змея",
           "Лошадь", "Коза", "Обезьяна", "Петух", "Собака", "Свинья"]

STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
STEMS_RU = ["ян-Дерево", "инь-Дерево", "ян-Огонь", "инь-Огонь",
            "ян-Земля", "инь-Земля", "ян-Металл", "инь-Металл",
            "ян-Вода", "инь-Вода"]
BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

# Arcana 1..22 as used by the matrix of destiny. Имена и короткие подписи
# берутся из паспорта смысла (core.symbols), чтобы не держать два списка.
ARCANA = {n: (s["name"], s["keywords"]) for n, s in _ARCANA_SYMBOLS.items()}


def arcana(n: int) -> dict:
    name, meaning = ARCANA.get(n, ("—", ""))
    return {"value": n, "name": name, "meaning": meaning}


# ------------------------------------------------------------------- matrix

def digit_sum(n: int) -> int:
    return sum(int(c) for c in str(abs(n)))


def reduce_22(n: int) -> int:
    """Fold a number into 1..22 by summing its digits.

    This is the standard rule of the matrix of destiny: 23 -> 5,
    1987 -> 25 -> 7, 48 -> 12. (Subtracting 22 gives different arcana
    and leaves day 23+ without a card, so it is not used.)
    """
    n = abs(n)
    while n > 22:
        n = sum(int(c) for c in str(n))
    return n or 22


def matrix_of_destiny(d: date) -> dict:
    """Matrix numbers. Every value is folded into 1..22."""
    day = reduce_22(d.day)
    month = reduce_22(d.month)
    year = reduce_22(d.year)                                  # 1991 -> 20
    karma = reduce_22(day + month + year)                     # 35 -> 8
    center = reduce_22(day + month + year + karma)            # 43 -> 7
    comfort = reduce_22(day + month + year + karma + center)  # 50 -> 5
    career = reduce_22(day + year)                            # 31 -> 4
    money = reduce_22(reduce_22(month + year) + center)       # 24 -> 6; 6+7 -> 13
    father_male = reduce_22(day + month)                      # 15
    father_female = money
    mother_male = reduce_22(father_female + center)
    mother_female = reduce_22(father_male + center)
    return {
        "day": day,
        "month": month,
        "year": year,
        "karma": karma,
        "center": center,
        "comfort": comfort,
        "career": career,
        "money": money,
        "talents": [day, reduce_22(day + comfort)],
        "ancestral": {
            "father_male": father_male,
            "mother_male": mother_male,
            "father_female": father_female,
            "mother_female": mother_female,
        },
    }


def fold_chain(n: int) -> str:
    """Цепочка свёртки числа до 1..22, для показа «как считается».

    1991 -> «1991 → 1+9+9+1 = 20», 35 -> «35 → 3+5 = 8», 7 -> «7».
    """
    n = abs(int(n))
    if n <= 22:
        return str(n)
    parts = [str(n)]
    while n > 22:
        digits = "+".join(list(str(n)))
        n = sum(int(c) for c in str(n))
        parts.append(f"{digits} = {n}")
    return " → ".join(parts)


def matrix_steps(d: date) -> list[dict]:
    """Пошаговый разбор матрицы: что складываем, что выходит, какой аркан.

    Шаг идёт в порядке вычисления, значения берутся те же, что и в
    matrix_of_destiny: день/месяц/год сначала сворачиваются сами по себе,
    дальше складываются уже свёрнутые числа.
    """
    raw = matrix_of_destiny(d)
    day, month, year = raw["day"], raw["month"], raw["year"]
    karma, center = raw["karma"], raw["center"]
    anc = raw["ancestral"]

    def step(key, label, expression, source, value):
        return {
            "key": key,
            "label": label,
            "expression": expression,       # что складываем, словами
            "fold": fold_chain(source),     # как число стало 1..22
            "value": value,
            "arcana": arcana(value),
        }

    return [
        step("day", "День", f"число рождения {d.day}", d.day, day),
        step("month", "Месяц", f"месяц рождения {d.month}", d.month, month),
        step("year", "Год", f"год рождения {d.year}", d.year, year),
        step("karma", "Карма",
             f"день + месяц + год = {day} + {month} + {year} = {day + month + year}",
             day + month + year, karma),
        step("center", "Центр",
             f"всё выше + карма = {day + month + year} + {karma} = {day + month + year + karma}",
             day + month + year + karma, center),
        step("comfort", "Комфорт",
             f"всё выше + центр = {day + month + year + karma} + {center} = {day + month + year + karma + center}",
             day + month + year + karma + center, raw["comfort"]),
        step("career", "Занятость", f"день + год = {day} + {year} = {day + year}",
             day + year, raw["career"]),
        step("money", "Деньги",
             f"месяц + год = {month} + {year} → {reduce_22(month + year)}, затем + центр = {reduce_22(month + year)} + {center} = {reduce_22(month + year) + center}",
             reduce_22(month + year) + center, raw["money"]),
        step("father_male", "Род по отцу", f"день + месяц = {day} + {month} = {day + month}",
             day + month, anc["father_male"]),
        step("mother_female", "Род по матери (жен.)",
             f"род по отцу + центр = {anc['father_male']} + {center} = {anc['father_male'] + center}",
             anc["father_male"] + center, anc["mother_female"]),
        step("father_female", "Род по отцу (жен.)",
             "совпадает с точкой «Деньги»", anc["father_female"], anc["father_female"]),
        step("mother_male", "Род по матери (муж.)",
             # Считается из «рода по отцу (жен.)», а не из «рода по матери
             # (жен.)»: в matrix_of_destiny mother_male = fold(father_female +
             # центр). У профиля Алексея эти две точки случайно совпали
             # (обе 6), и ошибка в подписи была не видна; на детских датах
             # они расходятся, и шаг начинал показывать чужое сложение
             # рядом с правильным числом.
             f"род по отцу (жен.) + центр = {anc['father_female']} + {center}"
             f" = {anc['father_female'] + center}",
             anc["father_female"] + center, anc["mother_male"]),
    ]


# ---------------------------------------------------------- sky (astronomy)

def julian_day(d: date, hour_ut: float) -> float:
    y, m = d.year, d.month
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return (math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1))
            + d.day + b - 1524.5 + hour_ut / 24.0)


def gmst_deg(jd: float) -> float:
    return (280.46061837 + 360.98564736629 * (jd - 2451545.0)) % 360.0


def sun_longitude(jd: float) -> float:
    d = jd - 2451545.0
    mean = 280.460 + 0.9856474 * d
    g = math.radians(357.528 + 0.9856003 * d)
    return (mean + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) % 360.0


def moon_longitude(jd: float) -> float:
    d = jd - 2451545.0
    mean = 218.316 + 13.176396 * d
    m = math.radians(134.963 + 13.064993 * d)      # Moon anomaly
    ms = math.radians(357.529 + 0.98560028 * d)    # Sun anomaly
    d_el = math.radians(297.850 + 12.190749 * d)   # elongation
    f = math.radians(93.272 + 13.229350 * d)       # argument of latitude
    return (mean + 6.289 * math.sin(m) + 1.274 * math.sin(2 * d_el - m)
            + 0.658 * math.sin(2 * d_el) + 0.214 * math.sin(2 * m)
            - 0.186 * math.sin(ms) - 0.114 * math.sin(2 * f)) % 360.0


def angles(jd: float, lat: float, lon: float) -> dict:
    ramc = math.radians((gmst_deg(jd) + lon) % 360.0)
    eps = math.radians(23.4393)
    phi = math.radians(lat)
    asc = math.degrees(math.atan2(
        math.cos(ramc),
        -(math.sin(ramc) * math.cos(eps) + math.tan(phi) * math.sin(eps))))
    mc = math.degrees(math.atan2(math.sin(ramc), math.cos(ramc) * math.cos(eps)))
    return {"asc": asc % 360.0, "mc": mc % 360.0}


def sign_of(lon: float) -> tuple[str, float]:
    idx = int(lon // 30) % 12
    return ZODIAC[idx], lon - idx * 30


def moon_phase_name(elong: float) -> str:
    """Фаза Луны по элонгации Солнце–Луна (0..360°).

    Названия — ключи `core.symbols.MOON_PHASES`: фаза отвечает за темп
    цикла, а не за «какой я», поэтому и оси у неё свои.
    """
    e = elong % 360.0
    if e < 22.5 or e >= 337.5:
        return "Новолуние"
    if e < 67.5:
        return "Молодая растущая"
    if e < 112.5:
        return "Первая четверть"
    if e < 157.5:
        return "Растущая"
    if e < 202.5:
        return "Полнолуние"
    if e < 247.5:
        return "Убывающая"
    if e < 292.5:
        return "Последняя четверть"
    return "Старая убывающая"


def celestial(d: date, hh: int, mm: int, utc_offset: float,
              lat: float, lon: float) -> dict:
    jd = julian_day(d, hh + mm / 60 - utc_offset)
    ang = angles(jd, lat, lon)
    out = {}
    lons = {}
    for key, lon_deg in (("sun", sun_longitude(jd)),
                         ("moon", moon_longitude(jd)),
                         ("asc", ang["asc"]),
                         ("mc", ang["mc"])):
        sign, deg = sign_of(lon_deg)
        out[key] = {"sign": sign, "degree": round(deg, 1)}
        lons[key] = lon_deg

    # Планеты в знаках — та же натальная карта, что и в космосе. Берём
    # геоцентрические долготы из core.space (локальный импорт: space сам
    # импортирует birth, на уровне модуля был бы цикл).
    # Ретроградность считаем той же разностью долгот, что и в core.space:
    # долгота на полсуток вперёд минус текущая, знак минус — движение назад.
    from core.space import PLANETS, _geo
    for planet in PLANETS:
        plon, _plat, _dist = _geo(planet["key"], jd)
        sign, deg = sign_of(plon)
        next_lon = _geo(planet["key"], jd + 0.5)[0]
        step = (next_lon - plon + 180.0) % 360.0 - 180.0
        out[planet["key"]] = {"sign": sign, "degree": round(deg, 1),
                              "retro": step < 0}

    # Фаза Луны — аспект Солнце–Луна, темп цикла.
    out["phase"] = moon_phase_name((lons["moon"] - lons["sun"]) % 360.0)
    return out


# Точки карты, между которыми считаем аспекты. Солнце и Луна — характер и
# эмоции, ASC — как человека видят, MC — публичная позиция: без них половина
# натальной карты выпадала из расчёта.
ASPECT_POINTS = ("sun", "moon", "asc", "mc", "mercury", "venus", "mars",
                 "jupiter", "saturn", "uranus", "neptune", "pluto")

# Аспекты: (имя, угол, орб в градусах, характер). Характер "tension" —
# напряжение, "harmony" — согласованность, "blend" — слияние (оно не считается
# ни тем, ни другим: два знака в одном градусе — это не баланс, а один знак).
ASPECTS = (
    ("соединение", 0.0, 8.0, "blend"),
    ("секстиль", 60.0, 6.0, "harmony"),
    ("квадрат", 90.0, 6.0, "tension"),
    ("трин", 120.0, 6.0, "harmony"),
    ("оппозиция", 180.0, 8.0, "tension"),
)


def planet_lon(sky: dict, key: str) -> float | None:
    """Экклиптическая долгота точки карты (0..360) из неба: знак + градус."""
    p = sky.get(key)
    if not isinstance(p, dict):
        return None
    try:
        idx = ZODIAC.index(p.get("sign"))
    except ValueError:
        return None
    return idx * 30.0 + float(p.get("degree") or 0)


def aspects(sky: dict) -> list[dict]:
    """Аспекты между точками карты: имя, пара точек, угол и орб.

    Расчёт один на проект: его берут и оси (`core/traits.py`), и условия
    работы (`core/work_conditions.py`). Свой второй список углов здесь
    означал бы, что одна и та же карта иногда «напряжённая», а иногда нет.
    """
    lons = {k: lon for k in ASPECT_POINTS
            if (lon := planet_lon(sky, k)) is not None}
    out = []
    keys = list(lons)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            diff = abs(lons[keys[i]] - lons[keys[j]]) % 360.0
            if diff > 180.0:
                diff = 360.0 - diff
            for name, angle, orb, kind in ASPECTS:
                if abs(diff - angle) <= orb:
                    out.append({"name": name, "a": keys[i], "b": keys[j],
                                "angle": angle, "orb": round(abs(diff - angle), 1),
                                "kind": kind})
                    break
    return out


def aspect_balance(sky: dict) -> tuple[float, float]:
    """(напряжение, гармония) 0..1 — свёртка аспектов карты.

    Делители — реальный диапазон на 12 точках карты (66 пар): замеры на
    выборке дат дают 3..11 напряжённых и 4..16 гармоничных аспектов. При
    старом делителе на 5 (он был для восьми точек) гармония упиралась в
    1.0 у большинства карт, и слой становился константой.
    """
    tension = sum(1 for a in aspects(sky) if a["kind"] == "tension")
    harmony = sum(1 for a in aspects(sky) if a["kind"] == "harmony")
    return min(1.0, tension / 12.0), min(1.0, harmony / 16.0)


def ascendant_sensitivity(d: date, hh: int, mm: int, utc_offset: float,
                          lat: float, lon: float) -> dict:
    """How much the ascendant depends on the time zone.

    This is the honest part of the reading: near a sign border the
    ascendant can flip within one hour of offset error.
    """
    out = {}
    for delta in (-1, 0, 1):
        off = utc_offset + delta
        sign, deg = sign_of(
            angles(julian_day(d, hh + mm / 60 - off), lat, lon)["asc"])
        out[f"UTC+{off:g}"] = {"sign": sign, "degree": round(deg, 1)}
    return out


# ------------------------------------------------------------ Chinese year

def new_moon_jde(k: float) -> float:
    """Meeus, Astronomical Algorithms, ch. 49. Accuracy is a few minutes."""
    t = k / 1236.85
    jde = (2451550.09766 + 29.530588861 * k + 0.00015437 * t ** 2
           - 0.000000150 * t ** 3 + 0.00000000073 * t ** 4)
    e = 1 - 0.002516 * t - 0.0000074 * t ** 2
    m = math.radians((2.5534 + 29.10535670 * k - 0.0000014 * t ** 2
                      - 0.00000011 * t ** 3) % 360)
    mp = math.radians((201.5643 + 385.81693528 * k + 0.0107582 * t ** 2
                       + 0.00001238 * t ** 3 - 0.000000058 * t ** 4) % 360)
    f = math.radians((160.7108 + 390.67050284 * k - 0.0016118 * t ** 2
                      - 0.00000227 * t ** 3 + 0.000000011 * t ** 4) % 360)
    om = math.radians((124.7746 - 1.56375588 * k + 0.0020672 * t ** 2
                       + 0.00000215 * t ** 3) % 360)
    corr = (-0.40720 * math.sin(mp)
            + 0.17241 * e * math.sin(m)
            + 0.01608 * math.sin(2 * mp)
            + 0.01039 * math.sin(2 * f)
            + 0.00739 * e * math.sin(mp - m)
            - 0.00514 * e * math.sin(mp + m)
            + 0.00208 * e * e * math.sin(2 * m)
            - 0.00111 * math.sin(mp - 2 * f)
            - 0.00057 * math.sin(mp + 2 * f)
            + 0.00056 * e * math.sin(2 * mp + m)
            - 0.00042 * math.sin(3 * mp)
            + 0.00042 * e * math.sin(m + 2 * f)
            + 0.00038 * e * math.sin(m - 2 * f)
            - 0.00024 * e * math.sin(2 * mp - m)
            - 0.00017 * math.sin(om)
            - 0.00007 * math.sin(mp + 2 * m)
            + 0.00004 * math.sin(2 * mp - 2 * f)
            + 0.00004 * math.sin(3 * m)
            + 0.00003 * math.sin(mp + m - 2 * f)
            + 0.00003 * math.sin(2 * mp + 2 * f)
            - 0.00003 * math.sin(mp + m + 2 * f)
            + 0.00003 * math.sin(mp - m + 2 * f)
            - 0.00002 * math.sin(mp - m - 2 * f)
            - 0.00002 * math.sin(3 * mp + m)
            + 0.00002 * math.sin(4 * mp))
    return jde + corr


def jd_to_date(jd: float) -> date:
    z = int(jd + 0.5)
    f = jd + 0.5 - z
    if z < 2299161:
        a = z
    else:
        alpha = int((z - 1867216.25) / 36524.25)
        a = z + 1 + alpha - alpha // 4
    b = a + 1524
    c = int((b - 122.1) / 365.25)
    dd = int(365.25 * c)
    e = int((b - dd) / 30.6001)
    day = b - dd - int(30.6001 * e) + f
    month = e - 1 if e < 14 else e - 13
    year = c - 4716 if month > 2 else c - 4715
    return date(year, month, int(day))


def chinese_new_year(year: int) -> date:
    """First new moon between 21 Jan and 21 Feb, in China standard time."""
    k0 = math.floor((year - 2000) * 12.3685) - 2
    for k in range(k0, k0 + 6):
        d = jd_to_date(new_moon_jde(k) + 8 / 24)
        if d.year == year and date(year, 1, 21) <= d <= date(year, 2, 21):
            return d
    return date(year, 2, 4)


# Китайский год: ветвь (животное) задаёт сезон — время года, в котором
# родился человек. Сезон — про общий тон и темп, а не про профессию.
SEASONS_BY_ANIMAL = {
    "Тигр": "весна", "Кролик": "весна", "Дракон": "весна",
    "Змея": "лето", "Лошадь": "лето", "Коза": "лето",
    "Обезьяна": "осень", "Петух": "осень", "Собака": "осень",
    "Свинья": "зима", "Крыса": "зима", "Бык": "зима",
}


def season_of(animal: str) -> str:
    """Сезон китайского года по животному (ветви)."""
    return SEASONS_BY_ANIMAL.get(animal, "")


def hour_branch_of(hh: int | None, mm: int | None) -> str:
    """Ветвь часа рождения: 23:00–01:00 — Крыса, 01:00–03:00 — Бык и т.д.

    Часовой столп — четвёртый из четырёх столпов китайского календаря, и он
    был единственным, который анкета считала и выбрасывала. Считается по
    **местному** времени рождения (не по пекинскому, как год): час рождения
    — это про то, в каком ритме суток человек появился, а не про часовой пояс.
    Без времени рождения ветви нет — угадывать её нельзя.
    """
    if hh is None:
        return ""
    h = (int(hh) % 24) + (int(mm or 0) / 60.0)
    return ANIMALS[int((h + 1) // 2) % 12]


def chinese(d: date, hh: int | None = None, mm: int | None = None,
            utc: float | None = None) -> dict:
    """Китайский год по дате рождения.

    Если переданы время и часовой пояс, дата переводится в пекинское время
    (UTC+8): китайский календарь привязан к Пекину, и родившийся, например,
    28 января в Москве вечером по Пекину может быть уже в следующем году.
    Без времени и пояса (например, для даты на небе) берётся переданная дата.
    """
    eff = d
    if hh is not None and utc is not None:
        jd = julian_day(d, (hh or 0) + (mm or 0) / 60.0 - float(utc))
        eff = jd_to_date(jd + 8 / 24)
    cny = chinese_new_year(eff.year)
    y = eff.year if eff >= cny else eff.year - 1
    stem = (y - 4) % 10
    branch = (y - 4) % 12
    return {
        "year": y,
        "new_year": cny.isoformat(),
        "animal": ANIMALS[branch],
        "element": STEMS_RU[stem].split("-")[1],
        "yin_yang": "ян" if stem % 2 == 0 else "инь",
        "season": season_of(ANIMALS[branch]),
        "stem": STEMS[stem],
        "branch": BRANCHES[branch],
        "pillar": f"{STEMS[stem]}{BRANCHES[branch]}",
        "pillar_ru": STEMS_RU[stem],
        # Ветвь часа рождения: ритм суток, в который человек родился.
        # Пустая строка — время рождения не указано.
        "hour_branch": hour_branch_of(hh, mm),
    }
