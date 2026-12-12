"""Place resolution: any city -> coordinates + historical UTC offset.

Two problems this solves:

1. A person can be born in any city, not just the 40 in the local table.
   Order: local table -> Nominatim (OpenStreetMap) -> Moscow fallback.
   Results are cached in data/place_cache.json forever: cities do not move.

2. The UTC offset of Russian cities changed several times. For the
   ascendant, one hour matters: it moves the horizon by ~15 degrees.
   The function historical_utc() returns the offset that was actually
   in force on the birth date, not today's offset.

   Model (Russia, 1919-2026):
     1919-06-21 .. 1930-06-20   standard zone time      base - 1
     1930-06-21 .. 1981-03-31   decree time (+1)        base
     1981-04-01 .. 1991-03-30   decree + summer time    base + 1 (Apr-Sep)
     1991-03-31 .. 1992-01-18   decree cancelled        base - 1 (winter), base (summer)
     1992-01-19 .. 2011-03-26   decree restored         base (winter), base + 1 (Apr-Oct)
     2011-03-27 .. 2014-10-25   permanent summer time   base + 1
     2014-10-26 .. today        current offset          base

   "base" is the current offset from the city table. Border dates are
   approximate within about a week; the report always shows an
   ascendant sensitivity table so the reader sees the risk.
"""
from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
# Кэш городов — такие же данные, как анкеты: на сервере ему место рядом
# с базой (KL_DATA_DIR), а не в папке кода, которая доступна только на чтение.
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(HERE, "..", "data")
CACHE_FILE = os.path.join(DATA, "place_cache.json")
# Справочник городов — статичный справочник, он едет вместе с кодом
# (data/cities.json генерит tools/make_cities.py), а не с данными инстанса:
# KL_DATA_DIR может быть пустым, а города нужны всегда.
DATASET_FILE = os.path.join(HERE, "..", "data", "cities.json")
# Мировой справочник иностранных городов: data/cities_world.json, генерит
# tools/make_world_cities.py из GeoNames (CC-BY 4.0). Россию не содержит —
# её полнее и точнее покрывает cities.json (см. datalist_cities ниже).
WORLD_FILE = os.path.join(HERE, "..", "data", "cities_world.json")

# ---------------------------------------------------------------------------
# City table: name -> (lat, lon, UTC offset today)
# Russian offsets are as of 26.10.2014; Kazakhstan as of 01.03.2024.
# ---------------------------------------------------------------------------

CITIES: dict[str, tuple[float, float, int]] = {
    # --- million-plus and regional centres, Russia
    "Москва": (55.7558, 37.6173, 3),
    "Санкт-Петербург": (59.9343, 30.3351, 3),
    "Новосибирск": (55.0084, 82.9357, 7),
    "Екатеринбург": (56.8389, 60.6057, 5),
    "Казань": (55.7963, 49.1088, 3),
    "Нижний Новгород": (56.3269, 44.0059, 3),
    "Челябинск": (55.1644, 61.4368, 5),
    "Самара": (53.1959, 50.1002, 4),
    "Омск": (54.9885, 73.3242, 6),
    "Ростов-на-Дону": (47.2357, 39.7015, 3),
    "Уфа": (54.7388, 55.9721, 5),
    "Красноярск": (56.0153, 92.8932, 7),
    "Воронеж": (51.6720, 39.1843, 3),
    "Пермь": (58.0105, 56.2502, 5),
    "Волгоград": (48.7080, 44.5133, 3),
    "Краснодар": (45.0355, 38.9753, 3),
    "Саратов": (51.5336, 46.0343, 4),
    "Тюмень": (57.1522, 65.5272, 5),
    "Тольятти": (53.5303, 49.3461, 4),
    "Ижевск": (56.8527, 53.2115, 4),
    "Барнаул": (53.3548, 83.7698, 7),
    "Иркутск": (52.2870, 104.3050, 8),
    "Хабаровск": (48.4827, 135.0838, 10),
    "Владивосток": (43.1155, 131.8855, 10),
    "Ярославль": (57.6261, 39.8845, 3),
    "Махачкала": (42.9764, 47.5024, 3),
    "Томск": (56.4846, 84.9476, 7),
    "Оренбург": (51.7682, 55.0969, 5),
    "Кемерово": (55.3547, 86.0873, 7),
    "Рязань": (54.6269, 39.6916, 3),
    "Астрахань": (46.3497, 48.0408, 4),
    "Набережные Челны": (55.7436, 52.3958, 3),
    "Пенза": (53.1950, 45.0183, 3),
    "Липецк": (52.6031, 39.5708, 3),
    "Киров": (58.6036, 49.6680, 3),
    "Тула": (54.1961, 37.6182, 3),
    "Калининград": (54.7104, 20.4522, 2),
    # --- other regional centres, Russia
    "Абакан": (53.7156, 91.4292, 7),
    "Архангельск": (64.5393, 40.5182, 3),
    "Белгород": (50.5977, 36.5858, 3),
    "Биробиджан": (48.7947, 132.9218, 10),
    "Благовещенск": (50.2907, 127.5272, 9),
    "Брянск": (53.2434, 34.3639, 3),
    "Великий Новгород": (58.5215, 31.2755, 3),
    "Владикавказ": (43.0367, 44.6678, 3),
    "Владимир": (56.1290, 40.4070, 3),
    "Вологда": (59.2181, 39.8885, 3),
    "Грозный": (43.3179, 45.6949, 3),
    "Иваново": (57.0004, 40.9739, 3),
    "Йошкар-Ола": (56.6388, 47.8908, 3),
    "Калуга": (54.5138, 36.2612, 3),
    "Кострома": (57.7665, 40.9269, 3),
    "Курган": (55.4408, 65.3411, 5),
    "Курск": (51.7304, 36.1926, 3),
    "Кызыл": (51.7191, 94.4378, 7),
    "Магадан": (59.5638, 150.8035, 11),
    "Майкоп": (44.6098, 40.1006, 3),
    "Мурманск": (68.9585, 33.0827, 3),
    "Нальчик": (43.4853, 43.6071, 3),
    "Орёл": (52.9671, 36.0696, 3),
    "Петрозаводск": (61.7849, 34.3469, 3),
    "Петропавловск-Камчатский": (53.0370, 158.6559, 12),
    "Псков": (57.8194, 28.3318, 3),
    "Салехард": (66.5299, 66.6134, 5),
    "Смоленск": (54.7818, 32.0401, 3),
    "Ставрополь": (45.0428, 41.9734, 3),
    "Сургут": (61.2540, 73.3962, 5),
    "Сыктывкар": (61.6688, 50.8364, 3),
    "Тамбов": (52.7212, 41.4523, 3),
    "Тверь": (56.8587, 35.9176, 3),
    "Улан-Удэ": (51.8335, 107.5841, 8),
    "Ульяновск": (54.3142, 48.4031, 4),
    "Ханты-Мансийск": (61.0042, 69.0019, 5),
    "Чебоксары": (56.1439, 47.2489, 3),
    "Череповец": (59.1269, 37.9093, 3),
    "Черкесск": (44.2269, 42.0466, 3),
    "Чита": (52.0340, 113.4994, 9),
    "Элиста": (46.3078, 44.2558, 3),
    "Южно-Сахалинск": (46.9591, 142.7380, 11),
    "Якутск": (62.0355, 129.6755, 9),
    "Симферополь": (44.9521, 34.1024, 3),
    "Севастополь": (44.6166, 33.5254, 3),
    # --- neighbours
    "Минск": (53.9006, 27.5590, 3),
    "Гомель": (52.4412, 30.9878, 3),
    "Брест": (52.0976, 23.7341, 3),
    "Витебск": (55.1848, 30.2016, 3),
    "Киев": (50.4501, 30.5234, 3),
    "Харьков": (49.9935, 36.2304, 2),
    "Одесса": (46.4825, 30.7233, 3),
    "Львов": (49.8397, 24.0297, 3),
    "Днепр": (48.4647, 35.0462, 2),
    "Алматы": (43.2220, 76.8512, 5),
    "Астана": (51.1694, 71.4491, 5),
    "Шымкент": (42.3417, 69.5901, 5),
    "Бишкек": (42.8746, 74.5698, 6),
    "Ташкент": (41.2995, 69.2401, 5),
    "Душанбе": (38.5598, 68.7870, 5),
    "Ашхабад": (37.9601, 58.3261, 5),
    "Баку": (40.4093, 49.8671, 4),
    "Тбилиси": (41.7151, 44.8271, 4),
    "Ереван": (40.1792, 44.4991, 4),
    "Кишинёв": (47.0105, 28.8638, 3),
    "Рига": (56.9496, 24.1052, 3),
    "Вильнюс": (54.6872, 25.2797, 3),
    "Таллин": (59.4370, 24.7536, 3),
}

_last_call = 0.0
_MIN_INTERVAL = 1.1  # Nominatim usage policy
_NOMINATIM_TIMEOUT = 6  # seconds: too long an offline hang

# ---------------------------------------------------------------- dataset
#
# Три уровня справочников (по убыванию важности):
#   1. CITIES   — курируемая таблица выше: сверенные пояса + соседние страны.
#   2. DATASET  — 1090 городов России (data/cities.json, tools/make_cities.py
#                 из ФИАС+Википедия), русские названия и выверенные пояса.
#   3. WORLD    — иностранные города (data/cities_world.json, GeoNames):
#                 локальные названия, пояс из IANA-зоны. России там нет.
# Мировой справочник огромен (31 тыс.), поэтому в <datalist> он не льётся
# целиком — только крупные города (datalist_cities), а резолвится весь.

def _load_dataset() -> dict[str, tuple[float, float, int]]:
    if not os.path.isfile(DATASET_FILE):
        return {}
    try:
        with open(DATASET_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        out: dict[str, tuple[float, float, int]] = {}
        for name, row in raw.items():
            lat, lon, utc = row.get("lat"), row.get("lon"), row.get("utc")
            if lat is None or lon is None or utc is None:
                continue
            out[name] = (float(lat), float(lon), int(utc))
        return out
    except Exception:
        return {}


def _load_world() -> dict[str, dict]:
    """Иностранные города с полной метаинформацией (страна, население).

    Храним словарь, а не кортежи: для datalist_cities нужен отсев по
    населению, а для резолва берём из него же lat/lon/utc.
    """
    if not os.path.isfile(WORLD_FILE):
        return {}
    try:
        with open(WORLD_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        out: dict[str, dict] = {}
        for name, row in raw.items():
            lat, lon, utc = row.get("lat"), row.get("lon"), row.get("utc")
            if lat is None or lon is None or utc is None:
                continue
            out[name] = {
                "lat": float(lat), "lon": float(lon), "utc": int(utc),
                "country": row.get("country", ""), "pop": int(row.get("pop", 0) or 0),
            }
        return out
    except Exception:
        return {}


DATASET = _load_dataset()
WORLD = _load_world()

# Координаты мира для резолва: name -> (lat, lon, utc).
_WORLD_COORDS: dict[str, tuple[float, float, int]] = {
    name: (m["lat"], m["lon"], m["utc"]) for name, m in WORLD.items()
}

# Общий справочник для резолва: мир + датасет + курируемая таблица.
# Курируемая и датасет важнее мира (перекрывают при совпадении имён).
ALL_CITIES: dict[str, tuple[float, float, int]] = {
    **_WORLD_COORDS, **DATASET, **CITIES
}

# Порог населения для попадания мирового города в <datalist>. Полный список
# (31 тыс.) браузер не переварит; мелкие и средние города резолвятся на
# сервере при вводе вручную, поэтому в списке нужны только крупные.
WORLD_DATALIST_MIN_POP = 100_000


def all_cities() -> dict[str, tuple[float, float, int]]:
    """Полный справочник (резолв): отсортирован по имени."""
    return dict(sorted(ALL_CITIES.items()))


def datalist_cities(min_world_pop: int = WORLD_DATALIST_MIN_POP) -> dict[str, dict]:
    """Справочник для <datalist>: Россия полностью + крупные города мира.

    В отличие от all_cities() (весь справочник для резолва), здесь мировой
    слой урезан по населению, чтобы автокомплит не тонул в десятках тысяч
    опций. Формат значения — {lat, lon, utc}, как ожидает фронт.
    """
    out: dict[str, dict] = {}
    for name, m in WORLD.items():
        if m["pop"] >= min_world_pop:
            out[name] = {"lat": m["lat"], "lon": m["lon"], "utc": m["utc"]}
    for name, (la, lo, u) in DATASET.items():
        out[name] = {"lat": la, "lon": lo, "utc": u}
    for name, (la, lo, u) in CITIES.items():
        out[name] = {"lat": la, "lon": lo, "utc": u}
    return dict(sorted(out.items()))


def cities_by_country(code: str, limit: int = 2000) -> dict[str, dict]:
    """Города одной страны для подсказок: сначала крупные.

    Россия берётся из cities.json (1090 городов с русскими названиями), все
    прочие — из мирового справочника GeoNames. limit ограничивает размер
    ответа: в крупных странах тысячи городов, и отдавать их все не нужно —
    человек всё равно вводит название, а не листает список.
    """
    code = (code or "").strip().upper()
    out: dict[str, dict] = {}
    if code == "RU":
        # Россия: датасет (русские названия) + курируемая таблица.
        for name, (la, lo, u) in DATASET.items():
            out[name] = {"lat": la, "lon": lo, "utc": u}
        for name, (la, lo, u) in CITIES.items():
            out[name] = {"lat": la, "lon": lo, "utc": u}
        items = sorted(out.items())
    else:
        rows = [
            (name, m) for name, m in WORLD.items()
            if (m.get("country") or "").upper() == code
        ]
        rows.sort(key=lambda kv: -kv[1]["pop"])  # крупные города первыми
        for name, m in rows[:limit]:
            out[name] = {"lat": m["lat"], "lon": m["lon"], "utc": m["utc"]}
        items = list(out.items())
    return dict(items)


def _norm(name: str) -> str:
    """Регистр и ё→е: люди пишут «олёкминск», «Олекминск» и «Олёкминск»."""
    return (name or "").strip().lower().replace("ё", "е")


_NORM_INDEX: dict[str, str] = {}
for _city in ALL_CITIES:
    _NORM_INDEX.setdefault(_norm(_city), _city)

# Защита от каскадных зависаний: если Nominatim не ответил,
# не дергать его снова 5 минут.
_offline_until = 0.0
_OFFLINE_COOLDOWN = 300  # 5 минут

# Города, где советская/русская декретная модель времени НЕ применяется.
# Всё остальное в курируемой таблице CITIES и в датасете РФ — российское.
FOREIGN = {
    "Минск", "Гомель", "Брест", "Витебск",
    "Киев", "Харьков", "Одесса", "Львов", "Днепр",
    "Алматы", "Астана", "Шымкент", "Бишкек", "Ташкент", "Душанбе",
    "Ашхабад", "Баку", "Тбилиси", "Ереван", "Кишинёв",
    "Рига", "Вильнюс", "Таллин",
}

# Российские города (нормализованные имена), к которым применяется декретная
# модель времени: датасет РФ + курируемая таблица без FOREIGN. Мировой
# справочник сюда НЕ входит — иностранные города российскими не являются.
_RUSSIAN = {_norm(k) for k in DATASET}
_RUSSIAN |= {_norm(k) for k in CITIES if k not in FOREIGN}


def _is_russian(place: str) -> bool:
    """True when the Soviet/Russian decree-time model should be applied.

    Иностранные города (мировой справочник) и неизвестные места модель не
    получают: для них historical_utc() возвращает текущий пояс. Раньше
    проверка сводилась к «есть ли имя в индексе», но после подключения
    мирового справочника это ошибочно помечало Париж или Токио российскими.
    """
    key = _norm(place)
    head = key.split(",")[0].strip()
    canonical = _NORM_INDEX.get(key) or _NORM_INDEX.get(head)
    if canonical is None:
        return False
    return _norm(canonical) in _RUSSIAN


# ------------------------------------------------------------------- cache

def _load_cache() -> dict:
    if not os.path.isfile(CACHE_FILE):
        return {}
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_cache(cache: dict) -> None:
    os.makedirs(DATA, exist_ok=True)
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ---------------------------------------------------------------- nominatim

def _nominatim(query: str) -> dict | None:
    """Ask OpenStreetMap for a city. Returns {lat, lon, display} or None.

    Offline behaviour is explicit: a failed call puts the resolver on a
    cooldown so a second lookup in the same request does not hang again.
    """
    global _last_call, _offline_until
    if time.time() < _offline_until:
        return None
    wait = _MIN_INTERVAL - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()

    params = urllib.parse.urlencode({
        "q": query, "format": "json", "limit": 1,
        "accept-language": "ru", "addressdetails": 1,
    })
    req = urllib.request.Request(
        "https://nominatim.openstreetmap.org/search?" + params,
        headers={"User-Agent": "CareerLab/1.0 (local career app)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=_NOMINATIM_TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8"))
        if data:
            item = data[0]
            return {
                "lat": float(item["lat"]),
                "lon": float(item["lon"]),
                "display": item.get("display_name", ""),
            }
    except Exception:
        # Сеть недоступна: замораживаем обращения на cooldown,
        # чтобы профиль строился сразу, без зависания на каждом запросе.
        _offline_until = time.time() + _OFFLINE_COOLDOWN
    return None


# ------------------------------------------------------------- local table

def _lookup_local(place: str) -> tuple[float, float, int] | None:
    key = _norm(place)
    # Точное совпадение (быстрый путь: датасет уже нормализован при индексации).
    canonical = _NORM_INDEX.get(key)
    if canonical:
        return ALL_CITIES[canonical]
    # "Москва, Россия" -> "Москва"
    head = key.split(",")[0].strip()
    canonical = _NORM_INDEX.get(head)
    if canonical:
        return ALL_CITIES[canonical]
    return None


# ------------------------------------------------------------------- public

def resolve(place: str, lat: float = 0.0, lon: float = 0.0,
            utc: int | None = None) -> dict:
    """Resolve any place name to {lat, lon, utc, source, display}.

    Explicit lat/lon win over the lookup (the user knows better).
    utc=None means "derive from the city table or the time zone".
    """
    place = (place or "").strip() or "Москва"

    if lat and lon:
        return {
            "place": place, "lat": lat, "lon": lon,
            "utc": utc if utc is not None else guess_utc(lon, place),
            "source": "вручную", "display": place,
        }

    local = _lookup_local(place)
    if local:
        la, lo, u = local
        return {"place": place, "lat": la, "lon": lo,
                "utc": utc if utc is not None else u,
                "source": "справочник", "display": place}

    key = "place:" + place.lower()
    cache = _load_cache()
    if key in cache:
        hit = cache[key]
        return {**hit, "place": place,
                "utc": utc if utc is not None else hit["utc"]}

    geo = _nominatim(place)
    if geo:
        # Approximate zone from longitude: 15 degrees per hour.
        u = utc if utc is not None else guess_utc(geo["lon"], place)
        out = {"lat": geo["lat"], "lon": geo["lon"], "utc": u,
               "source": "nominatim", "display": geo["display"]}
        cache[key] = out
        _save_cache(cache)
        return {**out, "place": place}

    # Nothing found: Moscow, but say so loudly.
    la, lo, u = CITIES["Москва"]
    if time.time() < _offline_until:
        src = "офлайн — подставлена Москва"
    else:
        src = "не найдено — подставлена Москва"
    return {"place": place, "lat": la, "lon": lo,
            "utc": utc if utc is not None else u,
            "source": src, "display": place}


def guess_utc(lon: float, place: str = "") -> int:
    """Rough time zone from longitude, snapped to whole hours."""
    u = round(lon / 15.0)
    if place and _is_russian(place):
        # Russia uses fixed offsets; longitude alone is off near borders.
        local = _lookup_local(place)
        if local:
            return local[2]
    return max(-12, min(14, int(u)))


# ------------------------------------------------------- historical offset

def _summer(d: date) -> bool:
    """Approximate summer-time window used by the USSR/Russia."""
    if d.year < 1981 or d.year > 2010:
        return False
    if d.year <= 1991:
        return 4 <= d.month <= 9
    return 4 <= d.month <= 10


def historical_utc(place: str, d: date, base: int | None = None) -> dict:
    """UTC offset in force on date d for a Russian city.

    Returns {utc, note} where note explains which rule was applied.
    For non-Russian cities returns the current offset with a note.
    """
    if base is None:
        local = _lookup_local(place)
        base = local[2] if local else guess_utc(0, place)

    is_ru = _is_russian(place)
    if not is_ru:
        return {"utc": base,
                "note": "текущий пояс (исторические переходы не моделируются)"}

    if d < date(1930, 6, 21):
        return {"utc": base - 1, "note": "поясное время до декретного (1930)"}

    if d < date(1981, 4, 1):
        return {"utc": base, "note": "декретное время +1 (1930–1981)"}

    if d < date(1991, 3, 31):
        return {"utc": base + (1 if _summer(d) else 0),
                "note": "декретное + летнее время (1981–1991)"}

    if d < date(1992, 1, 19):
        # Decree cancelled on 31.03.1991; summer time still applied.
        return {"utc": base - 1 + (1 if _summer(d) else 0),
                "note": "декретное отменено, летнее сохранено (1991–1992)"}

    if d < date(2011, 3, 27):
        return {"utc": base + (1 if _summer(d) else 0),
                "note": "декретное возвращено + летнее время (1992–2011)"}

    if d < date(2014, 10, 26):
        return {"utc": base + 1, "note": "постоянное летнее время (2011–2014)"}

    return {"utc": base, "note": "текущий постоянный пояс (с 26.10.2014)"}
