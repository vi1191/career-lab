"""Profile assembly: combines birth, name, tests into a single JSON card."""
from __future__ import annotations

import json
import os
from datetime import date, datetime

from core.birth import matrix_of_destiny, celestial, ascendant_sensitivity, chinese, arcana, aspects
from core.name import build as name_build, detect_gender
from core.traits import build_traits, TRAITS_VERSION
from core.place import CITIES, resolve, historical_utc
from core import readings

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(HERE), "data")
PROFILE_PATH = os.path.join(DATA_DIR, "profile.json")


# Время рождения напрямую задаёт асцендент, поэтому «слепая» подмена
# недопустима: 99:99 дало бы правдоподобный, но ложный растущий знак.
DEFAULT_TIME = (14, 0)


def _parse_time(s: str) -> tuple[int, int]:
    """Parse "HH:MM" into (hh, mm). Empty string -> documented default.

    Raises ValueError for anything outside 00:00..23:59 so a typo can never
    silently move the ascendant.
    """
    text = (s or "").strip()
    if not text:
        return DEFAULT_TIME

    parts = text.replace(":", " ").replace(";", " ").replace(".", " ").split()
    try:
        hh = int(parts[0]) if len(parts) > 0 else DEFAULT_TIME[0]
        mm = int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        raise ValueError(f"время «{text}» не понято — нужно ЧЧ:ММ, например 07:30")

    if not 0 <= hh <= 23:
        raise ValueError(f"час {hh} вне диапазона 0..23")
    if not 0 <= mm <= 59:
        raise ValueError(f"минуты {mm} вне диапазона 0..59")
    return hh, mm


def validate(data: dict) -> list[str]:
    """Human-readable problems with the raw birth form. Empty list = all good.

    Checked at the API boundary so the user gets one clear 400 instead of a
    profile quietly built from someone else's defaults.
    """
    problems: list[str] = []

    name = (data.get("name") or "").strip()
    if not name:
        problems.append("не указано имя")
    elif len(name) > 60:
        problems.append("имя длиннее 60 символов")

    raw_date = (data.get("date") or "").strip()
    if not raw_date:
        problems.append("не указана дата рождения")
    else:
        try:
            d = date.fromisoformat(raw_date)
        except ValueError:
            problems.append(f"дата «{raw_date}» не понята — нужно ГГГГ-ММ-ДД")
            d = None
        if d is not None and not (1900 <= d.year <= date.today().year):
            problems.append(f"год {d.year} выглядит недостоверно")

    try:
        _parse_time(data.get("time") or "")
    except ValueError as exc:
        problems.append(f"время рождения: {exc}")

    place = (data.get("place") or "").strip()
    if not place and not (data.get("lat") and data.get("lon")):
        problems.append("не указано место рождения")
    elif len(place) > 200:
        problems.append("место рождения длиннее 200 символов")

    for key, lo, hi in (("lat", -90.0, 90.0), ("lon", -180.0, 180.0)):
        if data.get(key) not in (None, ""):
            try:
                v = float(data[key])
            except (TypeError, ValueError):
                problems.append(f"{key} не является числом")
                continue
            if not lo <= v <= hi:
                problems.append(f"{key} = {v} вне диапазона {lo}..{hi}")

    if data.get("utc") not in (None, ""):
        try:
            utc = int(data["utc"])
        except (TypeError, ValueError):
            problems.append("часовой пояс не является числом")
        else:
            if not -12 <= utc <= 14:
                problems.append(f"часовой пояс {utc} вне диапазона -12..14")

    return problems


def _default_profile() -> dict:
    """Демонстрационная анкета для пустого локального режима.

    Данные вымышленные намеренно. Раньше здесь стояли настоящие имя, дата и
    место рождения владельца проекта — они лежали в открытом репозитории и
    показывались на экране входа как «чужой профиль без пароля». Никакая
    анкета из кода не должна выглядеть как чья-то личная.
    """
    return {
        "name": "Анна",
        "date": "1995-03-15",
        "time": "12:30",
        "place": "Москва",
        "lat": 55.7558,
        "lon": 37.6173,
        "utc": 3,
    }


def ensure_sky(prof: dict) -> dict:
    """Небо старой анкеты: если в нём нет планет — пересчитать из данных рождения.

    Анкеты, сохранённые до того, как в ``celestial`` появились 8 планет
    (коммит от 22.12.2026), имеют небо только с Солнцем, Луной, ASC и MC —
    звёздная карта во вкладке «Профиль» остаётся без планет, и человек видит
    «пропавшие» светила. Пересчёт детерминированный: результат тот же, что
    если бы анкета была создана сейчас, поэтому его безопасно сделать на
    лету, не трогая сохранённые данные. Если небо уже полное или анкеты
    не хватает для расчёта — возвращаем его как есть.
    """
    sky = prof.get("sky") or {}
    if "mercury" in sky and "pluto" in sky:
        return sky
    b = prof.get("birth") or {}
    try:
        d = date.fromisoformat(b.get("date") or "")
        hh, mm = _parse_time(b.get("time") or "")
        return celestial(d, hh, mm,
                         float(b.get("utc") or 0),
                         float(b.get("lat") or 0),
                         float(b.get("lon") or 0))
    except (ValueError, TypeError, KeyError):
        # Кривая дата/время/координаты в старой анкете — небо не трогаем,
        # лучше показать частичную карту, чем уронить выдачу профиля.
        return sky


def build(data: dict) -> dict:
    """Build a full profile card from raw input data.

    Accepts any name/date/place. Coordinates and the UTC offset in force
    on the birth date are resolved through core.place (local table ->
    Nominatim -> Moscow fallback).
    """
    name = data.get("name") or "Анна"
    d = date.fromisoformat(data.get("date") or "1995-03-15")
    # Время рождения необязательно: пустое значение — это «не помню».
    # Расчёт неба тогда идёт на DEFAULT_TIME (14:00), а в анкете время
    # остаётся пустым, чтобы интерфейс честно показывал «время не указано»
    # и не выдавал расчётное за настоящее.
    raw_time = (data.get("time") or "").strip()
    hh, mm = _parse_time(raw_time)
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
    ch = chinese(d, hh, mm, utc)
    nm = name_build(name)
    gender = (data.get("gender") or nm.get("gender") or "male").lower()
    if gender not in ("male", "female"):
        gender = nm.get("gender") or "male"
    tests = data.get("tests") or {}

    # Traits: two versions — with and without tests
    traits = build_traits(mat, sky, ch, nm, tests=tests) if tests else None
    traits_base = build_traits(mat, sky, ch, nm)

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

    prof = {
        "birth": {
            "name": name,
            "date": d.isoformat(),
            # Пустая строка — время рождения не указано (человек не помнит).
            # Небо при этом посчитано на DEFAULT_TIME; см. build().
            "time": f"{hh:02d}:{mm:02d}" if raw_time else "",
            "place": place,
            "lat": lat, "lon": lon, "utc": utc,
            "utc_note": utc_note,
            "place_source": res["source"],
            "gender": gender,
            # Страна (ISO-код), если выбрана в анкете. Нужна, чтобы список
            # городов в профиле фильтровался по стране. У старых профилей
            # поля нет — тогда пусто.
            "country": (data.get("country") or "") or None,
        },
        "matrix": {"raw": mat, "labels": mat_labels},
        "sky": sky,
        # Аспекты между точками карты (Солнце, Луна, ASC, MC + 8 планет):
        # их рисует звёздная карта неба рождения во вкладке «Профиль».
        # Считаются той же функцией, что и оси с условиями работы.
        "aspects": aspects(sky),
        "sky_sensitivity": sky_sens,
        "chinese": ch,
        "name": nm,
        "tests": tests,
        "traits_base": traits_base,
        "traits": traits or traits_base,
        "traits_v": TRAITS_VERSION,
        "confidence": confidence,
        "verdict": verdict,
        "top_axes": top,
        # Миллисекунды — та же причина, что и в core/db.now(): по этой метке
        # сверяется версия анкеты в ключе кэша.
        "saved_at": datetime.now().isoformat(timespec="milliseconds"),
    }
    # Короткие выводы по слоям: их показывает вкладка «Профиль» и печатает
    # Word. Считаются из тех же данных и из паспорта смысла (core/readings.py)
    # — второго набора фраз у проекта нет.
    prof["readings"] = readings.build(prof)
    return prof


def recompute_traits(prof: dict) -> dict:
    """Пересчитать traits по текущим весам слоёв, не трогая остальную анкету.

    Нужен миграции (`storage.migrate_traits`, вызывается при каждом старте)
    и проверкам: анкеты, сохранённые до смены весов, хранят старые traits
    (их видно в портрете и сводке черт). Небо, матрицу, китайский календарь
    и имя пересчитывать не нужно — они от весов не зависят; меняется только
    сводка слоёв и производные от неё поля (confidence, verdict, top_axes).
    """
    mat = (prof.get("matrix") or {}).get("raw") or {}
    sky = prof.get("sky") or {}
    ch = prof.get("chinese") or {}
    nm = prof.get("name") or {}
    tests = prof.get("tests") or {}

    # Анкеты до версии 4 хранили небо из четырёх точек и китайский год без
    # сезона. Формулы от даты не зависят от весов, поэтому недостающие поля
    # добираем по дате рождения — иначе после миграции старые анкеты
    # считались бы по неполной карте, а новые по полной.
    # Китайский год пересчитываем всегда: он теперь зависит от времени и
    # пояса (дата по Пекину), а старые анкеты хранят год «по календарной
    # дате» — для родившихся в начале года это другой год.
    b = prof.get("birth") or {}
    if b.get("date"):
        try:
            d = date.fromisoformat(b["date"])
            hh, mm = _parse_time(b.get("time") or "")
            utc = float(b.get("utc") or 0)
            if "mercury" not in sky:
                sky = celestial(d, hh, mm, utc,
                                float(b.get("lat") or 55.7558),
                                float(b.get("lon") or 37.6173))
            ch = chinese(d, hh, mm, utc)
        except (ValueError, TypeError):
            pass

    traits_base = build_traits(mat, sky, ch, nm)
    traits = build_traits(mat, sky, ch, nm, tests=tests) if tests else None
    traits = traits or traits_base

    confidence = traits.get("confidence", traits_base["confidence"]) \
        if traits else traits_base["confidence"]
    if confidence >= 70:
        verdict = "высокая согласованность — данные подтверждают друг друга"
    elif confidence >= 50:
        verdict = "средняя согласованность — есть зоны неопределённости"
    else:
        verdict = "низкая согласованность — слои расходятся, данные противоречат"

    axes_for_top = traits["axes"] if traits else traits_base["axes"]
    top = [{"axis": a["axis"], "label": a["label"], "value": a["mean"],
            "agreement": a["agreement"]} for a in axes_for_top[:5]]

    out = dict(prof)
    # Починенное небо обязательно записывается обратно. Раньше здесь его не
    # было: анкеты до версии 4 хранили небо из четырёх точек, пересчёт ниже
    # собирал полную карту (12 точек) и считал по ней черты, но в анкету
    # уходило старое поле sky. Черты были верными, а колесо неба во вкладке
    # «Профиль» читает p.sky и оставалось без планет — и потому что traits_v
    # уже совпадал с TRAITS_VERSION, повторная миграция это поле не чинила.
    out["sky"] = sky
    out["traits_base"] = traits_base
    out["traits"] = traits
    out["traits_v"] = TRAITS_VERSION
    out["confidence"] = confidence
    out["verdict"] = verdict
    out["top_axes"] = top
    return out
