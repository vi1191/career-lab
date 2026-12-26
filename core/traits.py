"""Сведение слоёв в общее пространство осей.

Роли слоёв разные, и это главное правило расчёта:

* символы (матрица, небо, китайский календарь, имя) задают **направление** —
  чего от человека ждать по складу;
* тесты уточняют **формат и темп**: это состояние на сегодня, а не диагноз.
  Они отвечают про знакомое и удобное и зависят от настроения, поэтому вес у
  них небольшой — коррекция, а не фундамент.

Внутри слоя источники сначала усредняются, поэтому слой из 13 арканов не
топит слой из одного ответа теста.
"""
from __future__ import annotations

from core.birth import (ZODIAC as _ZODIAC_LIST, moon_phase_name,
                        season_of)
from core.symbols import (ANIMALS as _ANIMALS, ARCANA as _ARCANA,
                          ELEMENTS as _ELEMENTS, MOON_PHASES as _MOON_PHASES,
                          NAME_NUMBERS as _NAME_NUMBERS,
                          PLANETS as _PLANETS, SEASONS as _SEASONS,
                          YIN_YANG as _YIN_YANG, ZODIAC as _ZODIAC)

AXES = {
    "structure": "Структура и порядок",
    "analysis": "Анализ и глубина",
    "creativity": "Творчество и образы",
    "communication": "Общение и контакт",
    "leadership": "Лидерство и воля",
    "empathy": "Эмпатия и чувство",
    "risk": "Скорость и риск",
    "detail": "Точность и детали",
    "autonomy": "Самостоятельность",
    "learning": "Обучаемость",
    "stability": "Устойчивость и рутина",
    "physical": "Движение и тело",
}

# Вес слоя в общей картине. Символы — направление (1.0), тесты — коррекция
# формата и темпа на сегодня (0.25). Число 0.25 даёт тестам около 20 %
# итогового процента в подборе профессий: больше — и подбор начинал
# объясняться настроением дня, меньше — тесты переставали что-либо менять.
SYMBOLIC_WEIGHT = 1.0
MEASURED_WEIGHT = 0.25

# Планеты в знаках — дополнительный слой поверх основной карты: Солнце,
# Луна, асцендент и MC остаются основой, а темы планет дают оттенок.
# Вес вдвое меньше символического: восемь планет усредняются в один слой и
# тянут оси к среднему, а сглаженная форма — это возвращение «универсальных
# шаблонов» в топ подбора, с которыми формула уже боролась.
PLANET_WEIGHT = 0.25

# Аспекты — свёртка всех пар точек карты (до 66 пар): это оттенок над всей
# картой, а не отдельная черта. Вес ещё меньше планетного.
ASPECT_WEIGHT = 0.15

# Ветвь часа рождения — самый «узкий» символ: два часа из суток. Вес мал,
# иначе человек с рождением в час Быка получал бы бычий склад из-за часа.
HOUR_BRANCH_WEIGHT = 0.10

# Версия формулы слоёв. Анкета хранит готовые traits; если веса или формула
# согласованности поменялись, сохранённые раньше анкеты показывают старую
# сводку. Миграция storage.migrate_traits пересчитывает их по текущим
# правилам, сверяясь с этой меткой. Меняйте число вместе с формулой, иначе
# миграция не сработает.
# 5 — роли слоёв: символы задают направление (1.0), тесты — коррекцию (0.25);
#     согласованность по разбросу с учётом весов слоёв.
# 6 — переписан паспорт смысла (core/symbols.py): у символов выраженные
#     пики и провалы вместо «у всех по чуть-чуть». Числа осей — часть
#     формулы, поэтому старые анкеты должны пересчитаться по новому паспорту.
# 7 — мёртвый слой B-ac убран (теста нет в банке, поле приходило только из
#     демо-анкеты); обучаемость разошлена на точность и скорость; добавлены
#     слои «аспекты» и «час» (ветвь часа рождения).
TRAITS_VERSION = 7

# Имена слоёв для человека. Ключи — внутренние метки из build_traits, а
# значения идут в текст портрета: «один слой (riasec) говорит 22» читается
# как ошибка, «интересы RIASEC» — как объяснение.
LAYER_NAMES = {
    "матрица": "матрица судьбы",
    "небо": "небо",
    "планеты": "планеты",
    "китай": "китайский календарь",
    "имя": "имя",
    "аспекты": "аспекты карты",
    "час": "ветвь часа",
    "bigfive": "Big Five",
    "riasec": "интересы RIASEC",
    "learning": "тест обучаемости",
    "anchors": "карьерные якоря",
    "temperament": "психотип",
    "riasec_k1": "интересы, младший набор",
    "riasec_k2": "интересы, средний набор",
    "riasec_k0": "интересы, начальный набор",
}


def layer_name(layer: str) -> str:
    """Внутренняя метка слоя -> как это называется для человека."""
    return LAYER_NAMES.get(layer, layer)


# ---------------------------------------------------------------- arcana
# Числа берутся из паспорта смысла (core.symbols): там сначала смысл словами,
# потом оси и объяснение, почему именно они. Здесь — только срез «символ →
# оси» для расчёта, чтобы у чисел и текста был один источник.

ARCANA_TRAITS = {n: s["axes"] for n, s in _ARCANA.items()}


def arcana_strengths(n: int, top: int = 3) -> list[str]:
    """Короткие названия сильных сторон аркана — для связки с профессиями.

    Те же три оси, что показывает таблица на /matrica-professii: топ по
    убыванию, при равных — порядок в ARCANA_TRAITS; подпись — первое слово
    названия оси («Лидерство и воля» → «лидерство»).
    """
    tr = ARCANA_TRAITS.get(n, {})
    order = sorted(tr.items(), key=lambda kv: -kv[1])[:top]
    return [AXES[k].split(" и ")[0].lower() for k, _ in order]


# Направления, где нужны сильные стороны аркана. Это тот же список, что в
# колонке «Направления» таблицы /matrica-professii: карточка вкладки
# «Матрица» показывает его прямо у аркана занятости, чтобы не уводить
# человека на другую страницу. Проверка tools/check_arcana_link.py сверяет
# этот словарь со строками таблицы — разойтись молча они больше не могут.
# Имена направлений — из каталога (core/professions.DIRECTION_MAP).
ARCANA_DIRECTIONS = {
    1:  ["Управление и бизнес", "Творчество и искусство", "Маркетинг и реклама"],
    2:  ["Наука и исследования", "Медицина и здоровье", "Спорт и фитнес"],
    3:  ["Медицина и здоровье", "Управление и бизнес", "Образование и обучение"],
    4:  ["IT и технологии", "Инженерия и производство", "Управление и бизнес"],
    5:  ["Логистика и транспорт", "IT и технологии", "Управление и бизнес"],
    6:  ["Медицина и здоровье", "Управление и бизнес", "Образование и обучение"],
    7:  ["Управление и бизнес", "Наука и исследования", "Продажи и клиентский сервис"],
    8:  ["IT и технологии", "Наука и исследования", "Инженерия и производство"],
    9:  ["IT и технологии", "Наука и исследования", "Финансы и экономика"],
    10: ["Творчество и искусство", "Дизайн и медиа", "Маркетинг и реклама"],
    11: ["Военное дело и безопасность", "Спорт и фитнес", "Строительство и недвижимость"],
    12: ["Маркетинг и реклама", "Дизайн и медиа", "Творчество и искусство"],
    13: ["Финансы и экономика", "Наука и исследования", "Юриспруденция и право"],
    14: ["Медицина и здоровье", "Сельское хозяйство и экология", "Социальная работа и HR"],
    15: ["Управление и бизнес", "Военное дело и безопасность", "Сельское хозяйство и экология"],
    16: ["Управление и бизнес", "Финансы и экономика", "Продажи и клиентский сервис"],
    17: ["Творчество и искусство", "Дизайн и медиа", "Маркетинг и реклама"],
    18: ["Творчество и искусство", "Дизайн и медиа", "Строительство и недвижимость"],
    19: ["Управление и бизнес", "Творчество и искусство", "Дизайн и медиа"],
    20: ["Управление и бизнес", "Образование и обучение", "Социальная работа и HR"],
    21: ["Туризм и сфера услуг", "Маркетинг и реклама", "Дизайн и медиа"],
    22: ["Творчество и искусство", "Дизайн и медиа", "Маркетинг и реклама"],
}


def arcana_directions(n: int) -> list[str]:
    """Направления аркана — тот же список, что в таблице /matrica-professii."""
    return list(ARCANA_DIRECTIONS.get(n, []))


# Примеры профессий аркана — третья колонка той же таблицы. Карточка вкладки
# «Матрица» показывает её рядом с сильными сторонами и направлениями: человек
# видит своё целиком, не переходя на другую страницу. Проверка
# tools/check_arcana_link.py сверяет словарь со строками таблицы.
ARCANA_PROFESSIONS = {
    1:  ["Генеральный директор (CEO)", "Руководитель проектов (Project Manager)",
         "Менеджер по продукту (Product Manager)"],
    2:  ["Научный сотрудник (исследователь)", "Математик / Статистик", "Ветеринар"],
    3:  ["Медсестра / Фельдшер", "HR-менеджер / Рекрутер",
         "Менеджер по работе с клиентами (Account Manager)"],
    4:  ["Системный администратор / Сетевой инженер", "Инженер-строитель / Прораб",
         "Операционный директор (COO)"],
    5:  ["Логист / Менеджер по логистике", "Системный аналитик", "Офис-менеджер"],
    6:  ["Психолог / Клинический психолог", "HR-менеджер / Рекрутер",
         "Менеджер по работе с клиентами (Account Manager)"],
    7:  ["Генеральный директор (CEO)", "Менеджер по продажам",
         "Предприниматель / Основатель стартапа"],
    8:  ["DevOps-инженер", "QA-инженер (тестировщик)", "Химик"],
    9:  ["Fullstack-разработчик", "Data Scientist / ML-инженер",
         "Мобильный разработчик (iOS/Android)"],
    10: ["Актер / Актриса", "Копирайтер / Контент-менеджер", "Фотожурналист"],
    11: ["Военный / Военнослужащий", "Тренер по фитнесу / Персональный тренер",
         "Спасатель / Пожарный"],
    12: ["Продуктовый маркетолог", "UX/UI-дизайнер", "Бренд-менеджер"],
    13: ["Трейдер / Брокер", "Полевой исследователь / экспедитор",
         "Физик / Астроном"],
    14: ["Медсестра / Фельдшер", "Зоотехник / Ветеринарный фельдшер",
         "Социальный работник"],
    15: ["Генеральный директор (CEO)", "Предприниматель / Основатель стартапа",
         "Спасатель / Пожарный"],
    16: ["Предприниматель / Основатель стартапа", "Генеральный директор (CEO)",
         "Трейдер / Брокер"],
    17: ["Актер / Актриса", "Режиссёр / Постановщик", "UX/UI-дизайнер"],
    18: ["Актер / Актриса", "UX/UI-дизайнер", "Архитектор"],
    19: ["Менеджер по продукту (Product Manager)", "Режиссёр / Постановщик",
         "Журналист / Корреспондент"],
    20: ["Менеджер по продажам", "Тренер / Наставник / Ментор",
         "Специалист по обучению и развитию (L&D)"],
    21: ["Гид / Экскурсовод", "SMM-менеджер", "Копирайтер / Контент-менеджер"],
    22: ["Писатель / Сценарист", "Музыкант / Композитор",
         "Художник / Иллюстратор"],
}


def arcana_professions(n: int) -> list[str]:
    """Примеры профессий аркана — та же колонка, что в таблице /matrica-professii."""
    return list(ARCANA_PROFESSIONS.get(n, []))


# ------------------------------------------------------------------- signs
# Знаки, животные, стихии и числа имени — тоже срез паспорта смысла
# (core.symbols): числа и объяснения живут вместе, а не в разных файлах.

SIGN_TRAITS = {name: s["axes"] for name, s in _ZODIAC.items()}

# ------------------------------------------------------------- animals

ANIMAL_TRAITS = {name: s["axes"] for name, s in _ANIMALS.items()}

# --------------------------------------------------------------- elements

ELEMENT_TRAITS = {name: s["axes"] for name, s in _ELEMENTS.items()}

# -------------------------------------------------------- name numbers

NAME_NUMBER_TRAITS = {n: s["axes"] for n, s in _NAME_NUMBERS.items()}

# ---------------------------------------------- небо: фаза Луны и планеты
# Фаза Луны (аспект Солнце–Луна) — темп цикла; планеты в знаках — тема
# планеты поверх стиля знака. Оси снова срез паспорта (core.symbols).

MOON_PHASE_TRAITS = {name: s["axes"] for name, s in _MOON_PHASES.items()}
PLANET_TRAITS = {key: s["axes"] for key, s in _PLANETS.items()}

# ------------------------------------------------- китай: полярность и сезон
YINYANG_TRAITS = {name: s["axes"] for name, s in _YIN_YANG.items()}
SEASON_TRAITS = {name: s["axes"] for name, s in _SEASONS.items()}


def planet_sign_axes(sign: str, key: str) -> dict:
    """Планета в знаке: стиль знака (70%) + тема планеты (30%).

    Знак отвечает на «как», планета — на «что». Если ось есть только у
    одного из двух, она берётся как есть: пустое место — не «ноль».
    """
    a = SIGN_TRAITS.get(sign, {})
    b = PLANET_TRAITS.get(key, {})
    out = {}
    for axis in set(a) | set(b):
        va, vb = a.get(axis), b.get(axis)
        if va is None:
            out[axis] = vb
        elif vb is None:
            out[axis] = va
        else:
            out[axis] = round(0.7 * va + 0.3 * vb)
    return out


def aspect_axes(sky: dict) -> dict:
    """Аспекты карты -> оси. Напряжение тянет к риску и лидерству,
    гармония — к стабильности и эмпатии.

    Аспектов в карте много (12 точек — до 66 пар), поэтому берём не каждый,
    а свёртку: сколько напряжённых и гармоничных. Каждый аспект двигает ось
    на небольшой шаг, чтобы карта не перекрывала тесты.
    """
    from core.birth import aspect_balance

    tension, harmony = aspect_balance(sky)
    out = {}
    # Напряжение: внутренний движок требует риска и самостоятельности.
    out["risk"] = round(50 + tension * 25 - harmony * 10)
    out["leadership"] = round(50 + tension * 15 - harmony * 5)
    out["stability"] = round(50 - tension * 20 + harmony * 15)
    out["empathy"] = round(50 + harmony * 12 - tension * 5)
    out["autonomy"] = round(50 + tension * 10)
    return out


def _moon_phase_of_sky(sky: dict) -> str:
    """Фаза Луны: из sky["phase"] или по знакам и градусам Солнца и Луны.

    Второй путь нужен старым анкетам: до версии 4 `sky` хранило только
    четыре точки без фазы, но знак и градус в нём уже есть.
    """
    phase = sky.get("phase")
    if phase:
        return str(phase)
    sun, moon = sky.get("sun") or {}, sky.get("moon") or {}
    if sun.get("sign") in _ZODIAC_LIST and moon.get("sign") in _ZODIAC_LIST:
        slon = _ZODIAC_LIST.index(sun["sign"]) * 30 + float(sun.get("degree") or 0)
        mlon = _ZODIAC_LIST.index(moon["sign"]) * 30 + float(moon.get("degree") or 0)
        return moon_phase_name((mlon - slon) % 360.0)
    return ""





# ----------------------------------------------- measured tests -> axes

def learning_to_axes(scores: dict) -> dict:
    """Обучаемость: точность и скорость раздельно, а не одним числом.

    Раньше в оси шло сводное `score` = точность·0,7 + скорость·0,3, и два
    разных человека получали одно число: «быстро и точно» и «медленно и с
    ошибками» с одинаковым score выглядели бы одинаково. Теперь точность
    отвечает за то, **насколько** человек усваивает новое (learning, и
    отсюда же аккуратность), скорость — за то, **как быстро** он переключается
    (learning с меньшим весом, autonomy — самостоятельный темп).

    Старым анкетам, где accuracy/speed нет, остаётся сводный score.
    """
    score = int(scores.get("score", 50) or 0)
    acc = scores.get("accuracy")
    spd = scores.get("speed")
    if acc is None or spd is None:
        return {"learning": score}
    return {
        # Точность — и «сколько усваиваешь», и «видишь ли детали»: это одно
        # умение — находить правило, а не угадывать.
        "learning": round(int(acc) * 0.8 + int(spd) * 0.2),
        "detail": round(int(acc) * 0.9 + int(spd) * 0.1),
        # Скорость — про самостоятельный темп: не ждать, пока поведут.
        "autonomy": round(int(spd) * 0.7 + int(acc) * 0.3),
    }


def bigfive_to_axes(bf: dict) -> dict:
    """IPIP factors 0..100 -> common axes. Neuroticism is inverted."""
    e, a, c, n, o = bf["E"], bf["A"], bf["C"], bf["N"], bf["O"]
    return {
        "communication": e,
        "empathy": a,
        "structure": c,
        "detail": round(c * 0.75 + o * 0.25),
        "stability": 100 - n,
        "creativity": o,
        "learning": round(o * 0.6 + c * 0.4),
        "analysis": round(o * 0.6 + c * 0.4),
        "leadership": round(e * 0.6 + o * 0.2 + 16),
        "autonomy": round(o * 0.5 + (100 - a) * 0.3 + 10),
        "risk": round(e * 0.5 + o * 0.5),
        "physical": round(e * 0.4 + 30),
    }


def riasec_to_axes(rs: dict) -> dict:
    """Holland scales 0..100 -> common axes."""
    return {
        "physical": rs["R"],
        "analysis": rs["I"],
        "learning": round(rs["I"] * 0.6 + rs["A"] * 0.4),
        "creativity": rs["A"],
        "empathy": rs["S"],
        "communication": round(rs["S"] * 0.6 + rs["E"] * 0.4),
        "leadership": rs["E"],
        "risk": round(rs["E"] * 0.7 + rs["A"] * 0.3),
        "structure": rs["C"],
        "detail": round(rs["C"] * 0.8 + rs["I"] * 0.2),
        "stability": rs["C"],
        "autonomy": round(rs["I"] * 0.5 + rs["A"] * 0.5),
    }


# Карьерные якоря Шейна (8 шкал) -> общие оси. Якорь отвечает не на «что умеешь»,
# а на «ради чего останешься», поэтому веса смещены в автономия/устойчивость/лидерство.
ANCHOR_AXES = {
    "tf": {"learning": 0.5, "analysis": 0.8, "autonomy": 0.3},
    "mg": {"leadership": 0.6, "communication": 0.4},
    "au": {"autonomy": 0.7, "creativity": 0.4, "risk": 0.3},
    "se": {"stability": 0.7, "structure": 0.6, "detail": 0.3},
    "dv": {"risk": 0.6, "learning": 0.4, "creativity": 0.3},
    "sv": {"empathy": 0.7, "communication": 0.3},
    "gg": {"leadership": 0.5, "communication": 0.4, "risk": 0.3},
    "li": {"stability": 0.4, "autonomy": 0.3},
}


def anchors_to_axes(ac: dict) -> dict:
    """Schein anchors 0..100 -> common axes (weighted mean per axis)."""
    num: dict[str, float] = {}
    den: dict[str, float] = {}
    for anchor, contrib in ANCHOR_AXES.items():
        val = float(ac.get(anchor, 0))
        for axis, w in contrib.items():
            num[axis] = num.get(axis, 0.0) + val * w
            den[axis] = den.get(axis, 0.0) + w
    return {axis: round(num[axis] / den[axis]) for axis in num if den[axis]}


# Психотип (4 шкалы нервной системы) -> общие оси. Это измеренный слой:
# сила даёт устойчивость, подвижность — темп и риск, пластичность — обучение.
TEMPERAMENT_AXES = {
    "fo": {"stability": 0.7, "physical": 0.5, "risk": 0.3},
    "eq": {"stability": 0.6, "detail": 0.4, "structure": 0.3},
    "mo": {"risk": 0.6, "communication": 0.4, "learning": 0.4, "physical": 0.3},
    "pl": {"learning": 0.5, "autonomy": 0.5, "creativity": 0.3},
}


def temperament_to_axes(tp: dict) -> dict:
    """Temperament scales 0..100 -> common axes (weighted mean per axis)."""
    num: dict[str, float] = {}
    den: dict[str, float] = {}
    for scale, contrib in TEMPERAMENT_AXES.items():
        val = float(tp.get(scale, 0))
        for axis, w in contrib.items():
            num[axis] = num.get(axis, 0.0) + val * w
            den[axis] = den.get(axis, 0.0) + w
    return {axis: round(num[axis] / den[axis]) for axis in num if den[axis]}


# ---------------------------------------------------------- synthesis

def _mean(vals: list) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def build_traits(matrix: dict, sky: dict, chinese_data: dict,
                 name: dict, tests: dict | None = None) -> dict:
    """Merge all layers into the axes space and compute agreement."""
    layers: dict[str, dict[str, list]] = {}

    def add(layer: str, traits: dict):
        bucket = layers.setdefault(layer, {})
        for k, v in traits.items():
            if k in AXES:
                bucket.setdefault(k, []).append(float(v))

    # Symbolic layers
    for key in ("day", "month", "year", "karma", "center", "comfort", "career", "money"):
        add("матрица", ARCANA_TRAITS.get(matrix[key], {}))
    # Таланты: talents[0] — это день (уже добавлен выше), берём только второй.
    talents = matrix.get("talents") or []
    for t in talents:
        if t == matrix.get("day"):
            continue
        add("матрица", ARCANA_TRAITS.get(t, {}))
    # Родовые линии: father_female — это money (уже добавлен выше), берём три.
    for k, v in (matrix.get("ancestral") or {}).items():
        if k == "father_female":
            continue
        add("матрица", ARCANA_TRAITS.get(v, {}))

    for pos in ("sun", "moon", "asc", "mc"):
        add("небо", SIGN_TRAITS.get(sky.get(pos, {}).get("sign", ""), {}))
    # Фаза Луны — аспект Солнце–Луна, темп цикла.
    phase = _moon_phase_of_sky(sky)
    if phase:
        add("небо", MOON_PHASE_TRAITS.get(phase, {}))
    # Планеты в знаках — отдельный слой, а не ещё восемь знаков в «небе»:
    # Солнце, Луна, асцендент и MC остаются основой карты, планеты дают
    # оттенок (тема планеты поверх стиля знака), не размывая её.
    for pkey in _PLANETS:
        planet = sky.get(pkey) or {}
        if planet.get("sign"):
            add("планеты", planet_sign_axes(planet["sign"], pkey))
    # Аспекты — как точки карты тянут друг друга. Раньше они участвовали
    # только в условиях работы, и профиль человека не знал про квадрат
    # Солнце–Марс у всего натального гороскопа.
    add("аспекты", aspect_axes(sky))

    add("китай", ANIMAL_TRAITS.get(chinese_data.get("animal", ""), {}))
    add("китай", ELEMENT_TRAITS.get(chinese_data.get("element", ""), {}))
    add("китай", YINYANG_TRAITS.get(chinese_data.get("yin_yang", ""), {}))
    season = (chinese_data.get("season")
              or season_of(chinese_data.get("animal", "")))
    add("китай", SEASON_TRAITS.get(season, {}))
    # Ветвь часа рождения — ритм суток, в который человек родился. Это тот же
    # список из 12 животных, что и у года, но другой символ: год — склад, час
    # — темп. Вес мал (HOUR_BRANCH_WEIGHT), иначе час рождения удваивал бы
    # вклад животного года.
    add("час", ANIMAL_TRAITS.get(chinese_data.get("hour_branch", ""), {}))

    stats = name.get("stats", {})
    for num_key in ("total_r", "soul_r", "personality_r"):
        add("имя", NAME_NUMBER_TRAITS.get(stats.get(num_key, 0), {}))
    # Число первой буквы — «с чего начинается»: первая буква имени.
    letters = name.get("letters") or []
    if letters and isinstance(letters[0], dict):
        first_val = letters[0].get("value")
        if isinstance(first_val, int):
            add("имя", NAME_NUMBER_TRAITS.get(first_val, {}))

    # Measured layers
    if tests:
        if tests.get("bigfive"):
            add("bigfive", bigfive_to_axes(tests["bigfive"]))
        if tests.get("learning"):
            add("learning", learning_to_axes(tests["learning"]))
        if tests.get("anchors"):
            add("anchors", anchors_to_axes(tests["anchors"]))
        if tests.get("temperament"):
            add("temperament", temperament_to_axes(tests["temperament"]))
        # Один тест интересов на человека: взрослый RIASEC или школьный
        # набор по приоритету. Если человек прошёл несколько (например,
        # взрослый и школьный), в расчёт идёт только первый — иначе
        # интересы получали бы в 2–4 раза больше веса, чем остальные тесты.
        # Школьные банки дают те же шесть шкал, что и взрослый RIASEC.
        for riasec_key in ("riasec", "riasec_k1", "riasec_k2", "riasec_k0"):
            if tests.get(riasec_key):
                add(riasec_key, riasec_to_axes(tests[riasec_key]))
                break

    # Символические слои в словаре не перечислены: им достаётся
    # SYMBOLIC_WEIGHT. Тесты перечислены — это коррекция, а не направление.
    weight_of = {
        "планеты": PLANET_WEIGHT,
        # Аспекты — свёртка 66 пар точек карты: по силе это не планета, а
        # оттенок над всей картой, поэтому вес ещё меньше.
        "аспекты": ASPECT_WEIGHT,
        "час": HOUR_BRANCH_WEIGHT,
        "bigfive": MEASURED_WEIGHT,
        "riasec": MEASURED_WEIGHT,
        "learning": MEASURED_WEIGHT,
        "anchors": MEASURED_WEIGHT,
        "temperament": MEASURED_WEIGHT,
        "riasec_k1": MEASURED_WEIGHT,
        "riasec_k2": MEASURED_WEIGHT,
        "riasec_k0": MEASURED_WEIGHT,
    }

    result = []
    for axis, label in AXES.items():
        per_layer = []
        for layer, bucket in layers.items():
            if axis in bucket:
                per_layer.append((layer, _mean(bucket[axis]),
                                  weight_of.get(layer, SYMBOLIC_WEIGHT)))
        if not per_layer:
            continue

        total_w = sum(w for _, _, w in per_layer)
        value = sum(v * w for _, v, w in per_layer) / total_w
        vals = [v for _, v, _ in per_layer]

        # Согласованность — тоже с учётом веса слоёв: разброс считается по
        # отклонениям от взвешенного среднего, умноженным на вес слоя.
        # Тесты (0.25) — поправка, и один их выброс (8 против 88) не должен
        # обваливать ось до 20 так же, как расхождение самих символов.
        # min/max/spread остаются фактическими значениями слоёв: по ним
        # портрет показывает, какие слои и на сколько разошлись.
        weighted = [(v - value) * w for _, v, w in per_layer]
        spread_w = max(weighted) - min(weighted)

        result.append({
            "axis": axis,
            "label": label,
            "mean": round(value),
            "min": round(min(vals)),
            "max": round(max(vals)),
            "spread": round(max(vals) - min(vals)),
            "agreement": max(0, min(100, round(100 - spread_w))),
            "sources": [{"layer": l, "value": round(v)} for l, v, _ in per_layer],
        })

    result.sort(key=lambda r: r["mean"], reverse=True)
    agreement = round(_mean([a["agreement"] for a in result])) if result else 0
    return {"axes": result, "confidence": agreement, "layers": list(layers)}
