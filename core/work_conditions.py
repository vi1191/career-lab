# -*- coding: utf-8 -*-
"""Слой «условия и мотивация работы» для Career Lab.

Этот модуль реализует второй канал скоринга после 12 базовых осей:
  1. Вектор потребностей человека (12 шкал 0..100, где 50 = нейтрально).
  2. Вектор того, что даёт профессия (12 шкал 0..100).
  3. Совместимость 0..100 по формуле с весами |n_i − 50|.

Шкалы:
  Среда работы (5):
    - team_solo: работаю один ↔ работаю в команде
    - freedom_regulation: жёсткий график ↔ свободный график
    - risk_stability: гарантированный оклад ↔ доход от результата
    - publicity: за кадром ↔ на виду
    - structure_pref: хаос ↔ порядок и система

  Мотиваторы (7):
    - motive_service: не важно ↔ польза людям
    - motive_status: не важно ↔ статус, признание
    - motive_knowledge: не важно ↔ экспертиза, рост
    - motive_money: деньги не главное ↔ доход — главный критерий
    - motive_creation: не важно ↔ создавать новое
    - motive_challenge: спокойная работа ↔ постоянный вызов
    - motive_lifestyle: карьера важнее ↔ баланс с жизнью

Источники для человека:
  - Якоря Шейна (tests.py): sv, gg, tf, au, se, mg, dv, li
  - Матрица судьбы (birth.py): позиции career, money
  - Символы (symbols.py): арканы, знаки, планеты
  - Big Five (tests.py): Conscientiousness → structure_pref
  - Дома гороскопа (будет добавлено): 10, 2, 6 дома
  - Аспекты планет (cosmos.py): соединения, трины, квадратуры

Источники для профессии:
  - O*NET Work Values (бесплатная база Минтруда США)
  - Ручная разметка недостающих шкал

Скоринг:
  w_i = |n_i − 50| / 50
  C = 100 − Σ w_i·|n_i − o_i| / Σ w_i
  S′ = S · (1 − λ_eff + λ_eff · C/100),   λ_eff = 0.25 · confidence
"""
from __future__ import annotations

from typing import Any

# ------------------------------------------------------------------ реестр шкал

CONDITIONS_AXES = {
    # Среда работы
    "team_solo": {
        "name": "Команда или один",
        "low": "работаю один",
        "high": "работаю в команде",
        "weight": 1.0,
    },
    "freedom_regulation": {
        "name": "Свобода или регламент",
        "low": "жёсткий график, регламент",
        "high": "свободный график, сам определяю процесс",
        "weight": 1.0,
    },
    "risk_stability": {
        "name": "Риск или стабильность",
        "low": "гарантированный оклад, предсказуемость",
        "high": "доход от результата, сделка, предпринимательство",
        "weight": 1.0,
    },
    "publicity": {
        "name": "Публичность",
        "low": "за кадром: данные, документы, техника",
        "high": "на виду: клиенты, аудитория, сцена",
        "weight": 1.0,
    },
    "structure_pref": {
        "name": "Порядок или хаос",
        "low": "хаос, творческий беспорядок",
        "high": "порядок и система",
        "weight": 1.0,
    },
    # Мотиваторы
    "motive_service": {
        "name": "Служение",
        "low": "не важно",
        "high": "польза людям, забота, служение",
        "weight": 1.0,
    },
    "motive_status": {
        "name": "Статус",
        "low": "не важно",
        "high": "статус, признание, влияние",
        "weight": 1.0,
    },
    "motive_knowledge": {
        "name": "Знания",
        "low": "не важно",
        "high": "постоянное изучение, экспертиза, рост",
        "weight": 1.0,
    },
    "motive_money": {
        "name": "Деньги",
        "low": "деньги не главное",
        "high": "доход — главный критерий",
        "weight": 1.0,
    },
    "motive_creation": {
        "name": "Творчество",
        "low": "не важно",
        "high": "самовыражение, создавать новое",
        "weight": 1.0,
    },
    "motive_challenge": {
        "name": "Вызов",
        "low": "спокойная работа",
        "high": "постоянный вызов, задачи которые никто не решал",
        "weight": 1.0,
    },
    "motive_lifestyle": {
        "name": "Образ жизни",
        "low": "карьера важнее",
        "high": "баланс с жизнью, работа не разрушает жизнь",
        "weight": 1.0,
    },
}

# ------------------------------------------------------------------ маппинг якорей

# Якоря Шейна → шкалы условий
# Веса подобраны так, чтобы якорь вносил основной вклад в свою шкалу,
# но не доминировал полностью.
ANCHOR_TO_CONDITIONS = {
    "sv": {"motive_service": 0.8},  # служение идее
    "gg": {"motive_status": 0.8},   # влияние и признание
    "tf": {"motive_knowledge": 0.8},  # профессиональная компетентность
    "au": {"freedom_regulation": 0.7, "team_solo": -0.3},  # автономия (минус team_solo = больше один)
    "se": {"risk_stability": -0.7},  # стабильность (минус = ниже по шкале = стабильность)
    "mg": {"team_solo": 0.6, "motive_status": 0.3},  # руководство
    "dv": {"motive_challenge": 0.7},  # чистый вызов
    "li": {"motive_lifestyle": 0.7},  # образ жизни
}

# ------------------------------------------------------------------ функции

def conditions_score(person_vec: dict[str, float], prof_vec: dict[str, float],
                     confidence: float = 1.0) -> float:
    """Совместимость условий 0..100.
    
    person_vec: вектор потребностей человека (12 шкал 0..100)
    prof_vec: вектор того, что даёт профессия (12 шкал 0..100)
    confidence: уверенность в разметке профессии (0..1)
    
    Возвращает совместимость 0..100.
    """
    # Веса: чем дальше от 50, тем важнее шкала
    weights = {axis: abs(person_vec[axis] - 50) / 50 for axis in CONDITIONS_AXES}
    
    total_weight = sum(weights.values())
    if total_weight < 1e-6:
        # Все шкалы нейтральны → совместимость 50
        return 50.0
    
    # Взвешенное расстояние
    distance = sum(
        weights[axis] * abs(person_vec[axis] - prof_vec[axis])
        for axis in CONDITIONS_AXES
    ) / total_weight
    
    # Совместимость: 100 = идеальное совпадение, 0 = полное несоответствие
    compatibility = max(0.0, 100.0 - distance)

    return compatibility


def blend_with_base(base_score: int, conditions_score: float,
                    confidence: float = 1.0) -> int:
    """Смешать базовый скор с скором условий.
    
    base_score: базовый скор 0..97 (по осям + RIASEC)
    conditions_score: совместимость условий 0..100
    confidence: уверенность в разметке профессии (0..1)
    
    Возвращает итоговый скор 0..97.
    """
    lambda_eff = 0.25 * confidence
    final = base_score * (1 - lambda_eff + lambda_eff * conditions_score / 100)
    return min(97, max(0, round(final)))


# ------------------------------------------------------------------ сборка вектора человека

# ------------------------------------------------------------------ загрузка символов

_SYMBOL_CONDITIONS: dict | None = None
_SYMBOL_CONDITIONS_PATH = None


def _load_symbol_conditions() -> dict:
    """Загрузить symbol_conditions.json (кэшируется)."""
    global _SYMBOL_CONDITIONS, _SYMBOL_CONDITIONS_PATH
    if _SYMBOL_CONDITIONS is not None:
        return _SYMBOL_CONDITIONS
    
    from pathlib import Path
    import json
    
    path = Path(__file__).parent.parent / "data" / "symbol_conditions.json"
    _SYMBOL_CONDITIONS_PATH = path
    if path.exists():
        with open(path, encoding="utf-8") as f:
            _SYMBOL_CONDITIONS = json.load(f)
    else:
        _SYMBOL_CONDITIONS = {"symbols": {}}
    
    return _SYMBOL_CONDITIONS


def _arcana_conditions(arcana_number: int) -> dict[str, float]:
    """Получить conditions для аркана 1..22."""
    data = _load_symbol_conditions()
    key = f"arcana_{arcana_number}"
    sym = data.get("symbols", {}).get(key)
    if not sym:
        return {}
    return sym.get("conditions", {})


_SIGN_ORDER = ["Овен", "Телец", "Близнецы", "Рак", "Лев", "Дева",
               "Весы", "Скорпион", "Стрелец", "Козерог", "Водолей", "Рыбы"]


def _sign_conditions(sign_name: str) -> dict[str, float]:
    """Получить conditions для знака зодиака."""
    data = _load_symbol_conditions()
    key = f"sign_{sign_name}"
    sym = data.get("symbols", {}).get(key)
    if not sym:
        return {}
    return sym.get("conditions", {})


def _house_signs(asc_sign: str) -> dict[str, str]:
    """Whole sign дома: 1=ASC, 2, 6, 10 (карьера, деньги, работа)."""
    try:
        idx = _SIGN_ORDER.index(asc_sign)
    except ValueError:
        return {}
    return {
        "1": _SIGN_ORDER[idx],
        "2": _SIGN_ORDER[(idx + 1) % 12],
        "6": _SIGN_ORDER[(idx + 5) % 12],
        "10": _SIGN_ORDER[(idx + 9) % 12],
    }


# Веса позиций матрицы судьбы при сборе вектора условий
_MATRIX_POSITION_WEIGHTS = {
    "career": 0.30, "money": 0.30,
    "day": 0.12, "month": 0.12, "year": 0.12,
    "karma": 0.08, "center": 0.08, "comfort": 0.08,
    "talents": 0.06,
    "ancestral": 0.03,
}


def _matrix_arcana_pairs(raw: dict) -> list[tuple[int, float]]:
    """Извлечь пары (аркан, вес) из всех позиций матрицы судьбы."""
    pairs: list[tuple[int, float]] = []
    for key, weight in _MATRIX_POSITION_WEIGHTS.items():
        val = raw.get(key)
        if not val:
            continue
        if key == "talents":
            for a in (val if isinstance(val, (list, tuple)) else [val]):
                if isinstance(a, int) and 1 <= a <= 22:
                    pairs.append((a, weight))
        elif key == "ancestral":
            if isinstance(val, dict):
                for a in val.values():
                    if isinstance(a, int) and 1 <= a <= 22:
                        pairs.append((a, weight))
        elif isinstance(val, int) and 1 <= val <= 22:
            pairs.append((val, weight))
    return pairs




_PLANET_NAMES = {
    "mercury": "Меркурий", "venus": "Венера", "mars": "Марс", "jupiter": "Юпитер",
    "saturn": "Сатурн", "uranus": "Уран", "neptune": "Нептун", "pluto": "Плутон",
}


def _planet_conditions(planet_key: str) -> dict[str, float] | None:
    """Условия планеты из symbol_conditions.json (если размечена)."""
    name = _PLANET_NAMES.get(planet_key)
    if not name:
        return None
    data = _load_symbol_conditions()
    entry = data["symbols"].get(f"planet_{name}")
    return entry["conditions"] if entry else None


def _planet_lon(sky: dict, planet_key: str) -> float | None:
    """Эклиптическая долгота планеты (0..360) из неба."""
    p = sky.get(planet_key)
    if not p or not isinstance(p, dict):
        return None
    sign = p.get("sign")
    degree = p.get("degree", 0)
    try:
        idx = _SIGN_ORDER.index(sign)
    except ValueError:
        return None
    return idx * 30.0 + float(degree)


def _aspect_modifiers(sky: dict) -> tuple[float, float]:
    """(напряжение, гармония) из аспектов между планетами.

    Напряжённые: квадрат (90°), оппозиция (180°). Гармоничные: трин (120°),
    секстиль (60°), соединение (0°). Возвращает (tension, harmony) 0..1.
    """
    lons = {}
    for key in _PLANET_NAMES:
        lon = _planet_lon(sky, key)
        if lon is not None:
            lons[key] = lon

    tension = 0.0
    harmony = 0.0
    keys = list(lons.keys())
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            diff = abs(lons[keys[i]] - lons[keys[j]]) % 360
            if diff > 180:
                diff = 360 - diff
            # Соединение (0°), секстиль (60°), трин (120°) — гармония
            if diff <= 8 or abs(diff - 60) <= 6 or abs(diff - 120) <= 6:
                harmony += 1
            # Квадрат (90°), оппозиция (180°) — напряжение
            elif abs(diff - 90) <= 6 or abs(diff - 180) <= 8:
                tension += 1
    # Нормализуем: максимум ~10 аспектов каждого типа
    return min(1.0, tension / 5.0), min(1.0, harmony / 5.0)



def _blend_symbol(result: dict, key: str, weight: float) -> None:
    """Смешать условия символа из symbol_conditions.json в результат."""
    data = _load_symbol_conditions()
    entry = data["symbols"].get(key)
    if not entry:
        return
    cond = entry.get("conditions", {})
    for axis, value in cond.items():
        if axis in result:
            result[axis] = result[axis] * (1 - weight) + float(value) * weight


def build_conditions(profile: dict) -> dict[str, float]:
    """Собрать вектор 12 шкал условий из профиля человека.

    Источники:
      1. Якоря Шейна (tests.py): sv, gg, tf, au, se, mg, dv, li
      1b. Big Five (IPIP-50, tests.py): E, A, C, N, O -> сдвиги условий
      2. Матрица судьбы (birth.py): все позиции-арканов (career, money, day, ...)
      3. Символы (symbol_conditions.json): разметка арканов, знаков, планет
      4. Восточные и нумерологические слои (chinese, phase, name): фаза Луны, животное, стихия, инь/ян, сезон, число имени

    Возвращает словарь {axis: value} где value 0..100, 50 = нейтрально.
    """
    result = {axis: 50.0 for axis in CONDITIONS_AXES}
    has_anchors = False

    # 1. Якоря Шейна
    tests = profile.get("tests", {}) or {}
    anchors = tests.get("anchors", {}) or {}
    if anchors:
        has_anchors = True
        for anchor_key, contributions in ANCHOR_TO_CONDITIONS.items():
            anchor_value = anchors.get(anchor_key, 50.0)
            for axis, weight in contributions.items():
                delta = (anchor_value - 50.0) * weight
                result[axis] += delta

    # 1b. Big Five (IPIP-50): измеренные черты -> сдвиги условий.
    #     Добросовестность C -> структура; экстраверсия E -> публичность/команда;
    #     открытость O -> свобода/знания/создание; доброжелательность A -> служение;
    #     нейротизм N -> обратная устойчивость к риску.
    bf = tests.get("bigfive") or {}
    if bf:
        e = float(bf.get("E", 50))
        a = float(bf.get("A", 50))
        c = float(bf.get("C", 50))
        n = float(bf.get("N", 50))
        o = float(bf.get("O", 50))
        result["structure_pref"] += (c - 50.0) * 0.40
        result["publicity"] += (e - 50.0) * 0.30
        result["team_solo"] += (e - 50.0) * 0.25
        result["freedom_regulation"] += (o - 50.0) * 0.25 - (c - 50.0) * 0.15
        result["risk_stability"] += ((100.0 - n) - 50.0) * 0.30
        result["motive_service"] += (a - 50.0) * 0.35
        result["motive_knowledge"] += (o - 50.0) * 0.30
        result["motive_creation"] += (o - 50.0) * 0.30
        result["motive_status"] += (e - 50.0) * 0.20
        result["motive_challenge"] += (o - 50.0) * 0.20 + (e - 50.0) * 0.15

    # 2. Матрица судьбы: взвешенное среднее арканов по всем позициям
    matrix = profile.get("matrix", {}) or {}
    raw = matrix.get("raw", {}) or {}
    pairs = _matrix_arcana_pairs(raw)

    if pairs:
        acc = {axis: 0.0 for axis in CONDITIONS_AXES}
        wsum = 0.0
        for arcana, weight in pairs:
            cond = _arcana_conditions(arcana)
            if not cond:
                continue
            for axis, value in cond.items():
                if axis in acc:
                    acc[axis] += value * weight
            wsum += weight
        if wsum > 0:
            arc_vec = {axis: acc[axis] / wsum for axis in CONDITIONS_AXES}
            arc_weight = 0.5 if has_anchors else 1.0
            for axis in CONDITIONS_AXES:
                result[axis] = result[axis] * (1 - arc_weight) + arc_vec[axis] * arc_weight

    # 3. Дома гороскопа: 10 (карьера), 2 (деньги), 6 (работа) — whole sign
    sky = profile.get("sky", {}) or {}
    asc = (sky.get("asc") or {}).get("sign")
    if asc:
        houses = _house_signs(asc)
        for house, weight in (("10", 0.25), ("2", 0.15), ("6", 0.15)):
            sign = houses.get(house)
            if not sign:
                continue
            cond = _sign_conditions(sign)
            for axis, value in cond.items():
                if axis in result:
                    result[axis] = result[axis] * (1 - weight) + value * weight

    # 4. Планета в 10 доме (карьера) — её условия, вес 0.2
    houses = _house_signs(asc) if asc else {}
    house10_sign = houses.get("10")
    if house10_sign:
        for planet_key in _PLANET_NAMES:
            p = sky.get(planet_key)
            if isinstance(p, dict) and p.get("sign") == house10_sign:
                cond = _planet_conditions(planet_key)
                if cond:
                    w = 0.2
                    for axis, value in cond.items():
                        if axis in result:
                            result[axis] = result[axis] * (1 - w) + value * w
                break  # только одна планета в 10 доме

    # 5. Аспекты планет: напряжение → вызов/риск, гармония → баланс/служение
    tension, harmony = _aspect_modifiers(sky)
    result["motive_challenge"] += tension * 5.0
    result["risk_stability"] += tension * 3.0
    result["motive_lifestyle"] += harmony * 5.0
    result["motive_service"] += harmony * 3.0

    # 6. Восточные и нумерологические слои: фаза Луны, животное, стихия,
    #    инь/ян, сезон, число имени — малые веса, чтобы не размывать якоря.
    phase = sky.get("phase")
    if phase:
        _blend_symbol(result, f"moon_{phase}", 0.15)
    chinese = profile.get("chinese", {}) or {}
    if chinese.get("animal"):
        _blend_symbol(result, f"animal_{chinese['animal']}", 0.12)
    if chinese.get("element"):
        _blend_symbol(result, f"element_{chinese['element']}", 0.10)
    if chinese.get("yin_yang"):
        _blend_symbol(result, f"yinyang_{chinese['yin_yang']}", 0.08)
    if chinese.get("season"):
        _blend_symbol(result, f"season_{chinese['season']}", 0.08)
    name_stats = (profile.get("name", {}) or {}).get("stats", {}) or {}
    name_total = name_stats.get("total")
    if name_total:
        _blend_symbol(result, f"name_number_{name_total}", 0.07)

    # 7. Ограничиваем значения диапазоном 0..100
    for axis in CONDITIONS_AXES:
        result[axis] = max(0.0, min(100.0, result[axis]))

    return result
