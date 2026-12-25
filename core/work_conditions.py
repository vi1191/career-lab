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


# Классические управители знаков: знак дома → планета, которая за него отвечает.
# Управитель дома говорит, **чем** человек зарабатывает и в каком ключе
# работает: Сатурн — порядок и ответственность, Нептун — образы и сострадание.
HOUSE_RULERS = {
    "Овен": "Марс", "Телец": "Венера", "Близнецы": "Меркурий", "Рак": "Луна",
    "Лев": "Солнце", "Дева": "Меркурий", "Весы": "Венера", "Скорпион": "Плутон",
    "Стрелец": "Юпитер", "Козерог": "Сатурн", "Водолей": "Уран", "Рыбы": "Нептун",
}

# Вес дома в векторе условий. Раньше учитывались только 10, 2 и 6 — то есть
# три дома из двенадцати, и человек с сильным 7 домом (партнёрство, клиенты)
# или 9 домом (обучение, смысл) получал такую же картину, как все остальные.
# Личные дома весят меньше рабочих: карта не должна размывать тесты.
HOUSE_WEIGHTS = {
    1: 0.10,   # как человека видят, темп и образ
    2: 0.16,   # деньги и свои ресурсы
    3: 0.08,   # общение, короткие поездки, учёба
    4: 0.06,   # корни, дом, тыл
    5: 0.08,   # творчество, игра, дети
    6: 0.16,   # работа, рутина, режим
    7: 0.12,   # партнёры, клиенты, договоры
    8: 0.08,   # кризисы, чужие ресурсы, риск
    9: 0.10,   # обучение, дальние страны, смысл
    10: 0.18,  # карьера, статус, позиция
    11: 0.10,  # планы, команды, сообщества
    12: 0.08,  # уединение, служение, закрытая работа
}

# Дома, чей управитель даёт отдельный вклад (работа, деньги, партнёры, карьера).
RULER_HOUSES = (1, 2, 6, 7, 10)


def _house_of(lon: float, asc_lon: float) -> int:
    """Номер whole-sign дома (1..12) по долготе точки и долготе ASC."""
    return int(((lon - asc_lon) % 360.0) // 30.0) + 1


def _asc_unstable(profile: dict) -> bool:
    """ASC у границы знака: спорное время рождения сдвинет его в соседний.

    ASC идёт со скоростью ~1° в минуту, то есть ±30 минут — это ~7° по знаку.
    Если ASC ближе 3° к границе, соседний знак возможен при любом неточном
    времени, и вес личного слоя (ASC и 1 дом) режем вдвое, а не строим
    вывод на угаданном часе. `sky_sensitivity` в анкете есть, но она показывает
    ±1 час — на таком шаге ASC уходит на два знака у большинства, и как порог
    она не годится.
    """
    asc = (profile.get("sky", {}) or {}).get("asc") or {}
    deg = asc.get("degree")
    if deg is None:
        return False
    return deg < 3.0 or deg > 27.0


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


_PLANET_BY_RU = {ru: key for key, ru in _PLANET_NAMES.items()}


def _planet_conditions(planet_key: str) -> dict[str, float] | None:
    """Условия планеты из symbol_conditions.json (если размечена).

    Принимает и ключ ("mars"), и русское имя ("Марс") — так удобнее звать из
    `HOUSE_RULERS`, где управитель записан по-русски.
    """
    name = _PLANET_NAMES.get(planet_key)
    if name is None and planet_key in _PLANET_BY_RU:
        name = planet_key
    if not name:
        return None
    data = _load_symbol_conditions()
    entry = data["symbols"].get(f"planet_{name}")
    return entry["conditions"] if entry else None


def _planet_lon(sky: dict, planet_key: str) -> float | None:
    """Эклиптическая долгота планеты (0..360) из неба."""
    from core.birth import planet_lon

    return planet_lon(sky, planet_key)


def _aspect_modifiers(sky: dict) -> tuple[float, float]:
    """(напряжение, гармония) аспектов карты 0..1.

    Считает `core.birth.aspect_balance` — тот же расчёт берут оси (`core/traits.py`).
    Свой второй список углов здесь означал бы, что одна и та же карта иногда
    «напряжённая», а иногда нет.
    """
    from core.birth import aspect_balance

    return aspect_balance(sky)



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

    # 3. Дома гороскопа: все 12, whole sign от ASC. Вес дома — по его смыслу
    #    для работы (`HOUSE_WEIGHTS`); раньше считались только 10, 2 и 6.
    #    Если ASC стоит у границы знака и «плавается» от часа поясса, вес
    #    личного слоя режем вдвое — иначе карта строилась бы на неточных данных.
    sky = profile.get("sky", {}) or {}
    asc = (sky.get("asc") or {}).get("sign")
    asc_lon = _planet_lon(sky, "asc")
    unstable = _asc_unstable(profile)
    house_scale = 0.5 if unstable else 1.0
    # Символические слои (карта, матрица, китайский календарь, имя) — коррекция
    # к тестам, а не замена им. При якорях Шейна режем их вдвое: иначе 12 домов
    # и 8 планет перекрывали бы измеренные черты человека.
    symbol_scale = 0.5 if has_anchors else 1.0

    if asc:
        for house, weight in HOUSE_WEIGHTS.items():
            sign = _SIGN_ORDER[(_SIGN_ORDER.index(asc) + house - 1) % 12]
            cond = _sign_conditions(sign)
            w = weight * house_scale * symbol_scale
            for axis, value in cond.items():
                if axis in result:
                    result[axis] = result[axis] * (1 - w) + value * w

    # 4. Планета в доме: её условия с весом дома (половина веса знака).
    #    Раньше учитывалась одна планета в 10 доме, остальные семь молчали.
    if asc_lon is not None:
        for planet_key in _PLANET_NAMES:
            lon = _planet_lon(sky, planet_key)
            if lon is None:
                continue
            cond = _planet_conditions(planet_key)
            if not cond:
                continue
            w = HOUSE_WEIGHTS[_house_of(lon, asc_lon)] * 0.5 * house_scale * symbol_scale
            for axis, value in cond.items():
                if axis in result:
                    result[axis] = result[axis] * (1 - w) + value * w

    # 4b. Управитель дома: чем человек зарабатывает. Знак дома → планета,
    #     которая за него отвечает; её условия идут малым весом.
    if asc:
        for house in RULER_HOUSES:
            sign = _SIGN_ORDER[(_SIGN_ORDER.index(asc) + house - 1) % 12]
            ruler = HOUSE_RULERS.get(sign)
            cond = _planet_conditions(ruler) if ruler else None
            if not cond:
                continue
            w = HOUSE_WEIGHTS[house] * 0.4 * house_scale * symbol_scale
            for axis, value in cond.items():
                if axis in result:
                    result[axis] = result[axis] * (1 - w) + value * w

    # 4c. Ретроградная планета: движение «внутрь» — меньше витрины и внешних
    #     сделок, больше разбора, переделки и самостоятельной работы.
    for planet_key in _PLANET_NAMES:
        p = sky.get(planet_key)
        if isinstance(p, dict) and p.get("retro"):
            result["publicity"] -= 4.0
            result["motive_challenge"] += 2.0
            result["motive_knowledge"] += 2.0
            result["risk_stability"] -= 2.0

    # 5. Аспекты точек карты: напряжение → вызов/риск, гармония → баланс.
    #    Нормировка поднята с 5 до 8: точек стало 12 (было 8), и старый
    #    делитель завышал вклад аспектов.
    tension, harmony = _aspect_modifiers(sky)
    result["motive_challenge"] += tension * 5.0 * symbol_scale
    result["risk_stability"] += tension * 3.0 * symbol_scale
    result["motive_lifestyle"] += harmony * 5.0 * symbol_scale
    result["motive_service"] += harmony * 3.0 * symbol_scale

    # 6. Восточные и нумерологические слои: фаза Луны, животное, стихия,
    #    инь/ян, сезон, число имени — малые веса, чтобы не размывать якоря.
    phase = sky.get("phase")
    if phase:
        _blend_symbol(result, f"moon_{phase}", 0.15 * symbol_scale)
    chinese = profile.get("chinese", {}) or {}
    if chinese.get("animal"):
        _blend_symbol(result, f"animal_{chinese['animal']}", 0.12 * symbol_scale)
    if chinese.get("element"):
        _blend_symbol(result, f"element_{chinese['element']}", 0.10 * symbol_scale)
    if chinese.get("yin_yang"):
        _blend_symbol(result, f"yinyang_{chinese['yin_yang']}", 0.08 * symbol_scale)
    if chinese.get("season"):
        _blend_symbol(result, f"season_{chinese['season']}", 0.08 * symbol_scale)
    # Число имени — свёрнутое (`total_r`), а не сырая сумма букв. По сырой
    # сумме ключ `name_number_287` не находился и слой молча не работал.
    name_stats = (profile.get("name", {}) or {}).get("stats", {}) or {}
    name_total = name_stats.get("total_r")
    if name_total == 10:
        name_total = 1  # 10 — не мастер-число, в таблице его нет
    if name_total:
        _blend_symbol(result, f"name_number_{name_total}", 0.07 * symbol_scale)

    # 7. Ограничиваем значения диапазоном 0..100
    for axis in CONDITIONS_AXES:
        result[axis] = max(0.0, min(100.0, result[axis]))

    return result
