"""Дорога до работы от дома.

Дом: Скандинавский бульвар, 9, Коммунарка (НАО Москва, 108801).
Координаты получены через Nominatim (см. data/geo_cache.json).

Зачем это нужно: резюме привязано к Одинцово, а живёт человек в Новой Москве —
это противоположные концы агломерации, 60+ км. Без учёта дороги отбор вакансий
даёт список, на который бессмысленно откликаться.

Модель простая и честная:
    <= 1.5 км      пешком, 4.7 км/ч
    >  1.5 км      12 мин на посадку/пересадку + 25 км/ч эффективных
                   (метро/наземный по прямой с коэффициентом 1.3)
Оценка грубая, но для ранжирования «близко / терпимо / далеко» её достаточно.
"""
from __future__ import annotations

import math

HOME = {
    "address": "Москва, пос. Коммунарка, Скандинавский бульвар, 9",
    "lat": 55.5634054,
    "lon": 37.5020133,
    "metro": "Коммунарка",
    "line": "Сокольническая",
    "postcode": "108801",
}

# Станции Сохнической линии от дома к центру: порядок нужен, чтобы считать
# «свою» линию без обращения к API.
RED_LINE = ["Коммунарка", "Ольховая", "Новомосковская", "Прокшино", "Филатов Луг",
            "Саларьево", "Румянцево", "Юго-Западная", "Проспект Вернадского",
            "Университет", "Библиотека им. Ленина", "Охотный ряд", "Тверская",
            "Пушкинская", "Динамо", "Белорусская", "Краснопресненская",
            "Чистые пруды", "Лубянка", "Курская", "Комсомольская", "Красные ворота"]

# Ближние города Подмосковья, куда реально ездить из Коммунарки.
NEAR_MO = ("одинцово", ":red", "kind", "кокошкино", "воскресенск-не")

WALK_KM = 1.5
WALK_SPEED = 4.7          # км/ч
TRANSIT_OVERHEAD = 12.0   # минут на посадку, пересадку, последнюю милю
TRANSIT_SPEED = 25.0      # км/ч эффективных с коэффициентом 1.3


def distance_km(lat, lon, origin: dict | None = None) -> float | None:
    """Прямая от дома (или origin) до точки, км."""
    o = origin or HOME
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    r = 6371.0
    p1, p2 = math.radians(o["lat"]), math.radians(lat)
    dp = p2 - p1
    dl = math.radians(lon - o["lon"])
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def commute_minutes(lat, lon) -> float | None:
    """Оценка времени в пути в одну сторону, минуты."""
    d = distance_km(lat, lon)
    if d is None:
        return None
    if d <= WALK_KM:
        return round(d / WALK_SPEED * 60)
    return round(TRANSIT_OVERHEAD + d / TRANSIT_SPEED * 60)


def line_bonus(metro: str) -> int:
    """Минус минут, если станция на той же линии, что и дом (без пересадки)."""
    m = (metro or "").lower().replace("м.", "").strip()
    if m in [s.lower() for s in RED_LINE]:
        return -10
    return 0


def grade(minutes: float | None) -> tuple[str, int]:
    """Вердикт и штраф к рейтингу.

    Штраф должен перекрывать разницу в «красоте» вакансии: 55 минут в одну
    сторону — это 1,8 часа жизни каждый рабочий день, ~44 часа в месяц. При
    слабом штрафе в топ лезли вакансии на другом конце агломерации, потому
    что у них выше зарплата в описании. Для человека из Коммунарки это ловушка.
    """
    if minutes is None:
        # Адрес скрыт: в Москве это в среднем 50+ минут, угадывать нельзя.
        return "адрес неизвестен", 15
    if minutes <= 25:
        return "очень близко", 0
    if minutes <= 40:
        return "терпимо", 3
    if minutes <= 50:
        return "далеко", 14
    if minutes <= 60:
        return "очень далеко", 30
    if minutes <= 75:
        return "очень далеко", 50
    return "нереально", 75


def apply(vacancy: dict, metro_field: str = "metro") -> dict:
    """Обогатить вакансию полями дороги. Ничего не возвращает — правит копию."""
    v = dict(vacancy)
    km = distance_km(v.get("lat"), v.get("lng"))
    mins = commute_minutes(v.get("lat"), v.get("lng"))
    if mins is not None:
        mins = max(5, mins + line_bonus(v.get(metro_field) or ""))
    label, penalty = grade(mins)
    v["distance_km"] = km
    v["commute_min"] = mins
    v["commute_label"] = label
    v["commute_penalty"] = penalty
    return v


def near_home(v: dict, max_km: float = 45.0) -> bool:
    """Годится ли вакансия по расстоянию (если координат нет — считаем годной)."""
    km = v.get("distance_km")
    return km is None or km <= max_km


def summary(vacancies: list[dict]) -> list[dict]:
    """Сводка по корзинам времени в пути — для отчёта."""
    buckets = {"очень близко": 0, "терпимо": 0, "далеко": 0,
               "очень далеко": 0, "нереально": 0, "адрес неизвестен": 0}
    for v in vacancies:
        buckets[v.get("commute_label", "адрес неизвестен")] = \
            buckets.get(v.get("commute_label", "адрес неизвестен"), 0) + 1
    return [{"label": k, "count": n} for k, n in buckets.items() if n]
