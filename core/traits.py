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

# Версия формулы слоёв. Анкета хранит готовые traits; если веса или формула
# согласованности поменялись, сохранённые раньше анкеты показывают старую
# сводку. Миграция storage.migrate_traits пересчитывает их по текущим
# правилам, сверяясь с этой меткой. Меняйте число вместе с формулой, иначе
# миграция не сработает.
TRAITS_VERSION = 3

# Имена слоёв для человека. Ключи — внутренние метки из build_traits, а
# значения идут в текст портрета: «один слой (riasec) говорит 22» читается
# как ошибка, «интересы RIASEC» — как объяснение.
LAYER_NAMES = {
    "матрица": "матрица судьбы",
    "небо": "небо",
    "китай": "китайский календарь",
    "имя": "имя",
    "b-ac": "базовые черты",
    "bigfive": "Big Five",
    "riasec": "интересы RIASEC",
    "learning": "тест обучаемости",
    "anchors": "карьерные якоря",
    "temperament": "психотип",
    "riasec_k1": "интересы, младший набор",
    "riasec_k2": "интересы, средний набор",
}


def layer_name(layer: str) -> str:
    """Внутренняя метка слоя -> как это называется для человека."""
    return LAYER_NAMES.get(layer, layer)


# ---------------------------------------------------------------- arcana

ARCANA_TRAITS = {
    1:  {"leadership": 80, "communication": 75, "creativity": 70, "learning": 70, "autonomy": 75},
    2:  {"analysis": 80, "empathy": 75, "autonomy": 70, "detail": 65, "learning": 70},
    3:  {"creativity": 75, "empathy": 80, "communication": 70, "stability": 65, "physical": 55},
    4:  {"structure": 90, "leadership": 80, "detail": 75, "stability": 80, "autonomy": 70},
    5:  {"structure": 75, "communication": 70, "learning": 75, "stability": 70, "analysis": 65},
    6:  {"empathy": 80, "communication": 80, "creativity": 65, "risk": 60},
    7:  {"leadership": 85, "risk": 80, "physical": 70, "autonomy": 80, "communication": 60},
    8:  {"structure": 80, "analysis": 75, "detail": 80, "stability": 70, "autonomy": 65},
    9:  {"analysis": 90, "autonomy": 85, "detail": 75, "learning": 80, "communication": 30},
    10: {"risk": 75, "communication": 65, "creativity": 70, "learning": 70},
    11: {"leadership": 85, "physical": 75, "empathy": 65, "risk": 70, "stability": 60},
    12: {"analysis": 75, "empathy": 70, "creativity": 65, "risk": 35, "autonomy": 60},
    13: {"analysis": 70, "risk": 70, "autonomy": 75, "detail": 60, "stability": 40},
    14: {"stability": 80, "empathy": 70, "detail": 70, "structure": 65, "risk": 40},
    15: {"leadership": 70, "risk": 75, "structure": 60, "physical": 65, "autonomy": 70},
    16: {"structure": 65, "risk": 75, "leadership": 65, "stability": 35, "analysis": 60},
    17: {"creativity": 85, "communication": 70, "empathy": 70, "learning": 70},
    18: {"creativity": 80, "empathy": 75, "analysis": 65, "detail": 60, "stability": 50},
    19: {"leadership": 80, "communication": 80, "creativity": 70, "physical": 65},
    20: {"learning": 80, "leadership": 70, "autonomy": 70, "empathy": 65, "communication": 65},
    21: {"structure": 70, "communication": 75, "learning": 70, "stability": 70, "creativity": 65},
    22: {"risk": 85, "creativity": 80, "autonomy": 75, "communication": 65, "stability": 25},
}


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
    21: ["Гостиницы и туризм", "Маркетинг и реклама", "Дизайн и медиа"],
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
         "Пожарный/спасатель МЧС"],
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

SIGN_TRAITS = {
    "Овен":     {"leadership": 80, "risk": 85, "physical": 75, "communication": 60, "detail": 40, "stability": 40},
    "Телец":    {"stability": 85, "structure": 70, "physical": 60, "detail": 65, "risk": 35, "empathy": 60},
    "Близнецы": {"communication": 85, "learning": 80, "creativity": 70, "detail": 50, "stability": 40},
    "Рак":      {"empathy": 85, "stability": 70, "creativity": 65, "analysis": 55, "risk": 40},
    "Лев":      {"leadership": 85, "creativity": 75, "communication": 75, "physical": 65, "detail": 45},
    "Дева":     {"analysis": 85, "detail": 90, "structure": 75, "learning": 70, "risk": 40, "empathy": 55},
    "Весы":     {"communication": 80, "empathy": 70, "creativity": 65, "structure": 60, "risk": 50},
    "Скорпион": {"analysis": 80, "leadership": 70, "autonomy": 75, "risk": 65, "empathy": 60},
    "Стрелец":  {"risk": 80, "learning": 80, "communication": 70, "physical": 70, "detail": 40},
    "Козерог":  {"structure": 85, "stability": 80, "leadership": 70, "detail": 75, "risk": 40},
    "Водолей":  {"creativity": 80, "autonomy": 80, "learning": 75, "analysis": 65, "communication": 60},
    "Рыбы":     {"empathy": 85, "creativity": 80, "analysis": 60, "stability": 45, "risk": 50},
}


# ------------------------------------------------------------- animals

ANIMAL_TRAITS = {
    "Крыса":    {"communication": 70, "analysis": 70, "learning": 75, "risk": 60},
    "Бык":      {"structure": 80, "stability": 80, "physical": 65, "detail": 70},
    "Тигр":     {"leadership": 80, "risk": 80, "physical": 75, "autonomy": 70},
    "Кролик":   {"empathy": 75, "stability": 65, "detail": 65, "communication": 65},
    "Дракон":   {"leadership": 80, "creativity": 75, "risk": 70, "learning": 70},
    "Змея":     {"analysis": 80, "autonomy": 70, "creativity": 65, "detail": 65},
    "Лошадь":   {"physical": 80, "risk": 70, "communication": 70, "autonomy": 65},
    "Коза":     {"creativity": 75, "empathy": 75, "communication": 65, "stability": 50},
    "Обезьяна": {"learning": 85, "creativity": 75, "communication": 70, "risk": 60},
    "Петух":    {"detail": 80, "structure": 75, "analysis": 70, "communication": 65},
    "Собака":   {"stability": 80, "empathy": 75, "detail": 70, "structure": 65},
    "Свинья":   {"empathy": 75, "stability": 70, "communication": 65, "detail": 60},
}


# --------------------------------------------------------------- elements

ELEMENT_TRAITS = {
    "Дерево":  {"learning": 75, "creativity": 65, "physical": 60},
    "Огонь":   {"leadership": 75, "risk": 75, "communication": 70},
    "Земля":   {"structure": 80, "stability": 75, "detail": 70},
    "Металл":  {"analysis": 75, "detail": 80, "autonomy": 70},
    "Вода":    {"empathy": 75, "creativity": 70, "analysis": 65},
}


# -------------------------------------------------------- name numbers

NAME_NUMBER_TRAITS = {
    1:  {"leadership": 80, "autonomy": 75, "risk": 65, "communication": 60},
    2:  {"empathy": 75, "communication": 70, "detail": 65, "stability": 60},
    3:  {"creativity": 75, "communication": 80, "learning": 70},
    4:  {"structure": 85, "detail": 75, "stability": 75, "analysis": 60},
    5:  {"risk": 80, "communication": 70, "learning": 75, "creativity": 65},
    6:  {"empathy": 85, "stability": 70, "creativity": 65},
    7:  {"analysis": 85, "autonomy": 75, "learning": 75},
    8:  {"leadership": 80, "structure": 75, "risk": 65, "detail": 65},
    9:  {"empathy": 75, "creativity": 70, "leadership": 65, "communication": 70},
    11: {"empathy": 85, "creativity": 80, "learning": 80, "analysis": 70},
    22: {"structure": 85, "leadership": 80, "analysis": 75, "detail": 75},
}


# ---------------------------------------------------------- B-ac (ipsative)

TEST_BAC_TRAITS = {
    "red_leader":    {"leadership": 80, "risk": 70, "physical": 60},
    "blue_analyst":  {"analysis": 85, "detail": 75, "structure": 70},
    "green_partner": {"empathy": 85, "communication": 75, "stability": 65},
}


# ----------------------------------------------- measured tests -> axes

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
                 name: dict, bac: dict | None = None,
                 tests: dict | None = None) -> dict:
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
    for t in matrix.get("talents", []):
        add("матрица", ARCANA_TRAITS.get(t, {}))
    for v in matrix.get("ancestral", {}).values():
        add("матрица", ARCANA_TRAITS.get(v, {}))

    for pos in ("sun", "moon", "asc", "mc"):
        add("небо", SIGN_TRAITS.get(sky.get(pos, {}).get("sign", ""), {}))

    add("китай", ANIMAL_TRAITS.get(chinese_data.get("animal", ""), {}))
    add("китай", ELEMENT_TRAITS.get(chinese_data.get("element", ""), {}))

    stats = name.get("stats", {})
    for num_key in ("total_r", "soul_r", "personality_r"):
        add("имя", NAME_NUMBER_TRAITS.get(stats.get(num_key, 0), {}))

    if bac:
        for k in bac:
            add("b-ac", TEST_BAC_TRAITS.get(k, {}))

    # Measured layers
    if tests:
        if tests.get("bigfive"):
            add("bigfive", bigfive_to_axes(tests["bigfive"]))
        if tests.get("riasec"):
            add("riasec", riasec_to_axes(tests["riasec"]))
        if tests.get("learning"):
            add("learning", {"learning": tests["learning"].get("score", 50)})
        if tests.get("anchors"):
            add("anchors", anchors_to_axes(tests["anchors"]))
        if tests.get("temperament"):
            add("temperament", temperament_to_axes(tests["temperament"]))
        # Школьные банки дают те же шесть шкал, что и взрослый RIASEC.
        for kid_key in ("riasec_k1", "riasec_k2"):
            if tests.get(kid_key):
                add(kid_key, riasec_to_axes(tests[kid_key]))

    # Символические слои в словаре не перечислены: им достаётся
    # SYMBOLIC_WEIGHT. Тесты перечислены — это коррекция, а не направление.
    weight_of = {
        "bigfive": MEASURED_WEIGHT,
        "riasec": MEASURED_WEIGHT,
        "learning": MEASURED_WEIGHT,
        "anchors": MEASURED_WEIGHT,
        "temperament": MEASURED_WEIGHT,
        "riasec_k1": MEASURED_WEIGHT,
        "riasec_k2": MEASURED_WEIGHT,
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
