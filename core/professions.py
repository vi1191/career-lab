"""Профессии и их требования к чертам / умениям.

Каждая профессия описывает, какие % от неё требуется по 12 осям и 6 RIASEC.
Оси (traits): structure, analysis, creativity, communication, leadership,
              empathy, risk, detail, autonomy, learning, stability, physical
RIASEC: R(реалист), I(исследователь), A(художник), S(помощник), E(организатор), C(систематизатор)

Веса 0–100. Сумма по осям не нормируется — одна профессия может требовать 90%
анализа и 80% точности одновременно.

Происхождение данных (подробно в THIRD_PARTY_NOTICES.md):
  * названия — общеупотребительные термины классификаторов ОКЗ / ISCO-08;
  * веса осей и RIASEC, типовые задачи, уровни входа и роста — собственные
    эвристики приложения.
Сторонних текстов в каталоге нет: описания и агрегаты вакансий hh.ru,
получавшиеся парсингом, удалены (автономный сбор и перепубликация текстов
вакансий противоречат условиям использования hh.ru). Актуальные зарплаты и
тексты вакансий приложение берёт только вживую, вкладкой «Вакансии».
"""
from __future__ import annotations

from ._profession_groups import GROUPS, GROUP_OF

# ---------------------------------------------------------------------------
# 12 осей и их подписи
# ---------------------------------------------------------------------------

AXES = (
    "structure", "analysis", "creativity", "communication", "leadership",
    "empathy", "risk", "detail", "autonomy", "learning", "stability",
    "physical",
)

AXES_RU = {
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

RIASEC = ("R", "I", "A", "S", "E", "C")

# Ось -> шкала интересов. Используется при дополнении неполного RIASEC
# профессии (см. `_fill_riasec`) и при задании весов осей (`AXES_WEIGHT`):
# шесть осей, у которых есть шкала интересов, описывают направление
# («что интересно делать»), остальные шесть — условия и стиль работы
# («как»). Для подбора направление важнее, поэтому первым — вес 2.
AXIS_TO_RIASEC = {
    "physical": "R", "analysis": "I", "creativity": "A",
    "empathy": "S", "leadership": "E", "structure": "C",
}

# Веса осей в подборе. Оси, связанные с интересами (AXIS_TO_RIASEC), весят
# вдвое больше остальных — и это объявлено, а не спрятано в формуле: раньше
# перевес возникал сам, потому что шесть осей входили и в «оси», и в
# RIASEC-проекцию, и переключатель «по дате / с тестами» менял формулу.
# Теперь вес осей один и тот же в обоих режимах, а RIASEC-составляющая —
# только тест интересов (`RIASEC_WEIGHT`), без проекции осей.
AXES_WEIGHT = {
    axis: (2.0 if axis in AXIS_TO_RIASEC else 1.0) for axis in AXES
}

# Доля теста интересов в итоговом проценте (остальное — оси). Тест —
# коррекция формата и темпа на сегодня, а не направление, поэтому доля
# небольшая; без теста итог идёт только по осям (веса перенормируются).
RIASEC_WEIGHT = 0.1

# Нейтральный уровень оси/шкалы, когда ни человек, ни профессия его не
# задали. Профиль подставляет его в _profile_axes, каталог — в средних и в
# центрированном косинусе: иначе незаполненные оси тянули среднее к нулю
# (лидерство «в среднем 15 из 100») и подбор уезжал в профессии, где все
# требования завышены.
_NEUTRAL = 50.0

RIASEC_NAMES = {
    "R": "Реалист (работа с техникой/инструментом)",
    "I": "Исследователь (анализ/исследование)",
    "A": "Художник (творчество/образы)",
    "S": "Помощник (люди/помощь)",
    "E": "Организатор (управление/убеждение)",
    "C": "Систематизатор (порядок/учёт)",
}

# ---------------------------------------------------------------------------
# Направления профессий
# ---------------------------------------------------------------------------

DIRECTIONS = [
    {"id": "it",           "name": "IT и технологии"},
    {"id": "science",      "name": "Наука и исследования"},
    {"id": "engineering",  "name": "Инженерия и производство"},
    {"id": "medicine",     "name": "Медицина и здоровье"},
    {"id": "beauty",       "name": "Красота и стиль"},
    {"id": "management",   "name": "Управление и бизнес"},
    {"id": "finance",      "name": "Финансы и экономика"},
    {"id": "law",          "name": "Юриспруденция и право"},
    {"id": "education",    "name": "Образование и обучение"},
    {"id": "arts",         "name": "Творчество и искусство"},
    {"id": "design",       "name": "Дизайн и медиа"},
    {"id": "marketing",    "name": "Маркетинг и реклама"},
    {"id": "sales",        "name": "Продажи и клиентский сервис"},
    {"id": "logistics",    "name": "Логистика и транспорт"},
    {"id": "construction", "name": "Строительство и недвижимость"},
    {"id": "agriculture",  "name": "Сельское хозяйство и экология"},
    {"id": "security",     "name": "Военное дело и безопасность"},
    # id исторический и означает «услуги населению» (O*NET-группа 39): в
    # рубрике не только гостиницы и туризм, но и клининг, выгул, похоронное,
    # досуг. Имя наружу — «Туризм и сфера услуг»; id не меняем: он в
    # DIRECTION_AXES, в каталогах и в сохранённом profDir интерфейса.
    {"id": "hospitality",  "name": "Туризм и сфера услуг"},
    {"id": "social",       "name": "Социальная работа и HR"},
    {"id": "sports",       "name": "Спорт и фитнес"},
    {"id": "culinary",     "name": "Кулинария и пищевое производство"},
]

# ---------------------------------------------------------------------------
# Базовый профиль направления — чем дополнить профессию, где ось не задана
# ---------------------------------------------------------------------------
#
# В каталоге у многих профессий описано 6–7 осей из 12. Раньше недостающие
# подставлялись нейтральными 50 — и выходило, что «прорабу не нужна физическая
# работа» (у него physical было 35, остальное — 50). Человек с низким
# physical получал 100 % с прорабом: форма профиля совпадала с формой
# профессии по несуществующим требованиям.
#
# Теперь недостающие оси берутся из типового профиля направления: стройка
# получает physical 70, бухгалтерия — detail 85 и structure 80, соцработа —
# empathy 85. Явно заданные оси профессии не трогаются: профиль направления
# только заполняет пробелы. Если у профессии своё значение расходится с
# направлением (например, «Прораб / Строительный мастер» с physical 35) —
# это правится в AXIS_OVERRIDES ниже, а не здесь.

DIRECTION_AXES: dict[str, dict[str, int]] = {
    "it": {
        "structure": 70, "analysis": 85, "creativity": 60, "communication": 50,
        "leadership": 45, "empathy": 45, "risk": 45, "detail": 75,
        "autonomy": 70, "learning": 85, "stability": 55, "physical": 30,
    },
    "science": {
        "structure": 70, "analysis": 90, "creativity": 70, "communication": 55,
        "leadership": 40, "empathy": 45, "risk": 45, "detail": 80,
        "autonomy": 75, "learning": 90, "stability": 55, "physical": 30,
    },
    "engineering": {
        "structure": 75, "analysis": 75, "creativity": 55, "communication": 50,
        "leadership": 45, "empathy": 40, "risk": 50, "detail": 75,
        "autonomy": 55, "learning": 65, "stability": 60, "physical": 60,
    },
    "medicine": {
        "structure": 75, "analysis": 80, "creativity": 45, "communication": 70,
        "leadership": 45, "empathy": 85, "risk": 50, "detail": 80,
        "autonomy": 55, "learning": 80, "stability": 60, "physical": 65,
    },
    "beauty": {
        "structure": 55, "analysis": 40, "creativity": 75, "communication": 75,
        "leadership": 40, "empathy": 75, "risk": 35, "detail": 65,
        "autonomy": 55, "learning": 55, "stability": 50, "physical": 60,
    },
    "management": {
        "structure": 70, "analysis": 70, "creativity": 55, "communication": 75,
        "leadership": 85, "empathy": 60, "risk": 60, "detail": 60,
        "autonomy": 70, "learning": 65, "stability": 55, "physical": 40,
    },
    "finance": {
        "structure": 80, "analysis": 85, "creativity": 35, "communication": 55,
        "leadership": 50, "empathy": 40, "risk": 45, "detail": 85,
        "autonomy": 55, "learning": 65, "stability": 65, "physical": 30,
    },
    "law": {
        "structure": 75, "analysis": 80, "creativity": 40, "communication": 65,
        "leadership": 55, "empathy": 50, "risk": 45, "detail": 80,
        "autonomy": 55, "learning": 70, "stability": 60, "physical": 35,
    },
    "education": {
        "structure": 65, "analysis": 70, "creativity": 60, "communication": 75,
        "leadership": 55, "empathy": 75, "risk": 40, "detail": 65,
        "autonomy": 55, "learning": 70, "stability": 60, "physical": 45,
    },
    "arts": {
        "structure": 45, "analysis": 45, "creativity": 90, "communication": 55,
        "leadership": 40, "empathy": 60, "risk": 45, "detail": 55,
        "autonomy": 70, "learning": 55, "stability": 40, "physical": 45,
    },
    "design": {
        "structure": 55, "analysis": 55, "creativity": 85, "communication": 60,
        "leadership": 45, "empathy": 55, "risk": 40, "detail": 65,
        "autonomy": 65, "learning": 65, "stability": 45, "physical": 40,
    },
    "marketing": {
        "structure": 55, "analysis": 65, "creativity": 75, "communication": 70,
        "leadership": 55, "empathy": 55, "risk": 55, "detail": 55,
        "autonomy": 60, "learning": 70, "stability": 45, "physical": 40,
    },
    "sales": {
        "structure": 55, "analysis": 50, "creativity": 50, "communication": 85,
        "leadership": 60, "empathy": 65, "risk": 55, "detail": 45,
        "autonomy": 55, "learning": 55, "stability": 50, "physical": 45,
    },
    "logistics": {
        "structure": 70, "analysis": 60, "creativity": 35, "communication": 55,
        "leadership": 55, "empathy": 40, "risk": 55, "detail": 65,
        "autonomy": 55, "learning": 55, "stability": 60, "physical": 65,
    },
    "construction": {
        "structure": 75, "analysis": 55, "creativity": 35, "communication": 55,
        "leadership": 65, "empathy": 40, "risk": 55, "detail": 65,
        "autonomy": 50, "learning": 50, "stability": 55, "physical": 70,
    },
    "agriculture": {
        "structure": 60, "analysis": 60, "creativity": 40, "communication": 45,
        "leadership": 45, "empathy": 45, "risk": 50, "detail": 55,
        "autonomy": 55, "learning": 55, "stability": 60, "physical": 75,
    },
    "security": {
        "structure": 80, "analysis": 60, "creativity": 30, "communication": 55,
        "leadership": 60, "empathy": 40, "risk": 75, "detail": 75,
        "autonomy": 50, "learning": 50, "stability": 70, "physical": 75,
    },
    "hospitality": {
        "structure": 60, "analysis": 45, "creativity": 55, "communication": 80,
        "leadership": 55, "empathy": 75, "risk": 40, "detail": 55,
        "autonomy": 50, "learning": 50, "stability": 55, "physical": 60,
    },
    "social": {
        "structure": 60, "analysis": 60, "creativity": 50, "communication": 75,
        "leadership": 55, "empathy": 85, "risk": 40, "detail": 55,
        "autonomy": 55, "learning": 65, "stability": 55, "physical": 40,
    },
    "sports": {
        "structure": 60, "analysis": 45, "creativity": 45, "communication": 70,
        "leadership": 60, "empathy": 65, "risk": 55, "detail": 45,
        "autonomy": 50, "learning": 55, "stability": 55, "physical": 90,
    },
    "culinary": {
        "structure": 65, "analysis": 50, "creativity": 60, "communication": 50,
        "leadership": 50, "empathy": 50, "risk": 45, "detail": 65,
        "autonomy": 50, "learning": 55, "stability": 55, "physical": 75,
    },
}

# Точечные правки осей для профессий, где значение в каталоге расходится
# со смыслом работы. Имя — точно как в каталоге.
AXIS_OVERRIDES: dict[str, dict[str, int]] = {
    # Прораб — это стройка: физическая работа нужна, а не 35 из 100.
    # «Прораб / Строительный мастер» объединён с «Инженер-строитель / Прораб»
    # (см. PROF_MERGES), поэтому правка стоит на каноническом имени.
    "Инженер-строитель / Прораб": {"physical": 60},
}

# ---------------------------------------------------------------------------
# База профессий: {name, direction, axes, riasec}
# ---------------------------------------------------------------------------

# Каждая профессия — словарь с полями:
#   name    — название
#   direction — ключ из DIRECTIONS
#   axes    — {ось: 0..100}  (0 = не требуется, 100 = критично)
#   riasec  — {код: 0..100}
#
# Веса отражают типичные требования рынка. Реальная профессия может отличаться
# в зависимости от компании, уровня, региона.

PROFESSIONS_MANUAL: list[dict] = [

# ================================================================
# IT и технологии
# ================================================================
    {
        "name": "Программист-разработчик (Frontend)",
        "direction": "it",
        "axes": {"structure": 60, "analysis": 70, "creativity": 75, "detail": 70, "autonomy": 65, "learning": 80, "communication": 40},
        "riasec": {"A": 80, "I": 70, "C": 60},
    },
    {
        "name": "Программист-разработчик (Backend)",
        "direction": "it",
        "axes": {"structure": 75, "analysis": 85, "creativity": 40, "detail": 70, "autonomy": 75, "learning": 80, "communication": 30},
        "riasec": {"I": 85, "C": 70, "R": 20},
    },
    {
        "name": "Fullstack-разработчик",
        "direction": "it",
        "axes": {"structure": 65, "analysis": 75, "creativity": 60, "detail": 65, "autonomy": 70, "learning": 85, "communication": 50},
        "riasec": {"I": 75, "A": 55, "C": 60},
    },
    {
        "name": "DevOps-инженер",
        "direction": "it",
        "axes": {"structure": 80, "analysis": 70, "detail": 75, "autonomy": 85, "learning": 75, "risk": 40, "stability": 60},
        "riasec": {"I": 60, "C": 75, "R": 50},
    },
    {
        "name": "Data Scientist / ML-инженер",
        "direction": "it",
        "axes": {"analysis": 95, "learning": 90, "structure": 70, "detail": 80, "autonomy": 75, "creativity": 60, "communication": 40},
        "riasec": {"I": 95, "C": 60, "A": 30},
    },
    {
        "name": "Аналитик данных (Data Analyst)",
        "direction": "it",
        "axes": {"analysis": 85, "detail": 75, "structure": 65, "communication": 60, "learning": 70, "creativity": 40},
        "riasec": {"I": 85, "C": 70, "S": 30},
    },
    {
        "name": "QA-инженер (тестировщик)",
        "direction": "it",
        "axes": {"detail": 90, "structure": 75, "analysis": 70, "stability": 65, "creativity": 40, "communication": 50},
        "riasec": {"C": 80, "I": 55, "R": 30},
    },
    {
        "name": "Системный аналитик",
        "direction": "it",
        "axes": {"analysis": 90, "structure": 75, "communication": 70, "detail": 70, "learning": 75, "autonomy": 60},
        "riasec": {"I": 80, "C": 65, "S": 40},
    },
    {
        "name": "Системный администратор / Сетевой инженер",
        "direction": "it",
        "axes": {"structure": 85, "detail": 75, "stability": 70, "autonomy": 65, "analysis": 60, "learning": 60},
        "riasec": {"R": 60, "C": 70, "I": 50},
    },
    {
        "name": "Инженер по кибербезопасности",
        "direction": "it",
        "axes": {"analysis": 85, "detail": 80, "risk": 60, "structure": 75, "learning": 80, "autonomy": 65},
        "riasec": {"I": 70, "C": 75, "R": 50},
    },
    {
        "name": "Мобильный разработчик (iOS/Android)",
        "direction": "it",
        "axes": {"creativity": 65, "analysis": 75, "detail": 70, "learning": 80, "structure": 60, "autonomy": 60},
        "riasec": {"I": 70, "A": 60, "C": 55},
    },
    {
        "name": "Инженер по машинному обучению",
        "direction": "it",
        "axes": {"analysis": 95, "learning": 95, "structure": 70, "creativity": 65, "detail": 75, "autonomy": 70},
        "riasec": {"I": 95, "C": 50, "A": 40},
    },
    {
        "name": "Тестировщик ручного (Manual QA)",
        "direction": "it",
        "axes": {"detail": 80, "structure": 60, "communication": 55, "stability": 60, "analysis": 55},
        "riasec": {"C": 65, "S": 35, "R": 30},
    },
    {
        "name": "Технический писатель",
        "direction": "it",
        "axes": {"structure": 75, "detail": 80, "communication": 65, "analysis": 55, "creativity": 40, "stability": 60},
        "riasec": {"A": 50, "C": 70, "I": 45},
    },
    {
        "name": "Архитектор ПО / Tech Lead",
        "direction": "it",
        "axes": {"analysis": 90, "leadership": 75, "structure": 85, "communication": 70, "learning": 80, "autonomy": 80, "detail": 70},
        "riasec": {"I": 80, "E": 65, "C": 60},
    },

# ================================================================
# Наука и исследования
# ================================================================
    {
        "name": "Научный сотрудник (исследователь)",
        "direction": "science",
        "axes": {"analysis": 95, "learning": 90, "autonomy": 85, "creativity": 70, "detail": 80, "structure": 50, "communication": 50},
        "riasec": {"I": 95, "A": 40, "C": 30},
    },
    {
        "name": "Физик / Астроном",
        "direction": "science",
        "axes": {"analysis": 95, "learning": 85, "autonomy": 80, "creativity": 70, "detail": 75, "structure": 40},
        "riasec": {"I": 95, "A": 30, "C": 20},
    },
    {
        "name": "Химик",
        "direction": "science",
        "axes": {"analysis": 85, "detail": 90, "structure": 75, "learning": 75, "stability": 60, "creativity": 40},
        "riasec": {"I": 85, "C": 70, "R": 30},
    },
    {
        "name": "Биолог / Биохимик",
        "direction": "science",
        "axes": {"analysis": 85, "detail": 85, "structure": 70, "learning": 80, "creativity": 40, "stability": 55},
        "riasec": {"I": 85, "C": 60, "S": 20},
    },
    {
        "name": "Математик / Статистик",
        "direction": "science",
        "axes": {"analysis": 95, "learning": 85, "autonomy": 80, "detail": 80, "structure": 60, "creativity": 60},
        "riasec": {"I": 90, "C": 50, "A": 40},
    },
    {
        "name": "Эколог",
        "direction": "science",
        "axes": {"analysis": 75, "detail": 65, "learning": 70, "physical": 40, "structure": 50, "communication": 45},
        "riasec": {"I": 70, "R": 50, "S": 30},
    },

# ================================================================
# Инженерия и производство
# ================================================================
    {
        "name": "Инженер-конструктор",
        "direction": "engineering",
        "axes": {"analysis": 80, "detail": 85, "structure": 75, "creativity": 60, "learning": 65, "autonomy": 60},
        "riasec": {"R": 70, "I": 75, "C": 65},
    },
    {
        "name": "Инженер-энергетик",
        "direction": "engineering",
        "axes": {"analysis": 80, "detail": 80, "structure": 70, "risk": 40, "stability": 60, "learning": 60},
        "riasec": {"R": 75, "I": 70, "C": 60},
    },
    {
        "name": "Инженер-строитель / Прораб",
        "direction": "engineering",
        "axes": {"structure": 85, "leadership": 70, "detail": 75, "communication": 60, "physical": 40, "analysis": 65},
        "riasec": {"R": 65, "E": 60, "C": 65},
    },
    {
        "name": "Механик / Автомеханик",
        "direction": "engineering",
        "axes": {"physical": 75, "detail": 70, "structure": 65, "analysis": 60, "autonomy": 60, "learning": 50},
        "riasec": {"R": 90, "I": 40, "C": 45},
    },
    {
        "name": "Электрик",
        "direction": "engineering",
        "axes": {"physical": 80, "detail": 80, "structure": 75, "risk": 50, "stability": 55, "learning": 45},
        "riasec": {"R": 90, "C": 60, "I": 30},
    },
    {
        "name": "Сварщик",
        "direction": "engineering",
        "axes": {"physical": 90, "detail": 70, "structure": 60, "stability": 65, "learning": 30, "autonomy": 50},
        "riasec": {"R": 95, "C": 40, "I": 15},
    },
    {
        "name": "Технолог производства",
        "direction": "engineering",
        "axes": {"structure": 80, "detail": 80, "analysis": 70, "communication": 55, "learning": 65, "stability": 60},
        "riasec": {"I": 60, "C": 70, "R": 50},
    },
    {
        "name": "Наладчик оборудования",
        "direction": "engineering",
        "axes": {"physical": 70, "detail": 75, "analysis": 65, "structure": 60, "learning": 60, "autonomy": 65},
        "riasec": {"R": 85, "I": 45, "C": 40},
    },
    {
        "name": "Геолог / Горный инженер",
        "direction": "engineering",
        "axes": {"physical": 70, "analysis": 75, "risk": 45, "learning": 65, "structure": 50, "detail": 60},
        "riasec": {"R": 75, "I": 65, "C": 30},
    },

# ================================================================
# Медицина и здоровье
# ================================================================
    {
        "name": "Врач-терапевт / Семейный врач",
        "direction": "medicine",
        "axes": {"analysis": 80, "empathy": 85, "communication": 75, "detail": 75, "stability": 70, "learning": 75, "structure": 60},
        "riasec": {"S": 85, "I": 80, "A": 20},
    },
    {
        "name": "Хирург",
        "direction": "medicine",
        "axes": {"analysis": 85, "detail": 90, "risk": 70, "physical": 60, "stability": 70, "learning": 80, "structure": 75},
        "riasec": {"I": 75, "R": 65, "S": 60},
    },
    {
        "name": "Врач-психиатр / Психотерапевт",
        "direction": "medicine",
        "axes": {"empathy": 90, "analysis": 80, "communication": 85, "learning": 85, "stability": 60, "detail": 65},
        "riasec": {"S": 90, "I": 75, "A": 40},
    },
    {
        "name": "Психолог / Клинический психолог",
        "direction": "medicine",
        "axes": {"empathy": 95, "communication": 90, "analysis": 70, "learning": 80, "stability": 60, "detail": 55},
        "riasec": {"S": 95, "I": 55, "A": 35},
    },
    {
        "name": "Фармацевт / Провизор",
        "direction": "medicine",
        "axes": {"detail": 85, "structure": 75, "analysis": 65, "stability": 70, "communication": 50, "learning": 60},
        "riasec": {"C": 75, "I": 55, "S": 40},
    },
    {
        "name": "Медсестра / Фельдшер",
        "direction": "medicine",
        "axes": {"empathy": 80, "communication": 70, "detail": 70, "stability": 75, "physical": 50, "structure": 65},
        "riasec": {"S": 85, "C": 60, "R": 30},
    },
    {
        "name": "Стоматолог",
        "direction": "medicine",
        "axes": {"detail": 90, "physical": 60, "analysis": 70, "communication": 55, "stability": 70, "learning": 65},
        "riasec": {"R": 70, "I": 55, "C": 65},
    },
    {
        "name": "Ветеринар",
        "direction": "medicine",
        "axes": {"analysis": 75, "empathy": 70, "detail": 75, "physical": 50, "learning": 70, "communication": 55},
        "riasec": {"I": 65, "S": 70, "R": 50},
    },
    {
        "name": "Физиотерапевт / Реабилитолог",
        "direction": "medicine",
        "axes": {"empathy": 80, "physical": 65, "communication": 75, "detail": 60, "learning": 60, "stability": 65},
        "riasec": {"S": 80, "R": 55, "A": 30},
    },
    {
        "name": "Диетолог / Нутрициолог",
        "direction": "medicine",
        "axes": {"analysis": 70, "communication": 70, "empathy": 65, "learning": 70, "detail": 60, "creativity": 50},
        "riasec": {"S": 65, "I": 60, "A": 45},
    },
    {
        "name": "Главный врач / Медицинский директор",
        "direction": "medicine",
        "axes": {"leadership": 85, "analysis": 75, "communication": 75, "risk": 50, "structure": 70, "empathy": 55, "detail": 60},
        "riasec": {"E": 85, "I": 60, "S": 50},
    },

# ================================================================
# Управление и бизнес
# ================================================================
    {
        "name": "Генеральный директор (CEO)",
        "direction": "management",
        "axes": {"leadership": 95, "risk": 75, "communication": 80, "analysis": 70, "autonomy": 90, "detail": 50, "stability": 40},
        "riasec": {"E": 95, "I": 50, "A": 30},
    },
    {
        "name": "Руководитель проектов (Project Manager)",
        "direction": "management",
        "axes": {"leadership": 80, "communication": 85, "structure": 75, "detail": 65, "risk": 40, "learning": 60, "autonomy": 65},
        "riasec": {"E": 85, "S": 50, "C": 60},
    },
    {
        "name": "Менеджер по продукту (Product Manager)",
        "direction": "management",
        "axes": {"leadership": 75, "analysis": 75, "communication": 80, "creativity": 65, "risk": 50, "learning": 75, "detail": 55},
        "riasec": {"E": 75, "I": 70, "A": 55},
    },
    {
        "name": "Менеджер по продажам",
        "direction": "management",
        "axes": {"communication": 90, "leadership": 70, "risk": 60, "empathy": 60, "stability": 50, "detail": 40, "autonomy": 65},
        "riasec": {"E": 90, "S": 60, "A": 20},
    },
    {
        "name": "HR-менеджер / Рекрутер",
        "direction": "management",
        "axes": {"empathy": 80, "communication": 85, "structure": 60, "detail": 55, "stability": 65, "analysis": 50},
        "riasec": {"S": 85, "E": 55, "C": 50},
    },
    {
        "name": "Операционный директор (COO)",
        "direction": "management",
        "axes": {"structure": 85, "leadership": 80, "detail": 75, "communication": 70, "stability": 70, "analysis": 65},
        "riasec": {"E": 80, "C": 70, "S": 40},
    },
    {
        "name": "Предприниматель / Основатель стартапа",
        "direction": "management",
        "axes": {"risk": 90, "leadership": 85, "autonomy": 95, "communication": 80, "creativity": 70, "detail": 40, "stability": 20},
        "riasec": {"E": 90, "A": 55, "I": 40},
    },
    {
        "name": "Менеджер по работе с клиентами (Account Manager)",
        "direction": "management",
        "axes": {"communication": 85, "empathy": 75, "detail": 60, "stability": 55, "leadership": 50, "analysis": 45},
        "riasec": {"S": 75, "E": 65, "C": 45},
    },
    {
        "name": "Офис-менеджер",
        "direction": "management",
        "axes": {"structure": 80, "detail": 75, "communication": 70, "stability": 75, "creativity": 30, "analysis": 40},
        "riasec": {"C": 80, "S": 55, "E": 35},
    },

# ================================================================
# Финансы и экономика
# ================================================================
    {
        "name": "Бухгалтер",
        "direction": "finance",
        "axes": {"detail": 90, "structure": 85, "stability": 80, "analysis": 60, "creativity": 20, "communication": 40},
        "riasec": {"C": 90, "I": 30, "E": 20},
    },
    {
        "name": "Финансовый аналитик",
        "direction": "finance",
        "axes": {"analysis": 90, "detail": 80, "structure": 70, "learning": 70, "communication": 50, "creativity": 30},
        "riasec": {"I": 80, "C": 70, "E": 30},
    },
    {
        "name": "Финансовый директор (CFO)",
        "direction": "finance",
        "axes": {"analysis": 85, "leadership": 80, "structure": 80, "detail": 75, "risk": 50, "communication": 65},
        "riasec": {"E": 75, "C": 75, "I": 60},
    },
    {
        "name": "Инвест-банкир / Аналитик",
        "direction": "finance",
        "axes": {"analysis": 90, "communication": 70, "risk": 60, "detail": 80, "stability": 50, "learning": 70, "creativity": 30},
        "riasec": {"I": 75, "E": 65, "C": 70},
    },
    {
        "name": "Аудитор",
        "direction": "finance",
        "axes": {"detail": 90, "structure": 85, "analysis": 75, "stability": 75, "communication": 50, "creativity": 20},
        "riasec": {"C": 85, "I": 50, "S": 25},
    },
    {
        "name": "Налоговый консультант",
        "direction": "finance",
        "axes": {"analysis": 80, "detail": 85, "structure": 80, "communication": 55, "learning": 65, "creativity": 25},
        "riasec": {"C": 80, "I": 60, "E": 30},
    },
    {
        "name": "Экономист",
        "direction": "finance",
        "axes": {"analysis": 80, "structure": 70, "detail": 65, "learning": 65, "communication": 50, "creativity": 35},
        "riasec": {"I": 70, "C": 60, "E": 35},
    },
    {
        "name": "Трейдер / Брокер",
        "direction": "finance",
        "axes": {"risk": 85, "analysis": 80, "detail": 70, "stability": 40, "learning": 70, "autonomy": 60, "communication": 40},
        "riasec": {"E": 60, "I": 70, "C": 50},
    },
    {
        "name": "Кредитный специалист / Кредитный аналитик",
        "direction": "finance",
        "axes": {"detail": 80, "analysis": 75, "structure": 75, "stability": 70, "communication": 50, "creativity": 25},
        "riasec": {"C": 75, "I": 60, "S": 30},
    },

# ================================================================
# Юриспруденция и право
# ================================================================
    {
        "name": "Юрист / Правовой консультант",
        "direction": "law",
        "axes": {"analysis": 85, "structure": 80, "detail": 85, "communication": 70, "learning": 65, "creativity": 30},
        "riasec": {"C": 75, "I": 70, "E": 40},
    },
    {
        "name": "Адвокат / Защитник",
        "direction": "law",
        "axes": {"communication": 90, "leadership": 75, "analysis": 80, "risk": 60, "detail": 70, "empathy": 55},
        "riasec": {"E": 80, "I": 65, "S": 40},
    },
    {
        "name": "Судья",
        "direction": "law",
        "axes": {"analysis": 85, "detail": 85, "structure": 85, "stability": 80, "risk": 30, "communication": 60},
        "riasec": {"C": 80, "I": 65, "E": 40},
    },
    {
        "name": "Корпоративный юрист",
        "direction": "law",
        "axes": {"analysis": 80, "structure": 80, "detail": 80, "communication": 65, "learning": 60, "creativity": 25},
        "riasec": {"C": 75, "I": 60, "E": 40},
    },
    {
        "name": "Нотариус",
        "direction": "law",
        "axes": {"detail": 90, "structure": 85, "stability": 80, "analysis": 70, "communication": 55, "creativity": 15},
        "riasec": {"C": 90, "I": 40, "S": 25},
    },
    {
        "name": "Правоохранительный орган (следователь, оперативник)",
        "direction": "law",
        "axes": {"risk": 65, "analysis": 70, "detail": 75, "physical": 40, "communication": 60, "stability": 60, "autonomy": 55},
        "riasec": {"R": 60, "I": 60, "C": 55},
    },

# ================================================================
# Образование и обучение
# ================================================================
    {
        "name": "Преподаватель вуза / Профессор",
        "direction": "education",
        "axes": {"communication": 80, "analysis": 80, "learning": 85, "creativity": 65, "autonomy": 75, "detail": 55},
        "riasec": {"I": 75, "S": 65, "A": 50},
    },
    {
        "name": "Школьный учитель (математика, физика и т.д.)",
        "direction": "education",
        "axes": {"communication": 80, "structure": 70, "empathy": 65, "creativity": 55, "stability": 65, "detail": 60},
        "riasec": {"S": 75, "A": 45, "E": 40},
    },
    {
        "name": "Преподаватель языков / Репетитор",
        "direction": "education",
        "axes": {"communication": 85, "creativity": 60, "empathy": 60, "structure": 55, "detail": 50, "autonomy": 65},
        "riasec": {"S": 75, "A": 55, "E": 30},
    },
    {
        "name": "Тренер / Наставник / Ментор",
        "direction": "education",
        "axes": {"communication": 85, "empathy": 70, "leadership": 65, "creativity": 55, "learning": 60, "stability": 50},
        "riasec": {"S": 75, "E": 60, "A": 40},
    },
    {
        "name": "Методист / Методист-преподаватель",
        "direction": "education",
        "axes": {"structure": 70, "analysis": 65, "detail": 65, "creativity": 60, "communication": 60, "learning": 65},
        "riasec": {"A": 55, "I": 55, "S": 50},
    },

# ================================================================
# Творчество и искусство
# ================================================================
    {
        "name": "Писатель / Сценарист",
        "direction": "arts",
        "axes": {"creativity": 95, "autonomy": 85, "analysis": 50, "communication": 60, "detail": 55, "stability": 30, "structure": 35},
        "riasec": {"A": 95, "I": 35, "S": 25},
    },
    {
        "name": "Музыкант / Композитор",
        "direction": "arts",
        "axes": {"creativity": 95, "autonomy": 80, "detail": 60, "physical": 40, "communication": 50, "stability": 30},
        "riasec": {"A": 95, "R": 35, "I": 20},
    },
    {
        "name": "Актер / Актриса",
        "direction": "arts",
        "axes": {"creativity": 90, "communication": 85, "empathy": 75, "physical": 50, "risk": 55, "detail": 35},
        "riasec": {"A": 90, "S": 55, "E": 40},
    },
    {
        "name": "Художник / Иллюстратор",
        "direction": "arts",
        "axes": {"creativity": 95, "autonomy": 80, "detail": 65, "physical": 40, "communication": 30, "stability": 25},
        "riasec": {"A": 95, "I": 20, "C": 15},
    },
    {
        "name": "Фотограф",
        "direction": "arts",
        "axes": {"creativity": 85, "detail": 65, "physical": 50, "autonomy": 70, "communication": 45, "learning": 40},
        "riasec": {"A": 85, "R": 45, "I": 25},
    },
    {
        "name": "Режиссёр / Постановщик",
        "direction": "arts",
        "axes": {"creativity": 90, "leadership": 80, "communication": 80, "detail": 55, "risk": 50, "autonomy": 70},
        "riasec": {"A": 85, "E": 70, "S": 45},
    },
    {
        "name": "Хореограф / Танцор",
        "direction": "arts",
        "axes": {"creativity": 90, "physical": 90, "communication": 55, "detail": 50, "stability": 35, "autonomy": 50},
        "riasec": {"A": 90, "R": 55, "S": 30},
    },

# ================================================================
# Дизайн и медиа
# ================================================================
    {
        "name": "UX/UI-дизайнер",
        "direction": "design",
        "axes": {"creativity": 85, "empathy": 75, "analysis": 65, "detail": 70, "communication": 65, "learning": 70, "structure": 50},
        "riasec": {"A": 85, "S": 65, "I": 55},
    },
    {
        "name": "Графический дизайнер / Иллюстратор",
        "direction": "design",
        "axes": {"creativity": 90, "detail": 65, "autonomy": 65, "communication": 45, "structure": 45, "physical": 35},
        "riasec": {"A": 90, "C": 35, "I": 25},
    },
    {
        "name": "Видеомонтажёр / Моушн-дизайнер",
        "direction": "design",
        "axes": {"creativity": 80, "detail": 65, "physical": 40, "learning": 65, "structure": 50, "autonomy": 55},
        "riasec": {"A": 85, "R": 40, "C": 35},
    },
    {
        "name": "Журналист / Корреспондент",
        "direction": "design",
        "axes": {"communication": 85, "creativity": 75, "analysis": 65, "risk": 45, "detail": 55, "learning": 60, "stability": 35},
        "riasec": {"A": 75, "S": 50, "I": 55},
    },
    {
        "name": "Копирайтер / Контент-менеджер",
        "direction": "design",
        "axes": {"creativity": 80, "communication": 80, "detail": 55, "structure": 50, "learning": 55, "analysis": 45},
        "riasec": {"A": 80, "S": 45, "E": 30},
    },
    {
        "name": "PR-менеджер / Связи с общественностью",
        "direction": "design",
        "axes": {"communication": 90, "creativity": 65, "risk": 50, "detail": 45, "leadership": 55, "empathy": 60},
        "riasec": {"E": 70, "A": 60, "S": 55},
    },
    {
        "name": "Фотожурналист",
        "direction": "design",
        "axes": {"creativity": 75, "communication": 70, "risk": 70, "physical": 55, "detail": 55, "learning": 50},
        "riasec": {"A": 70, "R": 60, "I": 40},
    },

# ================================================================
# Маркетинг и реклама
# ================================================================
    {
        "name": "Маркетолог / Digital-маркетолог",
        "direction": "marketing",
        "axes": {"creativity": 75, "analysis": 70, "communication": 70, "learning": 75, "detail": 50, "risk": 45, "structure": 45},
        "riasec": {"A": 70, "I": 65, "E": 55},
    },
    {
        "name": "SMM-менеджер",
        "direction": "marketing",
        "axes": {"creativity": 80, "communication": 80, "detail": 55, "learning": 65, "stability": 45, "structure": 50},
        "riasec": {"A": 80, "S": 55, "E": 40},
    },
    {
        "name": "Бренд-менеджер",
        "direction": "marketing",
        "axes": {"creativity": 75, "leadership": 70, "analysis": 65, "communication": 70, "detail": 50, "risk": 45},
        "riasec": {"E": 70, "A": 65, "I": 55},
    },
    {
        "name": "Таргетолог / Контекстолог",
        "direction": "marketing",
        "axes": {"analysis": 75, "detail": 75, "structure": 65, "learning": 65, "creativity": 45, "communication": 35},
        "riasec": {"I": 65, "C": 65, "A": 35},
    },
    {
        "name": "Маркетинговый аналитик",
        "direction": "marketing",
        "axes": {"analysis": 85, "detail": 75, "structure": 70, "learning": 70, "communication": 50, "creativity": 35},
        "riasec": {"I": 75, "C": 65, "E": 30},
    },
    {
        "name": "Рекламный дизайнер / Арт-директор",
        "direction": "marketing",
        "axes": {"creativity": 90, "leadership": 70, "communication": 65, "detail": 60, "analysis": 45, "structure": 45},
        "riasec": {"A": 90, "E": 65, "I": 30},
    },

# ================================================================
# Продажи и клиентский сервис
# ================================================================
    {
        "name": "Менеджер по продажам / Менеджер по работе с клиентами",
        "direction": "sales",
        "axes": {"communication": 90, "empathy": 70, "leadership": 60, "risk": 55, "detail": 45, "stability": 45, "creativity": 40},
        "riasec": {"E": 85, "S": 65, "C": 30},
    },
    {
        "name": "Оператор call-центра / Оператор поддержки",
        "direction": "sales",
        "axes": {"communication": 80, "empathy": 65, "stability": 75, "structure": 60, "detail": 45, "learning": 40},
        "riasec": {"S": 75, "C": 55, "E": 30},
    },
    {
        "name": "Консультант в розничной торговле",
        "direction": "sales",
        "axes": {"communication": 80, "empathy": 65, "physical": 45, "stability": 60, "detail": 40, "structure": 45},
        "riasec": {"S": 70, "E": 45, "R": 35},
    },
    {
        "name": "Менеджер по закупкам / Закупщик",
        "direction": "sales",
        "axes": {"analysis": 70, "communication": 70, "detail": 75, "structure": 70, "stability": 60, "creativity": 30},
        "riasec": {"C": 70, "E": 55, "I": 55},
    },

# ================================================================
# Логистика и транспорт
# ================================================================
    {
        "name": "Логист / Менеджер по логистике",
        "direction": "logistics",
        "axes": {"structure": 75, "detail": 70, "communication": 70, "analysis": 65, "stability": 60, "learning": 55, "creativity": 35},
        "riasec": {"C": 65, "E": 55, "I": 50},
    },
    {
        "name": "Водитель / Курьер / Экспедитор",
        "direction": "logistics",
        "axes": {"physical": 70, "stability": 65, "autonomy": 60, "detail": 45, "learning": 30, "communication": 35},
        "riasec": {"R": 85, "C": 35, "I": 20},
    },
    {
        "name": "Диспетчер транспорта / Логистический диспетчер",
        "direction": "logistics",
        "axes": {"communication": 80, "detail": 70, "risk": 55, "structure": 65, "stability": 60, "analysis": 50},
        "riasec": {"E": 60, "C": 55, "S": 45},
    },
    {
        "name": "Складской менеджер / Управляющий складом",
        "direction": "logistics",
        "axes": {"structure": 80, "detail": 75, "leadership": 65, "stability": 70, "communication": 55, "physical": 30},
        "riasec": {"C": 70, "E": 60, "R": 35},
    },
    {
        "name": "Таможенный брокер",
        "direction": "logistics",
        "axes": {"detail": 85, "structure": 80, "analysis": 70, "stability": 75, "communication": 45, "creativity": 20},
        "riasec": {"C": 85, "I": 50, "E": 30},
    },
    {
        "name": "Пилот гражданской авиации",
        "direction": "logistics",
        "axes": {"detail": 85, "structure": 85, "risk": 40, "stability": 70, "physical": 50, "analysis": 65, "learning": 60},
        "riasec": {"R": 65, "C": 70, "I": 50},
    },

# ================================================================
# Строительство и недвижимость
# ================================================================
    {
        "name": "Архитектор",
        "direction": "construction",
        "axes": {"creativity": 90, "analysis": 70, "detail": 70, "communication": 65, "structure": 60, "learning": 55},
        "riasec": {"A": 90, "I": 50, "E": 40},
    },
    {
        "name": "Прораб / Строительный мастер",
        "direction": "construction",
        "axes": {"leadership": 80, "structure": 75, "detail": 65, "communication": 60, "physical": 35, "risk": 40},
        "riasec": {"E": 70, "R": 50, "C": 50},
    },
    {
        "name": "Сметчик / Инженер-сметчик",
        "direction": "construction",
        "axes": {"detail": 90, "structure": 80, "analysis": 70, "stability": 75, "communication": 40, "creativity": 20},
        "riasec": {"C": 85, "I": 55, "E": 25},
    },
    {
        "name": "Риелтор / Менеджер по недвижимости",
        "direction": "construction",
        "axes": {"communication": 85, "risk": 55, "empathy": 60, "leadership": 55, "detail": 45, "stability": 40},
        "riasec": {"E": 80, "S": 55, "A": 30},
    },
    {
        "name": "Проектировщик (электрика, сантехника, вентиляция)",
        "direction": "construction",
        "axes": {"detail": 80, "structure": 75, "analysis": 70, "creativity": 40, "learning": 55, "autonomy": 55},
        "riasec": {"I": 65, "C": 60, "R": 45},
    },

# ================================================================
# Сельское хозяйство и экология
# ================================================================
    {
        "name": "Агроном",
        "direction": "agriculture",
        "axes": {"analysis": 70, "detail": 65, "physical": 50, "learning": 65, "structure": 55, "creativity": 30},
        "riasec": {"I": 65, "R": 55, "C": 40},
    },
    {
        "name": "Зоотехник / Ветеринарный фельдшер",
        "direction": "agriculture",
        "axes": {"empathy": 60, "detail": 70, "physical": 55, "analysis": 60, "stability": 60, "learning": 55},
        "riasec": {"S": 60, "R": 55, "I": 50},
    },
    {
        "name": "Лесник / Охотовед",
        "direction": "agriculture",
        "axes": {"physical": 70, "autonomy": 75, "stability": 60, "detail": 45, "learning": 40, "communication": 30},
        "riasec": {"R": 75, "I": 40, "S": 20},
    },
    {
        "name": "Эколог-технолог / Эколог-лаборант",
        "direction": "agriculture",
        "axes": {"detail": 75, "structure": 65, "analysis": 65, "stability": 60, "learning": 55, "creativity": 25},
        "riasec": {"I": 55, "C": 60, "R": 40},
    },

# ================================================================
# Военное дело и безопасность
# ================================================================
    {
        "name": "Военный / Военнослужащий",
        "direction": "security",
        "axes": {"physical": 85, "leadership": 70, "stability": 75, "structure": 80, "risk": 70, "detail": 55, "autonomy": 40},
        "riasec": {"R": 80, "E": 65, "C": 60},
    },
    {
        "name": "Полицейский / Сотрудник МВД",
        "direction": "security",
        "axes": {"physical": 75, "risk": 65, "communication": 65, "structure": 75, "stability": 70, "detail": 55, "leadership": 50},
        "riasec": {"R": 70, "C": 65, "E": 50},
    },
    {
        "name": "Частный охранник / Охранник",
        "direction": "security",
        "axes": {"physical": 70, "stability": 75, "structure": 70, "detail": 55, "risk": 50, "learning": 30, "communication": 40},
        "riasec": {"R": 75, "C": 55, "E": 30},
    },
    {
        "name": "Спасатель / Пожарный",
        "direction": "security",
        "axes": {"physical": 90, "risk": 75, "leadership": 55, "communication": 60, "stability": 60, "detail": 50},
        "riasec": {"R": 80, "S": 55, "E": 40},
    },

# ================================================================
# Туризм и сфера услуг (id hospitality — исторический)
# ================================================================
    {
        "name": "Менеджер отеля / Управляющий гостиницей",
        "direction": "hospitality",
        "axes": {"leadership": 75, "communication": 80, "detail": 70, "structure": 70, "empathy": 60, "stability": 55},
        "riasec": {"E": 75, "S": 60, "C": 60},
    },
    {
        "name": "Официант / Бармен",
        "direction": "hospitality",
        "axes": {"communication": 75, "physical": 60, "detail": 45, "stability": 55, "empathy": 55, "structure": 40},
        "riasec": {"S": 65, "R": 50, "E": 35},
    },
    {
        "name": "Повар / Шеф-повар",
        "direction": "hospitality",
        "axes": {"creativity": 70, "detail": 75, "structure": 70, "physical": 65, "leadership": 60, "stability": 55},
        "riasec": {"A": 65, "R": 60, "E": 50},
    },
    {
        "name": "Кондитер / Пекарь",
        "direction": "hospitality",
        "axes": {"detail": 85, "structure": 80, "creativity": 55, "physical": 55, "stability": 65, "learning": 40},
        "riasec": {"A": 60, "R": 60, "C": 65},
    },
    {
        "name": "Тур-менеджер / Туроператор",
        "direction": "hospitality",
        "axes": {"communication": 80, "creativity": 60, "detail": 65, "structure": 60, "risk": 45, "learning": 50},
        "riasec": {"E": 65, "A": 55, "S": 50},
    },
    {
        "name": "Гид / Экскурсовод",
        "direction": "hospitality",
        "axes": {"communication": 90, "creativity": 70, "physical": 55, "detail": 45, "learning": 60, "empathy": 55},
        "riasec": {"A": 70, "S": 60, "E": 50},
    },
    {
        "name": "Сомелье / Бариста",
        "direction": "hospitality",
        "axes": {"detail": 70, "creativity": 60, "communication": 55, "physical": 50, "stability": 55, "learning": 50},
        "riasec": {"A": 65, "R": 55, "S": 35},
    },

# ================================================================
# Социальная работа и HR
# ================================================================
    {
        "name": "Социальный работник",
        "direction": "social",
        "axes": {"empathy": 90, "communication": 80, "stability": 65, "detail": 55, "risk": 30, "creativity": 40, "analysis": 45},
        "riasec": {"S": 90, "A": 35, "I": 25},
    },
    {
        "name": "HR-директор / HRD",
        "direction": "social",
        "axes": {"leadership": 85, "empathy": 75, "communication": 80, "structure": 70, "analysis": 60, "detail": 55},
        "riasec": {"E": 80, "S": 70, "C": 50},
    },
    {
        "name": "Специалист по обучению и развитию (L&D)",
        "direction": "social",
        "axes": {"communication": 80, "empathy": 70, "creativity": 60, "learning": 75, "structure": 55, "detail": 50},
        "riasec": {"S": 75, "A": 55, "I": 50},
    },
    {
        "name": "Помощник / Ассистент руководителя / Секретарь",
        "direction": "social",
        "axes": {"detail": 80, "structure": 80, "communication": 70, "stability": 70, "creativity": 30, "analysis": 40},
        "riasec": {"C": 75, "S": 55, "E": 30},
    },

# ================================================================
# Спорт и фитнес
# ================================================================
    {
        "name": "Тренер по фитнесу / Персональный тренер",
        "direction": "sports",
        "axes": {"physical": 80, "communication": 75, "empathy": 60, "leadership": 60, "learning": 55, "detail": 45},
        "riasec": {"R": 75, "S": 55, "E": 50},
    },
    {
        "name": "Спортсмен / Профессиональный спортсмен",
        "direction": "sports",
        "axes": {"physical": 95, "risk": 60, "autonomy": 70, "detail": 50, "stability": 45, "communication": 40},
        "riasec": {"R": 90, "E": 40, "A": 30},
    },
    {
        "name": "Спортивный судья / Арбитр",
        "direction": "sports",
        "axes": {"detail": 75, "structure": 70, "risk": 50, "communication": 60, "stability": 65, "leadership": 50},
        "riasec": {"C": 65, "R": 50, "E": 45},
    },

# ================================================================
# Кулинария и пищевое производство
# ================================================================
    {
        "name": "Повар-универсал",
        "direction": "culinary",
        "axes": {"physical": 70, "detail": 70, "creativity": 60, "structure": 65, "stability": 55, "learning": 50},
        "riasec": {"R": 70, "A": 55, "C": 50},
    },
    {
        "name": "Кондитер",
        "direction": "culinary",
        "axes": {"detail": 85, "structure": 80, "creativity": 60, "physical": 55, "stability": 60, "learning": 40},
        "riasec": {"A": 60, "R": 60, "C": 65},
    },
    {
        "name": "Пекарь",
        "direction": "culinary",
        "axes": {"physical": 65, "detail": 75, "structure": 75, "stability": 70, "creativity": 40, "learning": 35},
        "riasec": {"R": 70, "C": 60, "A": 35},
    },
    {
        "name": "Сметанодел / Технолог пищевой продукции",
        "direction": "culinary",
        "axes": {"detail": 80, "structure": 75, "analysis": 70, "stability": 70, "learning": 55, "creativity": 30},
        "riasec": {"I": 60, "C": 70, "R": 45},
    },

]

# ---------------------------------------------------------------------------
# Собственные дополнения: направления, которых нет в классификаторе
# ---------------------------------------------------------------------------

# В каталоге выше не покрыты спорт, строительство и наука. Записи ниже
# написаны автором приложения: названия — общеупотребительные, веса — эвристики.
PROFESSIONS_EXTRA: list[dict] = [
    # --- Спорт и фитнес
    {"name": "Тренер по фитнесу", "direction": "sports",
     "axes": {"physical": 90, "communication": 75, "leadership": 65, "detail": 60,
              "learning": 65, "empathy": 60, "structure": 55},
     "riasec": {"R": 70, "S": 75, "E": 55}},
    {"name": "Инструктор по адаптивной физкультуре", "direction": "sports",
     "axes": {"physical": 80, "empathy": 85, "detail": 70, "structure": 70,
              "communication": 65, "stability": 60},
     "riasec": {"S": 85, "R": 65, "C": 50}},
    {"name": "Спортивный врач", "direction": "sports",
     "axes": {"analysis": 80, "detail": 80, "learning": 80, "physical": 60,
              "empathy": 65, "structure": 70, "communication": 60},
     "riasec": {"I": 85, "S": 65, "R": 50}},
    {"name": "Диетолог / нутрициолог", "direction": "sports",
     "axes": {"analysis": 75, "detail": 80, "structure": 70, "empathy": 70,
              "learning": 75, "communication": 65},
     "riasec": {"I": 80, "S": 70, "C": 55}},
    {"name": "Тренер по плаванию", "direction": "sports",
     "axes": {"physical": 90, "communication": 75, "detail": 65, "risk": 60,
              "structure": 60, "empathy": 65},
     "riasec": {"R": 80, "S": 70, "E": 45}},
    {"name": "Спортивный менеджер", "direction": "sports",
     "axes": {"leadership": 80, "communication": 80, "structure": 70, "analysis": 60,
              "risk": 55, "stability": 55},
     "riasec": {"E": 85, "S": 60, "C": 50}},
    {"name": "Массажист", "direction": "sports",
     "axes": {"physical": 80, "detail": 75, "empathy": 75, "structure": 60,
              "autonomy": 60, "stability": 60},
     "riasec": {"R": 75, "S": 70, "A": 40}},
    {"name": "Тренер детской спортивной школы", "direction": "sports",
     "axes": {"physical": 75, "communication": 80, "empathy": 75, "structure": 70,
              "leadership": 65, "learning": 60},
     "riasec": {"S": 85, "R": 65, "E": 50}},
    {"name": "Судья по спорту", "direction": "sports",
     "axes": {"detail": 85, "structure": 80, "risk": 60, "communication": 65,
              "stability": 70, "physical": 55},
     "riasec": {"C": 75, "R": 60, "E": 45}},
    {"name": "Реабилитолог / специалист ЛФК", "direction": "sports",
     "axes": {"analysis": 75, "empathy": 80, "physical": 70, "detail": 75,
              "learning": 75, "structure": 65},
     "riasec": {"S": 80, "I": 70, "R": 60}},

    # --- Строительство и недвижимость
    {"name": "Прораб", "direction": "construction",
     "axes": {"leadership": 85, "structure": 85, "detail": 75, "risk": 70,
              "communication": 75, "physical": 65, "stability": 55},
     "riasec": {"E": 80, "R": 70, "C": 60}},
    {"name": "Инженер-строитель (конструктор)", "direction": "construction",
     "axes": {"analysis": 85, "detail": 85, "structure": 80, "learning": 75,
              "creativity": 55, "stability": 60},
     "riasec": {"I": 85, "R": 65, "C": 60}},
    {"name": "Сметчик", "direction": "construction",
     "axes": {"detail": 90, "structure": 85, "analysis": 75, "stability": 70,
              "learning": 55, "communication": 45},
     "riasec": {"C": 90, "I": 65}},
    {"name": "Архитектор", "direction": "construction",
     "axes": {"creativity": 90, "analysis": 70, "detail": 70, "structure": 65,
              "communication": 60, "learning": 70, "autonomy": 65},
     "riasec": {"A": 90, "I": 65, "E": 40}},
    {"name": "Отделочник-универсал", "direction": "construction",
     "axes": {"physical": 90, "detail": 75, "autonomy": 70, "stability": 60,
              "creativity": 45, "structure": 55},
     "riasec": {"R": 90, "A": 40}},
    {"name": "Инженер по эксплуатации зданий", "direction": "construction",
     "axes": {"structure": 85, "detail": 75, "analysis": 70, "physical": 60,
              "stability": 75, "communication": 55},
     "riasec": {"C": 80, "R": 65, "I": 55}},
    {"name": "Риелтор", "direction": "construction",
     "axes": {"communication": 90, "risk": 70, "autonomy": 75, "analysis": 55,
              "structure": 50, "detail": 55, "learning": 60},
     "riasec": {"E": 85, "S": 60}},

    # --- Наука и исследования
    {"name": "Научный сотрудник", "direction": "science",
     "axes": {"analysis": 95, "learning": 90, "autonomy": 80, "creativity": 70,
              "detail": 75, "structure": 60, "stability": 50},
     "riasec": {"I": 95, "A": 45}},
    {"name": "Лаборант", "direction": "science",
     "axes": {"detail": 85, "structure": 80, "stability": 75, "physical": 55,
              "analysis": 60, "learning": 55},
     "riasec": {"C": 80, "R": 60, "I": 55}},
    {"name": "Аналитик данных (research)", "direction": "science",
     "axes": {"analysis": 90, "detail": 80, "learning": 85, "structure": 70,
              "communication": 55, "autonomy": 60},
     "riasec": {"I": 90, "C": 70}},
    {"name": "Аспирант-исследователь", "direction": "science",
     "axes": {"learning": 95, "analysis": 85, "autonomy": 80, "creativity": 65,
              "stability": 45, "detail": 65},
     "riasec": {"I": 90, "A": 45}},
    {"name": "Полевой исследователь / экспедитор", "direction": "science",
     "axes": {"physical": 80, "risk": 75, "analysis": 70, "autonomy": 80,
              "learning": 70, "detail": 60},
     "riasec": {"R": 80, "I": 70}},
    {"name": "Научный журналист", "direction": "science",
     "axes": {"communication": 85, "creativity": 75, "analysis": 70, "learning": 80,
              "detail": 65, "autonomy": 65},
     "riasec": {"A": 75, "I": 70, "S": 50}},
    {"name": "Биоинформатик", "direction": "science",
     "axes": {"analysis": 90, "learning": 90, "detail": 80, "structure": 70,
              "autonomy": 65, "creativity": 55},
     "riasec": {"I": 95, "C": 60}},
]

# ---------------------------------------------------------------------------
# Шаблоны типовых задач по направлениям (собственный текст приложения).
# Нужны, чтобы у каждой записи каталога был блок «что делать каждый день».
# ---------------------------------------------------------------------------

DUTIES_BY_DIRECTION: dict[str, list[str]] = {
    "it": ["Писать и поддерживать код на согласованном стеке",
           "Разбирать баги и воспроизводить проблемы пользователей",
           "Проектировать структуру данных и интерфейс модуля",
           "Проходить код-ревью и обсуждать решения",
           "Настраивать окружение, тесты и выкатку изменений"],
    "science": ["Формулировать гипотезу и план проверки",
                "Собирать и обрабатывать данные измерений",
                "Читать и разбирать публикации по теме",
                "Описывать методику и результаты в отчёте",
                "Обсуждать результаты с коллегами по группе"],
    "engineering": ["Читать и готовить чертежи и спецификации",
                    "Считать нагрузки, допуски и запас прочности",
                    "Вести документацию на изделие и изменения",
                    "Контролировать качество на этапе производства",
                    "Разбирать претензии и находить причину отказа"],
    "medicine": ["Принимать пациента и собирать анамнез",
                 "Назначать и трактовать обследования",
                 "Вести медицинскую документацию",
                 "Объяснять план лечения и следить за соблюдением",
                 "Консультироваться с коллегами по сложным случаям"],
    "beauty": ["Принимать клиента и выяснять задачу",
               "Подбирать услугу, материалы и варианты",
               "Выполнять услугу и следить за деталями",
               "Соблюдать санитарные нормы и стерильность",
               "Поддерживать порядок на рабочем месте"],
    "management": ["Ставить задачи и контролировать сроки",
                   "Собирать отчётность и считать результат команды",
                   "Проводить встречи и согласовывать приоритеты",
                   "Нанимать и адаптировать новых сотрудников",
                   "Разбирать конфликты и эскалации"],
    "finance": ["Сводить данные и строить отчёт",
                "Считать бюджет, план и факт",
                "Проверять документы и находить расхождения",
                "Моделировать сценарии и риски",
                "Готовить объяснения для руководства"],
    "law": ["Читать договоры и находить риски",
            "Готовить претензии, жалобы и исковые материалы",
            "Проверять документы на соответствие нормам",
            "Вести переписку с контрагентами и госорганами",
            "Сопровождать сделки и заседания"],
    "education": ["Готовить материалы и план занятия",
                  "Проводить занятия и объяснять материал",
                  "Проверять работы и давать обратную связь",
                  "Вести учёт успеваемости",
                  "Общаться с родителями и коллегами"],
    "arts": ["Искать идею и делать наброски",
             "Доводить работу до финального вида",
             "Собирать обратную связь и править",
             "Изучать работы коллег и приёмы",
             "Готовить материалы к показу или публикации"],
    "design": ["Собирать требования и референсы",
               "Делать макеты и варианты решения",
               "Дорабатывать макет по обратной связи",
               "Готовить файлы к передаче в разработку",
               "Следить за единым стилем в макетах"],
    "marketing": ["Собирать данные о рынке и конкурентах",
                  "Планировать кампанию и считать бюджет",
                  "Готовить тексты, баннеры и материалы",
                  "Следить за метриками и отключать неэффективное",
                  "Делать выводы и защищать результат"],
    "sales": ["Искать и квалифицировать клиентов",
              "Проводить переговоры и демо",
              "Готовить коммерческие предложения",
              "Вести сделку в CRM до оплаты",
              "Держать отношения с текущими клиентами"],
    "logistics": ["Планировать маршруты и загрузку",
                  "Отслеживать отправки и сроки",
                  "Согласовывать документы с перевозчиками",
                  "Разбирать задержки и находить причину",
                  "Считать стоимость доставки и оптимизировать"],
    "construction": ["Читать проект и готовить площадку",
                     "Контролировать объёмы и сроки работ",
                     "Проверять качество и безопасность",
                     "Вести исполнительную документацию",
                     "Согласовывать подрядчиков и поставки"],
    "agriculture": ["Готовить почву и посадочный материал",
                    "Вести наблюдения и замеры",
                    "Контролировать технику и расход материалов",
                    "Соблюдать сроки работ и технологию",
                    "Оценивать результат сезона и планировать"],
    "security": ["Соблюдать регламент и инструкции",
                 "Контролировать доступ и документы",
                 "Вести журнал событий и отчётность",
                 "Отрабатывать нештатные ситуации",
                 "Проверять объекты и оборудование"],
    "hospitality": ["Встречать и размещать гостей",
                    "Оформлять документы и бронирования",
                    "Решать запросы и конфликты гостей",
                    "Контролировать готовность номеров и зон",
                    "Работать с кассой и отчётностью смены"],
    "social": ["Принимать обращения и выяснять ситуацию",
               "Консультировать по услугам и правам",
               "Готовить документы и заявления",
               "Вести учёт обращений и отчётность",
               "Координировать помощь с другими службами"],
    "sports": ["Готовить программу тренировок",
               "Показывать технику и страховать",
               "Следить за нагрузкой и самочувствием",
               "Вести дневник результатов",
               "Держать дисциплину и мотивацию группы"],
    "culinary": ["Готовить блюда по технологическим картам",
                 "Следить за качеством и свежестью продуктов",
                 "Соблюдать санитарные нормы и технику безопасности",
                 "Вести заготовки и контролировать расход",
                 "Поддерживать чистоту рабочего места"],
}

# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Роль, а не направление: обязанности и рост по конкретной профессии.
# ---------------------------------------------------------------------------
# Направление даёт общий тон («что-то из медицины»), но внутри него роли
# устроены по-разному: у «Начальника рудника» и «Event-менеджера» нет ничего
# общего, кроме слова «руководит», а у «Телохранителя» и «Оператора
# аттракциона» — разный вход и разный рост. Поэтому сначала ищем роль по
# названию (`ROLE_DUTIES` / `ROLE_PATHS`), и только потом берём шаблон
# направления (`DUTIES_BY_DIRECTION`) или формулу по названию.
#
# Ключи — подстроки в названии (в нижнем регистре), порядок важен: от узких
# ролей к общим. Ключ с «+» в начале ищется и после дефиса. Это данные, а не
# «магия»: добавили профессию с новой ролью — добавьте сюда строку, иначе
# сработает шаблон направления.

ROLE_DUTIES: list[tuple[str, list[str]]] = [
    ("вуз)", [
              "Вести курсы и читать лекции",
              "Готовить программы дисциплин и материалы",
              "Проводить исследования и публикации",
              "Руководить аспирантами и диссертациями",
              "Экзаменовать и оценивать работы"]),
    ("директор детского сада", [
                                "Отвечать за детский сад целиком",
                                "Вести документы, штат и проверки",
                                "Работать с родителями и запросами",
                                "Контролировать питание и санитарное состояние",
                                "Отчитываться перед учредителем"]),
    ("ректор", [
                "Отвечать за вуз целиком",
                "Утверждать программы и штат",
                "Вести бюджет и договоры",
                "Работать с абитуриентами и партнёрами",
                "Отчитываться перед учредителем"]),
    ("помощник библиотекаря", [
                               "Каталогизировать и выдавать книги",
                               "Принимать возвраты и проверять состояние",
                               "Вести каталог и учёт фонда",
                               "Подбирать издания читателям",
                               "Готовить зал к мероприятиям"]),
    ("сопровождающий школьного автобуса", [
                                           "Саживать и высаживать детей",
                                           "Следить за ремнями и порядком",
                                           "Знать маршрут и точки",
                                           "Сообщать родителям и школе",
                                           "Соблюдать правила перевозки"]),
    ("заведующий производством", [
                                  "Отвечать за участок и смену",
                                  "Планировать задания и нормы",
                                  "Контролировать качество и брак",
                                  "Вести табель и дисциплину",
                                  "Соблюдать охрану труда"]),
    ("главный бухгалтер", [
                           "Вести учёт и отчётность компании",
                           "Контролировать участок бухгалтерии",
                           "Сдавать отчёты и проходить проверки",
                           "Строить учётную политику",
                           "Отвечать за закрытие периода"]),
    ("вуза / профессор", [
                          "Вести курсы и читать лекции",
                          "Готовить программы дисциплин и материалы",
                          "Проводить исследования и публикации",
                          "Руководить аспирантами и диссертациями",
                          "Экзаменовать и оценивать работы"]),
    ("школьный учитель", [
                          "Готовить уроки по программе и учебникам",
                          "Объяснять тему и разбирать ошибки",
                          "Проверять работы и вести журналы",
                          "Держать контакт с родителями",
                          "Готовить класс к контрольным и экзаменам"]),
    ("учитель начальных классов", [
                                   "Вести все предметы одного класса",
                                   "Учить читать, писать и считать",
                                   "Замечать темп и трудности ребёнка",
                                   "Разговаривать с родителями",
                                   "Вести журнал и портфолио"]),
    ("учитель средней школы", [
                               "Готовить уроки по своему предмету",
                               "Объяснять тему и разбирать задачи",
                               "Проверять работы и вести журналы",
                               "Готовить класс к экзаменам",
                               "Держать контакт с родителями"]),
    ("учитель старших классов", [
                                 "Готовить уроки по профильной программе",
                                 "Готовить к экзаменам и олимпиадам",
                                 "Проверять работы и разбирать ошибки",
                                 "Помогать с выбором профиля и вуза",
                                 "Вести элективные курсы"]),
    ("методист", [
                  "Разрабатывать программы и учебные материалы",
                  "Согласовывать их с требованиями и ФГОС",
                  "Обучать преподавателей и проверять работы",
                  "Собирать обратную связь и править материалы",
                  "Вести методический совет"]),
    ("дополнительного образования", [
                                     "Вести занятие по увлечению детей",
                                     "Подбирать задания под разный уровень",
                                     "Готовить детей к конкурсам и выступлениям",
                                     "Показывать прогресс родителям",
                                     "Вести журнал посещаемости"]),
    ("преподаватель СПО", [
                           "Вести теорию и практику в мастерской",
                           "Выдавать задания по профессии",
                           "Оценивать практические работы",
                           "Вести охрану труда на занятии",
                           "Готовить к экзаменам и разрядам"]),
    ("андрагог", [
                  "Строить обучение под взрослых и их опыт",
                  "Разбирать реальные рабочие ситуации",
                  "Оценивать результат обучения, а не запоминание",
                  "Подбирать формат и темп под группу",
                  "Собирать обратную связь и править курс"]),
    ("ассистент преподавателя", [
                                 "Готовить материалы и раздаточные файлы",
                                 "Проверять работы и домашние задания",
                                 "Вести журнал и посещаемость",
                                 "Помогать студентам на занятии",
                                 "Проводить практические занятия"]),
    ("врач-терапевт / семейный врач", [
                                       "Принимать пациентов и ставить диагноз",
                                       "Назначать лечение и контроль",
                                       "Вести амбулаторную карту",
                                       "Направлять к узким специалистам",
                                       "Объяснять диагноз понятными словами"]),
    ("врач общей практики", [
                             "Принимать пациентов с любой жалобой",
                             "Осматривать и назначать обследование",
                             "Вести амбулаторную карту",
                             "Направлять к специалистам",
                             "Ведать профилактику и диспансеризацию"]),
    ("спортивный врач", [
                         "Оценивать готовность спортсмена к нагрузке",
                         "Подбирать режим тренировок и восстановления",
                         "Контролировать допинг-правила",
                         "Возвращать в спорт после травм",
                         "Вести карту соревнований"]),
    ("арт-терапевт", [
                      "Проводить творческие сессии с пациентами",
                      "Подбирать упражнения под состояние человека",
                      "Отмечать сдвиги в состоянии и настроении",
                      "Вести записи сессий",
                      "Держать границы метода и этику"]),
    ("музыкальный терапевт", [
                              "Подбирать музыкальные упражнения под запрос",
                              "Проводить сеансы и фиксировать отклик",
                              "Согласовывать работу с лечащим врачом",
                              "Вести записи сессий",
                              "Отмечать динамику состояния"]),
    ("рефлексотерапевт", [
                          "Ставить диагноз методами восточной медицины",
                          "Проводить сеансы и следить за реакцией",
                          "Сочетать метод с основным лечением",
                          "Вести карту пациентов",
                          "Объяснять границы метода"]),
    ("терапевт по досугу", [
                            "Подбирать занятия под возможности человека",
                            "Проводить сеансы и отмечать отклик",
                            "Согласовывать план с врачами и родными",
                            "Вести записи и динамику",
                            "Держать безопасный темп"]),
    ("респираторный терапевт", [
                                "Проводить функцию внешнего дыхания",
                                "Подбирать кислородную терапию и ИВЛ",
                                "Обучать пациента дышать и пользоваться маской",
                                "Вести карту пациента",
                                "Разбирать обострения"]),
    ("подиатр", [
                 "Лечить стопы и коррекцию походки",
                 "Подбирать ортопедическую обувь и стельки",
                 "Проводить обработки и коррекцию",
                 "Обучать уходу за стопой",
                 "Вести карту пациента"]),
    ("аудиолог", [
                  "Проверять слух и порог слышимости",
                  "Подбирать слуховой аппарат и настройку",
                  "Обучать пользователя и проверке связи",
                  "Вести карту наблюдения",
                  "Направлять к ЛОР-врачу"]),
    ("врач-интернист", [
                        "Вести пациентов в стационаре",
                        "Назначать обследование и лечение",
                        "Вести историю болезни и назначения",
                        "Консультировать узких специалистов",
                        "Готовить выписку и наблюдения"]),
    ("врач-профилактик", [
                          "Проводить осмотры и диспансеризацию",
                          "Выявлять группы риска",
                          "Вести профилактическую работу",
                          "Обучать людей здоровью",
                          "Вести отчётность"]),
    ("госпиталист", [
                     "Вести пациентов стационара",
                     "Контролировать ежедневное состояние",
                     "Корректировать лечение по анализам",
                     "Вести документацию по пациенту",
                     "Готовить к выписке"]),
    ("специалист по реабилитации слабовидящих", [
                                                 "Оценивать сохранное зрение и быт",
                                                 "Обучать ориентировению и письму",
                                                 "Подбирать технические средства",
                                                 "Помогать адаптировать среду",
                                                 "Вести план реабилитации"]),
    ("техник-механик", [
                        "Обслуживать и настраивать механизмы",
                        "Проводить измерения и диагностику",
                        "Готовить узлы к ремонту",
                        "Вести техническую документацию",
                        "Следить за регламентом ТО"]),
    ("техник-электромеханик", [
                               "Собирать и настраивать электрооборудование",
                               "Проверять схемы и измерениями",
                               "Устранять неисправности",
                               "Вести документацию по работам",
                               "Соблюдать электробезопасность"]),
    ("техник-геолог", [
                       "Отбирать пробы и вести описания",
                       "Готовить образцы к анализу",
                       "Обрабатывать данные съёмки",
                       "Вести полевую документацию",
                       "Соблюдать безопасность на объекте"]),
    ("техник по дистанционному зондированию", [
                                               "Готовить съёмку и обрабатывать снимки",
                                               "Считать данные зондирования",
                                               "Проверять результаты на объекте",
                                               "Вести документацию съёмки",
                                               "Передавать выводы геологам"]),
    ("техник-эколог", [
                       "Отбирать пробы и проводить измерения",
                       "Готовить разделы ООС и отчёты",
                       "Следить за нормативами и разрешёнными сбросами",
                       "Вести производственный экологический контроль",
                       "Обучать персонал правилам"]),
    ("техник МРТ", [
                    "Готовить пациента и исключать противопоказания",
                    "Выполнять сканирование по протоколу",
                    "Проверять изображение и передавать врачу",
                    "Соблюдать радиационную и магнитную безопасность",
                    "Вести журнал исследований"]),
    ("нейрофизиолог-техник", [
                              "Готовить оборудование и электроды",
                              "Записывать исследования и следить за сигналом",
                              "Проверять артефакты и качество записи",
                              "Вести техническую документацию",
                              "Соблюдать безопасность пациента"]),
    ("техник-гистолог", [
                         "Готовить ткани и препараты",
                         "Окрашивать и миксировать",
                         "Следить за качеством красок и реактивов",
                         "Вести журнал образцов",
                         "Соблюдать правила работы с биоматериалом"]),
    ("зубной техник", [
                       "Изготовлять протезы и коронки по слепку",
                       "Работать с керамикой и металлом",
                       "Проверять посадку и прикус",
                       "Передавать работу врачу",
                       "Соблюдать стерильность"]),
    ("техник-строитель", [
                          "Готовить объекты к работам и проверки",
                          "Вести исполнительную документацию",
                          "Проводить измерения и испытания",
                          "Контролировать качество на участке",
                          "Соблюдать технику безопасности"]),
    ("техник-ядерщик", [
                        "Работать с источниками по регламенту",
                        "Проводить дозиметрию и учёт",
                        "Готовить образцы и измерения",
                        "Вести журнал радиационной безопасности",
                        "Соблюдать правила обращения"]),
    ("техник по робототехнике", [
                                 "Собирать и настраивать роботов",
                                 "Писать и отлаживать управляющие программы",
                                 "Проводить испытания и калибровку",
                                 "Документировать сборки",
                                 "Учить работе с установкой"]),
    ("техник по организации производства", [
                                            "Планировать смену и загруженность",
                                            "Следить за технологией и браком",
                                            "Вести документацию и нормы",
                                            "Контролировать охрану труда",
                                            "Предлагать улучшения"]),
    ("техник автомобилестроения", [
                                   "Диагностировать узлы и агрегаты",
                                   "Проводить регулировку и испытания",
                                   "Готовить документацию по ремонту",
                                   "Проверять соответствие нормам",
                                   "Соблюдать безопасность работ"]),
    ("геолог / горный инженер", [
                                 "Вести геологическую съёмку и описания",
                                 "Готовить схемы и отчёты по участку",
                                 "Считать запасы и условия недр",
                                 "Контролировать горные работы",
                                 "Соблюдать промышленную безопасность"]),
    ("главный инженер проекта", [
                                 "Руководить проектированием объекта",
                                 "Согласовывать разделы между собой",
                                 "Контролировать сроки и замечания экспертизы",
                                 "Защищать решения перед заказчиком",
                                 "Вести авторский надзор"]),
    ("главный инженер производства", [
                                      "Отвечать за производство целиком",
                                      "Планировать мощности и ремонты",
                                      "Контролировать охрану труда",
                                      "Внедрять изменения в технологию",
                                      "Считать затраты и потери"]),
    ("инженер КИПиА", [
                       "Налаживать приборы и датчики",
                       "Проверять сигналы и настройку контроллеров",
                       "Проводить поверки и калибровки",
                       "Устранять отказы на линии",
                       "Вести документацию по КИПиА"]),
    ("инженер лесного хозяйства", [
                                   "Вести лесоустройство и учёт насаждений",
                                   "Планировать рубки и посадки",
                                   "Организовывать охрану лесов от пожаров",
                                   "Считать прирост и восстановление",
                                   "Готовить отчётность"]),
    ("инженер ПТО", [
                     "Вести исполнительную документацию",
                     "Считать объёмы работ и КС",
                     "Готовить графики и ведомости",
                     "Согласовывать изменения с проектировщиком",
                     "Закрывать объекты"]),
    ("инженер путей сообщения", [
                                 "Содержать пути и сооружения в норме",
                                 "Проводить осмотры и измерения",
                                 "Планировать ремонты и окна",
                                 "Контролировать безопасность движения",
                                 "Вести документацию"]),
    ("инженер слаботочных систем", [
                                    "Проектировать и монтировать слаботочные системы",
                                    "Налаживать связь и сигнализацию",
                                    "Проводить измерения линий",
                                    "Принимать работы от монтажников",
                                    "Вести исполнительную документацию"]),
    ("инженер строительного контроля", [
                                        "Проверять работы на соответствие проекту",
                                        "Принимать скрытые работы",
                                        "Фиксировать нарушения и предписания",
                                        "Вести журнал контроля",
                                        "Проверять материалы и образцы"]),
    ("инженер телекоммуникаций", [
                                  "Проектировать сети связи",
                                  "Налаживать оборудование и линии",
                                  "Измерять параметры канала",
                                  "Устранять аварии",
                                  "Вести документацию сети"]),
    ("инженер-аграрий", [
                         "Вести полевые работы и агротехнику",
                         "Подбирать культуры и средства защиты",
                         "Считать урожаи и затраты",
                         "Контролировать технику и сроки",
                         "Соблюдать агротехнологические сроки"]),
    ("биомедицинский инженер", [
                                "Обслуживать медицинское оборудование",
                                "Проводить поверки и калибровки",
                                "Внедрять новые аппараты",
                                "Обучать персонал работе",
                                "Вести документацию по оборудованию"]),
    ("инженер-транспортник", [
                              "Планировать перевозки и маршруты",
                              "Подбирать подвижной состав",
                              "Считать тарифы и загрузку",
                              "Контролировать сроки и сохранность",
                              "Соблюдать правила перевозок"]),
    ("инженер водоснабжения и водоотведения", [
                                               "Рассчитывать сети и режимы",
                                               "Вести надзор за очистными",
                                               "Проводить испытания и промывки",
                                               "Считать потери и утечки",
                                               "Соблюдать нормы сброса"]),
    ("оператор-заправщик", [
                            "Заправлять технику и самолёты",
                            "Учитывать топливо и норму",
                            "Следить за исправностью узлов",
                            "Вести сменный журнал",
                            "Соблюдать правила пожарной безопасности"]),
    ("оператор почтовой связи", [
                                 "Принимать и оформлять отправления",
                                 "Считать тарифы и марки",
                                 "Вести реестр и накладные",
                                 "Разбирать претензии отправителей",
                                 "Соблюдать тайну переписки"]),
    ("оператор нефтепромыслового оборудования", [
                                                 "Вести установку по регламенту",
                                                 "Следить за давлением и расходом",
                                                 "Отбирать пробы",
                                                 "Вести журнал работы",
                                                 "Соблюдать промышленную безопасность"]),
    ("оператор компрессорной станции", [
                                        "Вести компрессоры по режиму",
                                        "Следить за давлением и температурой",
                                        "Проверять автоматику и защиту",
                                        "Вести журнал показаний",
                                        "Соблюдать правила безопасности"]),
    ("оператор насосной станции", [
                                   "Вести насосы и перекачку",
                                   "Следить за давлением и уровнями",
                                   "Проверять агрегаты и уплотнения",
                                   "Вести журнал показаний",
                                   "Сообщать об авариях"]),
    ("оператор скважин (добыча)", [
                                   "Вести скважину по плану добычи",
                                   "Контролировать дебит и обводнённость",
                                   "Проводить промывки и ремонты",
                                   "Вести суточный журнал",
                                   "Соблюдать безопасность"]),
    ("оператор загрузки машин", [
                                 "Загружать и крепить груз",
                                 "Соблюдать схему размещения",
                                 "Проверять вес и габариты",
                                 "Вести журнал отгрузок",
                                 "Соблюдать технику безопасности"]),
    ("оператор офисного оборудования", [
                                        "Обслуживать оргтехнику в офисе",
                                        "Заправлять расходники и бумагу",
                                        "Устранять замятия и сбои",
                                        "Выдавать технику сотрудникам",
                                        "Вести учёт расходников"]),
    ("оператор налива", [
                         "Наливать продукт в тару по нормам",
                         "Следить за герметичностью и чистотой",
                         "Проверять маркировку",
                         "Вести журнал партии",
                         "Соблюдать санитарные правила"]),
    ("оператор почтовой сортировки", [
                                      "Сортировать отправления по назначению",
                                      "Сканировать и проверять адреса",
                                      "Формировать партии и маршруты",
                                      "Разбирать нечитаемые адреса",
                                      "Соблюдать сроки доставки"]),
    ("оператор обжарочного оборудования", [
                                           "Вести обжарку по профилю температуры",
                                           "Отбирать пробы и оценивать цвет",
                                           "Чистить оборудование",
                                           "Вести журнал партии",
                                           "Соблюдать пожарную безопасность"]),
    ("оператор-смеситель пищевого производства", [
                                                  "Дозировать и смешивать компоненты",
                                                  "Соблюдать рецептуру и порядок",
                                                  "Проверять вес и однородность",
                                                  "Маркировать партии",
                                                  "Соблюдать санитарные правила"]),
    ("оператор пищеварочного оборудования", [
                                             "Вести пищеварочную линию",
                                             "Следить за температурой и влажностью",
                                             "Убирать и мыть узлы",
                                             "Вести журнал партии",
                                             "Соблюдать санитарные правила"]),
    ("оператор экструзионной линии", [
                                      "Вести линию по режиму",
                                      "Менять формующий инструмент",
                                      "Промерять профиль и править режим",
                                      "Убирать брак",
                                      "Вести журнал смены"]),
    ("оператор ковочного пресса", [
                                   "Вести пресс по режиму",
                                   "Проверять качество спрессованного продукта",
                                   "Менять формующий инструмент",
                                   "Вести журнал партии",
                                   "Соблюдать безопасность"]),
    ("оператор прокатного стана", [
                                   "Вести прокатку по прокатной карте",
                                   "Менять валки и инструмент",
                                   "Промерять прокат и править режим",
                                   "Вести журнал смены",
                                   "Соблюдать безопасность"]),
    ("физик / астроном", [
                          "Ставить задачу и считать модель",
                          "Сверять расчёт с измерением",
                          "Готовить статью или доклад",
                          "Воспроизводить эксперимент",
                          "Преподавать и проверять работы"]),
    ("химик", [
               "Ставить опыт и вести протокол",
               "Отбирать пробы и анализировать состав",
               "Соблюдать правила работы с реактивами",
               "Оформлять отчёт по результату",
               "Проверять методики и чистоту"]),
    ("биолог / биохимик", [
                           "Ставить опыт и вести живые объекты",
                           "Отбирать пробы и фиксировать наблюдения",
                           "Обрабатывать данные и строить графики",
                           "Соблюдать этику работы с объектами",
                           "Описывать результат в отчёте"]),
    ("математик / статистик", [
                               "Формулировать задачу и доказательство",
                               "Считать модели и проверять оценки",
                               "Проверять данные на качество",
                               "Объяснять результат заказчику",
                               "Реализовывать расчёты в коде"]),
    ("эколог", [
                "Оценивать воздействие на окружающую среду",
                "Отбирать пробы и проводить измерения",
                "Готовить разделы ООС и отчёты",
                "Следить за нормативами",
                "Проводить экологический мониторинг"]),
    ("биоинформатик", [
                       "Обрабатывать последовательности и данные",
                       "Подбирать алгоритмы и пайплайны",
                       "Проверять статистическую значимость",
                       "Воспроизводить чужие результаты",
                       "Описывать метод для биологов"]),
    ("биостатистик", [
                      "Планировать дизайн исследований",
                      "Считать выборку и мощность",
                      "Проверять модели и допущения",
                      "Объяснять результат исследователям",
                      "Готовить раздел «Методы» для статьи"]),
    ("почвовед", [
                  "Описывать и отбирать пробы почвы",
                  "Определять состав и плодородие",
                  "Оценивать эрозию и деградацию",
                  "Рекомендовать обработки и удобрения",
                  "Вести полевые записи и карты"]),
    ("зоолог", [
                "Наблюдать и описывать животных",
                "Отбирать пробы и вести учёт особей",
                "Оценивать состояние популяций",
                "Готовить отчёты и материалы",
                "Соблюдать этику полевых работ"]),
    ("молекулярный биолог", [
                             "Ставить молекулярные опыты",
                             "Работать с пробами и реактивами",
                             "Читать и анализировать данные",
                             "Соблюдать биобезопасность",
                             "Описывать метод и результат"]),
    ("генетик", [
                 "Проводить генетические анализы",
                 "Читать последовательности и трактовать результат",
                 "Оценивать риски и наследование",
                 "Соблюдать этику и тайну данных",
                 "Объяснять выводы пациентам и врачам"]),
    ("метеоролог", [
                    "Читать карты и прогнозы",
                    "Вести наблюдения и измерения",
                    "Выпускать прогноз и предупреждения",
                    "Сопровождать опасные явления",
                    "Вести архив данных"]),
    ("специалист по охране природы", [
                                      "Вести объекты и виды под охраной",
                                      "Проводить наблюдения за видами",
                                      "Готовить материалы для регулятора",
                                      "Проводить просветительскую работу",
                                      "Выявлять нарушения"]),
    ("специалист по природным паркам", [
                                        "Вести экотропы и посетителей",
                                        "Проводить экскурсии и занятия",
                                        "Следить за состоянием территории",
                                        "Вести учёт животных и растений",
                                        "Готовить отчёты парку"]),
    ("чертежник электрооборудования", [
                                       "Готовить чертежи по схеме",
                                       "Оформлять спецификации и кабели",
                                       "Согласовывать изменения с проектировщиком",
                                       "Вести архив чертежей",
                                       "Проверять чертежи на ошибки"]),
    ("чертежник-машиностроитель", [
                                   "Готовить рабочие чертежи детали",
                                   "Проставлять размеры и допуски",
                                   "Оформлять спецификации",
                                   "Согласовывать с технологом",
                                   "Вести архив и изменения"]),
    ("специалист по неразрушающему контролю", [
                                               "Проводить контроль без разбора изделия",
                                               "Оценивать дефекты по нормам",
                                               "Готовить заключение",
                                               "Следить за поверкой приборов",
                                               "Соблюдать безопасность"]),
    ("аналитик контроля качества", [
                                    "Проверять образцы по методике",
                                    "Вести протоколы испытаний",
                                    "Разбирать брак и причины",
                                    "Предlagать меры по качеству",
                                    "Следить за поверкой приборов"]),
    ("котельщик", [
                   "Обслуживать котёл и вспомогательное оборудование",
                   "Следить за давлением и водой",
                   "Проводить промывки и пробные пуски",
                   "Вести журнал работы",
                   "Соблюдать правила безопасности"]),
    ("крепильщик горный", [
                           "Крепить выработки и кровлю",
                           "Проверять качество крепи",
                           "Подбирать материал и способ",
                           "Вести журнал работ",
                           "Соблюдать безопасность под землёй"]),
    ("буровой рабочий", [
                         "Обслуживать буровую установку",
                         "Спускать и поднимать колонны",
                         "Готовить промывку и растворы",
                         "Вести журнал бурения",
                         "Соблюдать безопасность"]),
    ("бригадир ремонтников", [
                              "Ставить задачи бригаде и следить за сроками",
                              "Принимать работы и качество",
                              "Выдавать инструмент и материал",
                              "Вести наряд-задание",
                              "Отвечать за охрану труда"]),
    ("ремонтник вагонов", [
                           "Ремонтировать узлы и тележки",
                           "Проводить испытания после ремонта",
                           "Вести документацию по вагону",
                           "Следить за качеством запчастей",
                           "Соблюдать безопасность"]),
    ("футеровщик", [
                    "Выкладывать футеровку печей и аппаратов",
                    "Соблюдать схему кладки и зазоры",
                    "Готовить растворы и материалы",
                    "Принимать работу после сушки",
                    "Соблюдать безопасность"]),
    ("часовщик", [
                  "Разбирать и чистить механизм",
                  "Заправлять и регулировать ход",
                  "Менять изношенные детали",
                  "Проверять точность после ремонта",
                  "Вести учёт работ"]),
    ("водолаз", [
                 "Готовить снаряжение и проверять его",
                 "Работать под водой по наряду",
                 "Держать связь с поверхностью",
                 "Соблюдать глубину и время",
                 "Оказывать помощь напарнику"]),
    ("инструментальщик", [
                          "Изготовлять и затачивать инструмент",
                          "Промерять и править размеры",
                          "Подбирать инструмент под операцию",
                          "Вести учёт инструмента",
                          "Соблюдать безопасность"]),
    ("заточник инструмента", [
                              "Затачивать резцы и фрезы по алмазному кругу",
                              "Промерять геометрию после заточки",
                              "Подбирать алмаз и режим",
                              "Вести учёт заточки",
                              "Соблюдать безопасность"]),
    ("frontend", [
                  "Писать интерфейс по макетам",
                  "Верстать и подключать логику",
                  "Проверять в браузерах и на телефонах",
                  "Править по замечаниям тестировщика",
                  "Поддерживать код в репозитории"]),
    ("backend", [
                 "Писать серверную логику и API",
                 "Проектировать структуру данных",
                 "Покрывать код тестами",
                 "Смотреть логи и метрики",
                 "Поддерживать сервис в проде"]),
    ("fullstack", [
                   "Делать и интерфейс, и серверную часть",
                   "Держать единую модель данных",
                   "Покрывать код тестами",
                   "Разворачивать и настраивать",
                   "Поддерживать продукт целиком"]),
    ("мобильный разработчик", [
                               "Писать приложение под платформу",
                               "Верстать экраны и навигацию",
                               "Тестировать на устройствах",
                               "Собирать и выкладывать сборку",
                               "Править по отзывам"]),
    ("android", [
                 "Писать приложение под Android",
                 "Верстать экраны и обработчики",
                 "Тестировать на устройствах",
                 "Собирать и выкладывать сборку",
                 "Править по отзывам"]),
    ("ios", [
             "Писать приложение под iOS",
             "Верстать экраны и навигацию",
             "Тестировать на устройствах",
             "Собирать и выкладывать сборку",
             "Править по отзывам"]),
    ("flutter", [
                 "Писать кроссплатформенный интерфейс",
                 "Связывать UI с сервисами",
                 "Тестировать на платформах",
                 "Собирать сборки",
                 "Поддерживать версию"]),
    ("java", [
              "Писать сервисы на Java",
              "Проектировать классы и контракты",
              "Покрывать тестами",
              "Смотреть производительность",
              "Поддерживать код в команде"]),
    ("python", [
                "Писать код и скрипты на Python",
                "Обрабатывать данные и API",
                "Покрывать тестами",
                "Профилировать и оптимизировать",
                "Поддерживать код в команде"]),
    ("golang", [
                "Писать сервисы на Go",
                "Проектировать конкурентность",
                "Покрывать тестами",
                "Смотреть нагрузку и память",
                "Поддерживать сервис"]),
    ("c#/.net", [
                 "Писать сервисы на C# и .NET",
                 "Проектировать слои приложения",
                 "Покрывать тестами",
                 "Профилировать производительность",
                 "Поддерживать код"]),
    ("php", [
             "Писать серверную часть на PHP",
             "Работать с базами и шаблонами",
             "Закрывать типовые уязвимости",
             "Покрывать тестами",
             "Поддерживать проект"]),
    # --- Уточняющие ключи: важнее общих. Ключ с «+» ловится и после дефиса.
    # («врач-кардиолог» → ключ «+кардиолог»).
    ("делопроизводитель", ["Принимать, проверять и регистрировать документы",
                           "Вести номенклатуру дел и архив",
                           "Готовить приказы, письма и протоколы",
                           "Следить за сроками ответов и поручениями",
                           "Выдавать документы и вести переписку"]),
    ("судоводитель", ["Проверять судно, оборудование и погоду",
                      "Планировать маршрут и следить за безопасностью",
                      "Управлять судном и соблюдать правила плавания",
                      "Вести журнал и документацию рейса",
                      "Оказывать помощь при ЧП на воде"]),
    ("руководител", ["Ставить задачи и контролировать сроки",
                     "Собирать отчётность и считать результат команды",
                     "Проводить встречи и согласовывать приоритеты",
                     "Нанимать и адаптировать новых сотрудников",
                     "Разбирать конфликты и эскалации"]),
    ("бортинженер", ["Проверять системы самолёта перед рейсом",
                     "Контролировать двигатели и агрегаты в полёте",
                     "Докладывать пилоту об отказах",
                     "Соблюдать чек-листы и инструкцию",
                     "Заполнять документацию по рейсу"]),
    ("prompt-инженер", ["Формулировать запросы и тестировать модели",
                        "Собирать данные и примеры для подсказок",
                        "Оценивать ответы и находить ошибки",
                        "Встраивать подсказки в продукт и мерить эффект",
                        "Документировать находки и предлагать улучшения"]),
    ("автоинструктор", ["Готовить занятие и маршрут",
                        "Показывать приёмы вождения и объяснять",
                        "Страховать ученика за рулём",
                        "Следить за машиной и безопасностью",
                        "Вести записи прогресса ученика"]),
    ("фотожурналист", ["Искать тему, место и героев",
                       "Делать серию кадров и отбирать лучшее",
                       "Обрабатывать фото и писать подпись",
                       "Проверять факты и согласия героев",
                       "Сдавать материал в редакцию"]),
    ("мусоросборщик", ["Собирать отходы по маршруту",
                       "Сортировать фракции и загружать машину",
                       "Следить за чистотой площадок",
                       "Соблюдать технику безопасности",
                       "Сдавать смену и отчитываться по маршруту"]),
    ("энергоаудитор", ["Осматривать объекты и собирать данные",
                       "Считать потери и находить точки экономии",
                       "Готовить отчёт и расчёт окупаемости",
                       "Предлагать мероприятия и проверять эффект",
                       "Следить за нормами и документами"]),
    ("газорезчик", ["Читать чертёж и подбирать режим",
                    "Готовить газ, баллоны и место работ",
                    "Резать металл и обрабатывать кромку",
                    "Проверять размеры и качество реза",
                    "Соблюдать технику безопасности"]),
    ("туроператор", ["Подбирать маршруты, отели и транспорт",
                     "Считать тур и оформлять документы",
                     "Продавать туры и консультировать клиентов",
                     "Сопровождать группу и решать вопросы в поездке",
                     "Работать с поставщиками и возвратами"]),
    ("светооператор", ["Следить за работой светофоров",
                       "Устранять сбои и регулировать режимы",
                       "Вести журнал и заявки",
                       "Оформлять наряды и соблюдать безопасность",
                       "Сообщать о неисправностях"]),
    ("авиадиспетчер", ["Вести радиосвязь с экипажами",
                       "Разводить самолёты в воздухе и на земле",
                       "Следить за погодой и загрузкой",
                       "Докладывать о нештатных ситуациях",
                       "Вести документацию смены"]),
    ("параюрист", ["Помогать юристу в подготовке документов",
                   "Искать нормы и судебную практику",
                   "Проверять договоры и претензии",
                   "Вести дела и собирать материалы",
                   "Консультировать клиентов под контролем"]),
    ("веломеханик", ["Принимать заказ и диагностировать велосипед",
                     "Настраивать тормоза, переключатели и колёса",
                     "Ремонтировать и менять узлы",
                     "Катать тест и проверять настройку",
                     "Вести заказ и объяснять уход"]),
    ("электромеханик", ["Читать схемы и находить неисправность",
                        "Ремонтировать электродвигатели и агрегаты",
                        "Проводить испытания и измерения",
                        "Вести журнал работ и заявок",
                        "Соблюдать правила электробезопасности"]),
    ("модельер", ["Снимать мерки и строить выкройку",
                  "Конструировать и моделировать изделие",
                  "Раскраивать и собирать образец",
                  "Проверять посадку и качество",
                  "Обновлять лекала и технологии"]),
    ("закройщик", ["Снимать мерки и готовить выкройку",
                   "Раскраивать ткань по лекалам",
                   "Сшивать и обрабатывать изделия",
                   "Примерять и подгонять по фигуре",
                   "Вести заказ и считать расход"]),
    ("исследователь", ["Формулировать вопрос и обзор литературы",
                       "Планировать исследование и собирать данные",
                       "Проводить эксперимент или анализ",
                       "Описывать результаты и ограничения",
                       "Публиковать выводы и докладывать"]),
    ("охране труда", ["Проводить инструктажи и проверки",
                      "Оценивать риски и условия труда",
                      "Расследовать несчастные случаи",
                      "Готовить отчёты и предписания",
                      "Обучать персонал безопасности"]),
    ("call-центр", ["Принимать обращения и решать вопросы",
                    "Работать в CRM и фиксировать обращения",
                    "Соблюдать скрипты и стандарты общения",
                    "Передавать сложные случаи профильным службам",
                    "Отчитываться по показателям смены"]),
    ("генеральный директор", ["Определять стратегию и приоритеты компании",
                              "Отвечать за прибыль и ключевые показатели",
                              "Руководить топ-командой",
                              "Договариваться с партнёрами и инвесторами",
                              "Отвечать перед собственниками"]),
    ("координатор клинических", ["Согласовывать протокол с площадками",
                                 "Набирать и вести участников исследования",
                                 "Следить за сроками и документацией",
                                 "Соблюдать стандарты GCP",
                                 "Отчитываться спонсору и этическому комитету"]),
    ("медицинский статистик", ["Считать показатели и статистику",
                               "Готовить отчёты и таблицы",
                               "Проверять данные на ошибки",
                               "Описывать методы расчёта",
                               "Объяснять выводы заказчикам"]),
    ("hr-менеджер", [
                     "Закрывать вакансии и вести подбор",
                     "Проводить интервью и оценивать кандидатов",
                     "Вести кадровый учёт и документы",
                     "Сопровождать адаптацию новичков",
                     "Отчитываться по срокам закрытия"]),
    ("рекрутер", [
                  "Искать кандидатов и закрывать вакансии",
                  "Проводить интервью и оценивать соискателей",
                  "Вести базу резюме и воронку отбора",
                  "Согласовывать условия с нанимающим менеджером",
                  "Отчитываться по срокам и качеству найма"]),
    ("подбора персонала", [
                           "Искать кандидатов и закрывать вакансии",
                           "Проводить интервью и оценивать соискателей",
                           "Вести базу резюме и воронку отбора",
                           "Согласовывать условия с нанимающим менеджером",
                           "Отчитываться по срокам и качеству найма"]),
    ("продукту (product", [
                           "Собирать требования и приоритеты продукта",
                           "Вести бэклог и ставить задачи команде",
                           "Мерить результат и проверять гипотезы",
                           "Согласовывать релизы с командой и бизнесом",
                           "Общаться с пользователями и разбирать обратную связь"]),
    ("менеджер продукта", [
                           "Собирать требования и приоритеты продукта",
                           "Вести бэклог и ставить задачи команде",
                           "Мерить результат и проверять гипотезы",
                           "Согласовывать релизы с командой и бизнесом",
                           "Общаться с пользователями и разбирать обратную связь"]),
    ("офис-менеджер", [
                       "Организовывать работу офиса и документооборот",
                       "Заказывать канцтовары и следить за хозяйством",
                       "Встречать посетителей и координировать курьеров",
                       "Помогать руководителям с расписанием",
                       "Следить за порядком и расходом"]),
    ("smm-менеджер", [
                      "Планировать контент и публиковать посты",
                      "Работать с комментариями и сообщениями",
                      "Смотреть охваты и вовлечённость",
                      "Договариваться с блогерами и площадками",
                      "Отчитываться по заявкам и росту"]),
    ("pr-менеджер", [
                     "Держать контакты со СМИ и писать поводы",
                     "Готовить пресс-релизы и комментарии",
                     "Организовывать пресс-мероприятия",
                     "Следить за репутацией и упоминаниями",
                     "Отчитываться по охвату"]),
    ("связи с общественностью", [
                                 "Держать контакты со СМИ и писать поводы",
                                 "Готовить пресс-релизы и комментарии",
                                 "Организовывать пресс-мероприятия",
                                 "Следить за репутацией и упоминаниями",
                                 "Отчитываться по охвату"]),
    ("рекламе", [
                 "Собирать медиаплан и закупать размещения",
                 "Ставить задачи подрядчикам и проверять креативы",
                 "Считать стоимость заявки и окупаемость",
                 "Следить за креативами и текстами",
                 "Отчитываться по бюджету и результату"]),
    ("рекламы", [
                 "Собирать медиаплан и закупать размещения",
                 "Ставить задачи подрядчикам и проверять креативы",
                 "Считать стоимость заявки и окупаемость",
                 "Следить за креативами и текстами",
                 "Отчитываться по бюджету и результату"]),
    ("закупкам", [
                  "Искать поставщиков и сравнивать условия",
                  "Вести договоры и контролировать отгрузки",
                  "Считать запасы и заказывать вовремя",
                  "Проверять качество и возврата",
                  "Сокращать стоимость закупа"]),
    ("закупщик", [
                  "Искать поставщиков и сравнивать условия",
                  "Вести договоры и контролировать отгрузки",
                  "Считать запасы и заказывать вовремя",
                  "Проверять качество и возврата",
                  "Сокращать стоимость закупа"]),
    ("отеля", [
               "Принимать заезд и выселение гостей",
               "Управлять бронированиями и загрузкой",
               "Контролировать чистоту и состояние номеров",
               "Руководить персоналом службы",
               "Разбирать жалобы и считать выручку"]),
    ("управляющий гостиницей", [
                                "Принимать заезд и выселение гостей",
                                "Управлять бронированиями и загрузкой",
                                "Контролировать чистоту и состояние номеров",
                                "Руководить персоналом службы",
                                "Разбирать жалобы и считать выручку"]),
    ("фитнес-клуба", [
                      "Продавать абонементы и консультировать",
                      "Следить за залом и расписанием",
                      "Контролировать чистоту и оборудование",
                      "Работать с тренерами и гостями",
                      "Отчитываться по продлениям"]),
    ("лаборатории", [
                     "Планировать исследования и отчёты лаборатории",
                     "Распределять задачи между сотрудниками",
                     "Следить за методиками и оборудованием",
                     "Проверять данные и публикации",
                     "Отчитываться перед грантодателем"]),
    ("научного подразделения", [
                                "Планировать исследования и отчёты лаборатории",
                                "Распределять задачи между сотрудниками",
                                "Следить за методиками и оборудованием",
                                "Проверять данные и публикации",
                                "Отчитываться перед грантодателем"]),
    ("отдела продаж", [
                       "Планировать план продаж и распределение",
                       "Контролировать воронку и дебиторку",
                       "Нанимать и обучать менеджеров",
                       "Разбирать сложные сделки",
                       "Отчитываться перед собственниками"]),
    ("по работе с клиентами", [
                               "Вести клиентов и решать их вопросы",
                               "Согласовывать условия и сроки",
                               "Разбирать претензии и удерживать",
                               "Вести CRM и отчётность",
                               "Передавать вопросы профильным службам"]),
    ("информационной безопасности", [
                                     "Регламентировать защиту и контролировать её",
                                     "Расследовать инциденты",
                                     "Проверять доступы и уязвимости",
                                     "Обучать персонал правилам",
                                     "Отчитываться руководству"]),
    ("it-инфраструктуры", [
                           "Планировать развитие инфраструктуры",
                           "Руководить командой администраторов",
                           "Контролировать сервисы и резервные копии",
                           "Согласовывать бюджет и подрядчиков",
                           "Отчитываться по доступности сервисов"]),
    ("отдела тестирования", [
                             "Строить стратегию тестирования",
                             "Руководить тестировщиками и релизами",
                             "Следить за качеством выпусков",
                             "Автоматизировать проверки",
                             "Отчитываться по дефектам"]),
    ("отдела аналитики", [
                          "Формулировать задачи аналитикам",
                          "Строить отчётность и дашборды",
                          "Проверять качество данных",
                          "Защищать выводы перед бизнесом",
                          "Развивать хранилище данных"]),
    ("строительного проекта", [
                               "Планировать стройку и график работ",
                               "Контролировать подрядчиков и сроки",
                               "Принимать работы и следить за качеством",
                               "Считать сметы и изменения",
                               "Отчитываться заказчику"]),
    ("юридического отдела", [
                             "Проверять договоры и спорные сделки",
                             "Руководить юристами и претензионной работой",
                             "Согласовывать позицию с бизнесом",
                             "Следить за изменениями законов",
                             "Отчитываться по рискам"]),
    ("финансовый менеджер", [
                             "Планировать бюджет и денежный поток",
                             "Считать себестоимость и маржу",
                             "Готовить отчётность для руководства",
                             "Контролировать дебиторку и платежи",
                             "Обосновывать расходы"]),
    ("отдела логистики", [
                          "Планировать маршруты и загрузку",
                          "Контролировать сроки и стоимость доставки",
                          "Руководить складом и диспетчерами",
                          "Разбирать задержки и претензии",
                          "Считать и сокращать затраты"]),
    ("по устойчивому развитию", [
                                 "Собирать данные по ESG-показателям",
                                 "Готовить отчёты и цели",
                                 "Согласовывать инициативы с бизнесом",
                                 "Следить за требованиями регуляторов",
                                 "Показывать результат руководству"]),
    ("устойчивому развитию (esg", [
                                   "Собирать данные по ESG-показателям",
                                   "Готовить отчёты и цели",
                                   "Согласовывать инициативы с бизнесом",
                                   "Следить за требованиями регуляторов",
                                   "Показывать результат руководству"]),
    ("клинических данных", [
                            "Вести данные исследований по протоколу",
                            "Проверять полноту и чистоту записей",
                            "Готовить отчёты для регулятора и спонсора",
                            "Соблюдать стандарты GCP",
                            "Обучать площадки правилам"]),
    ("энергетики", [
                    "Следить за выработкой и режимами станции",
                    "Планировать ремонты и нагрузки",
                    "Считать выработку и потери",
                    "Взаимодействовать с сетями и регулятором",
                    "Соблюдать промышленную безопасность"]),
    ("гидроэлектростанции", [
                             "Следить за выработкой и режимами станции",
                             "Планировать ремонты и нагрузки",
                             "Считать выработку и потери",
                             "Взаимодействовать с сетями и регулятором",
                             "Соблюдать промышленную безопасность"]),
    ("ветроэнергетики", [
                         "Следить за выработкой и режимами станции",
                         "Планировать ремонты и нагрузки",
                         "Считать выработку и потери",
                         "Взаимодействовать с сетями и регулятором",
                         "Соблюдать промышленную безопасность"]),
    ("предотвращению потерь", [
                               "Находить схемы хищений и злоупотреблений",
                               "Проверять операции и документы",
                               "Проводить внутренние расследования",
                               "Внедрять контроль и обучать персонал",
                               "Отчитываться по возвратам"]),
    ("непрерывности бизнеса", [
                               "Планировать сценарии сбоев и восстановления",
                               "Тестировать планы и учения",
                               "Согласовывать планы с подразделениями",
                               "Разбирать причины инцидентов",
                               "Отчитываться руководству"]),
    ("религиозной организации", [
                                 "Проводить богослужения и обряды",
                                 "Наставлять и беседовать с людьми",
                                 "Организовывать общину и хозяйство",
                                 "Вести документы и отчётность",
                                 "Работать с добровольцами"]),
    ("социальной службы", [
                           "Принимать обращения и оценивать нужду",
                           "Составлять планы помощи",
                           "Координировать работу специалистов",
                           "Взаимодействовать с госорганами",
                           "Вести отчётность по случаям"]),
    ("административных служб", [
                                "Организовывать работу служб офиса",
                                "Контролировать подрядчиков и снабжение",
                                "Распределять задачи и сроки",
                                "Считать бюджет служб",
                                "Разбирать текущие вопросы"]),
    ("инженер-конструктор", [
                             "Разрабатывать конструкцию изделия",
                             "Считать прочность и материалы",
                             "Готовить чертежи и спецификации",
                             "Согласовывать с технологами и производством",
                             "Сопровождать опытные образцы"]),
    ("инженер-проектировщик", [
                               "Разрабатывать проектные решения",
                               "Считывать нагрузки и нормы",
                               "Готовить чертежи и пояснительную записку",
                               "Согласовывать разделы между собой",
                               "Проходить экспертизу"]),
    ("инженер-эколог", [
                        "Считать воздействие объекта",
                        "Готовить разделы ООС и разрешения",
                        "Проводить измерения и отбор проб",
                        "Следить за требованиями надзора",
                        "Обучать персонал экологическим правилам"]),
    ("инженер-энергетик", [
                           "Рассчитывать нагрузки и режимы",
                           "Подбирать оборудование и защиту",
                           "Готовить схемы и спецификации",
                           "Сопровождать пуск и испытания",
                           "Вести надзор за энергосистемой"]),
    ("инженер-химик", [
                       "Разрабатывать составы и технологии",
                       "Проводить испытания и анализы",
                       "Считать расход сырья и отходов",
                       "Следить за требованиями к продукции",
                       "Внедрять изменения в производство"]),
    ("по эксплуатации зданий", [
                                "Следить за инженерными системами здания",
                                "Планировать ремонты и проверки",
                                "Принимать работы подрядчиков",
                                "Вести документацию и заявки",
                                "Соблюдать нормы безопасности"]),
    ("сметчик", [
                 "Считать объёмы работ по чертежам",
                 "Применять расценки и индексы",
                 "Готовить смету и дефектовку",
                 "Обосновывать стоимость перед заказчиком",
                 "Сопровождать изменения и закрытие"]),
    ("кадастровый инженер", [
                             "Проводить измерения участка",
                             "Готовить межевой и технический план",
                             "Согласовывать границы с соседями",
                             "Готовить документы в Росреестр",
                             "Сопровождать регистрацию"]),
    ("инженер-механик", [
                         "Рассчитывать узлы и механизмы",
                         "Подбирать приводы и передачи",
                         "Готовить чертежи и спецификации",
                         "Сопровождать монтаж и наладку",
                         "Вести надзор за ремонтом"]),
    ("инженер-электронщик", [
                             "Разрабатывать схемы и платы",
                             "Паять и отлаживать узлы",
                             "Проводить измерения и испытания",
                             "Готовить документацию",
                             "Сопровождать серийное производство"]),
    ("инженер-технолог", [
                          "Разрабатывать техпроцесс",
                          "Подбирать оборудование и режимы",
                          "Считать нормы времени и расход",
                          "Внедрять изменения в цехе",
                          "Следить за качеством продукции"]),
    ("по машинному обучению", [
                               "Готовить данные и разметку",
                               "Строить и обучать модели",
                               "Мерить качество и сравнивать варианты",
                               "Внедрять модели в продукт",
                               "Следить за деградацией в проде"]),
    ("сервисный инженер", [
                           "Приезжать на объект и находить неисправность",
                           "Ремонтировать и настраивать оборудование",
                           "Проводить ТО и проверку",
                           "Объяснять заказчику работу",
                           "Вести заявку и отчёт"]),
    ("инженер отк", [
                     "Проверять продукцию по чертежам",
                     "Проводить измерения и испытания",
                     "Оформлять заключения и брак",
                     "Разбирать причины дефектов",
                     "Внедрять предупреждающие меры"]),
    ("инженер по охране", [
                           "Проводить инструктажи и проверки",
                           "Оценивать риски и условия труда",
                           "Расследовать несчастные случаи",
                           "Готовить отчёты и предписания",
                           "Обучать персонал безопасности"]),
    ("инженер-строитель", [
                           "Вести участок работ",
                           "Контролировать сроки и качество",
                           "Принимать работы и объёмы",
                           "Считать материалы и затраты",
                           "Соблюдать технику безопасности"]),
    ("оператор ввода данных", [
                               "Вводить и проверять данные",
                               "Сверять записи с источниками",
                               "Соблюдать шаблоны и сроки",
                               "Сообщать об ошибках в источниках",
                               "Вести журнал объёма"]),
    ("по обработке заказов", [
                              "Принимать заказы и проверять данные",
                              "Передавать заказы на сборку",
                              "Следить за сроками и отгрузкой",
                              "Разбирать нестыковки и оплаты",
                              "Отчитываться по смене"]),
    ("телефонист", [
                    "Принимать и переключать вызовы",
                    "Вести журнал смены",
                    "Передавать сообщения адресатам",
                    "Соблюдать речевой этикет",
                    "Сообщать о сбоях связи"]),
    ("кочегар", [
                 "Топить котёл и следить за давлением",
                 "Проверять арматуру и автоматику",
                 "Вести журнал показаний",
                 "Соблюдать правила безопасности",
                 "Сообщать о неисправностях"]),
    ("оператор котельной", [
                            "Вести котельную по режиму",
                            "Следить за давлением и температурой",
                            "Проверять автоматику и безопасность",
                            "Вести журнал показаний",
                            "Сообщать о неисправностях"]),
    ("оператор ядерного реактора", [
                                    "Вести реактор по регламенту",
                                    "Следить за параметрами и защитой",
                                    "Проводить измерения радиации",
                                    "Вести журнал и дозиметрию",
                                    "Соблюдать правила безопасности"]),
    ("оператор шлюза", [
                        "Готовить шлюз к пропуску судов",
                        "Следить за уровнями и механизмами",
                        "Согласовывать очередь с капитанами",
                        "Вести журнал прохода",
                        "Соблюдать безопасность"]),
    ("оператор конвейера", [
                            "Загружать и следить за лентой",
                            "Убирать завалы и брак",
                            "Следить за натяжением и исправностью",
                            "Вести журнал смены",
                            "Соблюдать технику безопасности"]),
    ("оператор химического производства", [
                                           "Вести процесс по регламенту",
                                           "Следить за параметрами и защитой",
                                           "Отбирать пробы и проверять качество",
                                           "Вести журнал и дозиметрию",
                                           "Соблюдать правила безопасности"]),
    ("оператор газ", [
                      "Вести газовое оборудование по режиму",
                      "Следить за давлением и утечками",
                      "Проверять автоматику безопасности",
                      "Вести журнал показаний",
                      "Соблюдать правила безопасности"]),
    ("оператор нефтеперекачки", [
                                 "Перекачивать нефть по магистрали",
                                 "Следить за давлением и расходом",
                                 "Контролировать герметичность",
                                 "Вести журнал перекачки",
                                 "Соблюдать правила безопасности"]),
    ("оператор буровой вышки", [
                                "Вести буровые работы по плану",
                                "Следить за режимом и промывкой",
                                "Менять колонны и инструмент",
                                "Вести журнал бурения",
                                "Соблюдать безопасность"]),
    ("оператор службы спасения", [
                                  "Принимать вызов и выезжать",
                                  "Проводить спасательные работы",
                                  "Оказывать первую помощь",
                                  "Вести журнал выездов",
                                  "Соблюдать безопасность на месте"]),
    # --- Руководители подразделений: у каждого своя предметная область ---
    ("начальник рудника", ["Планировать горные работы и сменные задания",
                           "Следить за промышленной безопасностью и охраной труда",
                           "Контролировать объёмы добычи и качество сырья",
                           "Руководить бригадами и сменами",
                           "Согласовывать технику, взрывные работы и подрядчиков"]),
    ("начальник цеха", ["Планировать загрузку цеха и сменные задания",
                        "Контролировать выполнение плана и качество продукции",
                        "Руководить мастерами и бригадами",
                        "Следить за исправностью оборудования и безопасностью",
                        "Отчитываться за расход материалов и простои"]),
    ("начальник производственного отдела", ["Составлять производственный план и график выпуска",
                                            "Сводить заявки, мощности и сроки",
                                            "Контролировать выполнение плана и причины отклонений",
                                            "Согласовывать заказы с продажами и снабжением",
                                            "Отчитываться по объёмам, загрузке и срокам"]),
    ("начальник отдела планирования производства", ["Составлять производственный план и график выпуска",
                                                    "Сводить заявки, мощности и сроки",
                                                    "Контролировать выполнение плана и причины отклонений",
                                                    "Согласовывать заказы с продажами и снабжением",
                                                    "Отчитываться по объёмам, загрузке и срокам"]),
    ("начальник технологического отдела", ["Разрабатывать и пересматривать технологические процессы",
                                           "Внедрять новое оборудование и оснастку",
                                           "Разбирать причины брака и менять технологию",
                                           "Готовить технологическую документацию",
                                           "Обучать мастеров и рабочих новым операциям"]),
    ("начальник конструкторского отдела", ["Ставить задачи конструкторам и проверять решения",
                                           "Утверждать чертежи и спецификации",
                                           "Согласовывать облик изделия с заказчиком и производством",
                                           "Следить за сроками опытных образцов",
                                           "Вести документацию на изделие и изменения"]),
    ("начальник отдела контроля качества", ["Описывать требования к качеству и методики проверки",
                                            "Контролировать приёмку партий и разбирать отклонения",
                                            "Вести реестр несоответствий и рекламаций",
                                            "Готовить отчётность и проходить проверки",
                                            "Обучать производство правилам контроля"]),
    ("директор по качеству", ["Описывать требования к качеству и методики проверки",
                              "Контролировать приёмку партий и разбирать отклонения",
                              "Вести реестр несоответствий и рекламаций",
                              "Готовить отчётность и проходить проверки",
                              "Обучать производство правилам контроля"]),
    ("менеджер по качеству", ["Описывать требования к качеству и методики проверки",
                              "Контролировать приёмку партий и разбирать отклонения",
                              "Вести реестр несоответствий и рекламаций",
                              "Готовить отчётность и проходить проверки",
                              "Обучать производство правилам контроля"]),
    ("начальник отдела охраны труда", ["Организовывать инструктажи и обучение по охране труда",
                                       "Проводить обходы и находить опасные места",
                                       "Расследовать происшествия и вести журнал",
                                       "Готовить документы для проверок и согласований",
                                       "Контролировать средства защиты и предписания"]),
    ("начальник склада", ["Организовывать приёмку, хранение и отгрузку",
                          "Контролировать остатки и инвентаризации",
                          "Руководить сменами кладовщиков и грузчиков",
                          "Следить за техникой и безопасностью на складе",
                          "Согласовывать поставки и отгрузки с перевозчиками"]),
    ("начальник строительного участка", ["Читать проект и разбивать фронт работ",
                                         "Контролировать объёмы, сроки и качество",
                                         "Организовывать бригады, технику и материалы",
                                         "Проверять исполнительную документацию и акты",
                                         "Следить за охраной труда на площадке"]),
    ("начальник транспортного отдела", ["Планировать графики и маршруты транспорта",
                                        "Контролировать выход техники и водителей",
                                        "Следить за ремонтом и путевыми листами",
                                        "Разбирать задержки и срывы рейсов",
                                        "Считать расходы на топливо и обслуживание"]),
    ("начальник участка/смены", ["Выдавать сменное задание и распределять людей",
                                 "Контролировать ход работ и выполнение плана",
                                 "Решать проблемы на месте и эскалировать сложное",
                                 "Проверять безопасность и порядок на участке",
                                 "Сдавать смену и вести отчётность"]),
    ("начальник административно-хозяйственного отдела", ["Закупать расходники, мебель и инвентарь",
                                                         "Организовывать уборку, ремонт и пропуска",
                                                         "Следить за договорами с подрядчиками",
                                                         "Вести документы и отчётность по закупкам",
                                                         "Решать бытовые вопросы сотрудников"]),
    ("специалист административно-хозяйственного отдела", ["Закупать расходники, мебель и инвентарь",
                                                          "Организовывать уборку, ремонт и пропуска",
                                                          "Следить за договорами с подрядчиками",
                                                          "Вести документы и отчётность по закупкам",
                                                          "Решать бытовые вопросы сотрудников"]),
    ("начальник отдела закупок", ["Искать поставщиков и запрашивать цены",
                                  "Проверять договоры, сроки и условия поставки",
                                  "Оформлять заявки и контролировать оплату",
                                  "Следить за исполнением поставок и претензиями",
                                  "Вести реестр закупок и отчитываться"]),
    ("менеджер по закупкам и снабжению", ["Искать поставщиков и запрашивать цены",
                                          "Проверять договоры, сроки и условия поставки",
                                          "Оформлять заявки и контролировать оплату",
                                          "Следить за исполнением поставок и претензиями",
                                          "Вести реестр закупок и отчитываться"]),
    ("начальник планово-экономического отдела", ["Сводить бюджеты и планы подразделений",
                                                 "Считать себестоимость и экономический эффект",
                                                 "Контролировать план-факт и объяснять отклонения",
                                                 "Готовить отчётность для руководства",
                                                 "Согласовывать показатели с финансами и производством"]),

    # --- Высшее руководство и директора ---
    ("технический директор (cto)", ["Выбирать технологии и архитектуру",
                                    "Руководить инженерными командами",
                                    "Контролировать сроки и качество разработки",
                                    "Планировать бюджет и найм",
                                    "Отчитываться перед бизнесом по результатам"]),
    ("директор по информационным технологиям (cio)", ["Выбирать технологии и подрядчиков",
                                                       "Руководить ИТ-службой и проектами",
                                                       "Контролировать доступы, риски и надёжность",
                                                       "Планировать бюджет и закупки",
                                                       "Отчитываться перед руководством по результатам"]),
    ("исполнительный директор (ceo)", ["Отвечать за стратегию, бюджет и результат компании",
                                       "Ставить цели руководителям и распределять ресурсы",
                                       "Принимать решения по крупным сделкам и рискам",
                                       "Договариваться с партнёрами, банками и регуляторами",
                                       "Смотреть на цифры бизнеса и менять курс"]),
    ("коммерческий директор (cco)", ["Отвечать за выручку и каналы продаж",
                                     "Ставить планы и распределять клиентов",
                                     "Утверждать цены, скидки и условия сделок",
                                     "Развивать партнёрства и ключевых клиентов",
                                     "Контролировать воронку и прогноз"]),
    ("операционный директор (coo)", ["Отвечать за операционку и издержки",
                                     "Выстраивать процессы между подразделениями",
                                     "Контролировать выполнение планов и показатели",
                                     "Убирать узкие места и внедрять стандарты",
                                     "Руководить операционными руководителями"]),
    ("производственный директор", ["Отвечать за выпуск, качество и издержки",
                                   "Планировать загрузку и развитие производства",
                                   "Руководить начальниками цехов и служб",
                                   "Внедрять новое оборудование и технологии",
                                   "Следить за безопасностью и охраной труда"]),
    ("директор магазина", ["Выполнять план продаж и держать маржу точки",
                           "Управлять сменой, графиком и дисциплиной",
                           "Контролировать выкладку, остатки и кассу",
                           "Нанимать и обучать продавцов",
                           "Разбирать жалобы и проверки"]),
    ("директор розничной сети", ["Выполнять план продаж по сети точек",
                                 "Открывать новые точки и выводить их на план",
                                 "Контролировать стандарты, остатки и цены",
                                 "Руководить управляющими магазинов",
                                 "Считать экономику точек и отчитываться"]),
    ("директор филиала", ["Выполнять план филиала по выручке и расходам",
                          "Руководить подразделениями филиала",
                          "Контролировать качество и сроки работы",
                          "Согласовывать бюджет и ресурсы с центром",
                          "Отчитываться по показателям и рискам"]),
    ("директор ресторана", ["Отвечать за смену, брони и зал",
                            "Контролировать кухню, качество и скорость отдачи",
                            "Считать выручку, расходы и недостачи",
                            "Нанимать и обучать персонал",
                            "Разбирать жалобы гостей и проверки"]),
    ("менеджер ресторана", ["Отвечать за смену, брони и зал",
                            "Контролировать кухню, качество и скорость отдачи",
                            "Считать выручку, расходы и недостачи",
                            "Нанимать и обучать персонал",
                            "Разбирать жалобы гостей и проверки"]),
    ("директор медицинского центра", ["Организовывать приём и график врачей",
                                      "Следить за качеством лечения и стандартами",
                                      "Руководить медперсоналом и обучением",
                                      "Отвечать за лицензии, проверки и отчётность",
                                      "Разбирать сложные случаи и жалобы"]),
    ("главный врач", ["Организовывать приём и график врачей",
                      "Следить за качеством лечения и стандартами",
                      "Руководить медперсоналом и обучением",
                      "Отвечать за лицензии, проверки и отчётность",
                      "Разбирать сложные случаи и жалобы"]),
    ("заведующий отделением", ["Организовывать приём и график врачей",
                               "Следить за качеством лечения и стандартами",
                               "Руководить медперсоналом и обучением",
                               "Отвечать за лицензии, проверки и отчётность",
                               "Разбирать сложные случаи и жалобы"]),
    ("заведующий аптекой", ["Управлять ассортиментом и запасами",
                            "Контролировать отпуск рецептурных препаратов",
                            "Руководить фармацевтами и графиком",
                            "Следить за сроками годности и хранением",
                            "Отчитываться по выручке и проверкам"]),
    ("директор учебного заведения", ["Организовывать учебный процесс и расписание",
                                     "Руководить педагогами и методической работой",
                                     "Отвечать за лицензии, проверки и документы",
                                     "Общаться с родителями и партнёрами",
                                     "Считать бюджет и распределять нагрузку"]),
    ("руководитель автосервиса", ["Организовывать приёмку машин и загрузку постов",
                                  "Контролировать сроки и качество ремонта",
                                  "Руководить механиками и графиком смен",
                                  "Считать стоимость работ и согласовывать смету",
                                  "Разбирать рекламации и возвраты"]),
    ("руководитель в апк", ["Планировать сезонные работы и посевы",
                            "Руководить бригадами и механизаторами",
                            "Следить за техникой, ГСМ и запасами",
                            "Контролировать урожайность и себестоимость",
                            "Согласовывать продажи и документы"]),
    ("руководитель лаборатории", ["Ставить задачи исследователям и лаборантам",
                                  "Планировать эксперименты и бюджет",
                                  "Проверять методики и результаты",
                                  "Организовывать поверку приборов и безопасность",
                                  "Писать отчёты и публикации"]),
    ("руководитель отдела страхования и кредитования", ["Организовывать работу кредитных специалистов",
                                                        "Контролировать одобрения, выдачу и просрочку",
                                                        "Следить за нормами и лимитами",
                                                        "Разбирать сложные сделки и отказы",
                                                        "Отчитываться по портфелю"]),
    ("руководитель службы эксплуатации", ["Организовывать обслуживание зданий и сетей",
                                          "Составлять график осмотров и ремонтов",
                                          "Руководить инженерами и подрядчиками",
                                          "Следить за заявками и авариями",
                                          "Вести документацию и планировать бюджет"]),
    ("руководитель службы эвакуации", ["Организовывать приём заявок и выезд эвакуаторов",
                                       "Контролировать водителей и график смен",
                                       "Следить за документами на автомобили и оплатой",
                                       "Разбирать споры и претензии",
                                       "Отвечать за технику и безопасность"]),
    ("руководитель юридического отдела (gla)", ["Распределять юридические запросы и дела",
                                                "Проверять договоры и судебные документы",
                                                "Оценивать риски сделок и решений",
                                                "Вести переговоры с контрагентами и госорганами",
                                                "Организовывать работу юристов и внешних советников"]),
    ("руководитель строительного проекта", ["Составлять план проекта, бюджет и вехи",
                                            "Распределять задачи и контролировать сроки",
                                            "Согласовывать изменения с заказчиком",
                                            "Снимать блокеры и договариваться о приоритетах",
                                            "Сдавать результат и писать итоговый отчёт"]),
    ("руководитель проектов", ["Составлять план проекта, бюджет и вехи",
                               "Распределять задачи и контролировать сроки",
                               "Согласовывать изменения с заказчиком",
                               "Снимать блокеры и договариваться о приоритетах",
                               "Сдавать результат и писать итоговый отчёт"]),
    ("it-проектный менеджер", ["Составлять план проекта, бюджет и вехи",
                               "Распределять задачи и контролировать сроки",
                               "Согласовывать изменения с заказчиком",
                               "Снимать блокеры и договариваться о приоритетах",
                               "Сдавать результат и писать итоговый отчёт"]),
    ("руководитель отдела продаж", ["Выполнять план продаж и держать воронку",
                                    "Распределять клиентов и контролировать менеджеров",
                                    "Проводить встречи и разбирать сделки",
                                    "Считать прогноз и отчётность",
                                    "Нанимать и обучать менеджеров"]),
    ("руководитель отдела it-инфраструктуры", ["Ставить задачи команде и контролировать сроки",
                                               "Выбирать стек, архитектуру и инструменты",
                                               "Проводить ревью решений и разбирать инциденты",
                                               "Планировать бюджет, найм и развитие команды",
                                               "Отчитываться перед бизнесом по результатам"]),
    ("руководитель группы разработки", ["Ставить задачи команде и контролировать сроки",
                                        "Выбирать стек, архитектуру и инструменты",
                                        "Проводить ревью решений и разбирать инциденты",
                                        "Планировать бюджет, найм и развитие команды",
                                        "Отчитываться перед бизнесом по результатам"]),
    ("руководитель отдела тестирования", ["Ставить задачи команде и контролировать сроки",
                                          "Выбирать стек, архитектуру и инструменты",
                                          "Проводить ревью решений и разбирать инциденты",
                                          "Планировать бюджет, найм и развитие команды",
                                          "Отчитываться перед бизнесом по результатам"]),
    ("руководитель отдела информационной безопасности", ["Ставить задачи команде и контролировать сроки",
                                                         "Выбирать стек, архитектуру и инструменты",
                                                         "Проводить ревью решений и разбирать инциденты",
                                                         "Планировать бюджет, найм и развитие команды",
                                                         "Отчитываться перед бизнесом по результатам"]),
    ("руководитель отдела аналитики", ["Ставить задачи команде и контролировать сроки",
                                       "Выбирать стек, архитектуру и инструменты",
                                       "Проводить ревью решений и разбирать инциденты",
                                       "Планировать бюджет, найм и развитие команды",
                                       "Отчитываться перед бизнесом по результатам"]),
    ("директор по персоналу (hrd)", ["Закрывать вакансии и вести подбор",
                                     "Вести кадровый учёт и документы",
                                     "Считать премии и льготы",
                                     "Проводить обучение, оценку и адаптацию",
                                     "Решать конфликты и отвечать на обращения сотрудников"]),
    ("менеджер по персоналу", ["Закрывать вакансии и вести подбор",
                               "Вести кадровый учёт и документы",
                               "Считать премии и льготы",
                               "Проводить обучение, оценку и адаптацию",
                               "Решать конфликты и отвечать на обращения сотрудников"]),
    ("менеджер по подбору персонала", ["Закрывать вакансии и вести подбор",
                                       "Вести кадровый учёт и документы",
                                       "Считать премии и льготы",
                                       "Проводить обучение, оценку и адаптацию",
                                       "Решать конфликты и отвечать на обращения сотрудников"]),
    ("менеджер по кадровому делопроизводству", ["Закрывать вакансии и вести подбор",
                                                "Вести кадровый учёт и документы",
                                                "Считать премии и льготы",
                                                "Проводить обучение, оценку и адаптацию",
                                                "Решать конфликты и отвечать на обращения сотрудников"]),
    ("менеджер по компенсациям и льготам", ["Закрывать вакансии и вести подбор",
                                            "Вести кадровый учёт и документы",
                                            "Считать премии и льготы",
                                            "Проводить обучение, оценку и адаптацию",
                                            "Решать конфликты и отвечать на обращения сотрудников"]),
    ("менеджер по обучению и развитию персонала", ["Закрывать вакансии и вести подбор",
                                                   "Вести кадровый учёт и документы",
                                                   "Считать премии и льготы",
                                                   "Проводить обучение, оценку и адаптацию",
                                                   "Решать конфликты и отвечать на обращения сотрудников"]),
    ("руководитель отдела персонала", ["Закрывать вакансии и вести подбор",
                                       "Вести кадровый учёт и документы",
                                       "Считать премии и льготы",
                                       "Проводить обучение, оценку и адаптацию",
                                       "Решать конфликты и отвечать на обращения сотрудников"]),
    ("руководитель отдела подбора персонала", ["Закрывать вакансии и вести подбор",
                                               "Вести кадровый учёт и документы",
                                               "Считать премии и льготы",
                                               "Проводить обучение, оценку и адаптацию",
                                               "Решать конфликты и отвечать на обращения сотрудников"]),
    ("руководитель отдела кадрового делопроизводства", ["Закрывать вакансии и вести подбор",
                                                        "Вести кадровый учёт и документы",
                                                        "Считать премии и льготы",
                                                        "Проводить обучение, оценку и адаптацию",
                                                        "Решать конфликты и отвечать на обращения сотрудников"]),

    # --- Маркетинг, PR, события, контент ---
    ("event-менеджер", ["Согласовывать площадку, подрядчиков и смету",
                        "Составлять программу и тайминг мероприятия",
                        "Координировать команду и подрядчиков в день события",
                        "Решать накладки в реальном времени",
                        "Сдавать отчёт и собирать обратную связь"]),
    ("gr-менеджер", ["Вести переговоры с госорганами и общественными организациями",
                     "Готовить обращения, запросы и отчёты",
                     "Отслеживать законопроекты и решения регуляторов",
                     "Строить связи с отраслевыми ассоциациями",
                     "Поддерживать репутацию компании в регионе"]),
    ("комьюнити-менеджер", ["Вести сообщество и чаты",
                            "Отвечать на вопросы и модерировать",
                            "Организовывать встречи и активности",
                            "Собирать обратную связь и идеи",
                            "Считать вовлечённость"]),
    ("контент-менеджер", ["Вести контент-план и публикации",
                          "Готовить тексты и материалы на сайт",
                          "Проверять факты, ссылки и вёрстку",
                          "Следить за сроками выхода",
                          "Собирать статистику просмотров"]),
    ("менеджер маркетплейсов", ["Вести карточки товаров и цены",
                                "Планировать акции и промо",
                                "Следить за остатками и поставками",
                                "Отвечать на отзывы и вопросы",
                                "Считать продажи и окупаемость"]),
    ("менеджер по внутренним коммуникациям", ["Готовить рассылки и новости компании",
                                              "Организовывать встречи и опросы",
                                              "Следить за календарём коммуникаций",
                                              "Собирать обратную связь сотрудников",
                                              "Оформлять материалы в корпоративных каналах"]),
    ("менеджер по медиапланированию", ["Считать охваты, бюджеты и каналы",
                                       "Согласовывать размещение с площадками",
                                       "Следить за выполнением плана размещений",
                                       "Собирать отчёты по результатам",
                                       "Перераспределять бюджет между каналами"]),
    ("промо-менеджер", ["Организовывать промо-акции и дегустации",
                        "Договариваться с площадками и промоутерами",
                        "Готовить раздаточные материалы",
                        "Контролировать работу на точках",
                        "Считать результат акций"]),
    ("арт-директор", ["Задавать визуальный стиль и правила",
                      "Принимать макеты и давать правки",
                      "Ставить задачи дизайнерам и фотографам",
                      "Согласовывать облик с заказчиком",
                      "Следить за единым стилем во всех материалах"]),
    ("трафик-менеджер", ["Настраивать рекламные кампании",
                         "Тестировать объявления и аудитории",
                         "Следить за ставками и бюджетом",
                         "Отключать неэффективные связки",
                         "Сводить отчёты по лидам и цене"]),
    ("менеджер по маркетингу и pr", ["Планировать кампании и бюджет",
                                     "Готовить тексты, баннеры и публикации",
                                     "Выбирать каналы и договариваться с площадками",
                                     "Следить за метриками и отключать неэффективное",
                                     "Отчитываться за результат кампании"]),
    ("бренд-менеджер", ["Планировать кампании и бюджет",
                        "Готовить тексты, баннеры и публикации",
                        "Выбирать каналы и договариваться с площадками",
                        "Следить за метриками и отключать неэффективное",
                        "Отчитываться за результат кампании"]),
    ("директор по маркетингу", ["Планировать кампании и бюджет",
                                "Готовить тексты, баннеры и публикации",
                                "Выбирать каналы и договариваться с площадками",
                                "Следить за метриками и отключать неэффективное",
                                "Отчитываться за результат кампании"]),
    ("менеджер по маркетинговым коммуникациям", ["Планировать кампании и бюджет",
                                                 "Готовить тексты, баннеры и публикации",
                                                 "Выбирать каналы и договариваться с площадками",
                                                 "Следить за метриками и отключать неэффективное",
                                                 "Отчитываться за результат кампании"]),
    ("менеджер по туризму", ["Подбирать туры, отели и перелёты",
                             "Считать стоимость и оформлять документы",
                             "Бронировать и согласовывать с поставщиками",
                             "Консультировать клиентов и решать проблемы в поездке",
                             "Вести отчётность и возвраты"]),
    ("менеджер по вэд", ["Готовить контракты и внешнеторговые документы",
                         "Согласовывать логистику и таможню",
                         "Следить за сроками и сертификатами",
                         "Вести переписку с иностранными поставщиками",
                         "Отчитываться по валютным и таможенным операциям"]),
    ("менеджер по работе с ключевыми клиентами", ["Вести ключевых клиентов и партнёров",
                                                  "Проводить встречи и переговоры",
                                                  "Готовить коммерческие предложения и договоры",
                                                  "Следить за исполнением обязательств",
                                                  "Развивать сотрудничество и удерживать клиента"]),
    ("менеджер по работе с партнерами", ["Вести ключевых клиентов и партнёров",
                                         "Проводить встречи и переговоры",
                                         "Готовить коммерческие предложения и договоры",
                                         "Следить за исполнением обязательств",
                                         "Развивать сотрудничество и удерживать клиента"]),
    ("менеджер по работе с клиентами", ["Вести ключевых клиентов и партнёров",
                                        "Проводить встречи и переговоры",
                                        "Готовить коммерческие предложения и договоры",
                                        "Следить за исполнением обязательств",
                                        "Развивать сотрудничество и удерживать клиента"]),
    ("консультант по стратегии", ["Собирать данные о рынке и компании",
                                 "Строить модели и считать эффект решений",
                                 "Готовить презентации и рекомендации",
                                 "Проводить интервью с заказчиком",
                                 "Защищать выводы перед руководством"]),
    ("риск-менеджер", ["Выявлять риски и вести реестр",
                       "Считать вероятность и последствия",
                       "Готовить меры снижения рисков",
                       "Контролировать лимиты и нарушения",
                       "Отчитываться по рискам руководству"]),
    ("scrum-мастер", ["Вести ритуалы команды и доску задач",
                      "Снимать блокеры и помогать с приоритетами",
                      "Следить за прозрачностью сроков и объёма",
                      "Помогать команде договариваться о правилах",
                      "Считать скорость и улучшать процесс"]),
    ("методолог", ["Описывать методики и регламенты",
                   "Готовить учебные программы и материалы",
                   "Проверять качество и единообразие подходов",
                   "Обучать исполнителей и собирать обратную связь",
                   "Обновлять документы по изменениям"]),
    ("архивариус", ["Принимать и регистрировать документы",
                    "Систематизировать и хранить дела",
                    "Выдавать справки и копии по запросу",
                    "Следить за сроками хранения и утилизацией",
                    "Вести номенклатуру дел и описи"]),
    ("помощник/ассистент руководителя", ["Вести календарь и встречи руководителя",
                                         "Организовывать совещания и протоколы",
                                         "Готовить документы и поручения",
                                         "Следить за сроками и напоминать",
                                         "Встречать гостей и организовывать поездки"]),

    # --- IT и данные ---
    ("devops", ["Поддерживать серверы, сети и сервисы",
                "Настраивать мониторинг и реагировать на сбои",
                "Выкатывать обновления и откатывать проблемные",
                "Проверять резервные копии и доступы",
                "Писать инструкции и разбирать инциденты"]),
    ("sre-инженер", ["Поддерживать серверы, сети и сервисы",
                     "Настраивать мониторинг и реагировать на сбои",
                     "Выкатывать обновления и откатывать проблемные",
                     "Проверять резервные копии и доступы",
                     "Писать инструкции и разбирать инциденты"]),
    ("системный администратор", ["Поддерживать серверы, сети и сервисы",
                                 "Настраивать мониторинг и реагировать на сбои",
                                 "Выкатывать обновления и откатывать проблемные",
                                 "Проверять резервные копии и доступы",
                                 "Писать инструкции и разбирать инциденты"]),
    ("сетевой администратор", ["Поддерживать серверы, сети и сервисы",
                               "Настраивать мониторинг и реагировать на сбои",
                               "Выкатывать обновления и откатывать проблемные",
                               "Проверять резервные копии и доступы",
                               "Писать инструкции и разбирать инциденты"]),
    ("сетевой инженер", ["Поддерживать серверы, сети и сервисы",
                         "Настраивать мониторинг и реагировать на сбои",
                         "Выкатывать обновления и откатывать проблемные",
                         "Проверять резервные копии и доступы",
                         "Писать инструкции и разбирать инциденты"]),
    ("системный инженер", ["Поддерживать серверы, сети и сервисы",
                           "Настраивать мониторинг и реагировать на сбои",
                           "Выкатывать обновления и откатывать проблемные",
                           "Проверять резервные копии и доступы",
                           "Писать инструкции и разбирать инциденты"]),
    ("администратор баз данных", ["Поддерживать базы данных и резервные копии",
                                  "Настраивать доступы и права",
                                  "Следить за нагрузкой и оптимизировать запросы",
                                  "Разбирать сбои и восстанавливать данные",
                                  "Вести документацию и отчитываться"]),
    ("архитектор сетей", ["Проектировать топологию и адресацию сети",
                          "Выбирать оборудование и провайдеров",
                          "Планировать резервирование и пропускную способность",
                          "Проверять безопасность и сегментацию",
                          "Вести документацию и стандарты"]),
    ("веб-администратор", ["Обновлять контент и настройки сайта",
                           "Следить за доступностью и скоростью",
                           "Проверять резервные копии и сертификаты",
                           "Разбирать жалобы на ошибки",
                           "Вести учёт изменений"]),
    ("тестировщик", ["Разбирать требования и писать тест-кейсы",
                     "Проверять сценарии и фиксировать дефекты",
                     "Автоматизировать проверки и поддерживать тесты",
                     "Перепроверять исправления и регрессии",
                     "Отчитываться о качестве релиза"]),
    ("qa-инженер", ["Разбирать требования и писать тест-кейсы",
                    "Проверять сценарии и фиксировать дефекты",
                    "Автоматизировать проверки и поддерживать тесты",
                    "Перепроверять исправления и регрессии",
                    "Отчитываться о качестве релиза"]),
    ("инженер по нагрузочному тестированию", ["Разбирать требования и писать тест-кейсы",
                                              "Проверять сценарии и фиксировать дефекты",
                                              "Автоматизировать проверки и поддерживать тесты",
                                              "Перепроверять исправления и регрессии",
                                              "Отчитываться о качестве релиза"]),
    ("аналитик данных", ["Собирать и проверять данные из разных источников",
                         "Строить отчёты, дашборды и витрины",
                         "Проверять гипотезы и считать метрики",
                         "Объяснять результаты заказчику",
                         "Поддерживать качество и документацию данных"]),
    ("data scientist", ["Собирать и проверять данные из разных источников",
                        "Строить отчёты, дашборды и витрины",
                        "Проверять гипотезы и считать метрики",
                        "Объяснять результаты заказчику",
                        "Поддерживать качество и документацию данных"]),
    ("bi-аналитик", ["Собирать и проверять данные из разных источников",
                     "Строить отчёты, дашборды и витрины",
                     "Проверять гипотезы и считать метрики",
                     "Объяснять результаты заказчику",
                     "Поддерживать качество и документацию данных"]),
    ("продуктовый аналитик", ["Собирать и проверять данные из разных источников",
                              "Строить отчёты, дашборды и витрины",
                              "Проверять гипотезы и считать метрики",
                              "Объяснять результаты заказчику",
                              "Поддерживать качество и документацию данных"]),
    ("аналитик dwh", ["Собирать и проверять данные из разных источников",
                      "Строить отчёты, дашборды и витрины",
                      "Проверять гипотезы и считать метрики",
                      "Объяснять результаты заказчику",
                      "Поддерживать качество и документацию данных"]),
    ("аналитик 1с", ["Собирать и проверять данные из разных источников",
                     "Строить отчёты, дашборды и витрины",
                     "Проверять гипотезы и считать метрики",
                     "Объяснять результаты заказчику",
                     "Поддерживать качество и документацию данных"]),
    ("data engineer", ["Собирать и проверять данные из разных источников",
                       "Строить отчёты, дашборды и витрины",
                       "Проверять гипотезы и считать метрики",
                       "Объяснять результаты заказчику",
                       "Поддерживать качество и документацию данных"]),
    ("sql-разработчик", ["Писать запросы и хранимые процедуры",
                         "Проектировать таблицы и витрины",
                         "Оптимизировать медленные запросы",
                         "Проверять целостность данных",
                         "Поддерживать документацию по схеме"]),
    ("системный аналитик", ["Собирать требования и описывать процессы",
                            "Готовить технические задания и схемы",
                            "Согласовывать решения с разработкой и заказчиком",
                            "Проверять результат на соответствие требованиям",
                            "Вести документацию и изменения"]),
    ("бизнес-аналитик", ["Собирать требования и описывать процессы",
                         "Готовить технические задания и схемы",
                         "Согласовывать решения с разработкой и заказчиком",
                         "Проверять результат на соответствие требованиям",
                         "Вести документацию и изменения"]),
    ("инженер по кибербезопасности", ["Проверять системы на уязвимости",
                                      "Настраивать защиту и доступы",
                                      "Разбирать инциденты и следы атак",
                                      "Готовить отчёты и рекомендации",
                                      "Следить за требованиями и обновлениями"]),
    ("специалист по информационной безопасности", ["Проверять системы на уязвимости",
                                                   "Настраивать защиту и доступы",
                                                   "Разбирать инциденты и следы атак",
                                                   "Готовить отчёты и рекомендации",
                                                   "Следить за требованиями и обновлениями"]),
    ("пентестер", ["Проверять системы на уязвимости",
                   "Настраивать защиту и доступы",
                   "Разбирать инциденты и следы атак",
                   "Готовить отчёты и рекомендации",
                   "Следить за требованиями и обновлениями"]),
    ("специалист по цифровой криминалистике", ["Проверять системы на уязвимости",
                                               "Настраивать защиту и доступы",
                                               "Разбирать инциденты и следы атак",
                                               "Готовить отчёты и рекомендации",
                                               "Следить за требованиями и обновлениями"]),
    ("архитектор программного обеспечения", ["Проектировать архитектуру и границы модулей",
                                             "Согласовывать технические решения с командами",
                                             "Проверять нагрузку, отказоустойчивость и безопасность",
                                             "Проводить ревью ключевых решений",
                                             "Вести документацию и стандарты"]),
    ("архитектор по", ["Проектировать архитектуру и границы модулей",
                       "Согласовывать технические решения с командами",
                       "Проверять нагрузку, отказоустойчивость и безопасность",
                       "Проводить ревью ключевых решений",
                       "Вести документацию и стандарты"]),
    ("технический писатель", ["Изучать продукт и интервьюировать разработчиков",
                              "Писать инструкции, справки и руководства",
                              "Поддерживать документацию в актуальном виде",
                              "Проверять примеры и скриншоты",
                              "Согласовывать терминологию и стиль"]),
    ("техническая поддержка", ["Принимать обращения и уточнять проблему",
                               "Диагностировать и устранять неисправности",
                               "Настраивать ПО, доступы и оборудование",
                               "Вести заявки и отчётность",
                               "Объяснять решение пользователю"]),
    ("специалист по внедрению и сопровождению crm", ["Принимать обращения и уточнять проблему",
                                                     "Диагностировать и устранять неисправности",
                                                     "Настраивать ПО, доступы и оборудование",
                                                     "Вести заявки и отчётность",
                                                     "Объяснять решение пользователю"]),
    ("оператор пк", ["Вводить и проверять данные в системе",
                     "Готовить отчёты и выгрузки",
                     "Следить за сохранностью и резервными копиями",
                     "Исправлять ошибки ввода и сверять реестры",
                     "Следовать регламенту обработки данных"]),
    ("оператор базы данных", ["Вводить и проверять данные в системе",
                              "Готовить отчёты и выгрузки",
                              "Следить за сохранностью и резервными копиями",
                              "Исправлять ошибки ввода и сверять реестры",
                              "Следовать регламенту обработки данных"]),
    ("специалист по ремонту компьютеров", ["Принимать обращения и уточнять проблему",
                                           "Диагностировать и устранять неисправности",
                                           "Настраивать ПО, доступы и оборудование",
                                           "Вести заявки и отчётность",
                                           "Объяснять решение пользователю"]),
    ("компьютерный мастер", ["Принимать обращения и уточнять проблему",
                             "Диагностировать и устранять неисправности",
                             "Настраивать ПО, доступы и оборудование",
                             "Вести заявки и отчётность",
                             "Объяснять решение пользователю"]),
    ("гейм-дизайнер", ["Придумывать механики, уровни и правила",
                       "Описывать сценарии и тексты",
                       "Собирать прототипы и тестировать на игроках",
                       "Согласовывать изменения с командой",
                       "Следить за балансом и целостностью мира"]),
    ("нарративный дизайнер", ["Придумывать механики, уровни и правила",
                              "Описывать сценарии и тексты",
                              "Собирать прототипы и тестировать на игроках",
                              "Согласовывать изменения с командой",
                              "Следить за балансом и целостностью мира"]),
    ("+программист", ["Писать и поддерживать код на согласованном стеке",
                     "Разбирать баги и воспроизводить проблемы",
                     "Проектировать структуру данных и интерфейсы модуля",
                     "Проходить код-ревью и обсуждать решения",
                     "Покрывать изменения тестами и выкатывать"]),
    ("+разработчик", ["Писать и поддерживать код на согласованном стеке",
                     "Разбирать баги и воспроизводить проблемы",
                     "Проектировать структуру данных и интерфейсы модуля",
                     "Проходить код-ревью и обсуждать решения",
                     "Покрывать изменения тестами и выкатывать"]),

    # --- Наука ---
    ("научный сотрудник", ["Формулировать гипотезу и план проверки",
                           "Ставить эксперименты и собирать данные",
                           "Обрабатывать результаты и считать статистику",
                           "Читать публикации и писать отчёты",
                           "Выступать с результатами и отвечать на вопросы"]),
    ("аспирант-исследователь", ["Формулировать гипотезу и план проверки",
                                "Ставить эксперименты и собирать данные",
                                "Обрабатывать результаты и считать статистику",
                                "Читать публикации и писать отчёты",
                                "Выступать с результатами и отвечать на вопросы"]),
    ("ассистент исследователя", ["Формулировать гипотезу и план проверки",
                                 "Ставить эксперименты и собирать данные",
                                 "Обрабатывать результаты и считать статистику",
                                 "Читать публикации и писать отчёты",
                                 "Выступать с результатами и отвечать на вопросы"]),
    ("+лаборант", ["Готовить реактивы, пробы и оборудование",
                  "Проводить измерения по методике",
                  "Записывать данные и вести журнал",
                  "Следить за чистотой, сроками и безопасностью",
                  "Передавать результаты специалистам"]),
    ("научный журналист", ["Искать тему, факты и героев",
                           "Проводить интервью и собирать материал",
                           "Писать и редактировать текст",
                           "Проверять факты, имена и цитаты",
                           "Выпускать материал в срок"]),
    ("журналист", ["Искать тему, факты и героев",
                   "Проводить интервью и собирать материал",
                   "Писать и редактировать текст",
                   "Проверять факты, имена и цитаты",
                   "Выпускать материал в срок"]),
    ("корреспондент", ["Искать тему, факты и героев",
                       "Проводить интервью и собирать материал",
                       "Писать и редактировать текст",
                       "Проверять факты, имена и цитаты",
                       "Выпускать материал в срок"]),
    ("корректор", ["Вычитывать тексты и находить ошибки",
                   "Проверять единообразие терминов и оформления",
                   "Сверять факты, ссылки и подписи",
                   "Править текст по стандарту редакции",
                   "Отдавать правки автору и выпускать номер"]),
    ("переводчик", ["Переводить тексты и документы",
                    "Подбирать терминологию и сверять глоссарий",
                    "Вычитывать перевод и проверять смысл",
                    "Работать с заказчиком по срокам и формату",
                    "Сдавать файлы в оговорённом виде"]),

    # --- Медицина и здоровье ---
    ("ассистент врача", ["Готовить кабинет и инструменты к приёму",
                         "Выполнять назначения врача и ставить процедуры",
                         "Вести документацию и учёт",
                         "Следить за стерильностью и порядком",
                         "Объяснять пациенту порядок и уход"]),
    ("+медсестра", ["Готовить кабинет и инструменты к приёму",
                   "Выполнять назначения врача и ставить процедуры",
                   "Вести документацию и учёт",
                   "Следить за стерильностью и порядком",
                   "Объяснять пациенту порядок и уход"]),
    ("медицинская сестра", ["Готовить кабинет и инструменты к приёму",
                            "Выполнять назначения врача и ставить процедуры",
                            "Вести документацию и учёт",
                            "Следить за стерильностью и порядком",
                            "Объяснять пациенту порядок и уход"]),
    ("+санитар", ["Готовить кабинет и инструменты к приёму",
                 "Выполнять назначения врача и ставить процедуры",
                 "Вести документацию и учёт",
                 "Следить за стерильностью и порядком",
                 "Объяснять пациенту порядок и уход"]),
    ("фармацевт", ["Консультировать по препаратам и рецептам",
                   "Отпускать лекарства и проверять дозировки",
                   "Следить за сроками и условиями хранения",
                   "Вести учёт и отчётность по аптеке",
                   "Предупреждать о совместимости и рисках"]),
    ("провизор", ["Консультировать по препаратам и рецептам",
                  "Отпускать лекарства и проверять дозировки",
                  "Следить за сроками и условиями хранения",
                  "Вести учёт и отчётность по аптеке",
                  "Предупреждать о совместимости и рисках"]),
    ("фармаколог", ["Консультировать по препаратам и рецептам",
                    "Отпускать лекарства и проверять дозировки",
                    "Следить за сроками и условиями хранения",
                    "Вести учёт и отчётность по аптеке",
                    "Предупреждать о совместимости и рисках"]),
    ("+психолог", ["Проводить консультации и диагностику",
                  "Составлять план занятий или терапии",
                  "Вести записи и отслеживать динамику",
                  "Давать упражнения и рекомендации",
                  "Общаться с родственниками и педагогами"]),
    ("+психотерапевт", ["Проводить консультации и диагностику",
                       "Составлять план занятий или терапии",
                       "Вести записи и отслеживать динамику",
                       "Давать упражнения и рекомендации",
                       "Общаться с родственниками и педагогами"]),
    ("дефектолог", ["Проводить консультации и диагностику",
                    "Составлять план занятий или терапии",
                    "Вести записи и отслеживать динамику",
                    "Давать упражнения и рекомендации",
                    "Общаться с родственниками и педагогами"]),
    ("логопед", ["Проводить консультации и диагностику",
                 "Составлять план занятий или терапии",
                 "Вести записи и отслеживать динамику",
                 "Давать упражнения и рекомендации",
                 "Общаться с родственниками и педагогами"]),
    ("ветеринар", ["Принимать животных и собирать историю",
                   "Осматривать, ставить диагноз и назначать лечение",
                   "Проводить процедуры и операции",
                   "Вести документацию и прививочные карты",
                   "Консультировать владельцев по уходу"]),
    ("+диетолог", ["Оценивать состояние и запрос клиента",
                  "Составлять программу и режим",
                  "Проводить занятия или процедуры",
                  "Следить за самочувствием и корректировать план",
                  "Вести записи и объяснять рекомендации"]),
    ("нутрициолог", ["Оценивать состояние и запрос клиента",
                     "Составлять программу и режим",
                     "Проводить занятия или процедуры",
                     "Следить за самочувствием и корректировать план",
                     "Вести записи и объяснять рекомендации"]),
    ("инструктор лфк", ["Оценивать состояние и запрос клиента",
                        "Составлять программу и режим",
                        "Проводить занятия или процедуры",
                        "Следить за самочувствием и корректировать план",
                        "Вести записи и объяснять рекомендации"]),
    ("массажист", ["Оценивать состояние и запрос клиента",
                   "Составлять программу и режим",
                   "Проводить занятия или процедуры",
                   "Следить за самочувствием и корректировать план",
                   "Вести записи и объяснять рекомендации"]),
    ("+физиотерапевт", ["Оценивать состояние и запрос клиента",
                       "Составлять программу и режим",
                       "Проводить занятия или процедуры",
                       "Следить за самочувствием и корректировать план",
                       "Вести записи и объяснять рекомендации"]),
    ("+реабилитолог", ["Оценивать состояние и запрос клиента",
                      "Составлять программу и режим",
                      "Проводить занятия или процедуры",
                      "Следить за самочувствием и корректировать план",
                      "Вести записи и объяснять рекомендации"]),
    ("стоматолог", ["Осматривать полость рта и делать снимки",
                    "Лечить кариес, каналы и дёсны",
                    "Ставить пломбы, коронки и протезы",
                    "Объяснять уход и назначать профилактику",
                    "Вести карту и следить за стерильностью"]),
    ("+анестезиолог", ["Оценивать риск и готовить пациента к наркозу",
                      "Подбирать и вводить анестезию",
                      "Следить за дыханием и показателями во время операции",
                      "Выводить из наркоза и вести послеоперационный период",
                      "Записывать протокол и сообщать о осложнениях"]),
    ("+патологоанатом", ["Принимать материал и оформлять направление",
                        "Проводить вскрытие и описывать находки",
                        "Брать образцы на гистологию",
                        "Готовить заключение о причине смерти",
                        "Консультироваться с лечащими врачами"]),
    ("судебно-медицинский", ["Осматривать тело и фиксировать повреждения",
                             "Проводить вскрытие и брать образцы",
                             "Определять давность и механизм повреждений",
                             "Готовить экспертное заключение",
                             "Выступать экспертом в суде"]),
    ("коронер", ["Осматривать тело и фиксировать повреждения",
                 "Проводить вскрытие и брать образцы",
                 "Определять давность и механизм повреждений",
                 "Готовить экспертное заключение",
                 "Выступать экспертом в суде"]),
    ("+рентгенолог", ["Проверять направление и готовить пациента",
                     "Делать снимки и КТ/МРТ по протоколу",
                     "Описывать снимки и ставить предварительный диагноз",
                     "Соблюдать радиационную безопасность",
                     "Обсуждать сложные случаи с врачами"]),
    ("радиотерапевт", ["Планировать облучение и рассчитывать дозы",
                       "Проверять оборудование и укладку пациента",
                       "Проводить сеансы и следить за состоянием",
                       "Вести протоколы и учитывать дозы",
                       "Соблюдать радиационную безопасность"]),
    ("ультразвуковой диагностики", ["Готовить пациента и выбирать датчик",
                                    "Проводить УЗИ по протоколу",
                                    "Описывать находки и делать заключение",
                                    "Вести документацию",
                                    "Обсуждать сложные случаи с врачами"]),
    ("функциональной диагностики", ["Готовить пациента и оборудование",
                                    "Проводить ЭКГ, ЭЭГ и нагрузочные пробы",
                                    "Описывать результаты и делать заключение",
                                    "Вести документацию",
                                    "Следить за исправностью приборов"]),
    ("+эндоскопист", ["Готовить пациента и оборудование",
                     "Проводить эндоскопическое исследование",
                     "Описывать находки и брать биопсию",
                     "Обрабатывать и стерилизовать аппарат",
                     "Вести документацию"]),
    ("клинической лабораторной диагностики", ["Принимать и маркировать пробы",
                                              "Проводить анализы по методикам",
                                              "Следить за качеством и контролем",
                                              "Выдавать результаты и писать заключения",
                                              "Вести журналы и следить за реактивами"]),
    ("+бактериолог", ["Принимать и маркировать пробы",
                     "Проводить анализы по методикам",
                     "Следить за качеством и контролем",
                     "Выдавать результаты и писать заключения",
                     "Вести журналы и следить за реактивами"]),
    ("эпидемиолог", ["Выявлять случаи и вести учёт",
                     "Проводить эпидемиологическое расследование",
                     "Контролировать санитарные меры и вакцинацию",
                     "Готовить отчёты и рекомендации",
                     "Консультировать службы и население"]),
    ("+педиатр", ["Осматривать ребёнка и собирать анамнез",
                 "Следить за развитием и прививками",
                 "Назначать обследования и лечение",
                 "Объяснять уход родителям",
                 "Вести карту и патронаж"]),
    ("врач детский", ["Осматривать ребёнка и собирать анамнез",
                      "Следить за развитием и прививками",
                      "Назначать обследования и лечение",
                      "Объяснять уход родителям",
                      "Вести карту и патронаж"]),
    ("+акушер", ["Наблюдать беременность и вести карту",
                "Проводить осмотры и УЗИ-скрининги",
                "Принимать роды и оказывать помощь",
                "Консультировать по планированию семьи",
                "Вести документацию и отчётность"]),
    ("+офтальмолог", ["Проверять зрение и осматривать глазное дно",
                     "Назначать обследования и ставить диагноз",
                     "Назначать лечение, капли и очки",
                     "Проводить малые процедуры",
                     "Вести карту и объяснять профилактику"]),
    ("+оториноларинголог", ["Осматривать ухо, горло и нос",
                           "Назначать обследования и ставить диагноз",
                           "Проводить процедуры и малые операции",
                           "Вести карту и объяснять лечение",
                           "Консультировать по профилактике"]),
    ("+хирург", ["Осматривать пациента и ставить показания",
                "Готовить к операции и планировать ход",
                "Проводить операцию и вести ассистентов",
                "Наблюдать после операции и вести швы",
                "Вести документацию и разбирать осложнения"]),
    ("+кардиолог", ["Осматривать пациента и снимать ЭКГ",
                   "Назначать обследования и ставить диагноз",
                   "Подбирать лечение и следить за давлением",
                   "Вести карту и объяснять образ жизни",
                   "Консультировать по профилактике"]),
    ("+невролог", ["Осматривать пациента и проверять рефлексы",
                  "Назначать обследования и ставить диагноз",
                  "Подбирать лечение и наблюдать динамику",
                  "Вести карту и объяснять режим",
                  "Консультировать по профилактике"]),
    ("+психиатр", ["Беседовать с пациентом и собирать анамнез",
                  "Оценивать состояние и ставить диагноз",
                  "Назначать лечение и наблюдать динамику",
                  "Вести документацию и соблюдать врачебную тайну",
                  "Взаимодействовать с семьёй и службами"]),
    ("+онколог", ["Осматривать пациента и изучать историю болезни",
                 "Назначать обследования и ставить стадию",
                 "Подбирать схему лечения с коллегами",
                 "Наблюдать динамику и вести карту",
                 "Обсуждать прогноз с пациентом и семьёй"]),
    ("+эндокринолог", ["Осматривать пациента и собирать анамнез",
                      "Назначать гормональные и другие анализы",
                      "Подбирать терапию и корректировать дозы",
                      "Вести карту и наблюдать динамику",
                      "Объяснять образ жизни и профилактику"]),
    ("+дерматолог", ["Осматривать кожу и собирать анамнез",
                    "Назначать анализы и ставить диагноз",
                    "Проводить процедуры и назначать лечение",
                    "Вести карту и объяснять уход",
                    "Консультировать по профилактике"]),
    ("+инфекционист", ["Осматривать пациента и собирать эпиданамнез",
                      "Назначать анализы и ставить диагноз",
                      "Подбирать терапию и наблюдать динамику",
                      "Вести учёт и сообщать в службы",
                      "Объяснять изоляцию и профилактику"]),
    ("+травматолог", ["Осматривать повреждение и делать снимки",
                     "Вправлять, фиксировать и накладывать гипс",
                     "Ассистировать и оперировать переломы",
                     "Наблюдать заживление и реабилитацию",
                     "Вести карту и документы"]),
    ("+гастроэнтеролог", ["Осматривать пациента и собирать анамнез",
                         "Назначать анализы и обследования",
                         "Подбирать диету и лечение",
                         "Вести карту и наблюдать динамику",
                         "Объяснять профилактику"]),
    ("+уролог", ["Осматривать пациента и собирать анамнез",
                "Назначать анализы и УЗИ",
                "Проводить процедуры и малые операции",
                "Подбирать лечение и наблюдать динамику",
                "Вести карту и объяснять профилактику"]),
    ("+аллерголог", ["Осматривать пациента и собирать анамнез",
                    "Проводить кожные пробы и анализы",
                    "Подбирать лечение и объяснять диету",
                    "Вести карту и наблюдать динамику",
                    "Консультировать по профилактике"]),
    ("+эрготерапевт", ["Оценивать движения и бытовые навыки",
                      "Составлять программу восстановления",
                      "Проводить занятия и процедуры",
                      "Следить за динамикой и корректировать план",
                      "Обучать пациента и родственников"]),
    ("мануальный терапевт", ["Осматривать спину и суставы",
                             "Проводить манипуляции и массаж",
                             "Назначать упражнения и объяснять режим",
                             "Вести карту и следить за динамикой",
                             "Направлять к врачу при необходимости"]),
    ("+оптик", ["Проверять зрение и подбирать очки",
               "Изготавливать и примерять линзы",
               "Объяснять уход и правила ношения",
               "Вести заказы и документацию",
               "Ремонтировать и регулировать оправы"]),
    ("+оптометрист", ["Проверять зрение и подбирать очки",
                     "Изготавливать и примерять линзы",
                     "Объяснять уход и правила ношения",
                     "Вести заказы и документацию",
                     "Ремонтировать и регулировать оправы"]),
    ("+фельдшер", ["Принимать вызов и оценивать состояние",
                  "Оказывать первую помощь и ставить капельницу",
                  "Вести наблюдение и фиксировать показатели",
                  "Объяснять пациенту дальнейшие действия",
                  "Заполнять карту и отчёт"]),
    ("врач", ["Принимать пациента и собирать анамнез",
              "Назначать и трактовать обследования",
              "Вести медицинскую документацию",
              "Объяснять план лечения и следить за соблюдением",
              "Консультироваться с коллегами по сложным случаям"]),

    # --- Образование ---
    ("учитель", ["Готовить материалы и план занятия",
                 "Проводить занятия и объяснять материал",
                 "Проверять работы и давать обратную связь",
                 "Вести учёт успеваемости",
                 "Общаться с родителями и коллегами"]),
    ("+преподаватель", ["Готовить материалы и план занятия",
                       "Проводить занятия и объяснять материал",
                       "Проверять работы и давать обратную связь",
                       "Вести учёт успеваемости",
                       "Общаться с родителями и коллегами"]),
    ("педагог", ["Готовить материалы и план занятия",
                 "Проводить занятия и объяснять материал",
                 "Проверять работы и давать обратную связь",
                 "Вести учёт успеваемости",
                 "Общаться с родителями и коллегами"]),
    ("воспитатель", ["Готовить материалы и план занятия",
                     "Проводить занятия и объяснять материал",
                     "Проверять работы и давать обратную связь",
                     "Вести учёт успеваемости",
                     "Общаться с родителями и коллегами"]),
    ("профессор", ["Готовить материалы и план занятия",
                   "Проводить занятия и объяснять материал",
                   "Проверять работы и давать обратную связь",
                   "Вести учёт успеваемости",
                   "Общаться с родителями и коллегами"]),
    ("репетитор", ["Готовить материалы и план занятия",
                   "Проводить занятия и объяснять материал",
                   "Проверять работы и давать обратную связь",
                   "Вести учёт успеваемости",
                   "Общаться с родителями и коллегами"]),
    ("методист образовательных программ", ["Составлять программы и учебные планы",
                                           "Готовить материалы и задания",
                                           "Поддерживать студентов и отвечать на вопросы",
                                           "Следить за прохождением курса",
                                           "Собирать обратную связь и улучшать программу"]),
    ("куратор/тьютор обучения", ["Составлять программы и учебные планы",
                                 "Готовить материалы и задания",
                                 "Поддерживать студентов и отвечать на вопросы",
                                 "Следить за прохождением курса",
                                 "Собирать обратную связь и улучшать программу"]),
    ("библиотекарь", ["Вести каталог и выдачу книг",
                      "Подбирать литературу по запросу",
                      "Организовывать фонд и порядок на полках",
                      "Проводить мероприятия и выставки",
                      "Оформлять документы и списания"]),
    ("няня", ["Следить за распорядком и безопасностью ребёнка",
              "Кормить, одевать и организовывать игры",
              "Помогать с занятиями и чтением",
              "Соблюдать гигиену и режим",
              "Общаться с родителями и рассказывать о дне"]),

    # --- Дизайн, искусство, медиа ---
    ("+дизайнер", ["Собирать требования и референсы по задаче",
                  "Готовить макеты, прототипы и варианты решения",
                  "Дорабатывать макет по обратной связи",
                  "Готовить файлы к передаче в разработку",
                  "Следить за единым стилем в материалах"]),
    ("+художник", ["Собирать требования и референсы по задаче",
                  "Готовить макеты, прототипы и варианты решения",
                  "Дорабатывать макет по обратной связи",
                  "Готовить файлы к передаче в разработку",
                  "Следить за единым стилем в материалах"]),
    ("+визуализатор", ["Собирать требования и референсы по задаче",
                      "Готовить макеты, прототипы и варианты решения",
                      "Дорабатывать макет по обратной связи",
                      "Готовить файлы к передаче в разработку",
                      "Следить за единым стилем в материалах"]),
    ("иллюстратор", ["Собирать требования и референсы по задаче",
                     "Готовить макеты, прототипы и варианты решения",
                     "Дорабатывать макет по обратной связи",
                     "Готовить файлы к передаче в разработку",
                     "Следить за единым стилем в материалах"]),
    ("моушн", ["Собирать требования и референсы по задаче",
               "Готовить макеты, прототипы и варианты решения",
               "Дорабатывать макет по обратной связи",
               "Готовить файлы к передаче в разработку",
               "Следить за единым стилем в материалах"]),
    ("фотограф", ["Согласовывать идею, сценарий и график съёмок",
                  "Готовить технику, свет и локацию",
                  "Снимать и записывать материал",
                  "Монтировать и обрабатывать результат",
                  "Сдавать исходники и финальные файлы"]),
    ("видеограф", ["Согласовывать идею, сценарий и график съёмок",
                   "Готовить технику, свет и локацию",
                   "Снимать и записывать материал",
                   "Монтировать и обрабатывать результат",
                   "Сдавать исходники и финальные файлы"]),
    ("видеомонтажер", ["Согласовывать идею, сценарий и график съёмок",
                       "Готовить технику, свет и локацию",
                       "Снимать и записывать материал",
                       "Монтировать и обрабатывать результат",
                       "Сдавать исходники и финальные файлы"]),
    ("видеооператор", ["Согласовывать идею, сценарий и график съёмок",
                       "Готовить технику, свет и локацию",
                       "Снимать и записывать материал",
                       "Монтировать и обрабатывать результат",
                       "Сдавать исходники и финальные файлы"]),
    ("звукооператор", ["Согласовывать идею, сценарий и график съёмок",
                       "Готовить технику, свет и локацию",
                       "Снимать и записывать материал",
                       "Монтировать и обрабатывать результат",
                       "Сдавать исходники и финальные файлы"]),
    ("звукорежиссер", ["Согласовывать идею, сценарий и график съёмок",
                       "Готовить технику, свет и локацию",
                       "Снимать и записывать материал",
                       "Монтировать и обрабатывать результат",
                       "Сдавать исходники и финальные файлы"]),
    ("актер", ["Разучивать роль, репертуар или программу",
               "Репетировать и слушать режиссёра",
               "Выступать перед зрителем или на съёмке",
               "Держать форму и расписание",
               "Участвовать в съёмках, примерках и пробах"]),
    ("артист", ["Разучивать роль, репертуар или программу",
                "Репетировать и слушать режиссёра",
                "Выступать перед зрителем или на съёмке",
                "Держать форму и расписание",
                "Участвовать в съёмках, примерках и пробах"]),
    ("танцор", ["Разучивать роль, репертуар или программу",
                "Репетировать и слушать режиссёра",
                "Выступать перед зрителем или на съёмке",
                "Держать форму и расписание",
                "Участвовать в съёмках, примерках и пробах"]),
    ("музыкант", ["Разучивать роль, репертуар или программу",
                  "Репетировать и слушать режиссёра",
                  "Выступать перед зрителем или на съёмке",
                  "Держать форму и расписание",
                  "Участвовать в съёмках, примерках и пробах"]),
    ("модель", ["Разучивать роль, репертуар или программу",
                "Репетировать и слушать режиссёра",
                "Выступать перед зрителем или на съёмке",
                "Держать форму и расписание",
                "Участвовать в съёмках, примерках и пробах"]),
    ("диктор", ["Разучивать роль, репертуар или программу",
                "Репетировать и слушать режиссёра",
                "Выступать перед зрителем или на съёмке",
                "Держать форму и расписание",
                "Участвовать в съёмках, примерках и пробах"]),
    ("ведущий мероприятий", ["Разучивать роль, репертуар или программу",
                             "Репетировать и слушать режиссёра",
                             "Выступать перед зрителем или на съёмке",
                             "Держать форму и расписание",
                             "Участвовать в съёмках, примерках и пробах"]),
    ("аниматор", ["Разучивать роль, репертуар или программу",
                  "Репетировать и слушать режиссёра",
                  "Выступать перед зрителем или на съёмке",
                  "Держать форму и расписание",
                  "Участвовать в съёмках, примерках и пробах"]),
    ("юморист", ["Придумывать шутки и проверять их на открытых микрофонах",
                  "Собирать сет и репетировать тайминг и паузы",
                  "Выступать в клубах, на корпоративах и в онлайн-эфирах",
                  "Читать реакцию зала и менять материал по ходу",
                  "Записывать выступления и разбирать, что зашло"]),
    ("клоун", ["Работать в образе: грим, костюм, номер",
                  "Держать контакт с залом и вести программу",
                  "Импровизировать вместе со зрителями",
                  "Репетировать номера и страховку",
                  "Ухаживать за костюмом и реквизитом"]),
    ("озвучан", ["Озвучивать персонажей, записывая диалоги в студии",
                  "Попадать в движение и дыхание актёра на экране",
                  "Подбирать голос и тембр под характер",
                  "Работать с режиссёром дубляжа и перебивать дубли",
                  "Следить за чистотой записи и уровнем шума"]),
    ("фокусник", ["Ставить трюки и доводить их до автоматизма",
                  "Делать и чинить реквизит",
                  "Вести программу и удерживать внимание зала",
                  "Прятать подготовку так, чтобы её не заметили",
                  "Разбирать свои показы и чужие выступления"]),
    ("каскадёр", ["Выполнять трюки: падение, удар, прыжок, езду",
                  "Разбирать сцену и считать тайминг и страховку",
                  "Проверять снаряжение и точки крепления",
                  "Страховать партнёров и следить за их безопасностью",
                  "Держать форму и восстанавливаться после травм"]),
    ("режиссер", ["Придумывать идею и драматургию",
                  "Писать сценарий и раскадровку",
                  "Собирать команду, актёров и площадку",
                  "Следить за съёмочным планом и бюджетом",
                  "Монтировать и сдавать материал заказчику"]),
    ("сценарист", ["Придумывать идею и драматургию",
                   "Писать сценарий и раскадровку",
                   "Собирать команду, актёров и площадку",
                   "Следить за съёмочным планом и бюджетом",
                   "Монтировать и сдавать материал заказчику"]),
    ("продюсер", ["Придумывать идею и драматургию",
                  "Писать сценарий и раскадровку",
                  "Собирать команду, актёров и площадку",
                  "Следить за съёмочным планом и бюджетом",
                  "Монтировать и сдавать материал заказчику"]),
    ("главный редактор", ["Формировать план публикаций и тем",
                          "Распределять авторов и правки",
                          "Читать и утверждать материалы",
                          "Следить за стилем и стандартами",
                          "Отвечать за выпуск и сроки"]),
    ("редактор", ["Формировать план публикаций и тем",
                  "Распределять авторов и правки",
                  "Читать и утверждать материалы",
                  "Следить за стилем и стандартами",
                  "Отвечать за выпуск и сроки"]),
    ("костюмер", ["Вести учёт предметов и костюмов",
                  "Готовить экспонаты и реквизит",
                  "Следить за сохранностью и условиями",
                  "Организовывать выдачу и возврат",
                  "Помогать в подготовке выставок и съёмок"]),
    ("музейный смотритель", ["Вести учёт предметов и костюмов",
                             "Готовить экспонаты и реквизит",
                             "Следить за сохранностью и условиями",
                             "Организовывать выдачу и возврат",
                             "Помогать в подготовке выставок и съёмок"]),
    ("искусствовед", ["Вести учёт предметов и костюмов",
                      "Готовить экспонаты и реквизит",
                      "Следить за сохранностью и условиями",
                      "Организовывать выдачу и возврат",
                      "Помогать в подготовке выставок и съёмок"]),

    # --- Красота, спорт, сервис ---
    ("парикмахер", ["Принимать клиента и выяснять задачу",
                    "Подбирать услугу, материалы и варианты",
                    "Выполнять услугу и следить за деталями",
                    "Соблюдать санитарные нормы и стерильность",
                    "Поддерживать порядок на рабочем месте"]),
    ("барбер", ["Принимать клиента и выяснять задачу",
                "Подбирать услугу, материалы и варианты",
                "Выполнять услугу и следить за деталями",
                "Соблюдать санитарные нормы и стерильность",
                "Поддерживать порядок на рабочем месте"]),
    ("косметолог", ["Принимать клиента и выяснять задачу",
                    "Подбирать услугу, материалы и варианты",
                    "Выполнять услугу и следить за деталями",
                    "Соблюдать санитарные нормы и стерильность",
                    "Поддерживать порядок на рабочем месте"]),
    ("маникюр", ["Принимать клиента и выяснять задачу",
                 "Подбирать услугу, материалы и варианты",
                 "Выполнять услугу и следить за деталями",
                 "Соблюдать санитарные нормы и стерильность",
                 "Поддерживать порядок на рабочем месте"]),
    ("бровист", ["Принимать клиента и выяснять задачу",
                 "Подбирать услугу, материалы и варианты",
                 "Выполнять услугу и следить за деталями",
                 "Соблюдать санитарные нормы и стерильность",
                 "Поддерживать порядок на рабочем месте"]),
    ("визажист", ["Принимать клиента и выяснять задачу",
                  "Подбирать услугу, материалы и варианты",
                  "Выполнять услугу и следить за деталями",
                  "Соблюдать санитарные нормы и стерильность",
                  "Поддерживать порядок на рабочем месте"]),
    ("+тренер", ["Готовить программу тренировок",
                "Показывать технику и страховать",
                "Следить за нагрузкой и самочувствием",
                "Вести дневник результатов",
                "Держать дисциплину и мотивацию группы"]),
    ("инструктор", ["Готовить программу тренировок",
                    "Показывать технику и страховать",
                    "Следить за нагрузкой и самочувствием",
                    "Вести дневник результатов",
                    "Держать дисциплину и мотивацию группы"]),

    # --- Продажи, торговля, финансы, право ---
    ("бухгалтер", ["Проводить документы и сверять счета",
                   "Считать налоги и готовить декларации",
                   "Закрывать период и сдавать отчётность",
                   "Сверяться с контрагентами и банком",
                   "Отвечать на запросы проверяющих"]),
    ("аудитор", ["Проверять документы и находить расхождения",
                 "Тестировать операции и оценивать риски",
                 "Готовить отчёт и рекомендации",
                 "Обсуждать замечания с заказчиком",
                 "Следить за сроками и стандартами"]),
    ("экономист", ["Считать бюджет, план и факт",
                   "Моделировать сценарии и риски",
                   "Готовить пояснительные записки",
                   "Сверять данные с бухгалтерией и производством",
                   "Отслеживать отклонения и предлагать решения"]),
    ("финансовый контролер", ["Считать бюджет, план и факт",
                              "Моделировать сценарии и риски",
                              "Готовить пояснительные записки",
                              "Сверять данные с бухгалтерией и производством",
                              "Отслеживать отклонения и предлагать решения"]),
    ("юрист", ["Читать договоры и находить риски",
               "Готовить претензии, жалобы и исковые материалы",
               "Проверять документы на соответствие нормам",
               "Вести переписку с контрагентами и госорганами",
               "Сопровождать сделки и заседания"]),
    ("адвокат", ["Читать договоры и находить риски",
                 "Готовить претензии, жалобы и исковые материалы",
                 "Проверять документы на соответствие нормам",
                 "Вести переписку с контрагентами и госорганами",
                 "Сопровождать сделки и заседания"]),
    ("нотариус", ["Читать договоры и находить риски",
                  "Готовить претензии, жалобы и исковые материалы",
                  "Проверять документы на соответствие нормам",
                  "Вести переписку с контрагентами и госорганами",
                  "Сопровождать сделки и заседания"]),
    ("продавец", ["Выяснять запрос и подбирать товар",
                  "Показывать товар и объяснять отличия",
                  "Оформлять продажу и принимать оплату",
                  "Следить за выкладкой и остатками",
                  "Разбирать возвраты и жалобы"]),
    ("кассир", ["Принимать оплату и выдавать чеки",
                "Считать смену и сдавать выручку",
                "Проверять цены и маркировку",
                "Оформлять возвраты и обмены",
                "Следить за кассой и терминалами"]),
    ("менеджер по продажам", ["Искать и квалифицировать клиентов",
                              "Проводить переговоры и демо",
                              "Готовить коммерческие предложения",
                              "Вести сделку в CRM до оплаты",
                              "Держать отношения с текущими клиентами"]),
    ("торговый представитель", ["Объезжать точки по маршруту",
                                "Договариваться о заказах и выкладке",
                                "Следить за остатками и сроками",
                                "Собирать оплату и документы",
                                "Отчитываться по визитам и продажам"]),
    ("мерчандайзер", ["Выкладывать товар по планограмме",
                      "Следить за ценниками и остатками",
                      "Пополнять полки и проверять сроки",
                      "Отчитываться по выкладке и фото",
                      "Общаться с администрацией точек"]),
    ("приемщик товаров", ["Принимать товар и проверять накладные",
                          "Сверять количество, качество и сроки",
                          "Размещать товар и вести учёт",
                          "Оформлять расхождения и возвраты",
                          "Следить за порядком в зоне приёмки"]),
    ("сотрудник пункта выдачи заказов", ["Принимать и выдавать заказы",
                                         "Проверять документы и коды",
                                         "Сортировать посылки и следить за полками",
                                         "Оформлять возвраты и претензии",
                                         "Отчитываться по смене"]),
    ("товаровед", ["Проверять качество и количество товара",
                   "Следить за сроками и условиями хранения",
                   "Оформлять документы приёмки и списания",
                   "Контролировать остатки и заказы",
                   "Разбирать претензии поставщиков"]),
    ("агент по недвижимости", ["Искать объекты и проверять документы",
                               "Показывать квартиры и офисы клиентам",
                               "Готовить объявления и презентации",
                               "Проводить переговоры о цене",
                               "Сопровождать сделку и оформление"]),
    ("медицинский представитель", ["Встречаться с врачами и фармацевтами",
                                   "Рассказывать о препаратах и исследованиях",
                                   "Раздавать материалы и собирать отзывы",
                                   "Выполнять план визитов",
                                   "Отчитываться в CRM"]),
    ("супервайзер", ["Проверять работу точек и смен",
                     "Ставить задачи сотрудникам на день",
                     "Следить за стандартами и выкладкой",
                     "Разбирать смены и отчитываться",
                     "Решать конфликты на месте"]),

    # --- Логистика и транспорт ---
    ("водитель", ["Проходить предрейсовый осмотр и проверять машину",
                  "Вести машину по маршруту и расписанию",
                  "Оформлять путевые листы и документы",
                  "Следить за топливом, ТО и чистотой",
                  "Сообщать о поломках и задержках"]),
    ("курьер", ["Получать заказы и проверять адреса",
                "Строить маршрут и соблюдать сроки",
                "Передавать заказ и получать подтверждение",
                "Оформлять документы и оплату",
                "Сообщать о проблемах на маршруте"]),
    ("кладовщик", ["Принимать товар и проверять накладные",
                   "Размещать товар и вести адресное хранение",
                   "Собирать заказы и отгружать",
                   "Проводить инвентаризацию и вести учёт остатков",
                   "Следить за порядком и техникой безопасности"]),
    ("грузчик", ["Разгружать и загружать товар",
                 "Укладывать и крепить груз",
                 "Перемещать товар по складу",
                 "Соблюдать нормы подъёма и безопасности",
                 "Помогать с инвентаризацией"]),
    ("комплектовщик", ["Читать задания на сборку заказов",
                       "Находить и отбирать товар по ячейкам",
                       "Упаковывать и маркировать заказы",
                       "Проверять состав и количество",
                       "Передавать заказы на отгрузку"]),
    ("диспетчер", ["Принимать заявки и распределять их",
                   "Вести график и контролировать выход техники",
                   "Отслеживать рейсы и сроки",
                   "Сообщать о задержках и авариях",
                   "Вести журнал и отчётность"]),
    ("+машинист", ["Готовить технику к работе и проходить осмотр",
                  "Управлять машиной или установкой по регламенту",
                  "Следить за показаниями и нагрузкой",
                  "Вести сменный журнал",
                  "Останавливать работу при неисправностях"]),
    ("оператор аттракциона", ["Проверять крепления и работу механизмов перед сменой",
                              "Инструктировать посетителей и следить за правилами",
                              "Запускать и останавливать аттракцион",
                              "Реагировать на остановки и нештатные ситуации",
                              "Сдавать смену и вести журнал"]),
    ("почт", ["Принимать и сортировать почту",
              "Разносить отправления по адресам",
              "Оформлять доставку и вручение",
              "Вести учёт и отчётность",
              "Общаться с получателями и решать проблемы"]),
    ("экспедитор", ["Организовывать отгрузку и доставку",
                    "Следить за сроками и маршрутом",
                    "Оформлять документы на груз",
                    "Согласовывать перевозчиков и склады",
                    "Отчитываться по доставке"]),

    # --- Строительство, производство, ремонт ---
    ("сварщик", ["Читать чертёж и готовить детали",
                 "Выставлять и прихватывать элементы",
                 "Варить швы и проверять качество",
                 "Следить за режимом и расходом материалов",
                 "Соблюдать технику безопасности"]),
    ("+электрик", ["Читать схемы и находить неисправность",
                  "Монтировать и подключать оборудование",
                  "Проверять изоляцию и заземление",
                  "Вести журнал работ и заявок",
                  "Соблюдать правила электробезопасности"]),
    ("сантехник", ["Читать схемы трубопроводов и приборов",
                   "Находить утечки и засоры",
                   "Монтировать и ремонтировать трубы и сантехнику",
                   "Проверять давление и герметичность",
                   "Оформлять заявки и объяснять объём работ"]),
    ("слесарь", ["Читать чертежи и техническую документацию",
                 "Разбирать, ремонтировать и собирать узлы",
                 "Подгонять детали и проверять зазоры",
                 "Вести журнал работ и заявок",
                 "Соблюдать технику безопасности"]),
    ("токарь", ["Читать чертёж и выбирать режимы обработки",
                "Настраивать станок и устанавливать заготовку",
                "Точить детали по размерам и допускам",
                "Контролировать размеры измерительным инструментом",
                "Следить за исправностью станка"]),
    ("фрезеровщик", ["Читать чертёж и выбирать режимы обработки",
                     "Настраивать станок и устанавливать заготовку",
                     "Фрезеровать детали по размерам и допускам",
                     "Контролировать размеры измерительным инструментом",
                     "Следить за исправностью станка"]),
    ("каменщик", ["Читать чертёж и размечать кладку",
                  "Готовить раствор и материалы",
                  "Выкладывать стены и перегородки",
                  "Проверять ровность и размеры",
                  "Соблюдать технику безопасности"]),
    ("маляр", ["Готовить поверхность и защищать соседние зоны",
               "Подбирать краску и грунт",
               "Наносить покрытие и следить за слоями",
               "Проверять качество и устранять дефекты",
               "Убирать за собой и сдавать работу"]),
    ("монтажник", ["Читать чертёж и готовить крепления",
                   "Собирать и устанавливать конструкции",
                   "Выверять положение и крепить",
                   "Проверять качество и безопасность",
                   "Соблюдать технику безопасности"]),
    ("машинист крана", ["Проверять кран и грузозахватные приспособления",
                        "Поднимать и перемещать грузы по команде",
                        "Следить за сигналами и зоной работы",
                        "Вести журнал и сообщать о неисправностях",
                        "Соблюдать правила безопасности"]),
    ("прораб", ["Читать проект и разбивать фронт работ",
                "Контролировать объёмы, сроки и качество",
                "Организовывать бригады, технику и материалы",
                "Проверять исполнительную документацию и акты",
                "Следить за охраной труда на площадке"]),
    ("+геодезист", ["Выполнять съёмку и разбивку на местности",
                   "Работать с тахеометром и нивелиром",
                   "Считать координаты и высоты",
                   "Готовить планы и отчёты",
                   "Проверять точность измерений"]),
    ("швея", ["Читать лекала и техзадание",
              "Раскраивать и стачивать детали",
              "Проверять швы и размеры",
              "Следить за сроком и качеством",
              "Обслуживать оборудование"]),
    ("портной", ["Читать лекала и техзадание",
                 "Раскраивать и стачивать детали",
                 "Проверять швы и размеры",
                 "Следить за сроком и качеством",
                 "Обслуживать оборудование"]),
    ("оператор производственной линии", ["Запускать и останавливать линию",
                                         "Следить за параметрами и качеством",
                                         "Подгружать сырьё и упаковку",
                                         "Записывать смену и сообщать о неисправностях",
                                         "Соблюдать технику безопасности"]),
    ("оператор станков с чпу", ["Читать программу и чертёж",
                                "Настраивать станок и устанавливать заготовку",
                                "Запускать обработку и следить за процессом",
                                "Контролировать размеры и качество",
                                "Устранять сбои и менять инструмент"]),
    ("оператор станка", ["Читать программу и чертёж",
                         "Настраивать станок и устанавливать заготовку",
                         "Запускать обработку и следить за процессом",
                         "Контролировать размеры и качество",
                         "Устранять сбои и менять инструмент"]),
    ("мастер по ремонту", ["Принимать заявку и уточнять неисправность",
                           "Диагностировать и согласовывать объём работ",
                           "Ремонтировать и проверять результат",
                           "Объяснять клиенту причину и сроки",
                           "Вести заказ и документы"]),
    ("мастер-приёмщик", ["Принимать машину и фиксировать жалобы",
                         "Согласовывать объём работ и сроки",
                         "Следить за загрузкой постов",
                         "Объяснять клиенту результат",
                         "Оформлять заказ-наряд и гарантию"]),
    ("механик", ["Диагностировать и ремонтировать технику",
                 "Проводить техническое обслуживание",
                 "Вести журнал работ и заявок",
                 "Заказывать запчасти и расходники",
                 "Соблюдать технику безопасности"]),
    ("автомеханик", ["Диагностировать и ремонтировать технику",
                     "Проводить техническое обслуживание",
                     "Вести журнал работ и заявок",
                     "Заказывать запчасти и расходники",
                     "Соблюдать технику безопасности"]),
    ("наладчик", ["Настраивать оборудование после установки",
                  "Проверять режимы и точность",
                  "Устранять сбои и регулировать узлы",
                  "Вести журнал и обучать операторов",
                  "Следить за техникой безопасности"]),
    ("инженер", ["Читать чертежи и техническую документацию",
                 "Считать нагрузки, допуски и запас прочности",
                 "Вести документацию на изделие и изменения",
                 "Контролировать качество на этапе производства",
                 "Разбирать претензии и находить причину отказа"]),
    ("+технолог", ["Разрабатывать и пересматривать технологические процессы",
                  "Внедрять новое оборудование и оснастку",
                  "Разбирать причины брака и менять технологию",
                  "Готовить технологическую документацию",
                  "Обучать мастеров и рабочих новым операциям"]),
    ("+техник", ["Работать с приборами и оборудованием по методике",
                "Вести измерения и записи",
                "Готовить образцы и материалы",
                "Следить за исправностью и сроками",
                "Оформлять результаты и отчёты"]),

    # --- Рабочие профессии: строительство, цех, ремонт, полиграфия ---
    ("архитектор", ["Собирать требования и условия площадки",
                    "Проектировать объём, планировку и фасады",
                    "Готовить чертежи и спецификации",
                    "Согласовывать проект с заказчиком и экспертизой",
                    "Сопровождать стройку и авторский надзор"]),
    ("шахтер", ["Проходить инструктаж и проверять снаряжение",
                "Выполнять горные работы по заданию",
                "Крепить выработки и следить за кровлей",
                "Соблюдать газовый режим и технику безопасности",
                "Сдавать смену и сообщать о неисправностях"]),
    ("взрывник", ["Готовить заряд и проверять средства взрывания",
                  "Ограждать опасную зону и подавать сигналы",
                  "Проводить взрыв и осматривать забой",
                  "Вести журнал и учитывать взрывчатые материалы",
                  "Соблюдать правила безопасности"]),
    ("дробильщик", ["Загружать сырьё и следить за режимом дробления",
                    "Проверять крупность и качество продукта",
                    "Следить за исправностью механизмов",
                    "Вести журнал и сообщать о неполадках",
                    "Соблюдать технику безопасности"]),
    ("монтер пути", ["Осматривать и проверять состояние пути",
                     "Менять шпалы, рельсы и крепления",
                     "Выправлять путь по уровню и шаблону",
                     "Ограждать место работ и подавать сигналы",
                     "Соблюдать технику безопасности"]),
    ("промышленный альпинист", ["Осматривать объект и готовить снаряжение",
                                "Страховать и проверять узлы",
                                "Выполнять работы на высоте по заданию",
                                "Соблюдать зоны безопасности внизу",
                                "Сдавать результат и убирать снаряжение"]),
    ("печатник", ["Готовить машину и краску к тиражу",
                  "Проверять цветопробу и совмещение",
                  "Печатать тираж и следить за качеством",
                  "Устранять дефекты и регулировать машину",
                  "Сдавать тираж и вести журнал"]),
    ("столяр", ["Читать чертёж и подбирать материалы",
                "Размечать, пилить и строгать детали",
                "Собирать изделие и проверять размеры",
                "Шлифовать и подгонять под чистовую отделку",
                "Следить за исправностью инструмента"]),
    ("плотник", ["Читать чертёж и подбирать материалы",
                 "Размечать, пилить и строгать детали",
                 "Собирать изделие и проверять размеры",
                 "Шлифовать и подгонять под чистовую отделку",
                 "Следить за исправностью инструмента"]),
    ("отделочник", ["Готовить основание и защищать соседние зоны",
                    "Наносить покрытие и выравнивать поверхность",
                    "Следить за качеством и толщиной слоя",
                    "Устранять дефекты и сдавать работу",
                    "Убирать за собой"]),
    ("штукатур", ["Готовить поверхность и раствор",
                  "Наносить и выравнивать штукатурку",
                  "Проверять ровность правилом и уровнем",
                  "Устранять дефекты и затирать",
                  "Убирать за собой"]),
    ("плиточник", ["Готовить основание и разметку",
                   "Резать и укладывать плитку",
                   "Следить за швами и ровностью",
                   "Затирать швы и устранять дефекты",
                   "Убирать за собой"]),
    ("кровельщик", ["Готовить основание и подъём материалов",
                    "Укладывать кровлю и крепить элементы",
                    "Герметизировать примыкания и стоки",
                    "Проверять протечки и устранять дефекты",
                    "Соблюдать технику безопасности"]),
    ("стропальщик", ["Проверять груз и стропы",
                     "Вязать и зацеплять груз по схеме",
                     "Подавать сигналы крановщику",
                     "Следить за зоной и безопасностью",
                     "Сдавать груз и убирать приспособления"]),
    ("такелажник", ["Проверять груз и стропы",
                    "Вязать и зацеплять груз по схеме",
                    "Подавать сигналы крановщику",
                    "Следить за зоной и безопасностью",
                    "Сдавать груз и убирать приспособления"]),
    ("сборщик", ["Собирать узлы и изделия по инструкции",
                 "Проверять комплектацию и крепёж",
                 "Проводить контрольные проверки",
                 "Маркировать и учитывать изделия",
                 "Соблюдать техпроцесс и безопасность"]),
    ("формовщик", ["Готовить форму и материалы",
                   "Заполнять форму и уплотнять смесь",
                   "Снимать и обрабатывать изделие",
                   "Проверять размеры и качество",
                   "Следить за исправностью оборудования"]),
    ("литейщик", ["Готовить форму и шихту",
                  "Заполнять форму и уплотнять смесь",
                  "Снимать и обрабатывать изделие",
                  "Проверять размеры и качество",
                  "Следить за исправностью оборудования"]),
    ("плавильщик", ["Загружать шихту и вести плавку",
                    "Следить за температурой и составом",
                    "Выпускать металл и вести журнал",
                    "Соблюдать технику безопасности и защиту",
                    "Сообщать о неисправностях"]),
    ("термист", ["Загружать детали и вести нагрев по режиму",
                 "Следить за температурой и временем выдержки",
                 "Контролировать твёрдость и структуру",
                 "Вести журнал и сообщать о неполадках",
                 "Соблюдать технику безопасности"]),
    ("аппаратчик", ["Вести процесс по регламенту",
                    "Следить за параметрами и показаниями приборов",
                    "Отбирать пробы и проверять качество",
                    "Вести журнал и сообщать о неисправностях",
                    "Соблюдать технику безопасности"]),
    ("гальваник", ["Готовить ванны и растворы",
                   "Завешивать детали и вести процесс",
                   "Следить за толщиной покрытия",
                   "Вести журнал и сообщать о неполадках",
                   "Соблюдать технику безопасности"]),
    ("шлифовщик", ["Читать чертёж и выбирать режим",
                   "Устанавливать заготовку и править круг",
                   "Шлифовать детали по размерам",
                   "Контролировать размеры и шероховатость",
                   "Следить за исправностью станка"]),
    ("штамповщик", ["Настраивать штамп и подачу материала",
                    "Штамповать детали по чертежу",
                    "Контролировать размеры и заусенцы",
                    "Следить за исправностью пресса",
                    "Соблюдать технику безопасности"]),
    ("сверловщик", ["Читать чертёж и размечать отверстия",
                    "Настраивать станок и сверлить по размерам",
                    "Контролировать диаметр и глубину",
                    "Менять инструмент и следить за охлаждением",
                    "Соблюдать технику безопасности"]),
    ("разметчик", ["Читать чертёж и выбирать базу",
                   "Размечать детали и наносить риски",
                   "Проверять размеры и допуски",
                   "Готовить детали к обработке",
                   "Следить за инструментом"]),
    ("резчик", ["Читать задание и подбирать режим резки",
                "Размечать и резать материал по размерам",
                "Контролировать качество кромки",
                "Вести учёт раскроя и отходов",
                "Следить за исправностью оборудования"]),
    ("электромонтёр", ["Читать схемы и находить неисправность",
                       "Монтировать и подключать оборудование",
                       "Проверять изоляцию и заземление",
                       "Вести журнал работ и заявок",
                       "Соблюдать правила электробезопасности"]),
    ("кабельщик", ["Прокладывать кабель и крепить трассы",
                   "Монтировать муфты и оконечные устройства",
                   "Проверять изоляцию и маркировку",
                   "Вести журнал работ",
                   "Соблюдать технику безопасности"]),
    ("установщик", ["Готовить место и крепёж",
                    "Монтировать оборудование по инструкции",
                    "Проверять работу и настройки",
                    "Объяснять заказчику пользование",
                    "Убирать за собой и сдавать работу"]),
    ("автомойщик", ["Принимать машину и уточнять услугу",
                    "Мыть кузов, салон и стёкла",
                    "Следить за расходом химии и воды",
                    "Проверять качество и устранять замечания",
                    "Соблюдать технику безопасности"]),
    ("автоэксперт", ["Осматривать автомобиль и фиксировать повреждения",
                     "Проверять документы и историю",
                     "Считать стоимость ремонта и ущерба",
                     "Готовить отчёт и заключение",
                     "Консультировать клиента"]),
    ("метролог", ["Проверять средства измерений по графику",
                  "Оформлять поверку и калибровку",
                  "Вести реестр приборов",
                  "Разбирать расхождения измерений",
                  "Следить за документами и сроками"]),
    ("специалист по планированию производства", ["Составлять график выпуска и загрузки",
                                                 "Сводить заявки, мощности и сроки",
                                                 "Контролировать выполнение плана",
                                                 "Сообщать о срывах и предлагать решения",
                                                 "Вести отчётность по загрузке"]),
    ("специалист по сертификации", ["Готовить документы на сертификацию",
                                    "Проверять продукцию и производство требованиям",
                                    "Взаимодействовать с органами и лабораториями",
                                    "Вести реестр сертификатов и сроков",
                                    "Отвечать на запросы и проверки"]),
    ("оператор", ["Работать на закреплённом оборудовании по регламенту",
                  "Следить за показаниями и параметрами процесса",
                  "Запускать, останавливать и переключать режимы",
                  "Записывать смену и сообщать о неисправностях",
                  "Соблюдать технику безопасности"]),
    ("мастер по ", ["Принимать заявку и уточнять неисправность",
                    "Диагностировать и согласовывать объём работ",
                    "Ремонтировать и проверять результат",
                    "Объяснять клиенту причину и сроки",
                    "Вести заказ и документы"]),
    ("мастер производства", ["Выдавать сменное задание и распределять людей",
                             "Контролировать ход работ и выполнение плана",
                             "Решать проблемы на месте и эскалировать сложное",
                             "Проверять безопасность и порядок на участке",
                             "Сдавать смену и вести отчётность"]),

    # --- Общие роли: сюда попадают, если ничего узкого не нашли ---
    ("секретарь", ["Вести календарь и встречи руководителя",
                   "Организовывать совещания и протоколы",
                   "Готовить документы и поручения",
                   "Следить за сроками и напоминать",
                   "Встречать гостей и организовывать поездки"]),
    ("hr-директор", ["Закрывать вакансии и вести подбор",
                     "Вести кадровый учёт и документы",
                     "Считать премии и льготы",
                     "Проводить обучение, оценку и адаптацию",
                     "Решать конфликты и отвечать на обращения сотрудников"]),
    ("hrd", ["Закрывать вакансии и вести подбор",
             "Вести кадровый учёт и документы",
             "Считать премии и льготы",
             "Проводить обучение, оценку и адаптацию",
             "Решать конфликты и отвечать на обращения сотрудников"]),
    ("обучению и развитию", ["Закрывать вакансии и вести подбор",
                             "Вести кадровый учёт и документы",
                             "Считать премии и льготы",
                             "Проводить обучение, оценку и адаптацию",
                             "Решать конфликты и отвечать на обращения сотрудников"]),
    ("логист", ["Планировать маршруты и загрузку",
                "Отслеживать отправки и сроки",
                "Согласовывать документы с перевозчиками",
                "Разбирать задержки и находить причину",
                "Считать стоимость доставки и оптимизировать"]),
    ("складской менеджер", ["Организовывать приёмку, хранение и отгрузку",
                            "Контролировать остатки и инвентаризации",
                            "Руководить сменами кладовщиков и грузчиков",
                            "Следить за техникой и безопасностью на складе",
                            "Согласовывать поставки и отгрузки с перевозчиками"]),
    ("управляющий складом", ["Организовывать приёмку, хранение и отгрузку",
                             "Контролировать остатки и инвентаризации",
                             "Руководить сменами кладовщиков и грузчиков",
                             "Следить за техникой и безопасностью на складе",
                             "Согласовывать поставки и отгрузки с перевозчиками"]),
    ("таможенный", ["Готовить декларации и документы",
                    "Проверять коды и пошлины",
                    "Согласовывать с таможней и брокерами",
                    "Следить за сроками выпуска",
                    "Отчитываться по операциям"]),
    ("пилот", ["Проходить медкомиссию и подготовку",
               "Проверять самолёт перед вылетом",
               "Вести самолёт по маршруту и следить за погодой",
               "Взаимодействовать с диспетчерами",
               "Заполнять документацию и отчёты"]),
    ("бортпроводник", ["Готовить салон к рейсу",
                       "Встречать пассажиров и проверять безопасность",
                       "Обслуживать пассажиров в полёте",
                       "Действовать по инструкции при аварии",
                       "Заполнять отчёты по рейсу"]),
    ("проводник", ["Проверять билеты и документы",
                   "Готовить вагон и места к посадке",
                   "Обслуживать пассажиров в пути",
                   "Следить за порядком и безопасностью",
                   "Сдавать вагон и отчётность"]),
    ("таксист", ["Принимать заказы и строить маршрут",
                 "Вести машину и соблюдать ПДД",
                 "Общаться с пассажирами и принимать оплату",
                 "Следить за чистотой и исправностью машины",
                 "Отчитываться по смене"]),
    ("риелтор", ["Искать объекты и проверять документы",
                 "Показывать квартиры и офисы клиентам",
                 "Готовить объявления и презентации",
                 "Проводить переговоры о цене",
                 "Сопровождать сделку и оформление"]),
    ("сиделка", ["Помогать в быту и гигиене",
                 "Следить за приёмом лекарств и самочувствием",
                 "Готовить еду и поддерживать порядок",
                 "Общаться и поддерживать человека",
                 "Сообщать родственникам и врачам о состоянии"]),
    ("уход на дому", ["Помогать в быту и гигиене",
                      "Следить за приёмом лекарств и самочувствием",
                      "Готовить еду и поддерживать порядок",
                      "Общаться и поддерживать человека",
                      "Сообщать родственникам и врачам о состоянии"]),
    ("фандрайзер", ["Искать доноров и партнёров",
                    "Готовить заявки на гранты и обращения",
                    "Проводить встречи и переговоры",
                    "Вести отчётность по сборам",
                    "Благодарить и удерживать жертвователей"]),
    ("священнослужитель", ["Проводить богослужения и обряды",
                           "Наставлять и беседовать с людьми",
                           "Организовывать приходскую жизнь",
                           "Посещать больных и нуждающихся",
                           "Вести документы и отчётность"]),
    ("мойщик посуды", ["Принимать посуду и сортировать",
                       "Мыть и дезинфицировать",
                       "Сушить и раскладывать по местам",
                       "Следить за чистотой зоны",
                       "Сообщать о поломках"]),
    ("мясник", ["Принимать и разделывать сырьё",
                "Обваливать и нарезать по заданию",
                "Следить за свежестью и хранением",
                "Соблюдать санитарные нормы",
                "Вести учёт выхода и отходов"]),
    ("боец скота", ["Принимать и разделывать сырьё",
                    "Обваливать и нарезать по заданию",
                    "Следить за свежестью и хранением",
                    "Соблюдать санитарные нормы",
                    "Вести учёт выхода и отходов"]),
    ("пиццамейкер", ["Готовить тесто и заготовки",
                     "Собирать пиццу по рецептуре",
                     "Выпекать и следить за временем",
                     "Соблюдать санитарные нормы",
                     "Поддерживать чистоту"]),
    ("кальянный", ["Готовить кальян и менять угли",
                   "Общаться с гостями и принимать заказы",
                   "Следить за безопасностью и чистотой",
                   "Вести учёт расходников",
                   "Отчитываться по смене"]),
    ("раздатчик", ["Выдавать блюда по меню",
                   "Следить за порциями и температурой",
                   "Пополнять витрину и подносы",
                   "Соблюдать санитарные нормы",
                   "Поддерживать чистоту"]),
    ("картограф", ["Собирать исходные данные и съёмки",
                   "Строить карты и планы",
                   "Проверять координаты и условные знаки",
                   "Готовить отчёты и описания",
                   "Обновлять данные по изменениям"]),
    ("+менеджер", ["Ставить задачи и контролировать сроки",
                  "Собирать отчётность и считать результат команды",
                  "Проводить встречи и согласовывать приоритеты",
                  "Нанимать и адаптировать новых сотрудников",
                  "Разбирать конфликты и эскалации"]),

    # --- Сельское хозяйство ---
    ("агроном", ["Планировать сезонные работы и посевы",
                 "Следить за состоянием почвы и растений",
                 "Рассчитывать удобрения и средства защиты",
                 "Вести наблюдения и замеры",
                 "Оценивать урожай и планировать следующий сезон"]),
    ("зоотехник", ["Составлять рационы и следить за здоровьем животных",
                   "Вести учёт привесов и продуктивности",
                   "Организовывать осеменение и отёл",
                   "Следить за ветеринарными требованиями",
                   "Планировать заготовку кормов"]),
    ("егерь", ["Следить за животными и угодьями",
               "Проводить учёт и патрулирование",
               "Контролировать правила охоты",
               "Вести документацию и отчёты",
               "Помогать с биотехническими работами"]),
    ("садовник", ["Ухаживать за растениями и газонами",
                  "Поливать, подрезать и удобрять",
                  "Следить за сезонными работами",
                  "Убирать территорию и поддерживать порядок",
                  "Обслуживать инвентарь"]),
    ("механизатор", ["Готовить технику и проходить осмотр",
                     "Выполнять полевые работы по графику",
                     "Следить за расходом ГСМ и режимом",
                     "Устранять мелкие неисправности",
                     "Вести журнал работ"]),

    # --- Охрана, силовые структуры, безопасность ---
    ("телохранитель", ["Сопровождать клиента и оценивать обстановку",
                       "Проверять маршруты, входы и контакты",
                       "Реагировать на угрозы и конфликты",
                       "Вести наблюдение и докладывать",
                       "Соблюдать регламент и закон"]),
    ("охранник", ["Проверять пропуска и доступ",
                  "Обходить объект и вести журнал",
                  "Реагировать на сигналы и происшествия",
                  "Контролировать камеры и ворота",
                  "Соблюдать регламент и инструкции"]),
    ("начальник службы безопасности", ["Организовывать охрану и пропускной режим",
                                       "Разрабатывать инструкции и планы",
                                       "Руководить сменами и подрядчиками",
                                       "Разбирать происшествия и проверять объекты",
                                       "Взаимодействовать с полицией и заказчиком"]),
    ("специалист службы безопасности", ["Проверять пропуска и доступ",
                                        "Обходить объект и вести журнал",
                                        "Реагировать на сигналы и происшествия",
                                        "Контролировать камеры и ворота",
                                        "Соблюдать регламент и инструкции"]),
    ("пожарный", ["Проверять пожарную технику и гидранты",
                  "Выезжать на вызовы и тушить пожары",
                  "Спасать людей и эвакуировать",
                  "Проводить профилактику и инструктажи",
                  "Вести документацию и нести службу"]),
    ("спасатель", ["Проверять снаряжение и технику",
                   "Выезжать на вызовы и проводить поиск",
                   "Эвакуировать людей и оказывать помощь",
                   "Работать в завалах, на воде и в горах",
                   "Вести документацию и дежурить"]),
    ("следователь", ["Принимать заявление и проверять материалы",
                     "Проводить осмотр, обыск и допрос",
                     "Назначать экспертизы и собирать доказательства",
                     "Готовить постановления и обвинение",
                     "Передавать дело в суд"]),
    ("полицейский", ["Проверять документы и пресекать нарушения",
                     "Выезжать на вызовы и охранять порядок",
                     "Составлять протоколы и рапорты",
                     "Работать с обращениями граждан",
                     "Соблюдать регламент и закон"]),
    ("инспектор дпс", ["Проверять документы и пресекать нарушения",
                       "Выезжать на вызовы и охранять порядок",
                       "Составлять протоколы и рапорты",
                       "Работать с обращениями граждан",
                       "Соблюдать регламент и закон"]),
    ("военнослужащий", ["Выполнять приказы и нести службу",
                        "Соблюдать устав и распорядок",
                        "Поддерживать технику и оружие в готовности",
                        "Участвовать в учениях и дежурствах",
                        "Вести документацию подразделения"]),
    ("оперативный уполномоченный", ["Принимать заявление и проверять материалы",
                                    "Проводить осмотр, обыск и допрос",
                                    "Назначать экспертизы и собирать доказательства",
                                    "Готовить постановления и обвинение",
                                    "Передавать дело в суд"]),
    ("дознаватель", ["Принимать заявление и проверять материалы",
                     "Проводить осмотр, обыск и допрос",
                     "Назначать экспертизы и собирать доказательства",
                     "Готовить постановления и обвинение",
                     "Передавать дело в суд"]),
    ("судебный пристав", ["Принимать исполнительные документы",
                          "Уведомлять стороны и вести дело",
                          "Разыскивать должников и имущество",
                          "Обеспечивать порядок в суде",
                          "Составлять акты и отчёты"]),
    ("специалист фнс", ["Проверять декларации и документы",
                        "Проводить камеральные и выездные проверки",
                        "Консультировать налогоплательщиков",
                        "Оформлять решения и требования",
                        "Вести учёт и отчётность"]),

    # --- Социальная сфера ---
    ("социальный работник", ["Принимать обращения и выяснять ситуацию",
                             "Выезжать на дом и оценивать условия",
                             "Оформлять документы и заявления",
                             "Вести учёт обращений и отчётность",
                             "Координировать помощь с другими службами"]),
    # --- Кулинария и ресторан ---
    ("повар", ["Готовить блюда по технологическим картам",
               "Следить за качеством и свежестью продуктов",
               "Соблюдать санитарные нормы и технику безопасности",
               "Вести заготовки и контролировать расход",
               "Поддерживать чистоту рабочего места"]),
    ("кондитер", ["Готовить тесто, кремы и начинки по рецептуре",
                  "Оформлять и украшать изделия",
                  "Следить за качеством и свежестью продуктов",
                  "Соблюдать санитарные нормы и технику безопасности",
                  "Поддерживать чистоту рабочего места"]),
    ("пекарь", ["Готовить тесто и закваски по рецептуре",
                "Выпекать изделия и следить за режимом",
                "Проверять качество и выход",
                "Следить за свежестью и хранением",
                "Поддерживать чистоту рабочего места"]),
    ("бармен", ["Готовить напитки и коктейли по рецептуре",
                "Общаться с гостями и принимать заказы",
                "Следить за баром и остатками",
                "Соблюдать санитарные нормы",
                "Отчитываться по смене"]),
    ("официант", ["Встречать гостей и принимать заказ",
                  "Подавать блюда и напитки",
                  "Следить за чистотой и сервировкой",
                  "Работать с кассой и оплатой",
                  "Разбирать просьбы и жалобы"]),
    ("шеф-повар", ["Составлять меню и техкарты",
                   "Организовывать работу кухни и смен",
                   "Контролировать качество и выход блюд",
                   "Считать себестоимость и заказывать продукты",
                   "Обучать поваров и следить за санитарией"]),
    ("су-шеф", ["Организовывать работу смены кухни",
                "Контролировать заготовки и заказы",
                "Следить за качеством и подачей",
                "Обучать поваров",
                "Замещать шеф-повара"]),
    ("хостес", ["Встречать гостей и вести рассадку",
                "Принимать брони и звонки",
                "Координировать официантов и зал",
                "Решать запросы гостей",
                "Вести журнал броней"]),
    ("сомелье", ["Консультировать по винной карте",
                 "Подбирать вино под блюда",
                 "Вести запас и следить за условиями хранения",
                 "Проводить дегустации и обучение персонала",
                 "Следить за ценами и поставщиками"]),

    # --- Туризм и сфера услуг ---
    ("горничная", ["Убирать номера и менять бельё",
                   "Проверять комплектацию и исправность",
                   "Сообщать о поломках и забытых вещах",
                   "Соблюдать санитарные нормы",
                   "Отчитываться по смене"]),
    ("дворецкий", ["Убирать номера и менять бельё",
                   "Проверять комплектацию и исправность",
                   "Сообщать о поломках и забытых вещах",
                   "Соблюдать санитарные нормы",
                   "Отчитываться по смене"]),
    ("портье", ["Встречать гостей и оформлять заселение",
                "Принимать брони и вести учёт",
                "Отвечать на вопросы и решать просьбы",
                "Работать с кассой и документами",
                "Координировать с другими службами"]),
    ("консьерж", ["Встречать гостей и оформлять заселение",
                  "Принимать брони и вести учёт",
                  "Отвечать на вопросы и решать просьбы",
                  "Работать с кассой и документами",
                  "Координировать с другими службами"]),
    ("экскурсовод", ["Готовить маршрут и рассказ",
                     "Проводить экскурсии и отвечать на вопросы",
                     "Следить за безопасностью группы",
                     "Оформлять билеты и документы",
                     "Собирать обратную связь"]),
    ("уборщик", ["Убирать помещения по графику",
                 "Мыть полы, окна и поверхности",
                 "Следить за расходом средств и инвентаря",
                 "Сообщать о поломках и нехватке расходников",
                 "Соблюдать технику безопасности"]),
    ("дворник", ["Убирать территорию и подъезды",
                 "Чистить снег и наледь",
                 "Следить за контейнерами и порядком",
                 "Сообщать о поломках и ямах",
                 "Соблюдать технику безопасности"]),
    ("разнорабочий", ["Выполнять подсобные работы на участке",
                      "Переносить материалы и убирать место",
                      "Помогать рабочим и водителям",
                      "Соблюдать технику безопасности",
                      "Следовать указаниям мастера"]),
    ("флорист", ["Принимать заказы и подбирать букеты",
                 "Следить за свежестью и уходом за цветами",
                 "Оформлять заказы и доставку",
                 "Вести учёт остатков",
                 "Поддерживать чистоту и порядок"]),
    ("выгульщик собак", ["Забирать собак и выводить на прогулку",
                         "Следить за поведением и безопасностью",
                         "Кормить и убирать за животными",
                         "Сообщать хозяину о состоянии",
                         "Соблюдать график и маршрут"]),
    ("тайный покупатель", ["Проходить сценарий проверки",
                           "Фиксировать нарушения и время обслуживания",
                           "Заполнять чек-лист и отчёт",
                           "Передавать фото и доказательства",
                           "Соблюдать конфиденциальность"]),
    ("билетер", ["Проверять билеты и пропускать зрителей",
                 "Консультировать по местам и проходу",
                 "Следить за порядком в зале",
                 "Сообщать о нарушениях",
                 "Работать с очередью"]),
    ("гардеробщик", ["Принимать и выдавать одежду по номеркам",
                     "Следить за порядком на вешалках",
                     "Отвечать на вопросы гостей",
                     "Сообщать о забытых вещах",
                     "Поддерживать чистоту"]),
    ("кастелян", ["Вести учёт белья и спецодежды",
                  "Выдавать и принимать бельё",
                  "Следить за стиркой и ремонтом",
                  "Проверять сроки и замену",
                  "Отчитываться по остаткам"]),
    ("оператор химчистки", ["Принимать вещи и проверять загрязнения",
                            "Подбирать режим чистки и материалы",
                            "Выполнять чистку и проверять результат",
                            "Оформлять заказы и сроки",
                            "Следить за оборудованием и безопасностью"]),
    ("киномеханик", ["Проверять проектор и звук перед сеансом",
                     "Запускать показ и следить за качеством",
                     "Устранять сбои",
                     "Вести журнал сеансов",
                     "Соблюдать технику безопасности"]),
    ("бальзамировщик", ["Готовить помещение и инструменты",
                        "Выполнять работу по регламенту",
                        "Следить за санитарными нормами",
                        "Оформлять документы",
                        "Общаться с родственниками тактично"]),
    ("работник похоронного бюро", ["Принимать заказ и согласовывать услуги",
                                   "Оформлять документы и смету",
                                   "Организовывать перевозку и церемонию",
                                   "Координировать с кладбищем и крематорием",
                                   "Поддерживать родственников"]),
    ("распорядитель похорон", ["Принимать заказ и согласовывать услуги",
                               "Оформлять документы и смету",
                               "Организовывать перевозку и церемонию",
                               "Координировать с кладбищем и крематорием",
                               "Поддерживать родственников"]),
    ("директор похоронного бюро", ["Организовывать работу бюро и смен",
                                   "Контролировать качество услуг",
                                   "Считать смету и отчитываться",
                                   "Руководить персоналом",
                                   "Разбирать претензии и проверки"]),
    ("супервайзер сферы услуг", ["Проверять работу точек и смен",
                                 "Ставить задачи сотрудникам на день",
                                 "Следить за стандартами и выкладкой",
                                 "Разбирать смены и отчитываться",
                                 "Решать конфликты на месте"]),
    ("менеджер по развлечениям и отдыху", ["Организовывать программы и события",
                                           "Координировать аниматоров и подрядчиков",
                                           "Следить за безопасностью гостей",
                                           "Считать бюджет и результат",
                                           "Разбирать отзывы и жалобы"]),
    # --- Волна 1 (П16): Финансы и «красные» роли. Уточняющие ключи выше
    # общих, поэтому «судья» — в самом низу: иначе он забрал бы
    # «Спортивного судью» и «Судью по спорту».
    ("финансовый аналитик", [
                             "Собирать данные о выручке, расходах и долгах",
                             "Строить модели и прогнозы бюджета",
                             "Сравнивать план и факт и объяснять расхождения",
                             "Готовить отчёты для руководства и банков",
                             "Оценивать риски и варианты решений"
    ]),
    ("финансовый директор", [
                             "Отвечать за деньги компании и финансовую отчётность",
                             "Планировать бюджет, прибыль и денежный поток",
                             "Привлекать финансирование и управлять долгом",
                             "Контролировать расходы и финансовые риски",
                             "Направлять работу бухгалтерии и финансовой службы"
    ]),
    ("начальник финансового отдела", [
                                      "Организовывать работу финансовых специалистов",
                                      "Сводить бюджеты и контролировать их исполнение",
                                      "Проверять платежи и договоры перед подписанием",
                                      "Готовить отчёты и пояснения для руководства",
                                      "Внедрять учёт и контроль финансовых операций"
    ]),
    ("финансовый советник", [
                             "Разбирать цели клиента и его доходы с расходами",
                             "Собирать план накоплений и инвестиций",
                             "Подбирать инструменты под срок и риск",
                             "Объяснять клиенту условия и риски",
                             "Проверять портфель и корректировать план"
    ]),
    ("финансовый инспектор", [
                              "Проверять отчётность и документы организаций",
                              "Сверять доходы, расходы и уплату налогов",
                              "Искать нарушения и оформлять акты",
                              "Запрашивать пояснения и проверять ответы",
                              "Следить за устранением замечаний"
    ]),
    ("инвестиционный аналитик", [
                                 "Оценивать компании и проекты по отчётности",
                                 "Считать доходность, риски и стоимость бизнеса",
                                 "Готовить инвестиционные записки и обзоры",
                                 "Следить за рынком и отраслью",
                                 "Проверять данные эмитентов и модели"
    ]),
    ("инвест-банкир", [
                       "Готовить сделки по привлечению денег и продаже бизнеса",
                       "Строить финансовые модели и презентации",
                       "Проводить переговоры с инвесторами и покупателями",
                       "Координировать юристов, аудиторов и консультантов",
                       "Сопровождать сделку до подписания и закрытия"
    ]),
    ("управляющий инвестиционным фондом", [
                                           "Определять стратегию и структуру портфеля",
                                           "Отбирать бумаги и проекты под правила фонда",
                                           "Управлять покупками, продажами и ликвидностью",
                                           "Следить за рисками и лимитами",
                                           "Отчитываться перед инвесторами и регулятором"
    ]),
    ("квант-аналитик", [
                        "Писать модели на математике и коде",
                        "Искать закономерности в рыночных данных",
                        "Проверять стратегии на истории",
                        "Считать риски и лимиты позиций",
                        "Объяснять результаты трейдерам и риск-менеджерам"
    ]),
    ("трейдер", [
                 "Покупать и продавать бумаги, валюту или сырьё",
                 "Следить за ценами, новостями и заявками",
                 "Считать позицию, лимиты и риск сделки",
                 "Держать журнал операций и результат",
                 "Соблюдать регламент и торговые процедуры"
    ]),
    ("биржевой брокер", [
                         "Принимать и исполнять заявки клиентов на бирже",
                         "Открывать счета и проверять документы клиента",
                         "Следить за маржой и обеспечением позиций",
                         "Консультировать по инструментам и процедурам",
                         "Вести отчётность по сделкам и комиссиям"
    ]),
    ("бэк-офис брокера", [
                          "Сверять сделки и подтверждения по счёту",
                          "Проводить расчёты и переводы ценных бумаг",
                          "Следить за сроками и статусами операций",
                          "Готовить отчёты для клиентов и регулятора",
                          "Разбирать расхождения с контрагентами"
    ]),
    ("кредитный аналитик", [
                            "Проверять заёмщика: документы, отчётность, долги",
                            "Считать лимит и ставку по скорингу",
                            "Готовить заключение для кредитного комитета",
                            "Проверять залог и поручителей",
                            "Следить за просрочкой по портфелю"
    ]),
    ("кредитный инспектор", [
                             "Проверять заявку и документы заёмщика",
                             "Осматривать залог и проверять его состояние",
                             "Считать платёж и условия кредита",
                             "Готовить договор и оформлять сделку",
                             "Контролировать целевое использование и платежи"
    ]),
    ("кредитный консультант", [
                               "Выяснять запрос клиента и подбирать программу",
                               "Считать платёж, ставку и переплату",
                               "Помогать собрать документы и подать заявку",
                               "Объяснять условия и последствия просрочки",
                               "Сопровождать клиента до выдачи кредита"
    ]),
    ("специалист по кредитованию", [
                                    "Принимать заявки на кредит и проверять документы",
                                    "Считать условия, платёж и график",
                                    "Готовить договор и оформлять сделку",
                                    "Вести портфель и напоминать о платежах",
                                    "Решать вопросы реструктуризации"
    ]),
    ("налоговый консультант", [
                               "Разбирать налоги клиента и законные способы их снизить",
                               "Готовить расчёты и налоговые декларации",
                               "Проверять договоры на налоговые последствия",
                               "Отвечать на требования налоговой",
                               "Следить за изменениями в законе и практике"
    ]),
    ("налоговый специалист", [
                              "Вести учёт налогов и расчёты с бюджетом",
                              "Готовить декларации и платёжные поручения",
                              "Сверять начисленные налоги с учётными данными",
                              "Отвечать на требования инспекции",
                              "Следить за сроками и изменениями ставок"
    ]),
    ("налоговый инспектор", [
                             "Проверять отчётность и декларации организаций",
                             "Сверять налоги и находить расхождения",
                             "Проводить камеральные и выездные проверки",
                             "Запрашивать пояснения и документы",
                             "Взыскивать недоимки и оформлять штрафы"
    ]),
    ("специалист по взысканию задолженности", [
                                               "Вести список просроченных долгов",
                                               "Звонить и писать должникам о платеже",
                                               "Согласовывать график и условия погашения",
                                               "Готовить документы для суда и приставов",
                                               "Следить за поступлениями и отчитываться"
    ]),
    ("андеррайтер", [
                     "Оценивать риск по заявке клиента",
                     "Проверять документы, историю и статистику",
                     "Считать тариф и условия договора",
                     "Принимать решение о выдаче или отказе",
                     "Обосновывать решение и вести записи"
    ]),
    ("актуарий", [
                  "Считать вероятности и стоимость рисков",
                  "Строить модели страхования и пенсий",
                  "Проверять тарифы и резервы компании",
                  "Готовить расчёты для регулятора и отчётности",
                  "Оценивать влияние изменений на портфель"
    ]),
    ("специалист по страхованию", [
                                   "Подбирать клиенту страховую программу",
                                   "Считать премию и условия покрытия",
                                   "Оформлять полис и проверять документы",
                                   "Объяснять исключения и порядок выплат",
                                   "Сопровождать клиента при обращении за выплатой"
    ]),
    ("специалист по страховым выплатам", [
                                          "Принимать заявления о страховом случае",
                                          "Проверять документы и обстоятельства события",
                                          "Считать размер выплаты по договору",
                                          "Готовить решение и согласовывать его",
                                          "Вести переписку с клиентом и партнёрами"
    ]),
    ("аджастер", [
                  "Выезжать на место и осматривать ущерб",
                  "Фиксировать повреждения и собирать документы",
                  "Считать стоимость ущерба и ремонта",
                  "Сверять случай с условиями полиса",
                  "Готовить заключение для страховой компании"
    ]),
    ("оценщик недвижимости", [
                              "Осматривать объект и собирать документы",
                              "Сравнивать аналоги и считать стоимость",
                              "Проверять право собственности и обременения",
                              "Готовить отчёт об оценке по стандарту",
                              "Защищать расчёт перед заказчиком и банком"
    ]),
    ("оценщик движимого имущества", [
                                     "Осматривать машины, оборудование и имущество",
                                     "Собирать документы и историю объекта",
                                     "Сравнивать аналоги и считать стоимость",
                                     "Готовить отчёт об оценке по стандарту",
                                     "Учитывать износ и рыночную ситуацию"
    ]),
    ("оценщик", [
                 "Осматривать объект и собирать документы",
                 "Сравнивать аналоги и считать стоимость",
                 "Готовить отчёт об оценке по стандарту",
                 "Учитывать износ и рыночную ситуацию",
                 "Защищать расчёт перед заказчиком и проверяющими"
    ]),
    ("казначей", [
                  "Следить за остатками и движением денег",
                  "Планировать платежи и кассовый разрыв",
                  "Размещать свободные средства и управлять долгом",
                  "Работать с банками и валютными операциями",
                  "Готовить отчёты о денежном потоке"
    ]),
    ("специалист по биллингу", [
                                "Выставлять счета и сверять начисления",
                                "Следить за поступлениями и задолженностью",
                                "Разбирать расхождения в оплатах",
                                "Отвечать на вопросы клиентов о счёте",
                                "Готовить отчёты по выручке и долгам"
    ]),
    ("специалист по открытию счетов", [
                                       "Проверять документы клиента и анкету",
                                       "Открывать счёт и оформлять договор",
                                       "Сверять клиента по базам и спискам",
                                       "Оформлять доступы и реквизиты",
                                       "Вести карточку клиента и отчётность"
    ]),
    ("специалист по ценообразованию", [
                                       "Считать себестоимость и маржу по товарам",
                                       "Сравнивать цены с рынком и конкурентами",
                                       "Готовить ценовые предложения и скидки",
                                       "Следить за исполнением прайса",
                                       "Оценивать эффект изменений цен"
    ]),
    ("специалист по регуляторным вопросам", [
                                             "Следить за требованиями и изменениями в правилах",
                                             "Готовить отчёты и документы для проверяющих",
                                             "Проверять сделки и продукты на соответствие",
                                             "Отвечать на запросы регулятора",
                                             "Подсказывать подразделениям, как соблюсти нормы"
    ]),
    ("фрод-аналитик", [
                       "Искать подозрительные операции в данных",
                       "Проверять клиентов и заявки по правилам",
                       "Настраивать и проверять правила и скоринг",
                       "Расследовать случаи и готовить выводы",
                       "Следить за новыми схемами мошенничества"
    ]),
    ("режиссёр", [
                  "Придумывать идею и драматургию",
                  "Работать со сценарием и раскадровкой",
                  "Подбирать актёров и проводить пробы",
                  "Ставить сцены на площадке и в кадре",
                  "Сводить материал с монтажом и звуком"
    ]),
    ("таргетолог", [
                    "Настраивать рекламные кампании в кабинетах",
                    "Собирать аудитории и минус-слова",
                    "Следить за ставками, кликами и конверсией",
                    "Считать стоимость заявки и окупаемость",
                    "Готовить отчёты и предложения по бюджету"
    ]),
    ("консультант в розничной торговле", [
                                          "Встречать покупателей и выяснять запрос",
                                          "Показывать товар и помогать с выбором",
                                          "Работать с кассой и оформлять покупку",
                                          "Поддерживать порядок и выкладку в зале",
                                          "Принимать возвраты и решать вопросы"
    ]),
    ("лесник", [
                "Обходить участок и следить за порядком",
                "Учитывать зверей, птиц и следы болезней",
                "Бороться с браконьерством и нарушениями",
                "Проверять документы на охоту и рубку",
                "Вести журналы и отчёты"
    ]),
    ("спортсмен", [
                   "Тренироваться по плану и следить за формой",
                   "Выступать на соревнованиях и выполнять разряд",
                   "Разбирать технику с тренером",
                   "Соблюдать режим, питание и восстановление",
                   "Держать документы и допуски к стартам"
    ]),
    ("спортивный судья", [
                          "Следить за правилами и ходом матча",
                          "Фиксировать нарушения и начислять очки",
                          "Принимать решения в спорных эпизодах",
                          "Вести протокол встречи",
                          "Сдавать экзамены и подтверждать категорию"
    ]),
    ("судья по спорту", [
                         "Следить за правилами и ходом матча",
                         "Фиксировать нарушения и начислять очки",
                         "Принимать решения в спорных эпизодах",
                         "Вести протокол встречи",
                         "Сдавать экзамены и подтверждать категорию"
    ]),
    ("судья", [
               "Изучать материалы дела и доводы сторон",
               "Проводить заседания и допрашивать участников",
               "Оценивать доказательства по закону",
               "Выносить решение и объяснять его мотивы",
               "Вести процессуальные документы"
    ]),
    # --- Волна 2 (П16): стройка и производство. Уточняющий ключ выше
    # общего: «изолировщик трубопроводов» стоит раньше «изолировщик».
    ("градостроитель", [
                        "Разрабатывать планировку кварталов и территорий",
                        "Проверять нормы: плотность, отступы, инсоляцию, парковки",
                        "Считать потребность в дорогах, сетях и социальных объектах",
                        "Согласовывать документы в надзорных органах",
                        "Защищать концепцию перед заказчиком и жителями"
    ]),
    ("напольных покрытий", [
                            "Готовить основание: проверять ровность, сухость и грунтовку",
                            "Резать и укладывать плитку, ламинат, паркет или линолеум",
                            "Держать рисунок и зазоры, оставлять компенсационные швы",
                            "Ставить плинтусы и пороги, убирать остатки материала",
                            "Принимать работу и объяснять уход за покрытием"
    ]),
    ("мозаичник", [
                   "Размечать рисунок и готовить основу",
                   "Резать и подгонять куски по цвету и рисунку",
                   "Укладывать элементы на раствор или клей",
                   "Затирать швы и полировать поверхность",
                   "Проверять ровность и прочность покрытия"
    ]),
    ("копровщик", [
                   # Pile-Driver Operators: это забивка свай, а не сварка каркасов
                   "Забивать сваи копром в грунт по проекту",
                   "Подавать сваю и направлять её в забой",
                   "Следить за вертикалью и глубиной погружения",
                   "Сверять сваю с проектом и проектными отметками",
                   "Вести журнал забивки и обслуживать копр"
    ]),
    ("гипсокартонщик", [
                        "Собирать каркас и крепить листы гипсокартона",
                        "Монтировать перегородки, короба и подвесные потолки",
                        "Шпаклевать стыки и углы, ставить защитные уголки",
                        "Проверять плоскость и ровность поверхностей",
                        "Готовить поверхность под отделку"
    ]),
    ("шпаклёвщик", [
                    "Готовить поверхность: очищать, грунтовать, заделывать трещины",
                    "Наносить шпаклёвку в несколько слоёв",
                    "Шлифовать и убирать пыль между слоями",
                    "Проверять стену на просвет и ровность",
                    "Готовить поверхность под покраску или обои"
    ]),
    ("стекольщик", [
                    "Резать и подгонять стекло по размеру проёма",
                    "Устанавливать стёкла в рамы и двери",
                    "Крепить и герметизировать стекло",
                    "Проверять посадку, зазоры и целостность",
                    "Менять битые стёкла и убирать осколки"
    ]),
    ("изолировщик трубопроводов", [
                                   "Очищать и сушить трубы перед изоляцией",
                                   "Обматывать трубы лентой, плёнкой или матами",
                                   "Ставить защитные кожухи и покрытия",
                                   "Проверять толщину и целостность слоя",
                                   "Работать на высоте и у горячих поверхностей"
    ]),
    ("изолировщик", [
                     "Готовить поверхность к изоляции",
                     "Наносить утеплитель, гидроизоляцию или антикоррозию",
                     "Закреплять слой и защищать его от повреждений",
                     "Проверять герметичность и толщину покрытия",
                     "Соблюдать требования пожарной безопасности"
    ]),
    ("обоевщик", [
                  "Готовить стены: очищать, грунтовать, заделывать трещины",
                  "Подбирать рисунок и считать количество полос",
                  "Клеить обои, разглаживая, без пузырей и заломов",
                  "Подгонять рисунок на стыках и в углах",
                  "Подрезать полотно и убирать за собой"
    ]),
    ("трубоукладчик", [
                       "Копать траншею и готовить основание",
                       "Укладывать и стыковать трубы",
                       "Соблюдать уклон и глубину прокладки",
                       "Опрессовывать трубопровод и засыпать траншею",
                       "Следить за исправностью техники"
    ]),
    ("обезвреживанию опасных отходов", [
                                        "Принимать и сортировать отходы по классам опасности",
                                        "Обезвреживать отходы по технологии",
                                        "Вести учёт, паспорта отходов и отчётность",
                                        "Соблюдать нормы хранения и вывоза",
                                        "Следить за состоянием оборудования и защитой"
    ]),
    ("ассенизатор", [
                     "Перекачивать содержимое колодцев и выгребных ям",
                     "Промывать камеры и трубопроводы",
                     "Загружать и вывозить отходы",
                     "Соблюдать санитарные нормы и правила",
                     "Обслуживать машину, насос и шланги"
    ]),
    ("мостовщик", [
                   "Укладывать асфальт и бетонные покрытия",
                   "Работать на вибротрамбовках и дорожных катках",
                   "Ровнять покрытие и задавать уклон",
                   "Заделывать швы и стыки",
                   "Держать схему движения на участке работ"
    ]),
    ("утеплению зданий", [
                          "Обследовать здание и находить потери тепла",
                          "Подбирать утеплитель и способ крепления",
                          "Монтировать утеплитель, пароизоляцию и отделку",
                          "Считать толщину и расход материала",
                          "Проверять результат и считать экономию тепла"
    ]),
    ("редевелопменту территорий", [
                                   "Обследовать брошенные территории и искать им применение",
                                   "Считать стоимость участка, проекта и окупаемость",
                                   "Согласовывать изменения с собственниками и органами",
                                   "Вести проект от идеи до запуска объекта",
                                   "Искать инвесторов и партнёров"
    ]),
    ("инспектор по строительству", [
                                    "Проверять ход работ и соответствие проекту",
                                    "Осматривать конструкции и скрытые работы",
                                    "Фиксировать нарушения и требовать устранения",
                                    "Проверять исполнительную документацию",
                                    "Вести предписания и отчёты по объекту"
    ]),
    ("чертёжник электрооборудования", [
                                       "Чертить схемы и планы электрооборудования",
                                       "Переводить эскизы инженера в рабочий чертёж",
                                       "Оформлять спецификации и обозначения по нормам",
                                       "Проверять чертёж на соответствие требованиям",
                                       "Вносить изменения и вести версии чертежей"
    ]),
    ("чертёжник-машиностроитель", [
                                   "Чертить детали и сборочные чертежи",
                                   "Собирать 3D-модели и сборочные единицы",
                                   "Проставлять размеры, допуски и обозначения",
                                   "Готовить чертёж для производства и контроля",
                                   "Вести изменения и хранить версии файлов"
    ]),
    ("прессовщик одежды", [
                           "Прессовать и обрабатывать изделия паром",
                           "Задавать режим по ткани и виду изделия",
                           "Расправлять складки и держать форму",
                           "Проверять качество после обработки",
                           "Соблюдать порядок и правила на участке"
    ]),
    ("обувщик", [
                 "Менять подошву, каблук и молнии, чинить обувь",
                 "Подгонять обувь по ноге клиента",
                 "Принимать заказ и называть срок",
                 "Проверять качество ремонта перед выдачей",
                 "Вести учёт материалов и заказов"
    ]),
    ("раскройщик текстиля", [
                             "Раскладывать выкройку по ткани",
                             "Считать расход и учитывать рисунок и дефекты",
                             "Резать ткань по лекалам",
                             "Подписывать детали и передавать их на сборку",
                             "Беречь нож, стол и материал"
    ]),
    ("вязальщик", [
                   "Вязать изделия на станке или вручную",
                   "Подбирать пряжу, плотность и размер",
                   "Исправлять петли и дефекты по ходу работы",
                   "Промеривать готовое изделие по размеру",
                   "Держать план выработки"
    ]),
    ("обжигальщик", [
                     "Загружать изделия в печь и задавать режим",
                     "Следить за температурой и временем обжига",
                     "Вынимать и охлаждать изделия по правилам",
                     "Отбраковывать треснувшие и деформированные",
                     "Вести журналы обжига"
    ]),
    ("контролёр счётчиков", [
                             "Осматривать счётчики и пломбы",
                             "Снимать показания и сверять их с базой",
                             "Опечатывать и менять счётчики",
                             "Составлять акты и разбирать спорные случаи",
                             "Следить за сроками поверки"
    ]),
    ("весовщик", [
                  "Взвешивать груз и фиксировать вес",
                  "Проверять тару и вычитать её вес",
                  "Оформлять документы на партию",
                  "Сверять вес с заявленным и сообщать о расхождении",
                  "Следить за исправностью весов"
    ]),
    ("rfid", [
              "Настраивать считыватели, метки и учётные системы",
              "Размечать товар и привязывать метки",
              "Проверять покрытие и пропуски считывания",
              "Разбирать сбои и обслуживать оборудование",
              "Сверять данные учёта с фактическим остатком"
    ]),
    ("намотчик катушек", [
                          "Наматывать провод на катушки и шпули",
                          "Задавать натяжение и число витков",
                          "Проверять целостность и сопротивление обмотки",
                          "Изолировать и маркировать изделие",
                          "Следить за исправностью станка"
    ]),
    ("лекальщик по металлу", [
                              "Изготавливать литейные модели по чертежу",
                              "Точить и подгонять модель из металла или пластика",
                              "Учитывать усадку металла при остывании",
                              "Шлифовать и покрывать модель защитным слоем",
                              "Править модель по ходу производства"
    ]),
    ("лекальщик по дереву", [
                             "Изготавливать литейные модели из дерева",
                             "Склеивать и точить заготовку по чертежу",
                             "Учитывать усадку и направление волокна",
                             "Шлифовать и покрывать модель защитным слоем",
                             "Править модель по ходу производства"
    ]),
    ("мебельщик", [
                   "Читать чертежи и раскраивать детали",
                   "Сбирать корпуса и фасады мебели",
                   "Ставить фурнитуру, петли и направляющие",
                   "Подгонять детали по месту и проверять зазоры",
                   "Устанавливать мебель у заказчика"
    ]),
    ("полировщик", [
                    "Шлифовать и полировать поверхность изделия",
                    "Подбирать абразив и пасту под материал",
                    "Следить за ровностью и блеском",
                    "Убирать пыль и остатки полироли",
                    "Работать в защите и беречь инструмент"
    ]),
    # --- Волна 3 (П16): медицина и сельское хозяйство. Уточняющий ключ
    # выше общего, как и в волнах 1-2.
    ("натуропат", [
                   "Собирать анамнез и образ жизни пациента",
                   "Подбирать методы без лекарств: диету, режим, травяные сборы",
                   "Объяснять разницу с классической медициной",
                   "Следить за реакцией и корректировать план",
                   "Направлять к врачу при отклонениях"
    ]),
    ("ортоптист", [
                   "Проверять бинокулярное зрение и движения глаз",
                   "Диагностировать косоглазие и его причины",
                   "Подбирать упражнения и коррекцию для пациента",
                   "Обучать родителей занятиям и уходу",
                   "Вести карты наблюдения и динамику"
    ]),
    ("цитогенетик", [
                     "Готовить образцы клеток для анализа",
                     "Культивировать клетки и проводить окрашивание",
                     "Читать и интерпретировать кариотип",
                     "Готовить заключение для врача-генетика",
                     "Вести лабораторные журналы и отчёты"
    ]),
    ("цитотехнолог", [
                      "Готовить мазки и препараты для исследования",
                      "Окрашивать и фиксировать образцы",
                      "Микроскопировать и описывать клетки",
                      "Передавать результаты лаборанту или врачу",
                      "Соблюдать технику безопасности и стерильность"
    ]),
    ("функциональной диагностике сердца", [
                                           "Проводить ЭКГ, ЭХО-КГ и холтеровское мониторирование",
                                           "Готовить пациента к исследованию",
                                           "Записывать и расшифровывать кардиограммы",
                                           "Готовить заключение для кардиолога",
                                           "Следить за исправностью аппаратуры"
    ]),
    ("диетсестра", [
                    "Уточнять рацион и вес пациента",
                    "Считать калории, белки, жиры и углеводы",
                    "Составлять меню под диагноз и предпочтения",
                    "Объяснять пациенту правила питания",
                    "Следить за весом и реакцией"
    ]),
    ("протезист-ортезист", [
                            "Снимать мерки и моделировать конечность",
                            "Изготавливать протез или ортез по слепку",
                            "Подгонять изделие по ноге или руке пациента",
                            "Обучать пользователя носке и уходу",
                            "Контролировать посадку и удобство"
    ]),
    ("слухопротезированию", [
                             "Проводить аудиометрию и проверять слух",
                             "Подбирать аппарат по кривой потери слуха",
                             "Настраивать аппарат по программе",
                             "Обучать пользователя носке и уходу",
                             "Проверять результат и корректировать настройки"
    ]),
    ("по работе с пациентами", [
                                "Встречать пациента и знакомить с отделением",
                                "Отвечать на вопросы о процедуре и уходе",
                                "Помогать ориентироваться в клинике",
                                "Собирать обратную связь и жалобы",
                                "Передавать информацию врачу или медсестре"
    ]),
    ("генетический консультант", [
                                  "Собирать родословную и семейный анамнез",
                                  "Объяснять риск наследственного заболевания",
                                  "Предлагать варианты тестирования",
                                  "Сопровождать семью после результата",
                                  "Вести карты и консультировать врачей"
    ]),
    ("медицинским записям", [
                             "Вести электронные карты пациентов",
                             "Кодировать диагнозы и процедуры",
                             "Проверять записи на полноту и корректность",
                             "Готовить выписки и отчёты",
                             "Соблюдать конфиденциальность и правила хранения"
    ]),
    ("общественный медицинский работник", [
                                           "Проводить профилактические осмотры и вакцинации",
                                           "Объяснять правила гигиены и здорового образа жизни",
                                           "Выявлять группы риска и вести их учёт",
                                           "Организовывать скрининги и диспансеризацию",
                                           "Готовить отчёты и программы профилактики"
    ]),
    ("дозиметрист", [
                     "Контролировать дозы облучения пациентов и персонала",
                     "Носить дозиметры и снимать показания",
                     "Вести учёт облучения и отчёты",
                     "Соблюдать нормы радиационной безопасности",
                     "Обучать персонал правилам работы с источниками"
    ]),
    ("помощник медицинской сестры", [
                                     "Помогать медсестре в уходе за пациентами",
                                     "Готовить перевязочный материал и инструменты",
                                     "Измерять давление, температуру и пульс",
                                     "Стерилизовать инструменты и убирать помещение",
                                     "Соблюдать санэпидрежим и протоколы"
    ]),
    ("медицинский ассистент", [
                               "Принимать пациентов и вести базовый осмотр",
                               "Брать кровь и готовить анализы",
                               "Помогать врачу на процедурах",
                               "Вести карты и записывать жалобы",
                               "Соблюдать стерильность и протоколы"
    ]),
    ("подготовке медицинского оборудования", [
                                              "Стерилизовать инструменты и готовить их к процедурам",
                                              "Проверять исправность аппаратов",
                                              "Готовить рабочие места врачей",
                                              "Утилизировать одноразовые материалы",
                                              "Вести журналы подготовки и стерилизации"
    ]),
    ("медицинский транскрибатор", [
                                   "Переводить аудиозаписи приёмов в текст",
                                   "Расшифровывать медицинскую терминологию",
                                   "Проверять записи на точность",
                                   "Соблюдать конфиденциальность данных",
                                   "Сдавать тексты врачу для правок"
    ]),
    ("флеботомист", [
                     "Брать кровь на анализы",
                     "Готовить пациента к забору",
                     "Маркировать пробирки и направления",
                     "Соблюдать технику забора и стерильность",
                     "Отправлять образцы в лабораторию"
    ]),
    ("фермер", [
                "Сеять, ухаживать и собирать урожай",
                "Кормить и ухаживать за животными",
                "Следить за погодой и рынком",
                "Продавать продукцию и вести учёт",
                "Ремонтировать технику и здания"
    ]),
    ("ведению хозяйства", [
                           "Консультировать фермера по агрономии и зоотехнике",
                           "Считать экономику хозяйства и рентабельность",
                           "Помогать с закупками и продажами",
                           "Следить за изменениями в законе и субсидиях",
                           "Готовить отчёты и планы развития"
    ]),
    ("сортировщик сельхозпродукции", [
                                      "Сортировать урожай по размеру, цвету и качеству",
                                      "Удалять повреждённые и гнилые плоды",
                                      "Упаковывать продукцию для хранения и продажи",
                                      "Взвешивать и маркировать партии",
                                      "Соблюдать санитарные нормы"
    ]),
    ("работник сельского хозяйства", [
                                      "Сеять, поливать и собирать урожай",
                                      "Ухаживать за растениями и животными",
                                      "Использовать технику и инструменты",
                                      "Следить за погодой и состоянием полей",
                                      "Соблюдать агротехнику и правила"
    ]),
    ("промысловый рыбак", [
                           "Ловить рыбу по нормам и в сезон",
                           "Ремонтировать лодку и снасти",
                           "Хранить и охлаждать улов",
                           "Продавать рыбу и вести учёт",
                           "Соблюдать правила рыболовства"
    ]),
    ("работник лесного хозяйства", [
                                    "Сажать и ухаживать за лесом",
                                    "Защищать лес от пожаров и вредителей",
                                    "Заготавливать дрова и деревья на вырубку",
                                    "Вести учёт деревьев и плантаций",
                                    "Работать в лесу по нормам безопасности"
    ]),
    ("вальщик леса", [
                      "Валить деревья бензопилой по технологии",
                      "Оценивать направление падения дерева",
                      "Зачищать стволы от сучьев и раскраивать брёвна",
                      "Работать в горах и на склонах",
                      "Соблюдать правила безопасности"
    ]),
    ("браковщик древесины", [
                             "Проверять брёвна на дефекты и сорт",
                             "Сортировать по породам и длине",
                             "Ставить клейма и маркировать партии",
                             "Вести учёт и отчёты",
                             "Работать с тяжёлыми брёвнами"
    ]),
    ("пастбищному хозяйству", [
                               "Ухаживать за пастбищами и сеять травы",
                               "Перегонять скот и следить за пастбищами",
                               "Контролировать здоровье животных",
                               "Соблюдать ротацию пастбищ",
                               "Вести учёт поголовья"
    ]),
    ("бригадир озеленителей", [
                               "Организовывать работу бригады озеленителей",
                               "Сажать деревья, кусты и цветы",
                               "Ухаживать за газонами и клумбами",
                               "Контролировать полив и подкормки",
                               "Закупать растения и инвентарь"
    ]),
    ("борьбе с вредителями", [
                              "Выявлять вредителей и болезни растений",
                              "Подбирать пестициды и гербициды",
                              "Опрыскивать растения и почву",
                              "Соблюдать нормы и сроки обработки",
                              "Вести журнал обработок"
    ]),
    ("опрыскиватель растений", [
                                "Опрыскивать растения пестицидами и удобрениями",
                                "Разводить растворы по норме",
                                "Следить за ветром и безопасностью",
                                "Промывать и обслуживать опрыскиватель",
                                "Вести журнал обработок"
    ]),
    ("арборист", [
                  "Обследовать деревья и оценивать здоровье",
                  "Обрезать ветки и удалять сухостой",
                  "Лечить болезни и повреждения",
                  "Устанавливать опоры и укреплять кроны",
                  "Работать на высоте и с пилой"
    ]),
    # --- Волна 4 (П16): наука, логистика и безопасность. В конец списка
    # намеренно: у «Преподаватель социологии (вуз)» роль берётся по ключу
    # «вуз)», и новый ключ «социолог» встал бы выше — преподаватель терял бы
    # свой набор. В конце ничего не перераспределяется.
    ("материаловед", [
                      "Исследовать свойства металлов, сплавов и полимеров",
                      "Ставить опыты: нагрев, деформация, износ",
                      "Читать чертежи и описывать техпроцессы",
                      "Подсказывать производству, как убрать брак",
                      "Оформлять отчёты по результатам"
    ]),
    ("климатической политики", [
                                "Собирать данные по выбросам и климатическим целям",
                                "Считать сценарии и их последствия",
                                "Готовить обзоры и доклады для ведомств",
                                "Следить за соглашениями и нормами",
                                "Объяснять результаты людям вне темы"
    ]),
    ("восстановлению экосистем", [
                                  "Обследовать повреждённые территории",
                                  "Проектировать восстановление: почвы, вода, растения",
                                  "Закладывать и ухаживать за посадками",
                                  "Следить за возвращением видов",
                                  "Готовить программы работ и отчёты"
    ]),
    ("гидролог", [
                  "Собирать пробы воды и измерять расход",
                  "Ставить и обслуживать гидропосты",
                  "Считать модели стока и уровня воды",
                  "Прогнозировать паводки и засухи",
                  "Готовить заключения и отчёты"
    ]),
    ("дистанционному зондированию", [
                                     "Обрабатывать снимки со спутников и дронов",
                                     "Сопоставлять снимки за разные годы",
                                     "Распознавать изменения на снимках",
                                     "Готовить карты и слои данных",
                                     "Проверять точность по наземным точкам"
    ]),
    ("социолог", [
                  "Проектировать опросы и анкеты",
                  "Собирать данные: опросы, интервью, наблюдения",
                  "Считать результаты в статистике",
                  "Описывать группы и тренды",
                  "Готовить отчёты и презентации"
    ]),
    ("антрополог / археолог", [
                               "Вести раскопки и фиксировать находки",
                               "Описывать и каталогизировать артефакты",
                               "Датировать находки и слои",
                               "Вести полевую документацию",
                               "Готовить отчёты и публикации"
    ]),
    ("географ", [
                 "Собирать данные о территории и людях",
                 "Строить карты и схемы",
                 "Работать с ГИС и снимками",
                 "Описывать природные и хозяйственные изменения",
                 "Готовить отчёты и доклады"
    ]),
    ("историк", [
                 "Работать с источниками и архивами",
                 "Сверять даты, факты и версии",
                 "Описывать эпохи и события",
                 "Готовить публикации и доклады",
                 "Объяснять материал широкой аудитории"
    ]),
    ("политолог", [
                   "Собирать данные о выборах и опросах",
                   "Анализировать партии, элиты и движения",
                   "Строить прогнозы и сценарии",
                   "Готовить аналитические записки",
                   "Следить за изменениями в законе"
    ]),
    ("водным ресурсам", [
                         "Считать баланс речных и подземных вод",
                         "Контролировать забор воды и сбросы",
                         "Проверять качество воды по пробам",
                         "Предлагать способы экономии",
                         "Вести отчётность перед ведомствами"
    ]),
    ("ассистент статистика", [
                              "Собирать и чистить данные",
                              "Считать таблицы, проценты и графики",
                              "Проверять выборки на ошибки",
                              "Готовить отчёты для исследователей",
                              "Вести архив данных и описания"
    ]),
    ("цепям поставок", [
                        "Отвечать за закупки, склад и доставку",
                        "Считать стоимость и сроки цепочки",
                        "Договариваться с поставщиками и перевозчиками",
                        "Управлять складскими запасами",
                        "Снижать издержки и развивать направления"
    ]),
    ("транспортному планированию", [
                                    "Строить маршруты и графики подачи",
                                    "Считать загрузки машин и складов",
                                    "Следить за сроками и простоями",
                                    "Искать, где транспорт недогружен",
                                    "Отчитываться перед заказчиком"
    ]),
    ("аэродромному обеспечению", [
                                  "Содержать аэродром и перроны в норме",
                                  "Контролировать разметку, свет и покрытия",
                                  "Планировать работы без помех полётам",
                                  "Следить за снегоуборкой и освещением",
                                  "Вести документацию и отчёты"
    ]),
    ("парковщик", [
                   "Принимать машины и распределять места",
                   "Следить за порядком на парковке",
                   "Пропускать оплату и выдавать талоны",
                   "Сообщать о повреждённых машинах",
                   "Держать подъезды свободными"
    ]),
    ("организации дорожного движения", [
                                        "Проектировать схемы движения, знаки и разметку",
                                        "Считать потоки и узкие места",
                                        "Согласовывать работы с дорожными службами",
                                        "Следить за безопасностью на участках",
                                        "Ставить светофоры и дорожные ограждения"
    ]),
    ("инспектор транспорта", [
                              "Проверять документы и техсостояние машин",
                              "Фиксировать нарушения и выписывать предписания",
                              "Проверять маршруты и лицензии",
                              "Разбирать жалобы пассажиров",
                              "Готовить материалы для суда"
    ]),
    ("обработки авиагрузов", [
                              "Организовывать погрузку и выгрузку рейсов",
                              "Проверять места и документы на груз",
                              "Вести учёт груза и складских мест",
                              "Следить за сроками и очередью рейсов",
                              "Отвечать за безопасность работ на перроне"
    ]),
    ("переработке отходов", [
                             "Организовывать сбор и вывоз вторсырья",
                             "Считать объёмы и точки приёма",
                             "Работать с предприятиями и жителями",
                             "Следить за нормами вывоза",
                             "Готовить отчёты по переработке"
    ]),
    ("складских рабочих", [
                           "Ставить задачи бригаде на смену",
                           "Принимать и размещать товар",
                           "Контролировать отгрузку и пересчёт",
                           "Следить за порядком и техникой безопасности",
                           "Отчитываться за остатки и ошибки"
    ]),
    ("сортировщик вторсырья", [
                               "Сортировать отходы по видам и фракциям",
                               "Удалять лишнее и опасное",
                               "Прессовать и упаковать сырьё",
                               "Следить за чистотой линии",
                               "Работать в перчатках и защите"
    ]),
    ("грузоперевозкам", [
                         "Подбирать машины и маршруты под груз",
                         "Считать ставки и сроки доставки",
                         "Договариваться с перевозчиками",
                         "Отслеживать груз в пути",
                         "Оформлять документы и разбирать споры"
    ]),
    ("наземному обслуживанию воздушных судов", [
                                                "Обслуживать самолёты на стоянке",
                                                "Заправлять, буксировать и грузить",
                                                "Проверять документы и узлы",
                                                "Соблюдать нормы безопасности на перроне",
                                                "Докладывать о готовности рейса"
    ]),
    ("управлению чс", [
                       "Готовить планы действий при чрезвычайных ситуациях",
                       "Учить персонал и население",
                       "Организовывать оповещение и эвакуацию",
                       "Содержать запасы и средства",
                       "Разбирать последствия и отчитываться"
    ]),
    ("начальник пожарной части", [
                                  "Командовать расчётом на выездах",
                                  "Вести боевую и тренировочную подготовку",
                                  "Проверять технику, снаряжение и форму",
                                  "Разбирать выезды и указывать на ошибки",
                                  "Отвечать за часть и её людей"
    ]),
    ("инспектор пожарного надзора", [
                                     "Проверять объекты на требования пожарной безопасности",
                                     "Составлять акты и предписания",
                                     "Проверять исполнение прошлых предписаний",
                                     "Разбирать пожары и их причины",
                                     "Проводить проверки с собственниками"
    ]),
    ("аналитик разведданных", [
                               "Собирать данные из открытых источников",
                               "Проверять факты и сверять между собой",
                               "Строить связи и хронологию событий",
                               "Оценивать достоверность источников",
                               "Готовить сводки и доклады"
    ]),
    ("отлову животных", [
                         "Ловить бездомных и потенциально опасных животных",
                         "Использовать сетки, ловушки и переноски",
                         "Передавать животных в приюты и клиники",
                         "Соблюдать правила обращения",
                         "Вести учёт отловов"
    ]),
    ("частный детектив", [
                          "Собирать информацию по заданию клиента",
                          "Проверять факты и документы",
                          "Вести наблюдение и фиксировать",
                          "Работать в рамках закона",
                          "Готовить отчёт и объяснять выводы"
    ]),
    ("транспортной безопасности", [
                                   "Проверять транспорт и пассажиров по правилам",
                                   "Разрабатывать планы безопасности",
                                   "Обучать персонал и проводить учения",
                                   "Расследовать инциденты",
                                   "Вести документацию и отчёты"
    ]),
    ("начальник охраны", [
                          "Организовывать посты и смены охраны",
                          "Контролировать пропускной режим",
                          "Разбирать инциденты и жалобы",
                          "Обучать охранников и проверять их",
                          "Отчитываться перед заказчиком"
    ]),
    ("инспектор пожарной охраны лесов", [
                                         "Проверять территории на пожарную опасность",
                                         "Обнаруживать и тушить лесные пожары",
                                         "Объяснять людям правила поведения в лесу",
                                         "Вести учёт возгораний",
                                         "Работать в поле и в труднодоступных местах"
    ]),
    ("исправительного учреждения", [
                                    "Сопровождать осуждённых и следить за порядком",
                                    "Проводить проверки и досмотры",
                                    "Разбирать нарушения и докладывать",
                                    "Вести документацию и учёты",
                                    "Соблюдать закон и права людей"
    ]),
    ("инспектор по парковке", [
                               "Проверять правильность парковки",
                               "Фиксировать нарушения и оформлять материалы",
                               "Объяснять водителям правила",
                               "Работать с жалобами и спорами",
                               "Готовить отчёты по участку"
    ]),
    # --- Волна 5 (П16): соцработа, дизайн, творчество и право. Ключи
    # сужены до точных названий: «писатель» ловил бы и «Технического
    # писателя», «криминалист» — «Криминалиста-техника» и специалиста по
    # цифровой криминалистике, и общий ключ забрал бы их наборы. Блок
    # в конце списка — как и волна 4.
    ('зависимостям', [
        'Проводить первую беседу и разбирать опыт употребления',
        'Составлять план восстановления и трезвости',
        'Вести группы поддержки и индивидуальные встречи',
        'Работать с семьёй и близкими',
        'Направлять в клинику и к психотерапевту',
    ]),
    ('консультант по психическому здоровью', [
        'Слушать и поддерживать людей в трудном состоянии',
        'Помогать разобраться в симптомах и вариантах помощи',
        'Вести группы взаимопомощи',
        'Направлять к психиатру и психотерапевту',
        'Держать границы и хранить тайну обращения',
    ]),
    ('реабилитационный консультант', [
        'Оценивать, что человек может и чего хочет после травмы',
        'Составлять план возвращения к работе и учёбе',
        'Подбирать приспособления и переоборудование рабочего места',
        'Связывать с работодателем, врачами и соцслужбами',
        'Помогать оформить льготы и пособия',
    ]),
    ('здоровому образу жизни', [
        'Рассказывать о питании, сне и движении',
        'Помогать составить посильный план привычек',
        'Вести занятия и марафоны',
        'Отслеживать прогресс и поддерживать без давления',
        'Направлять к врачу при признаках болезни',
    ]),
    ('помощник социального работника', [
        'Навещать подопечных на дому',
        'Помогать с документами и заявлениями',
        'Приносить продукты и лекарства',
        'Сообщать соцработнику о проблемах',
        'Вести короткие записи о визитах',
    ]),
    ('равным возможностям', [
        'Разбирать жалобы на дискриминацию',
        'Проверять, как нанимают и продвигают людей',
        'Готовить адаптацию рабочих мест',
        'Обучать руководителей правилам равенства',
        'Отчитываться о равенстве в найме и оплатах',
    ]),
    ('трудовым отношениям', [
        'Знать трудовой кодекс и коллективные договоры',
        'Консультировать по увольнениям, отпускам, спорам',
        'Вести переговоры с профсоюзом',
        'Готовить документы для инспекции труда',
        'Помогать сторонам договориться до суда',
    ]),
    ('соцвыплатам', [
        'Проверять право человека на выплату и льготу',
        'Собирать справки и подавать заявления',
        'Считать размер пособия по правилам',
        'Объяснять отказ и порядок обжалования',
        'Вести учёт обращений и сроков',
    ]),
    ('интервьюер', [
        'Читать вопросы по сценарию опроса',
        'Записывать ответы точно и без подсказок',
        'Разъяснять смысл непонятных вопросов',
        'Следить за квотами и отбором респондентов',
        'Проверять заполненные анкеты на пропуски',
    ]),
    ('уходу на дому', [
        'Помогать с гигиеной, одеждой и приёмом пищи',
        'Менять положение и водить по квартире',
        'Покупать продукты и готовить по назначению',
        'Напоминать о лекарствах по списку',
        'Записывать изменения и звать медсестру',
    ]),
    ('препресс-специалист', [
        'Готовить макет к печати: вылеты, обрез, цвет',
        'Переводить цвет в CMYK и проверять профили',
        'Собирать спуски полос и расставлять метки',
        'Проверять шрифты, картинки и разрешение',
        'Согласовывать пробный оттиск с заказчиком',
    ]),
    ('переплётчик', [
        'Обрезать и фальцевать печатные листы',
        'Шить и склеивать книжные блоки',
        'Делать твёрдые обложки и вставку блока',
        'Подбирать клей, нитки и материал обложки',
        'Проверять ровность и прочность готовой книги',
    ]),
    ('обивщик мебели', [
        'Снимать старую ткань и разбирать каркас',
        'Натягивать обивку и закреплять скобами',
        'Резать и пришивать чехлы по выкройке',
        'Клеить поролон и менять наполнитель',
        'Проверять стыки и ровность швов',
    ]),
    ('ювелир', [
        'Паять, пилить и шлифовать детали из металла',
        'Закреплять камни в оправе',
        'Изготавливать изделие по эскизу и 3D-модели',
        'Ремонтировать украшения и менять размер',
        'Чистить, полировать и проверять пробу',
    ]),
    ('огранщик алмазов', [
        'Размечать алмаз и выбирать схему огранки',
        'Шлифовать и полировать грани на станке',
        'Держать пропорции и симметрию огранки',
        'Проверять камень под лупой и на весах',
        'Оценивать потери сырья и выход готовых камней',
    ]),
    ('гравёр', [
        'Переносить рисунок на металл, камень или дерево',
        'Резать штрихи штихелем и бормашиной',
        'Проверять глубину и чистоту линий',
        'Гравировать надписи, гербы и орнаменты',
        'Править и точить инструмент',
    ]),
    ('камнерез', [
        'Размечать камень и делать распил',
        'Шлифовать и полировать плиты и изделия',
        'Резать по шаблону балясины, столешницы, памятники',
        'Подбирать инструмент и охлаждение под породу',
        'Проверять геометрию и отсутствие сколов',
    ]),
    ('стеклодув', [
        'Нагревать стекло в печи и набирать на трубку',
        'Выдувать и формовать изделие',
        'Отделывать края и горлышко',
        'Отжигать стекло, чтобы не треснуло',
        'Проверять толщину и ровность стенок',
    ]),
    ('гончар', [
        'Центровать глину на круге и вытягивать стенки',
        'Формовать горло, ручки и носик',
        'Сушить и обжигать изделие',
        'Покрывать глазурью и расписывать',
        'Проверять, нет ли трещин и деформации',
    ]),
    ('музейный реставратор', [
        'Осматривать экспонат и фиксировать повреждения',
        'Расчищать загрязнения и старые заплаты',
        'Подбирать материалы, близкие к оригиналу',
        'Вести карту реставрации и фотодневник',
        'Готовить экспонат к выставке и хранить условия',
    ]),
    ('программный директор', [
        'Составлять сетку и план эфира',
        'Договариваться с авторами и ведущими',
        'Решать, что выходит, а что снимают с эфира',
        'Следить за бюджетом и рейтингами',
        'Согласовывать выпуск с юристами и редакцией',
    ]),
    ('кастинг-директор', [
        'Искать актёров и типажи под роль',
        'Прослушивать и записывать пробы',
        'Вести базу актёров и их занятости',
        'Договариваться о ставках и датах съёмок',
        'Подбирать дублёров и массовку',
    ]),
    ('технический директор (медиа)', [
        'Отвечать за студию, свет, звук и монтаж',
        'Планировать закупку и ремонт оборудования',
        'Ставить график смен и техперсонала',
        'Следить за безопасностью съёмок',
        'Внедрять новые форматы и технологии вещания',
    ]),
    ('поэт / писатель', [
        'Придумывать сюжет, героев и мир',
        'Писать и переписывать тексты',
        'Искать издателя или публиковать сами',
        'Обсуждать правки с редактором',
        'Выступать на чтениях и продвигать книгу',
    ]),
    ('диджей', [
        'Подбирать треки под площадку и публику',
        'Сводить и ставить музыку вживую',
        'Следить за звуком и техникой на площадке',
        'Готовить сеты к событиям и праздникам',
        'Работать с заявками и вести эфир',
    ]),
    ('дирижёр', [
        'Разбирать партитуру и делать трактовку',
        'Проводить репетиции с оркестром или хором',
        'Задавать темп, динамику и вступление',
        'Подбирать репертуар и солистов',
        'Управлять концертом и гастролями',
    ]),
    ('фотолаборант', [
        'Принимать заказы и разбирать снимки',
        'Печатать фото и подбирать экспозицию',
        'Проявлять плёнку и готовить растворы',
        'Ретушировать и кадрировать по просьбе',
        'Проверять цветопробу и качество отпечатков',
    ]),
    ('помощник судьи', [
        'Готовить проекты решений и определений',
        'Искать практику и разъяснения по делу',
        'Проверять подсудность и сроки',
        'Вести протоколы и контролировать исполнение',
        'Отбирать дела к слушанию',
    ]),
    ('медиатор', [
        'Проводить переговоры между сторонами спора',
        'Слушать обе стороны без оценки',
        'Помогать найти условия соглашения',
        'Готовить текст мирового соглашения',
        'Соблюдать конфиденциальность и нейтральность',
    ]),
    ('депутат', [
        'Разбирать жалобы и обращения жителей',
        'Готовить и вносить законопроекты',
        'Работать в комитетах и на заседаниях',
        'Голосовать по законам и бюджету',
        'Отчитываться перед избирателями',
    ]),
    ('эксперт-криминалист', [
        'Осматривать место происшествия и изымать следы',
        'Назначать и проводить экспертизы',
        'Составлять заключение с выводами',
        'Работать с отпечатками, ДНК, следами орудий',
        'Выступать в суде как специалист',
    ]),
    ('стенографист', [
        'Записывать заседание дословно',
        'Расшифровывать стенограмму в протокол',
        'Проверять термины, имена и цитаты',
        'Сдавать протокол в срок',
        'Хранить запись и соблюдать тайну',
    ]),
    ('пробации', [
        'Вести дела условно осуждённых',
        'Составлять план надзора и встреч',
        'Проверять, как осуждённый соблюдает условия',
        'Готовить отчёты для суда',
        'Связывать его с работой, лечением и семьёй',
    ]),
    # --- Волна 6 (П16): остаток — красота, продажи, IT, управление,
    # маркетинг, кулинария, спорт, образование и туризм. Ключи по точным
    # названиям: «маркетолог» забрал бы свой набор у «Продуктового
    # маркетолога», «фастфуда» — у «Повара фастфуда». Блок в конце списка.
    ('лешмейкер', [
        'Подбирать длину, изгиб и объём ресниц',
        'Приклеивать пучки к натуральным ресницам',
        'Работать пинцетом, клеем и вентилятором',
        'Соблюдать стерильность рук и инструмента',
        'Назначать коррекцию и советовать уход',
    ]),
    ('лазерной эпиляции', [
        'Оценивать кожу и противопоказания',
        'Подбирать мощность и режим лазера',
        'Проводить пробу и саму процедуру',
        'Следить за охлаждением и защитой глаз',
        'Давать рекомендации по уходу между сеансами',
    ]),
    ('ногтевого сервиса', [
        'Делать маникюр и педикюр: форма, кутикула',
        'Полировать и укреплять ногтевую пластину',
        'Покрывать гелем и лаком, делать дизайн',
        'Стерилизовать инструменты и менять расходники',
        'Следить за состоянием кожи и ногтей',
    ]),
    ('спа-салона', [
        'Составлять график мастеров и записи',
        'Следить за загрузкой кабинетов',
        'Закупать косметику, бельё и расходники',
        'Контролировать стерильность и порядок',
        'Разбирать отзывы и жалобы клиентов',
    ]),
    ('шампунист', [
        'Мыть голову и делать массаж кожи',
        'Подбирать шампунь и уход по типу волос',
        'Наносить маски и кондиционер',
        'Сушить волосы и укладывать',
        'Следить за температурой воды и чистотой',
    ]),
    ('директор по продажам', [
        'Ставить план и разбивать его по менеджерам',
        'Строить воронку, скрипты и стандарты',
        'Нанимать, обучать и аттестовать команду',
        'Вести ключевых клиентов и крупные сделки',
        'Разбирать отчёты и добиваться плана',
    ]),
    ('пункта проката', [
        'Выдавать и принимать прокатный инвентарь',
        'Проверять исправность и комплектность',
        'Оформлять договор, залог и оплату',
        'Чистить и чинить снаряжение',
        'Следить за сроками возврата',
    ]),
    ('страховой агент', [
        'Находить клиентов и объяснять условия',
        'Подбирать полис и считать премию',
        'Оформлять договор и проверять документы',
        'Помогать с заявлением при страховом случае',
        'Продлевать полисы и вести базу клиентов',
    ]),
    ('телемаркетолог', [
        'Звонить по базе и представляться',
        'Рассказывать о продукте по скрипту',
        'Выявлять потребность и снимать возражения',
        'Записывать на встречу или передавать менеджеру',
        'Фиксировать результат звонка в CRM',
    ]),
    ('торговый агент', [
        'Объезжать магазины и проверять выкладку',
        'Принимать заказы и договариваться о поставке',
        'Оформлять накладные и следить за оплатой',
        'Продвигать новинки и акции',
        'Собирать остатки и отчёты о визитах',
    ]),
    ('медицинской информатике', [
        'Настраивать и поддерживать медицинские системы',
        'Внедрять электронные карты и расписания',
        'Обучать врачей работать в программе',
        'Следить за защитой персональных данных',
        'Готовить выгрузки и отчёты для статистики',
    ]),
    ('гис-специалист', [
        'Собирать карты, слои и пространственные данные',
        'Оцифровывать границы и объекты на карте',
        'Проверять точность координат и топологию',
        'Делать тематические карты и схемы',
        'Публиковать слои и настраивать ГИС-сервер',
    ]),
    ('управлению документацией', [
        'Вести номенклатуру дел и реестр документов',
        'Контролировать сроки исполнения и подписи',
        'Организовывать архив и выдачу копий',
        'Готовить приказы, протоколы и письма',
        'Следить за электронным документооборотом',
    ]),
    ('операционных исследований', [
        'Собирать данные о загрузке и издержках',
        'Строить модели очередей, запасов и потоков',
        'Искать узкие места в процессах',
        'Считать эффект от изменений',
        'Готовить отчёты и рекомендации руководителям',
    ]),
    ('предприниматель', [
        'Искать проблему и проверять спрос',
        'Собирать первую команду и продукт',
        'Искать деньги: гранты, инвесторы, выручка',
        'Отвечать за юридические и налоговые вопросы',
        'Нанимать людей по мере роста',
    ]),
    ('директор по инжинирингу', [
        'Отвечать за сроки и качество разработки',
        'Ставить инженерные процессы и стандарты',
        'Нанимать и растить руководителей команд',
        'Распределять бюджет и ресурсы',
        'Выбирать технологии и отчитываться перед советом',
    ]),
    ('маркетолог / digital-маркетолог', [
        'Изучать аудиторию и конкурентов',
        'Составлять план кампаний и бюджет',
        'Запускать рекламу и вести соцсети',
        'Считать стоимость заявки и конверсию',
        'Тестировать гипотезы и отчитываться',
    ]),
    ('маркетинговый аналитик', [
        'Собирать данные из рекламы и CRM',
        'Считать воронку, CAC и окупаемость',
        'Строить отчёты и дашборды',
        'Искать каналы с дешёвыми заявками',
        'Проверять гипотезы и объяснять цифры',
    ]),
    ('ресторана быстрого питания', [
        'Принимать заказы на кассе и в приложении',
        'Объяснять меню и собирать комбо',
        'Следить за чистотой зала и столиков',
        'Проверять комплектность и выдавать заказ',
        'Закрывать смену и передавать её следующему',
    ]),
    ('работник фастфуда', [
        'Готовить блюда по стандарту и таймеру',
        'Собирать заказы на линии и упаковывать',
        'Мыть оборудование и держать чистоту',
        'Следить за сроками и остатками продуктов',
        'Помогать на кассе в час пик',
    ]),
    ('организатор досуга', [
        'Составлять программу мероприятий и праздников',
        'Договариваться с ведущими, артистами и площадкой',
        'Закупать реквизит, призы и угощения',
        'Встречать гостей и вести программу',
        'Считать бюджет и разбирать итоги',
    ]),
    ('адаптивной физической культуре', [
        'Оценивать возможности и ограничения человека',
        'Подбирать упражнения и нагрузку под диагноз',
        'Вести занятия в зале, бассейне или на дому',
        'Страховать ученика и подбирать оборудование',
        'Следить за самочувствием и вести дневник',
    ]),
    ('помощник учителя', [
        'Готовить раздаточный материал и класс к уроку',
        'Помогать ученикам с заданиями',
        'Следить за дисциплиной и порядком',
        'Проверять тетради и простые работы',
        'Замещать учителя по плану',
    ]),
    ('капельдинер', [
        'Проверять билеты и приглашения на входе',
        'Помогать найти места в зале',
        'Следить за порядком и тишиной',
        'Отвечать на вопросы о программе',
        'Убирать зал после мероприятия',
    ]),
]


def _role_hit(low: str, key: str) -> int:
    """Позиция ключа роли в названии (в нижнем регистре) или -1.

    Ключ ищется по границе слова, иначе «руководитель» попадал бы в ключ
    «водитель», а «культурологии» — в «уролог». Ключ с «+» в начале ищется
    и после дефиса: «врач-кардиолог» ловится ключом «+кардиолог».
    """
    inner = key.startswith("+")
    # Ключ приводим к нижнему регистру: иначе «инженер КИПиА» никогда не
    # совпал бы с названием в нижнем регистре, и ключ молча не работал бы.
    k = (key[1:] if inner else key).lower()
    start = 0
    while True:
        i = low.find(k, start)
        if i < 0:
            return -1
        prev = low[i - 1] if i else ""
        if not prev or (not prev.isalpha() and (inner or prev != "-")):
            return i
        start = i + 1


# Общие ключи ролей: срабатывают только если уточняющий не подошёл. Без этого
# разделения порядок в списке решает всё — «руководител» стоял выше и затирал
# «руководителя лаборатории» и отделы, «врач» — «врача-кардиолог», «учитель» —
# «учителя начальных классов». Уточняющие ключи в ROLE_DUTIES идут выше общих,
# но полагаться на порядок хрупко: новый уточняющий ключ легко поставить ниже.
ROLE_BROAD_KEYS = frozenset({
    "руководител", "врач", "учитель", "педагог", "воспитатель", "инженер",
    "оператор", "техник", "программист", "менеджер", "мастер", "специалист",
    "работник", "+преподаватель", "+техник", "+менеджер", "+программист",
    "+инженер", "+врач",
})


def _role_key(name: str) -> str | None:
    """Ключ роли по названию: уточняющий раньше общего, как в `_role_duties`.

    Ключ — признак роли для группировки дублей (`tools/make_profession_groups.py`):
    «Менеджер по продажам» и «Руководитель отдела продаж» получают разные
    ключи, а «Водитель автобуса» и «Водитель троллейбуса» — один («водитель»).
    """
    low = name.lower()
    for broad in (False, True):
        for key, _duties in ROLE_DUTIES:
            if (key in ROLE_BROAD_KEYS) is not broad:
                continue
            if _role_hit(low, key) >= 0:
                return key
    return None


def _role_duties(name: str) -> list[str] | None:
    """Обязанности роли по названию: сначала уточняющий ключ, потом общий."""
    key = _role_key(name)
    if key is None:
        return None
    for k, duties in ROLE_DUTIES:
        if k == key:
            return list(duties)
    return None


# Рост по конкретной роли: вход и куда расти. То, чего здесь нет, получает
# формулу по названию (см. `_profession_path`): «младший <профессия>» →
# «старший <профессия>» — так рост перестаёт быть общим на всё направление.
ROLE_PATHS: list[tuple[str, list[str], list[str]]] = [
    ("телохранитель", ["Охранник / сотрудник ЧОП", "Телохранитель без опыта"],
     ["Старший телохранитель", "Руководитель личной охраны"]),
    ("оператор аттракциона", ["Помощник оператора аттракциона", "Оператор аттракциона"],
     ["Старший оператор аттракциона", "Администратор парка развлечений"]),
    ("начальник рудника", ["Горный мастер", "Начальник участка"],
     ["Директор по производству", "Технический директор предприятия"]),
    ("event-менеджер", ["Помощник организатора мероприятий", "Координатор событий"],
     ["Старший менеджер событий", "Руководитель агентства"]),
    ("повар", ["Помощник повара", "Повар на заготовках"],
     ["Су-шеф", "Шеф-повар"]),
    ("врач", ["Ординатор / интерн", "Врач общей практики"],
     ["Заведующий отделением", "Врач — эксперт высшей категории"]),
    ("учитель", ["Ассистент учителя", "Учитель-стажёр"],
     ["Методист", "Завуч / директор школы"]),
    ("+программист", ["Стажёр-разработчик", "Junior-разработчик"],
     ["Senior-разработчик", "Тимлид / архитектор"]),
    ("+разработчик", ["Стажёр-разработчик", "Junior-разработчик"],
     ["Senior-разработчик", "Тимлид / архитектор"]),
    ("бухгалтер", ["Помощник бухгалтера", "Бухгалтер на первичную документацию"],
     ["Главный бухгалтер", "Финансовый директор"]),
    ("водитель", ["Водитель-стажёр", "Водитель категории B"],
     ["Старший водитель", "Диспетчер / начальник автоколонны"]),
    ("охранник", ["Стажёр охраны", "Охранник объекта"],
     ["Старший смены", "Начальник службы безопасности"]),
    ("продавец", ["Стажёр торгового зала", "Продавец-консультант"],
     ["Старший продавец", "Администратор / управляющий магазина"]),
    ("сварщик", ["Подсобный рабочий", "Сварщик 3-го разряда"],
     ["Сварщик 5–6 разряда", "Мастер участка"]),
    ("+электрик", ["Помощник электромонтёра", "Электромонтёр"],
     ["Старший электромонтёр", "Главный энергетик"]),
    ("слесарь", ["Ученик слесаря", "Слесарь-ремонтник"],
     ["Слесарь 5–6 разряда", "Мастер участка"]),
    ("механик", ["Помощник механика", "Механик по обслуживанию"],
     ["Старший механик", "Начальник ремонтной службы"]),
    ("инженер", ["Инженер-стажёр", "Инженер-конструктор"],
     ["Ведущий инженер", "Главный инженер проекта"]),
    ("+медсестра", ["Санитарка", "Медсестра поста"],
     ["Старшая медсестра", "Главная медсестра"]),
    ("фармацевт", ["Фармацевт-стажёр", "Фармацевт зала"],
     ["Старший фармацевт", "Заведующий аптекой"]),
    ("юрист", ["Помощник юриста", "Юрист по договорам"],
     ["Ведущий юрист", "Руководитель юридического отдела"]),
    ("+дизайнер", ["Junior-дизайнер", "Дизайнер-исполнитель"],
     ["Senior-дизайнер", "Арт-директор"]),
    ("+психолог", ["Помощник психолога", "Психолог-консультант"],
     ["Ведущий специалист", "Руководитель службы / частная практика"]),
    ("пожарный", ["Стажёр пожарной части", "Пожарный"],
     ["Командир отделения", "Начальник караула"]),
    ("спасатель", ["Стажёр отряда", "Спасатель"],
     ["Командир отделения", "Начальник отряда"]),
    ("+тренер", ["Помощник тренера", "Инструктор групповых программ"],
     ["Старший тренер", "Руководитель клуба / сборной"]),
    ("парикмахер", ["Помощник мастера", "Парикмахер-стажёр"],
     ["Топ-мастер", "Владелец салона"]),
    ("повар-сушист", ["Помощник повара", "Сушист-стажёр"],
     ["Су-шеф", "Шеф-повар"]),
    ("бармен", ["Помощник бармена", "Бармен"],
     ["Старший бармен", "Управляющий бара"]),
    ("официант", ["Стажёр зала", "Официант"],
     ["Старший официант", "Менеджер зала"]),
    ("полицейский", ["Курсант", "Полицейский"],
     ["Старший оперуполномоченный", "Начальник подразделения"]),
    ("следователь", ["Помощник следователя", "Следователь"],
     ["Старший следователь", "Руководитель следственного отдела"]),
    ("агроном", ["Агроном-стажёр", "Агроном"],
     ["Главный агроном", "Руководитель хозяйства"]),
    ("+технолог", ["Техник-технолог", "Технолог"],
     ["Ведущий технолог", "Начальник технологического отдела"]),
    ("диспетчер", ["Оператор", "Диспетчер"],
     ["Старший диспетчер", "Начальник транспортного отдела"]),
    ("кладовщик", ["Стажёр склада", "Кладовщик"],
     ["Старший кладовщик", "Начальник склада"]),
    ("курьер", ["Курьер-стажёр", "Курьер"],
     ["Старший курьер", "Супервайзер доставки"]),
    ("+машинист", ["Помощник машиниста", "Машинист"],
     ["Старший машинист", "Начальник участка"]),
    ("+геодезист", ["Помощник геодезиста", "Геодезист"],
     ["Ведущий геодезист", "Начальник изыскательской партии"]),
    # --- Волна 1: IT и управление (остаток П16) ---
    ("devops", ["Системный администратор", "Junior DevOps"],
     ["DevOps-инженер", "SRE / руководитель инфраструктуры"]),
    ("data scientist", ["Аналитик данных", "Junior Data Scientist"],
     ["Data Scientist", "Lead DS / ML-архитектор"]),
    ("аналитик данных", ["Стажёр-аналитик", "Junior-аналитик"],
     ["Аналитик данных", "Lead-аналитик / руководитель отдела"]),
    ("qa-инженер", ["Стажёр тестировщик", "Junior QA"],
     ["QA-инженер", "Lead QA / руководитель тестирования"]),
    ("тестировщик", ["Стажёр тестировщик", "Junior-тестировщик"],
     ["Тестировщик", "Lead-тестировщик / QA-лид"]),
    ("системный аналитик", ["Бизнес-аналитик", "Системный аналитик"],
     ["Ведущий системный аналитик", "Руководитель отдела аналитики"]),
    ("архитектор по", ["Разработчик", "Tech Lead"],
     ["Архитектор ПО", "CTO / технический директор"]),
    ("tech lead", ["Разработчик", "Senior-разработчик"],
     ["Tech Lead", "Руководитель разработки / CTO"]),
    ("генеральный директор", ["Руководитель направления", "Заместитель директора"],
     ["Генеральный директор (CEO)", "Советник / собственник"]),
    ("руководитель проектов", ["Координатор проектов", "Помощник руководителя"],
     ["Менеджер проектов", "Директор по развитию / операционный директор"]),
    ("project manager", ["Координатор проектов", "Помощник руководителя"],
     ["Менеджер проектов", "Директор по развитию / операционный директор"]),
    ("менеджер по продукту", ["Аналитик", "Product-менеджер"],
     ["Senior Product Manager", "Директор по продукту (CPO)"]),
    ("product manager", ["Аналитик", "Product-менеджер"],
     ["Senior Product Manager", "Директор по продукту (CPO)"]),
    ("менеджер по продажам", ["Менеджер по работе с клиентами", "Специалист по продажам"],
     ["Руководитель отдела продаж", "Коммерческий директор"]),
    ("hr-менеджер", ["Рекрутер", "Специалист по подбору"],
     ["HR-менеджер", "Директор по персоналу (HRD)"]),
    ("операционный директор", ["Руководитель отдела", "Заместитель директора"],
     ["Операционный директор (COO)", "Советник / собственник"]),
    ("предприниматель", ["Специалист", "Основатель стартапа"],
     ["Предприниматель", "Инвестор / ментор"]),
    # --- Волна 2: финансы и право (остаток П16) ---
    ('финансовый аналитик', ['Стажёр-аналитик', 'Младший аналитик'], ['Финансовый аналитик', 'Руководитель финансового анализа']),
    ('финансовый директор', ['Финансовый менеджер', 'Главный бухгалтер'], ['Финансовый директор (CFO)', 'Финансовый директор группы компаний']),
    ('инвест-банкир', ['Аналитик', 'Младший банкир'], ['Инвест-банкир', 'Партнёр / директор направления']),
    ('аудитор', ['Помощник аудитора', 'Аудитор-стажёр'], ['Аудитор', 'Партнёр аудиторской фирмы']),
    ('налоговый консультант', ['Специалист по налогам', 'Помощник консультанта'], ['Налоговый консультант', 'Руководитель налоговой практики']),
    ('экономист', ['Ассистент экономиста', 'Младший экономист'], ['Экономист', 'Главный экономист / руководитель отдела']),
    ('трейдер', ['Стажёр', 'Младший трейдер'], ['Трейдер', 'Руководитель Trading-направления']),
    ('кредитный аналитик', ['Специалист по кредитам', 'Ассистент аналитика'], ['Кредитный аналитик', 'Руководитель кредитного отдела']),
    ('андеррайтер', ['Специалист', 'Младший андеррайтер'], ['Андеррайтер', 'Главный андеррайтер']),
    ('биржевой брокер', ['Стажёр', 'Помощник брокера'], ['Биржевой брокер', 'Руководитель брокерского дома']),
    ('инвестиционный аналитик', ['Стажёр-аналитик', 'Младший аналитик'], ['Инвестиционный аналитик', 'Руководитель инвестиционного отдела']),
    ('казначей', ['Финансовый аналитик', 'Ведущий казначей'], ['Казначей', 'Директор по казначейству']),
    ('кассир', ['Стажёр кассира', 'Кассир-стажёр'], ['Кассир', 'Старший кассир / контролёр кассы']),
    ('кредитный инспектор', ['Специалист по кредитам', 'Инспектор-стажёр'], ['Кредитный инспектор', 'Руководитель кредитного контроля']),
    ('налоговый специалист', ['Помощник бухгалтера', 'Специалист по учёту'], ['Налоговый специалист', 'Главный налоговый специалист']),
    ('начальник планово-экономического отдела', ['Экономист', 'Ведущий экономист'], ['Начальник планово-экономического отдела', 'Финансовый директор']),
    ('начальник финансового отдела', ['Финансовый менеджер', 'Главный бухгалтер'], ['Начальник финансового отдела', 'Финансовый директор (CFO)']),
    ('оценщик', ['Помощник оценщика', 'Специалист по оценке'], ['Оценщик', 'Руководитель оценочной компании']),
    ('риск-менеджер', ['Аналитик', 'Специалист по рискам'], ['Риск-менеджер', 'Директор по рискам (CRO)']),
    ('руководитель отдела страхования', ['Специалист по страхованию', 'Андеррайтер'], ['Руководитель отдела страхования', 'Директор по страхованию']),
    ('специалист по взысканию задолженности', ['Специалист', 'Юрист по взысканию'], ['Специалист по взысканию задолженности', 'Руководитель отдела взыскания']),
    ('специалист по кредитованию', ['Специалист по документам', 'Помощник клиента'], ['Специалист по кредитованию', 'Руководитель направления кредитования']),
    ('специалист по страхованию', ['Специалист по документам', 'Ассистент агента'], ['Специалист по страхованию', 'Руководитель страхового агентства']),
    ('специалист по ценообразованию', ['Аналитик', 'Экономист'], ['Специалист по ценообразованию', 'Руководитель отдела ценообразования']),
    ('финансовый контролер', ['Аудитор', 'Финансовый аналитик'], ['Финансовый контролер', 'Директор по внутреннему контролю']),
    ('финансовый менеджер', ['Финансовый аналитик', 'Бухгалтер'], ['Финансовый менеджер', 'Финансовый директор (CFO)']),
    ('актуарий', ['Специалист по расчётам', 'Ассистент актуария'], ['Актуарий', 'Главный актуарий / руководитель actuarial-отдела']),
    ('управляющий инвестиционным фондом', ['Аналитик', 'Портфельный менеджер'], ['Управляющий инвестиционным фондом', 'Партнёр фонда']),
    ('аджастер', ['Специалист по урегулированию', 'Оценщик'], ['Аджастер', 'Руководитель отдела урегулирования']),
    ('специалист по регуляторным вопросам', ['Юрист', 'Специалист по комплаенсу'], ['Специалист по регуляторным вопросам', 'Директор по комплаенсу']),
    ('финансовый советник', ['Специалист', 'Ассистент советника'], ['Финансовый советник', 'Руководитель направления / частная практика']),
    ('кредитный консультант', ['Специалист', 'Помощник консультанта'], ['Кредитный консультант', 'Руководитель кредитного консультирования']),
    ('налоговый инспектор', ['Специалист', 'Инспектор-стажёр'], ['Налоговый инспектор', 'Руководитель инспекции']),
    ('квант-аналитик', ['Аналитик данных', 'Junior-разработчик'], ['Квант-аналитик', 'Head of Quant / руководитель направления']),
    ('фрод-аналитик', ['Специалист по безопасности', 'Аналитик'], ['Фрод-аналитик', 'Руководитель антифрод-направления']),
    ('специалист по биллингу', ['Специалист по расчётам', 'Оператор'], ['Специалист по биллингу', 'Руководитель биллинга']),
    ('бэк-офис брокера', ['Оператор', 'Специалист по расчётам'], ['Бэк-офис брокера', 'Руководитель бэк-офиса']),
    ('специалист по открытию счетов', ['Оператор', 'Специалист по документам'], ['Специалист по открытию счетов', 'Руководитель операционного блока']),
    ('специалист по страховым выплатам', ['Специалист по документам', 'Оператор'], ['Специалист по страховым выплатам', 'Руководитель отдела выплат']),
    ('оценщик движимого имущества', ['Помощник оценщика', 'Специалист по оценке'], ['Оценщик движимого имущества', 'Руководитель оценочной компании']),
    ('оценщик недвижимости', ['Помощник оценщика', 'Специалист по оценке'], ['Оценщик недвижимости', 'Руководитель оценочной компании']),
    ('финансовый инспектор', ['Специалист', 'Инспектор-стажёр'], ['Финансовый инспектор', 'Руководитель контрольного органа']),
    ('адвокат', ['Стажёр / помощник', 'Младший адвокат'], ['Адвокат', 'Руководитель адвокатского образования']),
    ('судья', ['Секретарь судебного заседания', 'Помощник судьи'], ['Судья', 'Председательствующий / судья высшей инстанции']),
    ('нотариус', ['Помощник нотариуса', 'Специалист по документам'], ['Нотариус', 'Руководитель нотариальной палаты / частная практика']),
    ('помощник адвоката', ['Стажёр', 'Секретарь'], ['Помощник адвоката', 'Адвокат']),
    ('помощник нотариуса', ['Стажёр', 'Делопроизводитель'], ['Помощник нотариуса', 'Нотариус']),
    ('юридического отдела', ['Юрист', 'Специалист по договорам'], ['Руководитель юридического отдела (GLA)', 'Директор по правовым вопросам']),
    ('секретарь судебного', ['Делопроизводитель', 'Помощник'], ['Секретарь судебного заседания', 'Секретарь суда / специалист по делопроизводству']),
    ('юрисконсульт', ['Помощник юриста', 'Специалист по договорам'], ['Юрисконсульт', 'Руководитель юридического отдела']),
    ('помощник судьи', ['Специалист по делопроизводству', 'Секретарь'], ['Помощник судьи', 'Судья']),
    ('арбитр', ['Юрист', 'Медиатор-стажёр'], ['Арбитр / медиатор', 'Руководитель арбитражного центра']),
    ('депутат', ['Помощник депутата', 'Специалист по работе с обращениями'], ['Депутат', 'Руководитель фракции / аппарата']),
    ('эксперт-криминалист', ['Специалист-криминалист', 'Лаборант'], ['Эксперт-криминалист', 'Руководитель экспертной службы']),
    ('стенографист', ['Секретарь', 'Специалист по протоколам'], ['Судебный стенографист', 'Руководитель протокольного отдела']),
    ('инспектор по пробации', ['Социальный работник', 'Специалист по реабилитации'], ['Инспектор по пробации', 'Руководитель службы пробации']),
    # --- Волна 3: медицина (остаток П16) ---
    ('стоматолог-хирург', ['Стоматолог', 'Хирург-стоматолог'], ['Стоматолог-хирург', 'Главный стоматолог-хирург / руководитель клиники']),
    ('стоматолог детский', ['Стоматолог', 'Детский стоматолог-стажёр'], ['Стоматолог детский', 'Главный детский стоматолог / руководитель отделения']),
    ('стоматолог-ортопед', ['Стоматолог-ортопед', 'Ортодонт-стажёр'], ['Стоматолог-ортопед', 'Ведущий ортопед / руководитель клиники']),
    ('стоматолог-терапевт', ['Стоматолог', 'Стоматолог-терапевт-стажёр'], ['Стоматолог-терапевт', 'Ведущий стоматолог-терапевт / руководитель клиники']),
    ('стоматолог', ['Стоматолог-ординатор', 'Стоматолог-стажёр'], ['Стоматолог', 'Главный стоматолог / руководитель клиники']),
    ('зубной техник', ['Стоматологический техник', 'Зубной техник-стажёр'], ['Зубной техник', 'Старший зубной техник / руководитель зуботехнической лаборатории']),
    ('детский хирург', ['Хирург', 'Детский хирург-стажёр'], ['Детский хирург', 'Главный детский хирург / заведующий детской хирургией']),
    ('хирургический ассистент', ['Стажёр операционной', 'Ассистент хирурга'], ['Хирургический ассистент', 'Операционная сестра / старший ассистент']),
    ('хирургический техник', ['Стажёр операционной', 'Хирургический техник-стажёр'], ['Хирургический техник', 'Старший хирургический техник / руководитель оперблока']),
    ('хирург', ['Хирург-ординатор', 'Хирург-стажёр'], ['Хирург', 'Главный хирург / заведующий хирургическим отделением']),
    ('анестезиолога', ['Ассистент анестезиолога', 'Врач-стажёр'], ['Ассистент анестезиолога', 'Анестезиолог-реаниматолог']),
    ('акушерка', ['Акушерка', 'Акушерка-стажёр'], ['Акушерка', 'Старшая акушерка / заведующая родильным отделением']),
    ('госпиталист', ['Ординатор', 'Врач-госпиталист'], ['Госпиталист', 'Заведующий отделением / главный врач']),
    ('судебно-медицинский', ['Судебный медик', 'Судебно-медицинский эксперт-стажёр'], ['Коронер / судебно-медицинский эксперт', 'Главный судебно-медицинский эксперт']),
    ('помощник медицинской сестры', ['Сиделка', 'Младший медперсонал'], ['Помощник медицинской сестры', 'Медицинская сестра']),
    ('медицинская сестра', ['Медицинская сестра', 'Медбрат'], ['Медицинская сестра', 'Старшая медицинская сестра / главная медсестра']),
    ('санитар', ['Санитар', 'Младший медперсонал'], ['Санитар', 'Старший санитар / заведующий хозяйством отделения']),
    ('медицинский ассистент', ['Медицинский ассистент-стажёр', 'Операционист'], ['Медицинский ассистент', 'Старший медицинский ассистент / администратор клиники']),
    ('психиатрической клинике', ['Санитар', 'Помощник в психиатрической клинике'], ['Помощник в психиатрической клинике', 'Старший помощник / медбрат психиатрический']),
    ('общественный медицинский', ['Медсанработник', 'Общественный медицинский работник'], ['Общественный медицинский работник', 'Координатор программ здоровья']),
    ('медицинский секретарь', ['Секретарь клиники', 'Регистратор'], ['Медицинский секретарь', 'Администратор клиники / управляющий медцентром']),
    ('специалист по работе с пациентами', ['Специалист call-центра', 'Администратор'], ['Специалист по работе с пациентами', 'Руководитель клиентского сервиса клиники']),
    ('специалист по медицинским записям', ['Оператор ввода данных', 'Медицинский регистратор'], ['Специалист по медицинским записям', 'Руководитель отдела медицинских записей']),
    ('медицинский транскрибатор', ['Специалист по расшифровке', 'Оператор'], ['Медицинский транскрибатор', 'Руководитель отдела транскрибации']),
    ('ассистент физиотерапевта', ['Стажёр', 'Ассистент физиотерапевта'], ['Ассистент физиотерапевта', 'Физиотерапевт']),
    ('помощник физиотерапевта', ['Стажёр', 'Помощник физиотерапевта'], ['Помощник физиотерапевта', 'Физиотерапевт']),
    ('физиотерапевт', ['Физиотерапевт', 'Специалист ЛФК'], ['Физиотерапевт / реабилитолог', 'Главный реабилитолог / заведующий физиоотделением']),
    ('ассистент эрготерапевта', ['Стажёр', 'Ассистент эрготерапевта'], ['Ассистент эрготерапевта', 'Эрготерапевт']),
    ('помощник эрготерапевта', ['Стажёр', 'Помощник эрготерапевта'], ['Помощник эрготерапевта', 'Эрготерапевт']),
    ('эрготерапевт', ['Эрготерапевт', 'Специалист по адаптации'], ['Эрготерапевт', 'Руководитель реабилитации']),
    ('инструктор лфк', ['Инструктор ЛФК', 'Специалист по лечебной физкультуре'], ['Инструктор ЛФК', 'Старший инструктор ЛФК / руководитель отделения ЛФК']),
    ('респираторный терапевт', ['Респираторный терапевт', 'Специалист по дыхательной терапии'], ['Респираторный терапевт', 'Старший респираторный терапевт / заведующий отделением']),
    ('радиотерапевт', ['Радиотерапевт', 'Специалист лучевой терапии'], ['Радиотерапевт', 'Главный радиотерапевт / заведующий отделением лучевой терапии']),
    ('мануальный терапевт', ['Мануальный терапевт', 'Остеопат-стажёр'], ['Мануальный терапевт', 'Ведущий мануальный терапевт / частная практика']),
    ('терапевт по досугу', ['Терапевт по досугу', 'Ассистент по реабилитации'], ['Терапевт по досугу', 'Руководитель реабилитационных программ']),
    ('арт-терапевт', ['Арт-терапевт', 'Психолог-стажёр'], ['Арт-терапевт', 'Руководитель арт-терапевтических программ']),
    ('музыкальный терапевт', ['Музыкальный терапевт', 'Психолог-стажёр'], ['Музыкальный терапевт', 'Руководитель музыкально-терапевтических программ']),
    ('рефлексотерапевт', ['Рефлексотерапевт', 'Иглорефлексотерапевт-стажёр'], ['Рефлексотерапевт', 'Ведущий рефлексотерапевт / частная практика']),
    ('реабилитации слабовидящих', ['Специалист по реабилитации', 'Ортоптист-ассистент'], ['Специалист по реабилитации слабовидящих', 'Руководитель центра реабилитации']),
    ('рентген-лаборант', ['Рентген-лаборант', 'Фельдшер-лаборант'], ['Рентген-лаборант', 'Старший рентген-лаборант / заведующий рентгенкабинетом']),
    ('фельдшер-лаборант', ['Фельдшер-лаборант', 'Медицинский лабораторный техник'], ['Фельдшер-лаборант', 'Заведующий лабораторией']),
    ('фельдшер скорой', ['Фельдшер скорой помощи', 'Фельдшер-стажёр'], ['Фельдшер скорой помощи', 'Старший фельдшер / заведующий станцией скорой помощи']),
    ('лабораторный техник', ['Медицинский лабораторный техник', 'Лаборант-стажёр'], ['Медицинский лабораторный техник', 'Старший лабораторный техник / заведующий лабораторией']),
    ('+гистолог', ['Техник-гистолог', 'Лаборант-стажёр'], ['Техник-гистолог', 'Старший техник-гистолог / заведующий гистологией']),
    ('цитогенетик', ['Цитогенетик', 'Лаборант-стажёр'], ['Цитогенетик', 'Главный цитогенетик / руководитель лаборатории']),
    ('цитотехнолог', ['Цитотехнолог', 'Лаборант-стажёр'], ['Цитотехнолог', 'Старший цитотехнолог / заведующий цитологией']),
    ('техник мрт', ['Техник МРТ', 'Рентген-лаборант'], ['Техник МРТ', 'Старший техник МРТ / заведующий МРТ-отделением']),
    ('диагностике сердца', ['Специалист функциональной диагностики', 'Врач-стажёр'], ['Специалист по функциональной диагностике сердца', 'Главный специалист по функциональной диагностике']),
    ('нейрофизиолог', ['Нейрофизиолог-техник', 'Лаборант-стажёр'], ['Нейрофизиолог-техник', 'Старший нейрофизиолог-техник / заведующий диагностикой']),
    ('эндоскопист', ['Эндоскопист-техник', 'Медицинская сестра'], ['Эндоскопист-техник', 'Старший эндоскопист-техник / заведующий эндоскопией']),
    ('дозиметрист', ['Медицинский дозиметрист', 'Физик-стажёр'], ['Медицинский дозиметрист', 'Главный медицинский дозиметрист']),
    ('флеботомист', ['Флеботомист', 'Медицинская сестра'], ['Флеботомист', 'Старший флеботомист / заведующий процедурным кабинетом']),
    ('нутрициолог', ['Диетолог-ассистент', 'Специалист по питанию'], ['Диетолог / нутрициолог', 'Главный специалист по питанию / руководитель центра']),
    ('диетсестра', ['Диетсестра', 'Медицинская сестра'], ['Диетсестра', 'Старшая диетсестра / заведующий производством питания']),
    ('фармаколог', ['Фармаколог', 'Провизор-стажёр'], ['Фармаколог', 'Главный фармаколог / руководитель клинических исследований']),
    ('эпидемиолог', ['Эпидемиолог', 'Врач-гигиенист'], ['Эпидемиолог', 'Главный эпидемиолог / руководитель центра гигиены']),
    ('оптометрист', ['Оптометрист', 'Ассистент оптометриста'], ['Оптометрист', 'Ведущий оптометрист / руководитель клиники']),
    ('подиатр', ['Подиатр', 'Медицинский ассистент'], ['Подиатр', 'Ведущий подиатр / частная практика']),
    ('аудиолог', ['Аудиолог', 'Специалист по слухопротезированию'], ['Аудиолог', 'Главный аудиолог / руководитель центра слуха']),
    ('ортоптист', ['Ортоптист', 'Ассистент ортоптиста'], ['Ортоптист', 'Ведущий ортоптист / руководитель отделения']),
    ('протезист', ['Протезист-ортезист', 'Техник-стажёр'], ['Протезист-ортезист', 'Главный протезист / руководитель мастерской']),
    ('слухопротезированию', ['Специалист по слухопротезированию', 'Аудиолог-ассистент'], ['Специалист по слухопротезированию', 'Руководитель центра слухопротезирования']),
    ('генетический консультант', ['Генетик-консультант', 'Врач-генетик'], ['Генетический консультант', 'Главный генетический консультант / руководитель отдела']),
    ('ассистент логопеда', ['Ассистент логопеда', 'Специалист по реабилитации'], ['Ассистент логопеда', 'Логопед / дефектолог']),
    ('техник по медицинским изделиям', ['Техник по медизделиям', 'Инженер-стажёр'], ['Техник по медицинским изделиям', 'Старший техник / руководитель сервисной службы']),
    ('специалист по подготовке медицинского оборудования', ['Техник', 'Специалист по оборудованию'], ['Специалист по подготовке медицинского оборудования', 'Руководитель сервисной службы']),
    ('клинических данных', ['Менеджер клинических данных', 'Координатор исследований'], ['Менеджер клинических данных', 'Руководитель отдела клинических данных']),
    ('координатор клинических', ['Координатор клинических исследований', 'Ассистент исследователя'], ['Координатор клинических исследований', 'Руководитель клинических исследований']),
    ('директор медицинского центра', ['Управляющий клиникой', 'Заместитель директора'], ['Директор медицинского центра', 'Управляющий сетью клиник']),
    ('заведующий аптекой', ['Провизор', 'Фармацевт-стажёр'], ['Заведующий аптекой', 'Главный провизор / сетевой управляющий']),
    ('заведующий отделением', ['Врач-специалист', 'Заместитель заведующего'], ['Заведующий отделением', 'Главный врач / заместитель главного врача']),
    # --- Волна 4: наука и образование (остаток П16) ---
    ('аспирант', ['Аспирант-исследователь', 'Лаборант-исследователь'], ['Аспирант-исследователь', 'Научный сотрудник / кандидат наук']),
    ('ассистент исследователя', ['Стажёр-исследователь', 'Лаборант'], ['Ассистент исследователя', 'Научный сотрудник / руководитель лаборатории']),
    ('исследователь опросов', ['Оператор опросов', 'Аналитик-стажёр'], ['Исследователь опросов', 'Руководитель аналитики / менеджер исследований']),
    ('медицинский исследователь', ['Лаборант-исследователь', 'Ассистент исследователя'], ['Медицинский исследователь', 'Руководитель клинических исследований']),
    ('полевой исследователь', ['Полевой помощник', 'Стажёр-исследователь'], ['Полевой исследователь / экспедитор', 'Руководитель экспедиции']),
    ('исследователь', ['Младший научный сотрудник', 'Стажёр-исследователь'], ['Научный сотрудник (исследователь)', 'Главный научный сотрудник / заведующий лабораторией']),
    ('физик / астроном', ['Лаборант-исследователь', 'Аспирант'], ['Физик / астроном', 'Главный научный сотрудник / заведующий обсерваторией']),
    ('химик', ['Лаборант-химик', 'Аспирант-химик'], ['Химик', 'Главный химик / заведующий лабораторией']),
    ('молекулярный биолог', ['Лаборант-исследователь', 'Аспирант'], ['Молекулярный биолог', 'Руководитель молекулярно-биологической лаборатории']),
    ('биолог', ['Лаборант', 'Ассистент исследователя'], ['Биолог / биохимик', 'Главный биолог / заведующий лабораторией']),
    ('математик / статистик', ['Младший научный сотрудник', 'Аспирант'], ['Математик / статистик', 'Главный научный сотрудник / заведующий отделом']),
    ('биостатистик', ['Аналитик', 'Ассистент исследователя'], ['Биостатистик', 'Руководитель биостатистики']),
    ('биоинформатик', ['Специалист по данным', 'Ассистент биоинформатика'], ['Биоинформатик', 'Руководитель биоинформатики']),
    ('+биоинформатик', ['Техник-биоинформатик', 'Лаборант'], ['Техник-биоинформатик', 'Старший техник-биоинформатик / руководитель направления']),
    ('микробиолог', ['Лаборант-микробиолог', 'Ассистент исследователя'], ['Микробиолог', 'Главный микробиолог / заведующий лабораторией']),
    ('генетик', ['Лаборант-генетик', 'Ассистент исследователя'], ['Генетик', 'Главный генетик / руководитель отдела']),
    ('почвовед', ['Лаборант-почвовед', 'Полевой помощник'], ['Почвовед', 'Главный почвовед / руководитель отдела']),
    ('зоолог', ['Лаборант-зоолог', 'Полевой помощник'], ['Зоолог', 'Главный зоолог / заведующий отделом']),
    ('материаловед', ['Лаборант-материаловед', 'Техник-испытатель'], ['Материаловед', 'Главный материаловед / заведующий лабораторией']),
    ('метеоролог', ['Метеоролог-стажёр', 'Оператор наблюдений'], ['Метеоролог', 'Главный метеоролог / заведующий станцией']),
    ('гидролог', ['Техник-гидролог', 'Полевой помощник'], ['Гидролог', 'Главный гидролог / заведующий отделом']),
    ('техник-геолог', ['Техник-геолог', 'Полевой помощник'], ['Техник-геолог', 'Старший техник-геолог / руководитель партии']),
    ('техник-ядерщик', ['Техник-ядерщик', 'Оператор-стажёр'], ['Техник-ядерщик', 'Старший техник-ядерщик / руководитель установки']),
    ('географ', ['Ассистент географа', 'Полевой помощник'], ['Географ', 'Главный географ / заведующий отделом']),
    ('антрополог', ['Ассистент исследователя', 'Полевой помощник'], ['Антрополог / археолог', 'Главный антрополог / руководитель экспедиции']),
    ('историк', ['Архивист', 'Младший научный сотрудник'], ['Историк', 'Главный историк / заведующий отделом']),
    ('социолог', ['Ассистент исследователя', 'Оператор опросов'], ['Социолог', 'Руководитель социологической службы']),
    ('политолог', ['Аналитик-стажёр', 'Младший научный сотрудник'], ['Политолог', 'Главный политолог / руководитель аналитического центра']),
    ('промышленный эколог', ['Эколог-стажёр', 'Инженер-эколог'], ['Промышленный эколог', 'Руководитель экологической службы']),
    ('экологическому надзору', ['Инспектор-стажёр', 'Эколог-специалист'], ['Инспектор по экологическому надзору', 'Руководитель надзорного органа']),
    ('эколог', ['Эколог-лаборант', 'Специалист по охране природы'], ['Эколог', 'Главный эколог / руководитель природоохранного отдела']),
    ('охране природы', ['Инспектор', 'Эколог-стажёр'], ['Специалист по охране природы', 'Руководитель природоохранной организации']),
    ('природным паркам', ['Инспектор парка', 'Экскурсовод-стажёр'], ['Специалист по природным паркам', 'Директор национального парка']),
    ('восстановлению экосистем', ['Эколог-стажёр', 'Ландшафтный дизайнер'], ['Специалист по восстановлению экосистем', 'Руководитель восстановительных программ']),
    ('водным ресурсам', ['Гидролог-стажёр', 'Инженер-эколог'], ['Специалист по водным ресурсам', 'Главный специалист по водным ресурсам']),
    ('климатической политики', ['Аналитик', 'Эколог-стажёр'], ['Аналитик климатической политики', 'Руководитель климатического направления']),
    ('дистанционному зондированию', ['Техник-стажёр', 'Гис-специалист'], ['Специалист по дистанционному зондированию', 'Руководитель центра данных ДЗЗ']),
    ('пищевого производства', ['Лаборант', 'Техник-стажёр'], ['Лаборант пищевого производства', 'Старший лаборант / заведующий лабораторией']),
    ('лаборант-биолог', ['Лаборант', 'Студент-биолог'], ['Лаборант-биолог', 'Старший лаборант-биолог / заведующий отделом']),
    ('лаборант-химик', ['Лаборант', 'Студент-химик'], ['Лаборант-химик', 'Старший лаборант-химик / заведующий отделом']),
    ('лаборант-эколог', ['Лаборант', 'Эколог-стажёр'], ['Лаборант-эколог', 'Старший лаборант-эколог / заведующий лабораторией']),
    ('лаборант', ['Лаборант', 'Техник-лаборатории'], ['Лаборант', 'Старший лаборант / заведующий лабораторией']),
    ('научного подразделения', ['Научный сотрудник', 'Заместитель руководителя'], ['Руководитель научного подразделения', 'Директор по науке / научный руководитель']),
    ('научный журналист', ['Редактор-стажёр', 'Научный сотрудник'], ['Научный журналист', 'Главный редактор научного издания']),
    ('вуза / профессор', ['Ассистент кафедры', 'Доцент-стажёр'], ['Преподаватель вуза / профессор', 'Заведующий кафедрой / ректор']),
    ('репетитор', ['Студент-репетитор', 'Ассистент преподавателя'], ['Преподаватель языков / репетитор', 'Руководитель языковой школы / частная практика']),
    ('преподаватель спо', ['Мастер производственного обучения', 'Ассистент'], ['Преподаватель СПО', 'Старший мастер / заместитель директора']),
    ('методист образовательных', ['Преподаватель', 'Специалист по программам'], ['Методист образовательных программ', 'Руководитель методического отдела']),
    ('методист', ['Методист', 'Преподаватель-методист'], ['Методист / методист-преподаватель', 'Главный методист / руководитель учебного центра']),
    ('ассистент преподавателя', ['Студент-ассистент', 'Лаборант кафедры'], ['Ассистент преподавателя', 'Преподаватель']),
    ('преподаватель', ['Ассистент кафедры', 'Стажёр-преподаватель'], ['Преподаватель', 'Доцент / профессор / заведующий кафедрой']),
    ('воспитатель в общежитии', ['Воспитатель', 'Педагог-стажёр'], ['Воспитатель в общежитии', 'Старший воспитатель / методист']),
    ('воспитатель', ['Воспитатель', 'Педагог-стажёр'], ['Воспитатель', 'Старший воспитатель / заведующий отделением']),
    ('помощник учителя', ['Стажёр', 'Ассистент класса'], ['Помощник учителя', 'Учитель / педагог']),
    ('специальный педагог', ['Педагог-стажёр', 'Ассистент учителя'], ['Специальный педагог', 'Руководитель коррекционной программы']),
    ('дополнительного образования', ['Педагог-стажёр', 'Вожатый'], ['Педагог дополнительного образования', 'Руководитель центра доп. образования']),
    ('андрагог', ['Тренер', 'Специалист по обучению взрослых'], ['Андрагог', 'Руководитель центра обучения взрослых']),
    ('директор учебного заведения', ['Заместитель директора', 'Учитель'], ['Директор учебного заведения / заведующий учебным процессом', 'Директор сети учебных заведений']),
    ('директор детского сада', ['Заведующий отделением', 'Воспитатель'], ['Директор детского сада', 'Директор сети детских садов']),
    ('ректор', ['Проректор', 'Заместитель ректора'], ['Ректор / администратор вуза', 'Попечительский совет / правление']),
    ('куратор', ['Тьютор', 'Наставник'], ['Куратор / тьютор обучения', 'Руководитель программ наставничества']),
    ('библиотекарь', ['Помощник библиотекаря', 'Специалист по документу'], ['Библиотекарь', 'Главный библиотекарь / заведующий библиотечным фондом']),
    ('помощник библиотекаря', ['Стажёр', 'Делопроизводитель'], ['Помощник библиотекаря', 'Библиотекарь']),
    ('биотехнолог', ['Лаборант', 'Ассистент исследователя'], ['Биотехнолог', 'Главный биотехнолог / руководитель производства']),
    ('дефектолог', ['Логопед-стажёр', 'Педагог-стажёр'], ['Дефектолог / логопед', 'Руководитель коррекционной службы']),
    ('няня', ['Сиделка', 'Няня без категории'], ['Няня', 'Старшая няня / администратор семейного центра']),
    ('школьного автобуса', ['Водитель', 'Сопровождающий-стажёр'], ['Сопровождающий школьного автобуса', 'Старший сопровождающий / диспетчер']),
    # --- Волна 5: инженерия и стройка (остаток П16) ---
    ('наладчик', ['Наладчик оборудования'], ['Разряд выше / Мастер участка']),
    ('архитектор', ['Архитектор'], ['Главный архитектор проекта / Партнёр бюро']),
    ('риелтор', ['Риелтор / Менеджер по недвижимости'], ['Ведущий риелтор / Руководитель агентства']),
    ('отделочник', ['Отделочник-универсал'], ['Разряд выше / Мастер участка']),
    ('авиатехник', ['Авиатехник'], ['Разряд выше / Мастер участка']),
    ('автоинструктор', ['Автоинструктор'], ['Разряд выше / Мастер участка']),
    ('автомойщик', ['Автомойщик'], ['Разряд выше / Мастер участка']),
    ('автоэксперт', ['Автоэксперт'], ['Разряд выше / Мастер участка']),
    ('автоэлектрик', ['Автоэлектрик'], ['Разряд выше / Мастер участка']),
    ('арматурщик', ['Арматурщик'], ['Разряд выше / Мастер участка']),
    ('архитектор-градостроитель', ['Архитектор-градостроитель'], ['Главный архитектор проекта / Партнёр бюро']),
    ('архитектор-проектировщик', ['Архитектор-проектировщик'], ['Главный архитектор проекта / Партнёр бюро']),
    ('бетонщик', ['Бетонщик'], ['Разряд выше / Мастер участка']),
    ('взрывник', ['Взрывник'], ['Разряд выше / Мастер участка']),
    ('газорезчик', ['Газорезчик'], ['Разряд выше / Мастер участка']),
    ('директор по качеству', ['Директор по качеству'], ['Заместитель генерального директора / Директор']),
    ('рабочий', ['Дорожный рабочий'], ['Разряд выше / Мастер участка']),
    ('дробильщик', ['Дробильщик'], ['Разряд выше / Мастер участка']),
    ('каменщик', ['Каменщик'], ['Разряд выше / Мастер участка']),
    ('картограф', ['Картограф'], ['Разряд выше / Мастер участка']),
    ('компьютерный мастер', ['Компьютерный мастер'], ['Разряд выше / Мастер участка']),
    ('кочегар/оператор', ['Кочегар/Оператор котельной'], ['Разряд выше / Мастер участка']),
    ('ландшафтный архитектор', ['Ландшафтный архитектор'], ['Разряд выше / Мастер участка']),
    ('маляр', ['Маляр'], ['Разряд выше / Мастер участка']),
    ('мастер по кузовному ремонту', ['Мастер по кузовному ремонту'], ['Старший мастер / Мастер участка']),
    ('мастер по ремонту и обслуживанию бытовой техники', ['Мастер по ремонту и обслуживанию бытовой техники'], ['Старший мастер / Мастер участка']),
    ('мастер-приёмщик', ['Мастер-приёмщик'], ['Старший мастер / Мастер участка']),
    ('менеджер по качеству', ['Менеджер по качеству'], ['Руководитель направления / Директор']),
    ('метролог', ['Метролог'], ['Разряд выше / Мастер участка']),
    ('монтажник', ['Монтажник'], ['Старший сборщик / Бригадир']),
    ('монтер', ['Монтер пути'], ['Разряд выше / Мастер участка']),
    ('начальник конструкторского отдела', ['Начальник конструкторского отдела'], ['Заместитель директора / Директор производства']),
    ('начальник отдела контроля качества', ['Начальник отдела контроля качества'], ['Заместитель директора / Директор производства']),
    ('начальник отдела охраны труда и промышленной безопасности', ['Начальник отдела охраны труда и промышленной безопасности'], ['Заместитель директора / Директор производства']),
    ('начальник отдела планирования производства', ['Начальник отдела планирования производства'], ['Заместитель директора / Директор производства']),
    ('начальник производственного отдела', ['Начальник производственного отдела'], ['Заместитель директора / Директор производства']),
    ('начальник строительного участка', ['Начальник строительного участка'], ['Заместитель директора / Директор производства']),
    ('начальник участка', ['Начальник участка/смены'], ['Заместитель директора / Директор производства']),
    ('начальник цеха', ['Начальник цеха'], ['Заместитель директора / Директор производства']),
    ('оператор производственной линии', ['Оператор производственной линии'], ['Старший оператор / Мастер смены']),
    ('оператор станков с чпу', ['Оператор станков с ЧПУ'], ['Старший оператор / Мастер смены']),
    ('печатник', ['Печатник'], ['Разряд выше / Мастер участка']),
    ('производственный директор', ['Производственный директор / Технический директор'], ['Разряд выше / Мастер участка']),
    ('альпинист', ['Промышленный альпинист'], ['Разряд выше / Мастер участка']),
    ('руководитель автосервиса', ['Руководитель автосервиса'], ['Руководитель направления / Директор']),
    ('руководитель службы эксплуатации', ['Руководитель службы эксплуатации'], ['Руководитель направления / Директор']),
    ('руководитель строительного проекта', ['Руководитель строительного проекта'], ['Руководитель направления / Директор']),
    ('сантехник', ['Сантехник'], ['Разряд выше / Мастер участка']),
    ('сверловщик', ['Сверловщик'], ['Разряд выше / Мастер участка']),
    ('специалист по охране труда и технике безопасности', ['Специалист по охране труда и технике безопасности'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист по планированию производства', ['Специалист по планированию производства'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист по сертификации', ['Специалист по сертификации'], ['Ведущий специалист / Руководитель отдела']),
    ('столяр', ['Столяр'], ['Разряд выше / Мастер участка']),
    ('строитель', ['Строитель'], ['Разряд выше / Мастер участка']),
    ('стропальщик', ['Стропальщик'], ['Разряд выше / Мастер участка']),
    ('термист', ['Термист'], ['Разряд выше / Мастер участка']),
    ('техник-механик', ['Техник-механик'], ['Главный специалист / Руководитель направления']),
    ('токарь', ['Токарь'], ['Разряд выше / Мастер участка']),
    ('транспортировщик', ['Транспортировщик'], ['Разряд выше / Мастер участка']),
    ('формовщик', ['Формовщик'], ['Разряд выше / Мастер участка']),
    ('фрезеровщик', ['Фрезеровщик'], ['Разряд выше / Мастер участка']),
    ('шахтер', ['Шахтер'], ['Разряд выше / Мастер участка']),
    ('швея/портной', ['Швея/портной'], ['Разряд выше / Мастер участка']),
    ('шиномонтажник', ['Шиномонтажник'], ['Разряд выше / Мастер участка']),
    ('шлифовщик', ['Шлифовщик'], ['Разряд выше / Мастер участка']),
    ('штамповщик', ['Штамповщик'], ['Разряд выше / Мастер участка']),
    ('штукатур', ['Штукатур'], ['Разряд выше / Мастер участка']),
    ('чертёжник', ['Чертёжник электрооборудования'], ['Разряд выше / Мастер участка']),
    ('техник-строитель', ['Техник-строитель'], ['Главный специалист / Руководитель направления']),
    ('техник-электромеханик', ['Техник-электромеханик'], ['Главный специалист / Руководитель направления']),
    ('техник по робототехнике', ['Техник по робототехнике'], ['Главный специалист / Руководитель направления']),
    ('техник-эколог', ['Техник-эколог'], ['Главный специалист / Руководитель направления']),
    ('техник по организации производства', ['Техник по организации производства'], ['Главный специалист / Руководитель направления']),
    ('техник автомобилестроения', ['Техник автомобилестроения'], ['Главный специалист / Руководитель направления']),
    ('специалист по неразрушающему контролю', ['Специалист по неразрушающему контролю'], ['Ведущий специалист / Руководитель отдела']),
    ('аналитик контроля качества', ['Аналитик контроля качества'], ['Ведущий аналитик / Руководитель отдела']),
    ('техник по охране труда', ['Техник по охране труда'], ['Главный специалист / Руководитель направления']),
    ('менеджер проектов солнечной энергетики', ['Менеджер проектов солнечной энергетики'], ['Руководитель направления / Директор']),
    ('котельщик', ['Котельщик'], ['Разряд выше / Мастер участка']),
    ('оператор нефтепромыслового оборудования', ['Оператор нефтепромыслового оборудования'], ['Старший оператор / Мастер смены']),
    ('крепильщик', ['Крепильщик горный'], ['Разряд выше / Мастер участка']),
    ('буровой рабочий', ['Буровой рабочий'], ['Разряд выше / Мастер участка']),
    ('оператор компрессорной станции', ['Оператор компрессорной станции'], ['Старший оператор / Мастер смены']),
    ('оператор насосной станции', ['Оператор насосной станции'], ['Старший оператор / Мастер смены']),
    ('оператор скважин (добыча)', ['Оператор скважин (добыча)'], ['Старший оператор / Мастер смены']),
    ('оператор загрузки машин', ['Оператор загрузки машин'], ['Старший оператор / Мастер смены']),
    ('оператор конвейера', ['Оператор конвейера'], ['Старший оператор / Мастер смены']),
    ('градостроитель', ['Градостроитель'], ['Разряд выше / Мастер участка']),
    ('укладчик', ['Укладчик напольных покрытий'], ['Разряд выше / Мастер участка']),
    ('плиточник', ['Плиточник'], ['Разряд выше / Мастер участка']),
    ('мозаичник', ['Мозаичник'], ['Разряд выше / Мастер участка']),
    ('копровщик', ['Копровщик'], ['Разряд выше / Мастер участка']),
    ('гипсокартонщик', ['Гипсокартонщик'], ['Разряд выше / Мастер участка']),
    ('шпаклёвщик', ['Шпаклёвщик'], ['Разряд выше / Мастер участка']),
    ('стекольщик', ['Стекольщик'], ['Разряд выше / Мастер участка']),
    ('изолировщик', ['Изолировщик'], ['Разряд выше / Мастер участка']),
    ('обоевщик', ['Обоевщик'], ['Разряд выше / Мастер участка']),
    ('трубоукладчик', ['Трубоукладчик'], ['Разряд выше / Мастер участка']),
    ('монтажник солнечных тепловых систем', ['Монтажник солнечных тепловых систем'], ['Старший сборщик / Бригадир']),
    ('кровельщик', ['Кровельщик'], ['Разряд выше / Мастер участка']),
    ('монтажник металлоконструкций', ['Монтажник металлоконструкций'], ['Старший сборщик / Бригадир']),
    ('монтажник солнечных панелей', ['Монтажник солнечных панелей'], ['Старший сборщик / Бригадир']),
    ('энергоаудитор', ['Энергоаудитор'], ['Разряд выше / Мастер участка']),
    ('установщик заборов', ['Установщик заборов'], ['Старший сборщик / Бригадир']),
    ('специалист по обезвреживанию опасных отходов', ['Специалист по обезвреживанию опасных отходов'], ['Ведущий специалист / Руководитель отдела']),
    ('ассенизатор', ['Ассенизатор'], ['Разряд выше / Мастер участка']),
    ('мостовщик', ['Мостовщик'], ['Разряд выше / Мастер участка']),
    ('специалист по утеплению зданий', ['Специалист по утеплению зданий'], ['Ведущий специалист / Руководитель отдела']),
    ('установщик модульных зданий', ['Установщик модульных зданий'], ['Старший сборщик / Бригадир']),
    ('бригадир', ['Бригадир ремонтников'], ['Разряд выше / Мастер участка']),
    ('монтажник радиосвязи и телеком-вышек', ['Монтажник радиосвязи и телеком-вышек'], ['Старший сборщик / Бригадир']),
    ('монтажник телекоммуникационного оборудования', ['Монтажник телекоммуникационного оборудования'], ['Старший сборщик / Бригадир']),
    ('мастер по ремонту электродвигателей', ['Мастер по ремонту электродвигателей'], ['Старший мастер / Мастер участка']),
    ('электромонтёр', ['Электромонтёр по ремонту транспорта'], ['Разряд выше / Мастер участка']),
    ('установщик аудиовидеооборудования', ['Установщик аудиовидеооборудования'], ['Старший сборщик / Бригадир']),
    ('монтажник охранно-пожарной сигнализации', ['Монтажник охранно-пожарной сигнализации'], ['Старший сборщик / Бригадир']),
    ('установщик автостёкол', ['Установщик автостёкол'], ['Старший сборщик / Бригадир']),
    ('ремонтник', ['Ремонтник вагонов'], ['Разряд выше / Мастер участка']),
    ('мастер по ремонту садовой техники', ['Мастер по ремонту садовой техники'], ['Старший мастер / Мастер участка']),
    ('веломеханик', ['Веломеханик'], ['Разряд выше / Мастер участка']),
    ('мастер по ремонту автодомов', ['Мастер по ремонту автодомов'], ['Старший мастер / Мастер участка']),
    ('мастер по ремонту дверей', ['Мастер по ремонту дверей'], ['Старший мастер / Мастер участка']),
    ('мастер по ремонту климатического и холодильного оборудования', ['Мастер по ремонту климатического и холодильного оборудования'], ['Старший мастер / Мастер участка']),
    ('футеровщик', ['Футеровщик'], ['Разряд выше / Мастер участка']),
    ('кабельщик', ['Кабельщик-линейщик'], ['Разряд выше / Мастер участка']),
    ('мастер по ремонту фототехники', ['Мастер по ремонту фототехники'], ['Старший мастер / Мастер участка']),
    ('мастер по ремонту медтехники', ['Мастер по ремонту медтехники'], ['Старший мастер / Мастер участка']),
    ('мастер по ремонту музыкальных инструментов', ['Мастер по ремонту музыкальных инструментов'], ['Старший мастер / Мастер участка']),
    ('часовщик', ['Часовщик'], ['Разряд выше / Мастер участка']),
    ('техник по обслуживанию ветрогенераторов', ['Техник по обслуживанию ветрогенераторов'], ['Главный специалист / Руководитель направления']),
    ('мастер по ремонту торговых автоматов', ['Мастер по ремонту торговых автоматов'], ['Старший мастер / Мастер участка']),
    ('водолаз', ['Водолаз'], ['Разряд выше / Мастер участка']),
    ('мастер по замкам', ['Мастер по замкам'], ['Старший мастер / Мастер участка']),
    ('электромеханик', ['Электромеханик СЦБ'], ['Разряд выше / Мастер участка']),
    ('техник геотермальных систем', ['Техник геотермальных систем'], ['Главный специалист / Руководитель направления']),
    ('сборщик летательных аппаратов', ['Сборщик летательных аппаратов'], ['Старший сборщик / Бригадир']),
    ('сборщик электрооборудования', ['Сборщик электрооборудования'], ['Старший сборщик / Бригадир']),
    ('сборщик электромеханических изделий', ['Сборщик электромеханических изделий'], ['Старший сборщик / Бригадир']),
    ('сборщик двигателей', ['Сборщик двигателей'], ['Старший сборщик / Бригадир']),
    ('сборщик металлоконструкций', ['Сборщик металлоконструкций'], ['Старший сборщик / Бригадир']),
    ('сборщик на конвейере', ['Сборщик на конвейере'], ['Старший сборщик / Бригадир']),
    ('оператор экструзионной линии', ['Оператор экструзионной линии'], ['Старший оператор / Мастер смены']),
    ('оператор ковочного пресса', ['Оператор ковочного пресса'], ['Старший оператор / Мастер смены']),
    ('оператор прокатного стана', ['Оператор прокатного стана'], ['Старший оператор / Мастер смены']),
    ('плавильщик', ['Плавильщик'], ['Разряд выше / Мастер участка']),
    ('литейщик', ['Литейщик'], ['Разряд выше / Мастер участка']),
    ('оператор литьевой машины', ['Оператор литьевой машины'], ['Старший оператор / Мастер смены']),
    ('инструментальщик', ['Инструментальщик'], ['Разряд выше / Мастер участка']),
    ('оператор сварочных автоматов', ['Оператор сварочных автоматов'], ['Старший оператор / Мастер смены']),
    ('разметчик', ['Разметчик по металлу'], ['Разряд выше / Мастер участка']),
    ('гальваник', ['Гальваник'], ['Разряд выше / Мастер участка']),
    ('заточник', ['Заточник инструмента'], ['Разряд выше / Мастер участка']),
    ('прессовщик', ['Прессовщик одежды'], ['Разряд выше / Мастер участка']),
    ('обувщик', ['Обувщик'], ['Разряд выше / Мастер участка']),
    ('раскройщик', ['Раскройщик текстиля'], ['Разряд выше / Мастер участка']),
    ('вязальщик', ['Вязальщик'], ['Разряд выше / Мастер участка']),
    ('оператор пилорамы', ['Оператор пилорамы'], ['Старший оператор / Мастер смены']),
    ('оператор деревообрабатывающего станка', ['Оператор деревообрабатывающего станка'], ['Старший оператор / Мастер смены']),
    ('оператор ядерного реактора', ['Оператор ядерного реактора'], ['Старший оператор / Мастер смены']),
    ('оператор химического производства', ['Оператор химического производства'], ['Старший оператор / Мастер смены']),
    ('оператор газового производства', ['Оператор газового производства'], ['Старший оператор / Мастер смены']),
    ('оператор нефтеперекачки', ['Оператор нефтеперекачки'], ['Старший оператор / Мастер смены']),
    ('аппаратчик химического производства', ['Аппаратчик химического производства'], ['Старший аппаратчик / Мастер смены']),
    ('оператор смесителя', ['Оператор смесителя'], ['Старший оператор / Мастер смены']),
    ('резчик', ['Резчик'], ['Разряд выше / Мастер участка']),
    ('оператор формовочной машины', ['Оператор формовочной машины'], ['Старший оператор / Мастер смены']),
    ('обжигальщик', ['Обжигальщик'], ['Разряд выше / Мастер участка']),
    ('оператор упаковочной линии', ['Оператор упаковочной линии'], ['Старший оператор / Мастер смены']),
    ('оператор окраски', ['Оператор окраски'], ['Старший оператор / Мастер смены']),
    ('оператор промывочного оборудования', ['Оператор промывочного оборудования'], ['Старший оператор / Мастер смены']),
    ('сборщик шин', ['Сборщик шин'], ['Старший сборщик / Бригадир']),
    ('контролёр', ['Контролёр счётчиков'], ['Разряд выше / Мастер участка']),
    ('весовщик', ['Весовщик'], ['Разряд выше / Мастер участка']),
    ('менеджер геотермальной энергетики', ['Менеджер геотермальной энергетики'], ['Руководитель направления / Директор']),
    ('менеджер биоэнергетической станции', ['Менеджер биоэнергетической станции'], ['Руководитель направления / Директор']),
    ('менеджер гидроэлектростанции', ['Менеджер гидроэлектростанции'], ['Руководитель направления / Директор']),
    ('менеджер по разработке биотоплива', ['Менеджер по разработке биотоплива'], ['Руководитель направления / Директор']),
    ('менеджер ветроэнергетических проектов', ['Менеджер ветроэнергетических проектов'], ['Руководитель направления / Директор']),
    ('менеджер по развитию ветроэнергетики', ['Менеджер по развитию ветроэнергетики'], ['Руководитель направления / Директор']),
    ('специалист по редевелопменту территорий', ['Специалист по редевелопменту территорий'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист по rfid-системам', ['Специалист по RFID-системам'], ['Ведущий специалист / Руководитель отдела']),
    ('техник-нанотехнолог', ['Техник-нанотехнолог'], ['Главный специалист / Руководитель направления']),
    ('техник-фотоник', ['Техник-фотоник'], ['Главный специалист / Руководитель направления']),
    ('техник радиационного мониторинга', ['Техник радиационного мониторинга'], ['Главный специалист / Руководитель направления']),
    ('инспектор по строительству', ['Инспектор по строительству'], ['Старший инспектор / Руководитель надзора']),
    ('оператор буровой вышки', ['Оператор буровой вышки'], ['Старший оператор / Мастер смены']),
    ('техник авионики', ['Техник авионики'], ['Главный специалист / Руководитель направления']),
    ('установщик автоэлектроники', ['Установщик автоэлектроники'], ['Старший сборщик / Бригадир']),
    ('мастер по ремонту и обслуживанию зданий', ['Мастер по ремонту и обслуживанию зданий'], ['Старший мастер / Мастер участка']),
    ('такелажник', ['Такелажник'], ['Разряд выше / Мастер участка']),
    ('мастер производства', ['Мастер производства'], ['Старший мастер / Мастер участка']),
    ('намотчик', ['Намотчик катушек'], ['Разряд выше / Мастер участка']),
    ('сборщик часовых механизмов', ['Сборщик часовых механизмов'], ['Старший сборщик / Бригадир']),
    ('модельщик', ['Модельщик по металлу и пластику'], ['Разряд выше / Мастер участка']),
    ('лекальщик', ['Лекальщик по металлу'], ['Разряд выше / Мастер участка']),
    ('оператор многоцелевых станков', ['Оператор многоцелевых станков'], ['Старший оператор / Мастер смены']),
    ('оператор швейного оборудования', ['Оператор швейного оборудования'], ['Старший оператор / Мастер смены']),
    ('аппаратчик отбеливания и крашения', ['Аппаратчик отбеливания и крашения'], ['Старший аппаратчик / Мастер смены']),
    ('оператор прядильного оборудования', ['Оператор прядильного оборудования'], ['Старший оператор / Мастер смены']),
    ('мебельщик', ['Мебельщик'], ['Разряд выше / Мастер участка']),
    ('техник биомассовой электростанции', ['Техник биомассовой электростанции'], ['Главный специалист / Руководитель направления']),
    ('техник гидроэлектростанции', ['Техник гидроэлектростанции'], ['Главный специалист / Руководитель направления']),
    ('техник биотопливного производства', ['Техник биотопливного производства'], ['Главный специалист / Руководитель направления']),
    ('оператор разделительных установок', ['Оператор разделительных установок'], ['Старший оператор / Мастер смены']),
    ('полировщик', ['Полировщик'], ['Разряд выше / Мастер участка']),
    ('оператор клеевых установок', ['Оператор клеевых установок'], ['Старший оператор / Мастер смены']),
    ('оператор холодильных установок', ['Оператор холодильных установок'], ['Старший оператор / Мастер смены']),
    ('оператор бумажного оборудования', ['Оператор бумажного оборудования'], ['Старший оператор / Мастер смены']),
    # --- Волна 6: остальное (остаток П16) ---
    ('писатель', ['Технический писатель'], ['Старший специалист / Руководитель направления']),
    ('ветеринар', ['Ветеринар'], ['Старший специалист / Руководитель направления']),
    ('менеджер по работе с клиентами (account manager)', ['Менеджер по работе с клиентами (Account Manager)'], ['Руководитель направления / Директор']),
    ('офис', ['Офис-менеджер'], ['Старший специалист / Руководитель направления']),
    ('музыкант', ['Музыкант / Композитор'], ['Старший специалист / Руководитель направления']),
    ('актер', ['Актер / Актриса'], ['Старший специалист / Руководитель направления']),
    ('художник', ['Художник / Иллюстратор'], ['Старший специалист / Руководитель направления']),
    ('фотограф', ['Фотограф'], ['Старший специалист / Руководитель направления']),
    ('режиссёр', ['Режиссёр / Постановщик'], ['Старший специалист / Руководитель направления']),
    ('хореограф', ['Хореограф / Танцор'], ['Старший специалист / Руководитель направления']),
    ('журналист', ['Журналист / Корреспондент'], ['Старший специалист / Руководитель направления']),
    ('копирайтер', ['Копирайтер / Контент-менеджер'], ['Старший специалист / Руководитель направления']),
    ('pr', ['PR-менеджер / Связи с общественностью'], ['Старший специалист / Руководитель направления']),
    ('фотожурналист', ['Фотожурналист'], ['Старший специалист / Руководитель направления']),
    ('маркетолог', ['Маркетолог / Digital-маркетолог'], ['Старший специалист / Руководитель направления']),
    ('smm', ['SMM-менеджер'], ['Старший специалист / Руководитель направления']),
    ('бренд', ['Бренд-менеджер'], ['Старший специалист / Руководитель направления']),
    ('таргетолог', ['Таргетолог / Контекстолог'], ['Старший специалист / Руководитель направления']),
    ('маркетинговый аналитик', ['Маркетинговый аналитик'], ['Старший специалист / Руководитель направления']),
    ('оператор call-центра', ['Оператор call-центра / Оператор поддержки'], ['Старший оператор / Мастер смены']),
    ('консультант в розничной торговле', ['Консультант в розничной торговле'], ['Ведущий специалист / Руководитель отдела']),
    ('менеджер по закупкам', ['Менеджер по закупкам / Закупщик'], ['Руководитель направления / Директор']),
    ('логист', ['Логист / Менеджер по логистике'], ['Старший специалист / Руководитель направления']),
    ('складской', ['Складской менеджер / Управляющий складом'], ['Старший специалист / Руководитель направления']),
    ('брокер', ['Таможенный брокер'], ['Старший специалист / Руководитель направления']),
    ('пилот', ['Пилот гражданской авиации'], ['Старший специалист / Руководитель направления']),
    ('зоотехник', ['Зоотехник / Ветеринарный фельдшер'], ['Старший специалист / Руководитель направления']),
    ('лесник', ['Лесник / Охотовед'], ['Старший специалист / Руководитель направления']),
    ('военнослужащий', ['Военный / Военнослужащий'], ['Старший специалист / Руководитель направления']),
    ('менеджер отеля', ['Менеджер отеля / Управляющий гостиницей'], ['Руководитель направления / Директор']),
    ('кондитер', ['Кондитер / Пекарь'], ['Старший специалист / Руководитель направления']),
    ('тур', ['Тур-менеджер / Туроператор'], ['Старший специалист / Руководитель направления']),
    ('гид', ['Гид / Экскурсовод'], ['Старший специалист / Руководитель направления']),
    ('сомелье', ['Сомелье / Бариста'], ['Старший специалист / Руководитель направления']),
    ('работник', ['Социальный работник'], ['Старший специалист / Руководитель направления']),
    ('hr', ['HR-директор / HRD'], ['Старший специалист / Руководитель направления']),
    ('специалист по обучению и развитию (l&d)', ['Специалист по обучению и развитию (L&D)'], ['Ведущий специалист / Руководитель отдела']),
    ('помощник', ['Помощник / Ассистент руководителя / Секретарь'], ['Старший специалист / Руководитель направления']),
    ('спортсмен', ['Спортсмен / Профессиональный спортсмен'], ['Старший специалист / Руководитель направления']),
    ('инструктор', ['Инструктор по адаптивной физкультуре'], ['Старший специалист / Руководитель направления']),
    ('спортивный менеджер', ['Спортивный менеджер'], ['Старший специалист / Руководитель направления']),
    ('массажист', ['Массажист'], ['Старший специалист / Руководитель направления']),
    ('реабилитолог', ['Реабилитолог / специалист ЛФК'], ['Старший специалист / Руководитель направления']),
    ('2d', ['2D-художник'], ['Старший специалист / Руководитель направления']),
    ('3d', ['3D-визуализатор'], ['Старший специалист / Руководитель направления']),
    ('bi', ['BI-аналитик'], ['Старший специалист / Руководитель направления']),
    ('data', ['Data Engineer'], ['Старший специалист / Руководитель направления']),
    ('email', ['Email-маркетолог'], ['Старший специалист / Руководитель направления']),
    ('gr', ['GR-менеджер'], ['Старший специалист / Руководитель направления']),
    ('it', ['IT-рекрутер'], ['Старший специалист / Руководитель направления']),
    ('prompt', ['Prompt-инженер'], ['Старший специалист / Руководитель направления']),
    ('scrum', ['Scrum-мастер'], ['Старший специалист / Руководитель направления']),
    ('seo', ['SEO-специалист'], ['Старший специалист / Руководитель направления']),
    ('sre', ['SRE-инженер'], ['Старший специалист / Руководитель направления']),
    ('агент по недвижимости', ['Агент по недвижимости'], ['Старший агент / Руководитель агентства']),
    ('агрохимик', ['Агрохимик'], ['Старший специалист / Руководитель направления']),
    ('администратор', ['Администратор'], ['Старший администратор / Управляющий']),
    ('администратор баз данных', ['Администратор баз данных'], ['Старший администратор / Управляющий']),
    ('администратор магазина', ['Администратор магазина'], ['Старший администратор / Управляющий']),
    ('администратор проектов', ['Администратор проектов'], ['Старший администратор / Управляющий']),
    ('аналитик 1с', ['Аналитик 1С'], ['Ведущий специалист / Руководитель отдела']),
    ('аналитик dwh', ['Аналитик DWH'], ['Ведущий специалист / Руководитель отдела']),
    ('аналитик продаж', ['Аналитик продаж'], ['Ведущий специалист / Руководитель отдела']),
    ('аниматор', ['Аниматор'], ['Старший специалист / Руководитель направления']),
    ('артист', ['Артист'], ['Старший специалист / Руководитель направления']),
    ('архивариус', ['Архивариус'], ['Старший специалист / Руководитель направления']),
    ('бизнес-аналитик', ['Бизнес-аналитик'], ['Старший бизнес-аналитик / Руководитель направления']),
    ('билетер', ['Билетер'], ['Старший специалист / Руководитель направления']),
    ('бортинженер', ['Бортинженер'], ['Старший специалист / Руководитель направления']),
    ('бортпроводник', ['Бортпроводник'], ['Старший специалист / Руководитель направления']),
    ('бровист', ['Бровист'], ['Старший специалист / Руководитель направления']),
    ('веб', ['Веб-аналитик'], ['Старший специалист / Руководитель направления']),
    ('мероприятий', ['Ведущий мероприятий'], ['Старший специалист / Руководитель направления']),
    ('видеограф', ['Видеограф'], ['Старший специалист / Руководитель направления']),
    ('видеомонтажер', ['Видеомонтажер'], ['Старший специалист / Руководитель направления']),
    ('видеооператор', ['Видеооператор'], ['Старший специалист / Руководитель направления']),
    ('визажист', ['Визажист'], ['Старший специалист / Руководитель направления']),
    ('выгульщик', ['Выгульщик собак'], ['Старший специалист / Руководитель направления']),
    ('гардеробщик', ['Гардеробщик'], ['Старший специалист / Руководитель направления']),
    ('продюсер', ['Генеральный продюсер'], ['Старший специалист / Руководитель направления']),
    ('редактор', ['Главный редактор'], ['Старший специалист / Руководитель направления']),
    ('горничная/дворецкий', ['Горничная/дворецкий'], ['Старший специалист / Руководитель направления']),
    ('грузчик', ['Грузчик'], ['Старший специалист / Руководитель направления']),
    ('дворник', ['Дворник'], ['Старший специалист / Руководитель направления']),
    ('железнодорожной', ['Дежурный по железнодорожной станции'], ['Старший специалист / Руководитель направления']),
    ('делопроизводитель', ['Делопроизводитель'], ['Старший специалист / Руководитель направления']),
    ('диктор/ведущий', ['Диктор/ведущий'], ['Старший специалист / Руководитель направления']),
    ('директор магазина', ['Директор магазина'], ['Заместитель директора / Директор']),
    ('директор по логистике', ['Директор по логистике'], ['Заместитель директора / Директор']),
    ('директор по маркетингу', ['Директор по маркетингу'], ['Заместитель директора / Директор']),
    ('директор по персоналу (hrd)', ['Директор по персоналу (HRD)'], ['Заместитель директора / Директор']),
    ('директор по продукту', ['Директор по продукту'], ['Заместитель директора / Директор']),
    ('директор ресторана', ['Директор ресторана'], ['Заместитель директора / Директор']),
    ('директор розничной сети', ['Директор розничной сети'], ['Заместитель директора / Директор']),
    ('директор филиала', ['Директор филиала'], ['Заместитель директора / Директор']),
    ('дознаватель', ['Дознаватель'], ['Старший специалист / Руководитель направления']),
    ('егерь', ['Егерь'], ['Старший специалист / Руководитель направления']),
    ('звукооператор/звукорежиссер', ['Звукооператор/звукорежиссер'], ['Старший специалист / Руководитель направления']),
    ('инспектор дпс', ['Инспектор ДПС'], ['Старший инспектор / Руководитель надзора']),
    ('инспектор миграционной службы', ['Инспектор миграционной службы'], ['Старший инспектор / Руководитель надзора']),
    ('инспектор фсин', ['Инспектор ФСИН'], ['Старший инспектор / Руководитель надзора']),
    ('интернет', ['Интернет-маркетолог'], ['Старший специалист / Руководитель направления']),
    ('исполнительный директор (ceo)', ['Исполнительный директор (CEO)'], ['Старший специалист / Руководитель направления']),
    ('кальянный мастер', ['Кальянный мастер'], ['Старший специалист / Руководитель направления']),
    ('капитан', ['Капитан судна'], ['Старший специалист / Руководитель направления']),
    ('кастелян', ['Кастелян'], ['Старший специалист / Руководитель направления']),
    ('категорийный менеджер', ['Категорийный менеджер'], ['Старший специалист / Руководитель направления']),
    ('кинолог', ['Кинолог'], ['Старший специалист / Руководитель направления']),
    ('коммерческий директор (cco)', ['Коммерческий директор (CCO)'], ['Старший специалист / Руководитель направления']),
    ('комплектовщик', ['Комплектовщик'], ['Старший специалист / Руководитель направления']),
    ('комьюнити', ['Комьюнити-менеджер'], ['Старший специалист / Руководитель направления']),
    ('кондуктор', ['Кондуктор'], ['Старший специалист / Руководитель направления']),
    ('консультант sap', ['Консультант SAP'], ['Ведущий специалист / Руководитель отдела']),
    ('консультант по стратегии', ['Консультант по стратегии'], ['Ведущий специалист / Руководитель отдела']),
    ('консьерж', ['Консьерж'], ['Старший специалист / Руководитель направления']),
    ('контент', ['Контент-маркетолог'], ['Старший специалист / Руководитель направления']),
    ('координатор отдела продаж', ['Координатор отдела продаж'], ['Руководитель направления / Директор']),
    ('корректор', ['Корректор'], ['Старший специалист / Руководитель направления']),
    ('косметолог', ['Косметолог'], ['Старший специалист / Руководитель направления']),
    ('костюмер', ['Костюмер'], ['Старший специалист / Руководитель направления']),
    ('лешмейкер', ['Лешмейкер'], ['Старший специалист / Руководитель направления']),
    ('маркировщик', ['Маркировщик'], ['Старший специалист / Руководитель направления']),
    ('мастер лазерной эпиляции', ['Мастер лазерной эпиляции'], ['Старший мастер / Мастер участка']),
    ('мастер ногтевого сервиса', ['Мастер ногтевого сервиса'], ['Старший мастер / Мастер участка']),
    ('матрос', ['Матрос'], ['Старший специалист / Руководитель направления']),
    ('представитель', ['Медицинский представитель'], ['Старший специалист / Руководитель направления']),
    ('мелиоратор', ['Мелиоратор'], ['Старший специалист / Руководитель направления']),
    ('менеджер маркетплейсов', ['Менеджер маркетплейсов'], ['Руководитель направления / Директор']),
    ('менеджер по внутренним коммуникациям', ['Менеджер по внутренним коммуникациям'], ['Руководитель направления / Директор']),
    ('менеджер по вэд', ['Менеджер по ВЭД'], ['Руководитель направления / Директор']),
    ('менеджер по закупкам и снабжению', ['Менеджер по закупкам и снабжению'], ['Руководитель направления / Директор']),
    ('менеджер по кадровому делопроизводству', ['Менеджер по кадровому делопроизводству'], ['Руководитель направления / Директор']),
    ('менеджер по компенсациям и льготам', ['Менеджер по компенсациям и льготам'], ['Руководитель направления / Директор']),
    ('менеджер по маркетинговым коммуникациям', ['Менеджер по маркетинговым коммуникациям'], ['Руководитель направления / Директор']),
    ('менеджер по маркетингу и pr', ['Менеджер по маркетингу и PR'], ['Руководитель направления / Директор']),
    ('менеджер по медиапланированию', ['Менеджер по медиапланированию'], ['Руководитель направления / Директор']),
    ('менеджер по обучению и развитию персонала', ['Менеджер по обучению и развитию персонала'], ['Руководитель направления / Директор']),
    ('менеджер по оптовым продажам', ['Менеджер по оптовым продажам'], ['Руководитель направления / Директор']),
    ('менеджер по персоналу', ['Менеджер по персоналу'], ['Руководитель направления / Директор']),
    ('менеджер по подбору персонала', ['Менеджер по подбору персонала'], ['Руководитель направления / Директор']),
    ('менеджер по работе с ключевыми клиентами', ['Менеджер по работе с ключевыми клиентами'], ['Руководитель направления / Директор']),
    ('менеджер по работе с партнерами', ['Менеджер по работе с партнерами'], ['Руководитель направления / Директор']),
    ('менеджер по рекламе', ['Менеджер по рекламе'], ['Руководитель направления / Директор']),
    ('менеджер по транспортной логистике', ['Менеджер по транспортной логистике'], ['Руководитель направления / Директор']),
    ('менеджер по туризму', ['Менеджер по туризму'], ['Руководитель направления / Директор']),
    ('менеджер продукта', ['Менеджер продукта'], ['Руководитель направления / Директор']),
    ('менеджер ресторана', ['Менеджер ресторана'], ['Руководитель направления / Директор']),
    ('мерчандайзер', ['Мерчандайзер'], ['Старший специалист / Руководитель направления']),
    ('методолог', ['Методолог'], ['Старший специалист / Руководитель направления']),
    ('механизатор', ['Механизатор'], ['Старший специалист / Руководитель направления']),
    ('модель', ['Модель'], ['Старший специалист / Руководитель направления']),
    ('мойщик', ['Мойщик посуды'], ['Старший специалист / Руководитель направления']),
    ('смотритель/искусствовед', ['Музейный смотритель/Искусствовед'], ['Старший специалист / Руководитель направления']),
    ('начальник административно-хозяйственного отдела', ['Начальник административно-хозяйственного отдела'], ['Заместитель директора / Директор']),
    ('начальник отдела закупок', ['Начальник отдела закупок'], ['Заместитель директора / Директор']),
    ('начальник склада', ['Начальник склада'], ['Заместитель директора / Директор']),
    ('начальник службы безопасности', ['Начальник службы безопасности'], ['Заместитель директора / Директор']),
    ('начальник транспортного отдела', ['Начальник транспортного отдела'], ['Заместитель директора / Директор']),
    ('нейропсихолог', ['Нейропсихолог'], ['Старший специалист / Руководитель направления']),
    ('обвальщик/мясник', ['Обвальщик/Мясник'], ['Старший специалист / Руководитель направления']),
    ('обходчик', ['Обходчик путей сообщения'], ['Старший специалист / Руководитель направления']),
    ('уполномоченный', ['Оперативный уполномоченный'], ['Старший специалист / Руководитель направления']),
    ('оператор-заправщик', ['Оператор-заправщик'], ['Старший оператор / Мастер смены']),
    ('оператор пк', ['Оператор ПК/Оператор базы данных'], ['Старший оператор / Мастер смены']),
    ('оператор почтовой связи', ['Оператор почтовой связи'], ['Старший оператор / Мастер смены']),
    ('оператор химчистки', ['Оператор химчистки'], ['Старший оператор / Мастер смены']),
    ('переводчик', ['Переводчик'], ['Старший специалист / Руководитель направления']),
    ('пиццамейкер', ['Пиццамейкер'], ['Старший специалист / Руководитель направления']),
    ('почтальон', ['Почтальон'], ['Старший специалист / Руководитель направления']),
    ('приемщик', ['Приемщик товаров'], ['Старший специалист / Руководитель направления']),
    ('продуктовый аналитик', ['Продуктовый аналитик'], ['Старший специалист / Руководитель направления']),
    ('продуктовый маркетолог', ['Продуктовый маркетолог'], ['Старший специалист / Руководитель направления']),
    ('промо', ['Промо-менеджер'], ['Старший специалист / Руководитель направления']),
    ('промоутер', ['Промоутер'], ['Старший специалист / Руководитель направления']),
    ('разнорабочий', ['Разнорабочий'], ['Старший специалист / Руководитель направления']),
    ('режиссер', ['Режиссер'], ['Старший специалист / Руководитель направления']),
    ('ресечер', ['Ресечер'], ['Старший специалист / Руководитель направления']),
    ('ретушер', ['Ретушер'], ['Старший специалист / Руководитель направления']),
    ('руководитель pr-отдела', ['Руководитель PR-отдела'], ['Руководитель направления / Директор']),
    ('руководитель в апк', ['Руководитель в АПК'], ['Руководитель направления / Директор']),
    ('руководитель группы разработки', ['Руководитель группы разработки'], ['Руководитель направления / Директор']),
    ('руководитель лаборатории', ['Руководитель лаборатории'], ['Руководитель направления / Директор']),
    ('руководитель отдела it-инфраструктуры', ['Руководитель отдела IT-инфраструктуры'], ['Руководитель направления / Директор']),
    ('руководитель отдела аналитики', ['Руководитель отдела аналитики'], ['Руководитель направления / Директор']),
    ('руководитель отдела информационной безопасности', ['Руководитель отдела информационной безопасности'], ['Руководитель направления / Директор']),
    ('руководитель отдела кадрового делопроизводства', ['Руководитель отдела кадрового делопроизводства'], ['Руководитель направления / Директор']),
    ('руководитель отдела логистики', ['Руководитель отдела логистики'], ['Руководитель направления / Директор']),
    ('руководитель отдела маркетинга и рекламы', ['Руководитель отдела маркетинга и рекламы'], ['Руководитель направления / Директор']),
    ('руководитель отдела персонала', ['Руководитель отдела персонала'], ['Руководитель направления / Директор']),
    ('руководитель отдела подбора персонала', ['Руководитель отдела подбора персонала'], ['Руководитель направления / Директор']),
    ('руководитель отдела по работе с клиентами', ['Руководитель отдела по работе с клиентами'], ['Руководитель направления / Директор']),
    ('руководитель отдела продаж', ['Руководитель отдела продаж'], ['Руководитель направления / Директор']),
    ('руководитель отдела тестирования', ['Руководитель отдела тестирования'], ['Руководитель направления / Директор']),
    ('садовник', ['Садовник'], ['Старший специалист / Руководитель направления']),
    ('сетевой', ['Сетевой администратор'], ['Старший специалист / Руководитель направления']),
    ('системный администратор linux', ['Системный администратор Linux'], ['Старший специалист / Руководитель направления']),
    ('составитель', ['Составитель поездов'], ['Старший специалист / Руководитель направления']),
    ('сотрудник', ['Сотрудник пункта выдачи заказов'], ['Старший специалист / Руководитель направления']),
    ('специалист административно-хозяйственного отдела', ['Специалист административно-хозяйственного отдела'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист по внедрению и сопровождению crm', ['Специалист по внедрению и сопровождению CRM'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист по информационной безопасности', ['Специалист по информационной безопасности'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист по тендерам', ['Специалист по тендерам'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист пресс-службы', ['Специалист пресс-службы'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист службы безопасности', ['Специалист службы безопасности'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист технической поддержки', ['Специалист технической поддержки'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист фнс', ['Специалист ФНС'], ['Ведущий специалист / Руководитель отдела']),
    ('стилист', ['Стилист'], ['Старший специалист / Руководитель направления']),
    ('сторисмейкер', ['Сторисмейкер'], ['Старший специалист / Руководитель направления']),
    ('пристав', ['Судебный пристав-исполнитель'], ['Старший специалист / Руководитель направления']),
    ('супервайзер', ['Супервайзер'], ['Старший специалист / Руководитель направления']),
    ('су', ['Су-шеф'], ['Старший специалист / Руководитель направления']),
    ('табельщик', ['Табельщик'], ['Старший специалист / Руководитель направления']),
    ('покупатель', ['Тайный покупатель'], ['Старший специалист / Руководитель направления']),
    ('тату', ['Тату-мастер'], ['Старший специалист / Руководитель направления']),
    ('технический директор (cto)', ['Технический директор (CTO)'], ['Старший специалист / Руководитель направления']),
    ('товаровед', ['Товаровед'], ['Старший специалист / Руководитель направления']),
    ('трафик', ['Трафик-менеджер'], ['Старший специалист / Руководитель направления']),
    ('трейд', ['Трейд-маркетолог'], ['Старший специалист / Руководитель направления']),
    ('уборщик', ['Уборщик'], ['Старший специалист / Руководитель направления']),
    ('упаковщик', ['Упаковщик'], ['Старший специалист / Руководитель направления']),
    ('фасовщик', ['Фасовщик'], ['Старший специалист / Руководитель направления']),
    ('флорист', ['Флорист'], ['Старший специалист / Руководитель направления']),
    ('хостес', ['Хостес'], ['Старший специалист / Руководитель направления']),
    ('специалист по медицинской информатике', ['Специалист по медицинской информатике'], ['Ведущий специалист / Руководитель отдела']),
    ('гис', ['ГИС-специалист'], ['Старший специалист / Руководитель направления']),
    ('специалист по управлению документацией', ['Специалист по управлению документацией'], ['Ведущий специалист / Руководитель отдела']),
    ('пентестер', ['Пентестер'], ['Старший специалист / Руководитель направления']),
    ('специалист по цифровой криминалистике', ['Специалист по цифровой криминалистике'], ['Ведущий специалист / Руководитель отдела']),
    ('аналитик операционных исследований', ['Аналитик операционных исследований'], ['Ведущий специалист / Руководитель отдела']),
    ('ассистент', ['Ассистент статистика'], ['Старший специалист / Руководитель направления']),
    ('натуропат', ['Натуропат'], ['Старший специалист / Руководитель направления']),
    ('офтальмологический техник', ['Офтальмологический техник'], ['Старший специалист / Руководитель направления']),
    ('оптик', ['Оптик'], ['Старший специалист / Руководитель направления']),
    ('директор по устойчивому развитию', ['Директор по устойчивому развитию'], ['Заместитель директора / Директор']),
    ('директор по продажам', ['Директор по продажам'], ['Заместитель директора / Директор']),
    ('директор по цепям поставок', ['Директор по цепям поставок'], ['Заместитель директора / Директор']),
    ('менеджер по регуляторным вопросам', ['Менеджер по регуляторным вопросам'], ['Руководитель направления / Директор']),
    ('менеджер по предотвращению потерь', ['Менеджер по предотвращению потерь'], ['Руководитель направления / Директор']),
    ('менеджер по непрерывности бизнеса', ['Менеджер по непрерывности бизнеса'], ['Руководитель направления / Директор']),
    ('специалист по устойчивому развитию (esg)', ['Специалист по устойчивому развитию (ESG)'], ['Ведущий специалист / Руководитель отдела']),
    ('менеджер по продаже рекламы', ['Менеджер по продаже рекламы'], ['Руководитель направления / Директор']),
    ('страховой', ['Страховой агент'], ['Старший специалист / Руководитель направления']),
    ('телемаркетолог', ['Телемаркетолог'], ['Старший специалист / Руководитель направления']),
    ('оператор по обработке заказов', ['Оператор по обработке заказов'], ['Старший оператор / Мастер смены']),
    ('специалист по закупкам (документы)', ['Специалист по закупкам (документы)'], ['Ведущий специалист / Руководитель отдела']),
    ('оператор ввода данных', ['Оператор ввода данных'], ['Старший оператор / Мастер смены']),
    ('оператор офисного оборудования', ['Оператор офисного оборудования'], ['Старший оператор / Мастер смены']),
    ('консультант по зависимостям', ['Консультант по зависимостям'], ['Ведущий специалист / Руководитель отдела']),
    ('психотерапевт', ['Семейный психотерапевт'], ['Старший специалист / Руководитель направления']),
    ('консультант по психическому здоровью', ['Консультант по психическому здоровью'], ['Ведущий специалист / Руководитель отдела']),
    ('реабилитационный консультант', ['Реабилитационный консультант'], ['Старший специалист / Руководитель направления']),
    ('социальный', ['Медицинский социальный работник'], ['Старший специалист / Руководитель направления']),
    ('специалист по здоровому образу жизни', ['Специалист по здоровому образу жизни'], ['Ведущий специалист / Руководитель отдела']),
    ('священнослужитель', ['Священнослужитель'], ['Старший специалист / Руководитель направления']),
    ('руководитель религиозной организации', ['Руководитель религиозной организации'], ['Руководитель направления / Директор']),
    ('специалист по равным возможностям', ['Специалист по равным возможностям'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист по трудовым отношениям', ['Специалист по трудовым отношениям'], ['Ведущий специалист / Руководитель отдела']),
    ('фандрайзер', ['Фандрайзер'], ['Старший специалист / Руководитель направления']),
    ('руководитель социальной службы', ['Руководитель социальной службы'], ['Руководитель направления / Директор']),
    ('специалист по соцвыплатам', ['Специалист по соцвыплатам'], ['Ведущий специалист / Руководитель отдела']),
    ('интервьюер', ['Интервьюер'], ['Старший специалист / Руководитель направления']),
    ('параюрист', ['Параюрист'], ['Старший специалист / Руководитель направления']),
    ('секретарь', ['Секретарь суда'], ['Старший специалист / Руководитель направления']),
    ('реставратор', ['Музейный реставратор'], ['Старший специалист / Руководитель направления']),
    ('программный директор (медиа)', ['Программный директор (медиа)'], ['Старший специалист / Руководитель направления']),
    ('кастинг', ['Кастинг-директор'], ['Старший специалист / Руководитель направления']),
    ('технический директор (медиа)', ['Технический директор (медиа)'], ['Старший специалист / Руководитель направления']),
    ('поэт', ['Поэт / Писатель'], ['Старший специалист / Руководитель направления']),
    ('техник аудио- и видеотехники', ['Техник аудио- и видеотехники'], ['Главный специалист / Руководитель направления']),
    ('техник вещания', ['Техник вещания'], ['Главный специалист / Руководитель направления']),
    ('светооператор', ['Светооператор'], ['Старший специалист / Руководитель направления']),
    ('диджей', ['Диджей'], ['Старший специалист / Руководитель направления']),
    ('дирижёр', ['Дирижёр'], ['Старший специалист / Руководитель направления']),
    ('фотолаборант', ['Фотолаборант'], ['Старший специалист / Руководитель направления']),
    ('барбер', ['Барбер'], ['Старший специалист / Руководитель направления']),
    ('спа', ['Управляющий спа-салона'], ['Старший специалист / Руководитель направления']),
    ('раздатчик', ['Раздатчик пищи'], ['Старший специалист / Руководитель направления']),
    ('киномеханик', ['Киномеханик'], ['Старший специалист / Руководитель направления']),
    ('бальзамировщик', ['Бальзамировщик'], ['Старший специалист / Руководитель направления']),
    ('распорядитель', ['Распорядитель похорон'], ['Старший специалист / Руководитель направления']),
    ('портье', ['Портье'], ['Старший специалист / Руководитель направления']),
    ('директор похоронного бюро', ['Директор похоронного бюро'], ['Заместитель директора / Директор']),
    ('организатор', ['Организатор досуга'], ['Старший специалист / Руководитель направления']),
    ('менеджер фитнес-клуба', ['Менеджер фитнес-клуба'], ['Руководитель направления / Директор']),
    ('специалист по транспортному планированию', ['Специалист по транспортному планированию'], ['Ведущий специалист / Руководитель отдела']),
    ('аналитик логистики', ['Аналитик логистики'], ['Ведущий специалист / Руководитель отдела']),
    ('авиадиспетчер', ['Авиадиспетчер'], ['Старший специалист / Руководитель направления']),
    ('специалист по аэродромному обеспечению', ['Специалист по аэродромному обеспечению'], ['Ведущий специалист / Руководитель отдела']),
    ('судоводитель', ['Судоводитель маломерного судна'], ['Старший специалист / Руководитель направления']),
    ('оператор шлюза', ['Оператор шлюза'], ['Старший оператор / Мастер смены']),
    ('парковщик', ['Парковщик'], ['Старший специалист / Руководитель направления']),
    ('специалист по организации дорожного движения', ['Специалист по организации дорожного движения'], ['Ведущий специалист / Руководитель отдела']),
    ('инспектор транспорта', ['Инспектор транспорта'], ['Старший инспектор / Руководитель надзора']),
    ('проводник', ['Проводник пассажирского транспорта'], ['Старший специалист / Руководитель направления']),
    ('мусоросборщик', ['Мусоросборщик'], ['Старший специалист / Руководитель направления']),
    ('оператор налива', ['Оператор налива'], ['Старший оператор / Мастер смены']),
    ('координатор по переработке отходов', ['Координатор по переработке отходов'], ['Руководитель направления / Директор']),
    ('сортировщик', ['Сортировщик вторсырья'], ['Старший специалист / Руководитель направления']),
    ('агент по грузоперевозкам', ['Агент по грузоперевозкам'], ['Старший агент / Руководитель агентства']),
    ('оператор почтовой сортировки', ['Оператор почтовой сортировки'], ['Старший оператор / Мастер смены']),
    ('специалист по наземному обслуживанию воздушных судов', ['Специалист по наземному обслуживанию воздушных судов'], ['Ведущий специалист / Руководитель отдела']),
    ('боец', ['Боец скота'], ['Старший специалист / Руководитель направления']),
    ('оператор обжарочного оборудования', ['Оператор обжарочного оборудования'], ['Старший оператор / Мастер смены']),
    ('оператор пищеварочного оборудования', ['Оператор пищеварочного оборудования'], ['Старший оператор / Мастер смены']),
    ('препресс', ['Препресс-специалист'], ['Старший специалист / Руководитель направления']),
    ('переплётчик', ['Переплётчик'], ['Старший специалист / Руководитель направления']),
    ('закройщик', ['Закройщик-модельер'], ['Старший специалист / Руководитель направления']),
    ('обивщик', ['Обивщик мебели'], ['Старший специалист / Руководитель направления']),
    ('ювелир', ['Ювелир'], ['Старший специалист / Руководитель направления']),
    ('огранщик', ['Огранщик алмазов'], ['Старший специалист / Руководитель направления']),
    ('гравёр', ['Гравёр'], ['Старший специалист / Руководитель направления']),
    ('камнерез', ['Камнерез'], ['Старший специалист / Руководитель направления']),
    ('стеклодув', ['Стеклодув'], ['Старший специалист / Руководитель направления']),
    ('гончар', ['Гончар'], ['Старший специалист / Руководитель направления']),
    ('фермер', ['Фермер'], ['Старший специалист / Руководитель направления']),
    ('техник-агроном', ['Техник-агроном'], ['Главный специалист / Руководитель направления']),
    ('техник лесного хозяйства', ['Техник лесного хозяйства'], ['Главный специалист / Руководитель направления']),
    ('консультант по ведению хозяйства', ['Консультант по ведению хозяйства'], ['Ведущий специалист / Руководитель отдела']),
    ('рыбак', ['Промысловый рыбак'], ['Старший специалист / Руководитель направления']),
    ('вальщик', ['Вальщик леса'], ['Старший специалист / Руководитель направления']),
    ('оператор лесозаготовительной техники', ['Оператор лесозаготовительной техники'], ['Старший оператор / Мастер смены']),
    ('браковщик', ['Браковщик древесины'], ['Старший специалист / Руководитель направления']),
    ('специалист по управлению чс', ['Специалист по управлению ЧС'], ['Ведущий специалист / Руководитель отдела']),
    ('начальник пожарной части', ['Начальник пожарной части'], ['Заместитель директора / Директор']),
    ('инспектор пожарного надзора', ['Инспектор пожарного надзора'], ['Старший инспектор / Руководитель надзора']),
    ('криминалист', ['Криминалист-техник'], ['Старший специалист / Руководитель направления']),
    ('аналитик разведданных', ['Аналитик разведданных'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист по отлову животных', ['Специалист по отлову животных'], ['Ведущий специалист / Руководитель отдела']),
    ('детектив', ['Частный детектив'], ['Старший специалист / Руководитель направления']),
    ('специалист по транспортной безопасности', ['Специалист по транспортной безопасности'], ['Ведущий специалист / Руководитель отдела']),
    ('специалист по предотвращению потерь (ритейл)', ['Специалист по предотвращению потерь (ритейл)'], ['Ведущий специалист / Руководитель отдела']),
    ('начальник охраны', ['Начальник охраны'], ['Заместитель директора / Директор']),
    ('оператор службы спасения', ['Оператор службы спасения'], ['Старший оператор / Мастер смены']),
    ('менеджер административных служб', ['Менеджер административных служб'], ['Руководитель направления / Директор']),
    ('директор по инжинирингу', ['Директор по инжинирингу'], ['Заместитель директора / Директор']),
    ('менеджер по развлечениям и отдыху', ['Менеджер по развлечениям и отдыху'], ['Руководитель направления / Директор']),
    ('специалист по пастбищному хозяйству', ['Специалист по пастбищному хозяйству'], ['Ведущий специалист / Руководитель отдела']),
    ('техник точного земледелия', ['Техник точного земледелия'], ['Главный специалист / Руководитель направления']),
    ('техник-гидролог', ['Техник-гидролог'], ['Главный специалист / Руководитель направления']),
    ('специалист по адаптивной физической культуре', ['Специалист по адаптивной физической культуре'], ['Ведущий специалист / Руководитель отдела']),
    ('сиделка', ['Сиделка'], ['Старший специалист / Руководитель направления']),
    ('инспектор пожарной охраны лесов', ['Инспектор пожарной охраны лесов'], ['Старший инспектор / Руководитель надзора']),
    ('инспектор по парковке', ['Инспектор по парковке'], ['Старший инспектор / Руководитель надзора']),
    ('специалист по борьбе с вредителями', ['Специалист по борьбе с вредителями'], ['Ведущий специалист / Руководитель отдела']),
    ('опрыскиватель', ['Опрыскиватель растений'], ['Старший специалист / Руководитель направления']),
    ('арборист', ['Арборист'], ['Старший специалист / Руководитель направления']),
    ('капельдинер', ['Капельдинер / Билетёр'], ['Старший специалист / Руководитель направления']),
    ('шампунист', ['Шампунист'], ['Старший специалист / Руководитель направления']),
    ('торговый агент', ['Торговый агент'], ['Старший специалист / Руководитель направления']),
    ('руководитель офиса', ['Руководитель офиса'], ['Руководитель направления / Директор']),
    ('телефонист', ['Телефонист / Оператор коммутатора'], ['Старший специалист / Руководитель направления']),
    ('администратор отеля', ['Администратор отеля'], ['Старший администратор / Управляющий']),
    ('специалист по ремонту компьютеров и офисной техники', ['Специалист по ремонту компьютеров и офисной техники'], ['Ведущий специалист / Руководитель отдела']),
    ('таксист', ['Таксист'], ['Старший специалист / Руководитель направления']),
    # Волна 5: пути для ролей, которых не было в каталоге.
    ("юморист", ["Открытый микрофон", "Юморист-любитель"],
     ["Стендап-комик с сольным сетом", "Автор шоу / хедлайнер"]),
    ("клоун", ["Аниматор на праздниках", "Клоун в парке развлечений"],
     ["Клоун театральной труппы", "Художник-руководитель номера"]),
    ("озвучан", ["Чтец аудиокниг", "Актёр озвучания без опыта"],
     ["Актёр дубляжа", "Режиссёр дубляжа"]),
    ("фокусник", ["Фокусник-самоучка", "Ассистент иллюзиониста"],
     ["Иллюзионист с собственной программой", "Консультант по трюкам / артист театра"]),
    ("каскадёр", ["Каскадёр-стажёр", "Актёр массовки со спортивной базой"],
     ["Каскадёр второго плана", "Каскадёр-координатор (stunt coordinator)"]),
]


def _profession_path(prof: dict) -> dict[str, list[str]]:
    """Вход и рост конкретной профессии: роль → формула → направление.

    Раньше `start` и `up` брались из `CAREER_PATHS` по направлению, поэтому
    у «Телохранителя» и «Оператора аттракциона» (одно направление — сейчас
    «Туризм и сфера услуг») рост был одинаковым. Теперь сначала ищется роль
    (`ROLE_PATHS`), потом формула по названию, и только для совсем общих
    случаев остаётся путь направления.
    """
    name = prof["name"]
    low = name.lower()
    for key, start, up in ROLE_PATHS:
        if _role_hit(low, key) >= 0:
            return {"start": list(start), "up": list(up)}

    lead = ("начальник", "директор", "руководитель", "заведующий", "главный",
            "генеральный", "исполнительный", "коммерческий", "операционный",
            "производственный", "технический", "шеф", "бригадир", "мастер",
            "супервайзер", "старший", "ведущий", "председатель")
    if low.startswith(lead) or "директор" in low:
        return {"start": ["Специалист того же профиля", "Заместитель руководителя"],
                "up": ["Руководитель направления", "Директор / владелец практики"]}

    if low.startswith("младший ") or low.startswith("помощник "):
        base = low.split(" ", 1)[1]
        return {"start": ["Стажёр без опыта", "Ученик"],
                "up": ["Специалист: " + base, "Старший " + base]}

    return {"start": ["Стажёр / помощник", "Младший " + low],
            "up": ["Старший " + low, "Руководитель направления"]}


def _fill_axes(prof: dict) -> dict:
    """Дополнить оси профессии недостающими до двенадцати.

    Недостающие оси берём из базового профиля направления (`DIRECTION_AXES`).
    Явно заданные оси профессии не трогаем — направление только заполняет
    пробелы. Точечные правки (`AXIS_OVERRIDES`) применяются после: они
    исправляют значение, которое уже стоит в каталоге.

    Зачем: без этого недостающие оси считались нейтральными 50, и профессия
    получала совпадение по требованиям, которых у неё никто не задавал
    (у «Прораба» не было физической работы, а человек с низким physical
    получал с ним 100 %).
    """
    axes = dict(prof.get("axes") or {})
    base = DIRECTION_AXES.get(prof.get("direction"), {})
    for k in AXES:
        if k not in axes:
            axes[k] = base.get(k, 50)
    for k, v in (AXIS_OVERRIDES.get(prof.get("name"), {}) or {}).items():
        axes[k] = v
    out = dict(prof)
    out["axes"] = axes
    return out


def _fill_riasec(prof: dict) -> dict:
    """Дополнить RIASEC профессии недостающими шкалами до шести.

    У части профессий каталога описано 2–3 шкалы интересов. Раньше такие
    профессии выпадали из RIASEC-составляющей (итог считался только по
    осям), и их проценты были несравнимы с остальными: у одних людей в
    подборе участвовали 60 % формулы, у других — 100 % по осям.

    Недостающие шкалы берём из осей профессии — та же связь ось → шкала
    (`AXIS_TO_RIASEC`), что и у человека; где ось не задана, ставим
    нейтральные 50. Явно заданные шкалы не трогаем. Так все профессии
    считаются по одному правилу, а явные значения каталога сохраняются.
    """
    r = prof.get("riasec") or {}
    if len([k for k in RIASEC if r.get(k)]) >= len(RIASEC):
        return prof
    axes = prof.get("axes") or {}
    out = dict(r)
    for axis, code in AXIS_TO_RIASEC.items():
        if out.get(code) is not None:
            continue
        val = axes.get(axis)
        out[code] = int(round(float(val))) if val is not None else 50
    prof = dict(prof)
    prof["riasec"] = out
    return prof


# ---------------------------------------------------------------------------
# Объединение дублей каталога
# ---------------------------------------------------------------------------
# Каталог собирается из четырёх источников, и одна и та же роль иногда
# записана дважды: коротким именем («Психолог») и полным («Психолог /
# Клинический психолог»). В подборе человек видел две почти одинаковые
# карточки, а в таблице арканов — третью формулировку.
#
# Поэтому дубли объединяются здесь: ключ — имя, которое больше не
# используется, значение — каноническое имя (как правило, оно уже стоит в
# ARCANA_PROFESSIONS и в таблице /matrica-professii). Запись-дубль
# отбрасывается, остаётся каноническая — со своим направлением и осями.
# Сознательно разные роли не сливаются, даже если одно слово общее:
# «Арбитр / Медиатор» и «Спортивный судья / Арбитр», «Полевой исследователь /
# экспедитор» и «Водитель / Курьер / Экспедитор», «Технический директор
# (CTO)» и «Технический директор (медиа)», «Специальный педагог (начальная
# школа)» и «(дошкольное образование)», «Программист-разработчик (Backend)»
# и «(Frontend)».
PROF_MERGES: dict[str, str] = {
    # --- короткое имя в HH-базе -> полное имя из ручной базы
    "Data Scientist": "Data Scientist / ML-инженер",
    "ML-инженер": "Data Scientist / ML-инженер",
    "PR-менеджер": "PR-менеджер / Связи с общественностью",
    "Автомеханик": "Механик / Автомеханик",
    "Адвокат": "Адвокат / Защитник",
    "Актер": "Актер / Актриса",
    "Аналитик данных": "Аналитик данных (Data Analyst)",
    "Арт-директор": "Рекламный дизайнер / Арт-директор",
    "Бариста": "Сомелье / Бариста",
    "Бармен": "Официант / Бармен",
    "Биолог": "Биолог / Биохимик",
    "Водитель": "Водитель / Курьер / Экспедитор",
    "Военнослужащий": "Военный / Военнослужащий",
    "Врач-психиатр": "Врач-психиатр / Психотерапевт",
    "Врач-терапевт": "Врач-терапевт / Семейный врач",
    "Геолог/горный инженер": "Геолог / Горный инженер",
    "Главный врач": "Главный врач / Медицинский директор",
    "Графический дизайнер": "Графический дизайнер / Иллюстратор",
    "Диетолог": "Диетолог / Нутрициолог",
    "Журналист": "Журналист / Корреспондент",
    "Зоотехник": "Зоотехник / Ветеринарный фельдшер",
    "Инженер-сметчик": "Сметчик / Инженер-сметчик",
    "Клинический психолог": "Психолог / Клинический психолог",
    "Контекстолог": "Таргетолог / Контекстолог",
    "Контент-менеджер": "Копирайтер / Контент-менеджер",
    "Копирайтер": "Копирайтер / Контент-менеджер",
    "Корреспондент": "Журналист / Корреспондент",
    "Курьер": "Водитель / Курьер / Экспедитор",
    "Маркетолог": "Маркетолог / Digital-маркетолог",
    "Менеджер по логистике": "Логист / Менеджер по логистике",
    "Менеджер по работе с клиентами":
        "Менеджер по работе с клиентами (Account Manager)",
    "Моушн-дизайнер": "Видеомонтажёр / Моушн-дизайнер",
    "Музыкант": "Музыкант / Композитор",
    "Оператор call-центра": "Оператор call-центра / Оператор поддержки",
    "Официант": "Официант / Бармен",
    "Охранник": "Частный охранник / Охранник",
    "Повар": "Повар / Шеф-повар",
    "Пожарный/спасатель МЧС": "Спасатель / Пожарный",
    "Помощник/ассистент руководителя":
        "Помощник / Ассистент руководителя / Секретарь",
    "Провизор": "Фармацевт / Провизор",
    "Психолог": "Психолог / Клинический психолог",
    "Руководитель проектов": "Руководитель проектов (Project Manager)",
    "Секретарь": "Помощник / Ассистент руководителя / Секретарь",
    "Сетевой инженер": "Системный администратор / Сетевой инженер",
    "Системный администратор": "Системный администратор / Сетевой инженер",
    "Сомелье": "Сомелье / Бариста",
    "Сценарист": "Писатель / Сценарист",
    "Танцор": "Хореограф / Танцор",
    "Таргетолог": "Таргетолог / Контекстолог",
    "Фармацевт": "Фармацевт / Провизор",
    "Шеф-повар": "Повар / Шеф-повар",
    "Экскурсовод": "Гид / Экскурсовод",
    "Экспедитор": "Водитель / Курьер / Экспедитор",
    "Юрист": "Юрист / Правовой консультант",
    # --- дубли из дополнительного списка
    "Инженер-строитель (конструктор)": "Инженер-строитель / Прораб",
    "Научный сотрудник": "Научный сотрудник (исследователь)",
    "Прораб": "Инженер-строитель / Прораб",
    "Риелтор": "Риелтор / Менеджер по недвижимости",
    "Сметчик": "Сметчик / Инженер-сметчик",
    "Тренер по фитнесу": "Тренер по фитнесу / Персональный тренер",
    # --- дубли внутри ручной базы
    "Кондитер": "Кондитер / Пекарь",
    "Пекарь": "Кондитер / Пекарь",
    "Менеджер по продажам / Менеджер по работе с клиентами":
        "Менеджер по продажам",
    "Прораб / Строительный мастер": "Инженер-строитель / Прораб",
    # --- дубль в O*NET-базе
    "Специальный педагог (детский сад)":
        "Специальный педагог (дошкольное образование)",
}


def _merge_catalog() -> list[dict]:
    """Один собственный каталог: классификатор + ручная база + дополнения.

    Сначала имя приводится к каноническому (`PROF_MERGES`), потом записи с
    одинаковым именем сливаются. При коллизии остаётся запись, имя которой
    уже каноническое (а не переименованный дубль); если таких несколько —
    первая по порядку источников: ручная база даёт больше полей.
    """
    from ._professions_gen import PROFESSIONS_HH  # крупные веса вынесены отдельно
    try:
        from ._professions_onet import PROFESSIONS_ONET
    except ImportError:
        PROFESSIONS_ONET = []

    merged: list[tuple[dict, str, str]] = []
    for source in (PROFESSIONS_MANUAL, PROFESSIONS_EXTRA, PROFESSIONS_HH,
                   PROFESSIONS_ONET):
        for p in source:
            raw = p["name"].strip()
            canon = PROF_MERGES.get(raw, raw)
            merged.append((p, raw, canon))
    # Канонические записи идут раньше переименованных дублей: сортировка
    # устойчивая, поэтому порядок каталога не меняется.
    merged.sort(key=lambda item: item[1] != item[2])

    seen: set[str] = set()
    out: list[dict] = []
    for p, raw, canon in merged:
        key = canon.lower()
        if key in seen:
            continue
        seen.add(key)
        row = dict(p)
        row["name"] = canon
        # Обязанности: сначала роль по названию, потом запись каталога, потом
        # шаблон направления. Роль важнее записи: в hh-каталоге один и тот же
        # управленческий набор стоял у 85 разных профессий, и «Event-менеджер»
        # с «Начальником рудника» рассказывали одно и то же.
        # `duties_source` (П16) — откуда на самом деле взялся набор: карточка
        # по нему подписывает блок честно — «что делаете каждый день» только
        # у роли, у шаблона направления — «что обычно делают в такой сфере».
        role = _role_duties(canon)
        if role:
            row["duties"] = role
            row["duties_source"] = "role"
        elif row.get("duties"):
            row["duties_source"] = "catalog"
        else:
            row["duties"] = DUTIES_BY_DIRECTION.get(row["direction"], [])
            row["duties_source"] = "direction"
        out.append(_fill_riasec(_fill_axes(row)))
    return out


PROFESSIONS: list[dict] = _merge_catalog()


# ---------------------------------------------------------------------------
# Группы дублей (П6): одно и то же, записанное разными словами
# ---------------------------------------------------------------------------

def group_of(name: str) -> str:
    """Каноническое имя группы профессии (сама профессия, если группы нет)."""
    return GROUP_OF.get(name, name)


def profession_groups() -> list[dict]:
    """Список групп дублей: {title, direction, members}."""
    out: list[dict] = []
    for title, members in GROUPS.items():
        first = next((p for p in PROFESSIONS if p["name"] == members[0]), None)
        if not first:
            continue
        out.append({"title": title, "direction": first["direction"],
                    "members": list(members)})
    return out


def group_matches(results: list[dict]) -> list[dict]:
    """Свернуть результаты `match` в группы: группа = лучший член.

    Возвращает список {name, direction, direction_name, score, members,
    count, low, high}, отсортированный по убыванию `score`. Группа без
    дублей — это сама профессия (`count=1`). `low`/`high` — диапазон
    процентов членов группы: если дубли совпадают по форме, разница мала.
    """
    best: dict[str, dict] = {}
    for row in results:
        g = group_of(row["name"])
        cur = best.get(g)
        if cur is None:
            best[g] = {"name": row["name"], "direction": row["direction"],
                       "direction_name": row.get("direction_name", ""),
                       "score": row["score"], "members": [row["name"]],
                       "scores": [row["score"]]}
        else:
            cur["members"].append(row["name"])
            cur["scores"].append(row["score"])
            if row["score"] > cur["score"]:
                cur["name"] = row["name"]
                cur["score"] = row["score"]
                cur["direction"] = row["direction"]
                cur["direction_name"] = row.get("direction_name", "")
    out = []
    for g, d in best.items():
        scores = d.pop("scores")
        d["count"] = len(d["members"])
        d["low"] = min(scores)
        d["high"] = max(scores)
        out.append(d)
    out.sort(key=lambda x: -x["score"])
    return out


# ---------------------------------------------------------------------------
# Справочники
# ---------------------------------------------------------------------------

# direction_id -> {name, professions: [...]}
DIRECTION_MAP: dict[str, dict] = {}
for d in DIRECTIONS:
    DIRECTION_MAP[d["id"]] = {"name": d["name"], "professions": []}

for p in PROFESSIONS:
    did = p["direction"]
    if did in DIRECTION_MAP:
        DIRECTION_MAP[did]["professions"].append(p["name"])
    else:
        DIRECTION_MAP[did] = {"name": d["name"], "professions": [p["name"]]}


def get_directions() -> list[dict]:
    """All directions with profession counts."""
    out = []
    for d in DIRECTIONS:
        did = d["id"]
        dm = DIRECTION_MAP.get(did, {"name": d["name"], "professions": []})
        out.append({"id": did, "name": d["name"], "count": len(dm["professions"])})
    return out


def get_professions_by_direction(direction_id: str) -> list[str]:
    """Return list of profession names in a direction."""
    dm = DIRECTION_MAP.get(direction_id)
    return dm["professions"] if dm else []


def count_phrase(case: str = "nom") -> str:
    """Число профессий и согласованное с ним слово — для текстов страниц.

    Каталог правят (слияние дублей, новые роли), поэтому цифру в вёрстку не
    зашивают: страницы пишут метку `__PROF_COUNT__` (и `__PROF_COUNT_DAT__`,
    `__PROF_COUNT_INS__`), а сервер подставляет актуальное число — иначе на
    сайте остаётся цифра от прошлого каталога. `case` — падеж: "nom"
    («1134 профессии»), "dat" («1134 профессиям»), "ins" («1134 профессиями»).
    """
    n = len(PROFESSIONS)
    if case == "dat":
        return f"{n} профессиям"
    if case == "ins":
        return f"{n} профессиями"
    mod100, mod10 = n % 100, n % 10
    if 11 <= mod100 <= 14:
        word = "профессий"
    elif mod10 == 1:
        word = "профессия"
    elif 2 <= mod10 <= 4:
        word = "профессии"
    else:
        word = "профессий"
    return f"{n} {word}"


def get_profession(name: str) -> dict | None:
    """Look up a profession by exact name. Returns axes + riasec or None."""
    for p in PROFESSIONS:
        if p["name"] == name:
            return p
    return None


def get_professions_matching_axis(axis_name: str, min_weight: int = 70) -> list[dict]:
    """Return professions that require at least min_weight% of a given axis."""
    results = []
    for p in PROFESSIONS:
        w = p["axes"].get(axis_name, 0)
        if w >= min_weight:
            results.append({"name": p["name"], "direction": p["direction"], "weight": w})
    results.sort(key=lambda x: -x["weight"])
    return results


def get_professions_matching_riasec(riasec_code: str, min_weight: int = 70) -> list[dict]:
    """Return professions that require at least min_weight% of a RIASEC code."""
    results = []
    for p in PROFESSIONS:
        w = p["riasec"].get(riasec_code, 0)
        if w >= min_weight:
            results.append({"name": p["name"], "direction": p["direction"], "weight": w})
    results.sort(key=lambda x: -x["weight"])
    return results


# ---------------------------------------------------------------------------
# Карьерное дерево: вход -> текущая роль -> рост и смежные роли
# ---------------------------------------------------------------------------

# Кэш смежных профессий: name -> [{name, direction, score}...]
_TREE_ADJ: dict[str, list[dict]] | None = None


def _build_adjacency() -> None:
    """Построить список смежных ролей для каждой профессии по косинусу осей.

    Вызывается один раз; результат кэшируется. Для полного каталога —
    ~200 000 пар, выполняется ~2 секунды. Число профессий здесь не пишем:
    каталог правят, а цифра в комментарии устаревает молча.
    """
    global _TREE_ADJ
    if _TREE_ADJ is not None:
        return
    _TREE_ADJ = {}
    axis_keys = tuple(AXES)
    for p in PROFESSIONS:
        pa = p["axes"]
        if not pa:
            continue
        best: list[dict] = []
        for q in PROFESSIONS:
            if q["name"] == p["name"]:
                continue
            qa = q["axes"]
            if not qa:
                continue
            score = _dot_product(pa, qa, axis_keys)
            if score > 30:  # фильтр шума
                best.append({"name": q["name"], "direction": q["direction"],
                             "same": q["direction"] == p["direction"],
                             "score": round(score)})
        best.sort(key=lambda x: -x["score"])
        _TREE_ADJ[p["name"]] = best[:30]


def tree_for(name: str, n_lateral: int = 3, n_similar: int = 3) -> dict | None:
    """Короткое карьерное дерево профессии.

    start / up — вход и рост конкретной профессии (`_profession_path`:
    роль → формула по названию → путь направления); lateral — соседние роли
    внутри того же направления; similar — профессии из других сфер с
    похожими требованиями к складу. Всё считается из собственного каталога,
    без внешних данных.
    """
    prof = get_profession(name)
    if not prof:
        return None

    path = _profession_path(prof)

    if _TREE_ADJ is None:
        _build_adjacency()

    lateral: list[dict] = []
    similar: list[dict] = []
    for a in (_TREE_ADJ or {}).get(name, []):
        if a["name"] == name:
            continue
        if a["same"] and len(lateral) < n_lateral:
            lateral.append(a)
        elif not a["same"] and len(similar) < n_similar:
            similar.append(a)
        if len(lateral) >= n_lateral and len(similar) >= n_similar:
            break

    tree: dict = {
        "start": path["start"],
        "now": name,
        "up": path["up"],
        "lateral": lateral,
        "similar": similar,
    }
    # Соседние профессии из O*NET (Related Occupations) — не «похожий склад»,
    # а реальные переходы, которые описал Минтруд. Попадают отдельным ключом
    # `next`: в `lateral` лежат роли того же направления, и подмешать туда
    # смежную профессию из другой сферы было бы подменой.
    extras = onet_extras(name)
    if extras and extras.get("related"):
        tree["next"] = [{"name": n} for n in extras["related"] if n != name]
    if extras:
        # Чем занят человек в профессии по данным O*NET — словами, а не
        # процентами: это то, что школьник может «примерить» на себя.
        # Названия — по-русски с оригиналом в скобках (`onet_ru_label`):
        # человек читает по-русски, а по английскому находит курс или
        # вакансию. Словарь покрывает деятельность и навыки; способности и
        # знания наружу не показываются и переводом не страдают.
        for key in ("skills", "abilities", "knowledge", "activities"):
            if extras.get(key):
                tree[key] = [onet_ru_label(x) for x in extras[key]]
    return tree
# ---------------------------------------------------------------------------

def _profile_axes(profile: dict, with_tests: bool = True) -> dict[str, float]:
    """12 осей 0..100 из профиля.

    `with_tests=False` — чтение «по дате рождения»: только символические слои
    (`traits_base`). Иначе берётся сводка с тестами (`traits`), где тесты
    дают коррекцию формата и темпа, а не направление.
    """
    if with_tests:
        traits = profile.get("traits") or profile.get("traits_base")
    else:
        traits = profile.get("traits_base") or profile.get("traits")
    traits = traits or {}
    out = {a: _NEUTRAL for a in AXES}
    for item in traits.get("axes", []):
        if item.get("axis") in out:
            out[item["axis"]] = float(item.get("mean", _NEUTRAL))
    return out


# Какой тест интересов считать: взрослый RIASEC или школьный набор
# (k1 — 5–8 класс, k2 — 9–11 класс, k0 — младший набор 1–4 класс).
RIASEC_TEST_KEYS = ("riasec", "riasec_k1", "riasec_k2", "riasec_k0")


def _profile_riasec(profile: dict, with_tests: bool = True) -> dict[str, float] | None:
    """RIASEC 0..100 из теста интересов или None, если теста нет.

    RIASEC-составляющая — это и есть тест интересов: оси в неё не
    проецируются, иначе те же шесть осей входили бы в итог дважды и
    весили бы больше остальных (скрытая перевзвеска). Тест уже входит в
    `traits` через слой интересов, но там он размывается по 12 осям;
    здесь он сравнивается с RIASEC профессии напрямую (доля `RIASEC_WEIGHT`).

    Без теста возвращаем None: RIASEC-составляющая тогда не считается, и
    итог идёт только по осям (см. `_match_scores`). `with_tests=False` —
    чтение «по дате рождения»: тесты не берём, значит и RIASEC нет.
    """
    tests = profile.get("tests") or {}
    riasec = {}
    if with_tests:
        for key in RIASEC_TEST_KEYS:
            if tests.get(key):
                riasec = tests[key]
                break
    if not riasec:
        return None
    return {k: float(riasec.get(k, 0)) for k in RIASEC}


def _dot_product(a: dict, b: dict, keys: tuple) -> float:
    """Dot product of two dicts over given keys. Returns 0..100."""
    sum_ab = 0.0
    sum_b2 = 0.0
    for k in keys:
        va = a.get(k, 0)
        vb = b.get(k, 0)
        sum_ab += va * vb
        sum_b2 += vb * vb
    if sum_b2 == 0:
        return 0.0
    # Normalize by person's magnitude
    sum_a2 = sum(v * v for v in [a.get(k, 0) for k in keys])
    norm_a = sum_a2 ** 0.5
    norm_b = sum_b2 ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return (sum_ab / (norm_a * norm_b)) * 100.0


# ------------------------------------------------------------------ подобие
#
# Почему не обычный косинус. Все числа в профилях неотрицательные (0..100),
# поэтому косинус двух таких векторов почти всегда лежит между 0,85 и 1:
# «совпадение» у любой профессии выходило 58–85 %, и число ничего не
# говорило — ничем не отличалось от «подходит всё».
#
# Поэтому сравниваются не абсолютные значения, а **форма** профиля: у
# человека из осей вычитается его личное среднее, у профессии — её личное
# среднее. Пики человека ищут пики профессии, а провалы — провалы.
# Раньше из обоих векторов вычиталось среднее по каталогу, но у людей все
# оси (60–80) выше среднего каталога (51–65): вектор человека получался
# почти целиком положительным, и у всех побеждали профессии с высокими
# требованиями сразу по многим осям (Архитектор ПО, Прораб, Менеджер
# продукта). У миши, Ольги и Валерия топ совпадал, хотя профили разные.
# Косинус формы переводится в проценты по шкале ниже: 0 % — профиль не похож
# на требования, 97 % — потолок («100 % совпадения» не показываем).
#
# Незаполненные оси профессии (в каталоге у большинства профессий задано
# 5–7 осей из 12) больше не подставляются нейтральными 50: после центрирования
# они превращались в «требования ниже среднего», которых никто не задавал —
# у Светланы так наверх лезли «Бровист» и «Визажист». Теперь сравниваем
# форму только по тем осям, которые у профессии заданы, а человека
# центрируем по всем 12 (его оси всегда заполнены). Штраф за неполноту
# остаётся мягким (0,85 + 0,15 · доля заполненных), чтобы профессия с 6
# осями из 12 не обходила профессию с 10–11 осями. Раньше штраф был
# жёстким (корень из доли), и профессии с 6–7 осями проигрывали почти
# всем, а «средние» шаблоны вылезали наверх. Отрицательный косинус не
# штрафуем: умножение на <1 сделало бы его ближе к нулю и завысило процент.

# Шкала процентов. Косинус форм лежит в -1..1, поэтому шкала линейная:
# -1 (противоположность) → 0 %, 0 (нет ни сходства, ни противоположности)
# → 50 %, +1 (полное совпадение) → 100 %. Один процент — одна и та же
# разница похожести на всём диапазоне, без растянутого верха.
# Раньше растяжка была ±0,8: всё выше 0,8 показывалось как 100 %, и у
# человека набегало по 16 профессий «со 100 %» — разница маскировалась.
# Потолок 97 %: 100 % не показываем, это оценка похожести формы, а не
# точное совпадение.
_SIM_SPAN = 1.0
_SIM_MAX = 97

# RIASEC-составляющую учитываем, только если у профессии описано хотя бы
# 4 шкалы из 6. После `_fill_riasec` шкалы дополнены до шести, поэтому
# условие выполняется у всех; проверка оставлена как защита от пустого
# или укороченного RIASEC (тогда итог считается только по осям).
_RIASEC_MIN_FILLED = 4

# ---------------------------------------------------------------------------
# Условия работы: загрузка из data/profession_conditions_mapped.json
# ---------------------------------------------------------------------------
_PROF_CONDITIONS: dict | None = None


def _load_prof_conditions() -> dict:
    """Загрузить условия профессий (кэшируется)."""
    global _PROF_CONDITIONS
    if _PROF_CONDITIONS is not None:
        return _PROF_CONDITIONS
    import json
    from pathlib import Path
    path = Path(__file__).parent.parent / "data" / "profession_conditions_mapped.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            _PROF_CONDITIONS = json.load(f).get("professions", {})
    else:
        _PROF_CONDITIONS = {}
    return _PROF_CONDITIONS


def _prof_conditions(prof_name: str) -> dict | None:
    """Условия профессии по имени: {conditions, confidence} или None."""
    profs = _load_prof_conditions()
    return profs.get(prof_name)


_ONET_EXTRAS: dict | None = None


def _load_onet_extras() -> dict:
    """Дополнительные данные O*NET (кэшируются): уровень входа, соседи, навыки.

    Файл генерирует `tools/add_onet_extras.py`. Ключ — O*NET-код профессии.
    """
    global _ONET_EXTRAS
    if _ONET_EXTRAS is not None:
        return _ONET_EXTRAS
    import json
    from pathlib import Path
    path = Path(__file__).parent.parent / "data" / "onet_extras.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            _ONET_EXTRAS = json.load(f).get("codes", {})
    else:
        _ONET_EXTRAS = {}
    return _ONET_EXTRAS


_ONET_RU: dict[str, str] | None = None


def _load_onet_ru() -> dict[str, str]:
    """Перевод элементов O*NET (деятельность и навыки), кэшируется.

    Файл `data/onet_ru.json` — ручной: это перевод названий, а не выгрузка
    из базы, поэтому генератора у него нет.
    """
    global _ONET_RU
    if _ONET_RU is not None:
        return _ONET_RU
    import json
    from pathlib import Path
    path = Path(__file__).parent.parent / "data" / "onet_ru.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            _ONET_RU = json.load(f).get("items", {})
    else:
        _ONET_RU = {}
    return _ONET_RU


def onet_ru_label(en: str) -> str:
    """Название элемента O*NET по-русски, с оригиналом в скобках.

    Оригинал не выбрасываем: человек ищет курсы, вакансии и описания по
    англоязычным названиям, и «Разбор данных и информации» без «Analyzing
    Data or Information» ему не помогает найти источник. Нет перевода —
    отдаём название как есть: элемент из карточки не теряется.
    """
    ru = _load_onet_ru().get(en)
    return f"{ru} ({en})" if ru else en


_CODE_TO_NAME: dict[str, str] | None = None


def _code_to_name() -> dict[str, str]:
    """O*NET-код -> имя профессии каталога (для списка соседей).

    Строится один раз и кэшируется: каталог и условия O*NET после загрузки
    не меняются. Раньше карта перестраивалась на каждую профессию с
    `related` внутри `onet_extras` — 1134 проходов по каталогу на один
    полный подбор (П14: 429 мс → 27 мс).
    """
    global _CODE_TO_NAME
    if _CODE_TO_NAME is not None:
        return _CODE_TO_NAME
    out: dict[str, str] = {}
    for p in PROFESSIONS:
        code = (_prof_conditions(p["name"]) or {}).get("onet_code")
        if code and code not in out:
            out[code] = p["name"]
    _CODE_TO_NAME = out
    return out


def onet_extras(prof_name: str) -> dict | None:
    """Что ещё известно о профессии: соседи, навыки, деятельность.

    Возвращает None, если данных O*NET для профессии нет. Соседи (`related`)
    приходят уже именами каталога, а не кодами: код «13-1031.00» человеку
    ничего не говорит. Уровень входа (Job Zone) наружу не отдаём (П15):
    это чужая мера O*NET, к нашему расчёту она не относится.
    """
    pcond = _prof_conditions(prof_name)
    code = (pcond or {}).get("onet_code")
    if not code:
        return None
    row = _load_onet_extras().get(code)
    if not row:
        return None
    out: dict = {}
    if row.get("related"):
        names = _code_to_name()
        out["related"] = [names[c] for c in row["related"] if c in names]
    for key in ("skills", "abilities", "knowledge", "activities"):
        if row.get(key):
            out[key] = row[key]
    return out or None


def _person_conditions_confidence(profile: dict) -> float:
    """Уверенность в векторе условий человека 0..1.

    Есть якоря Шейна -> 1.0. Только матрица (без тестов) -> 0.8: матрица
    считается по дате, но это символы, а не измерение, поэтому и вес ниже.
    """
    tests = profile.get("tests", {}) or {}
    anchors = tests.get("anchors", {}) or {}
    if anchors:
        return 1.0
    matrix = profile.get("matrix", {}) or {}
    raw = matrix.get("raw", {}) or {}
    if raw.get("career") or raw.get("money"):
        return 0.8
    return 0.0



# ------------------------------------------------------------------ П14
# Кэш матрицы требований: то, что в косинусе форм зависит только от
# профессии (заполненные оси, её взвешенное среднее `mb`, центрированный
# вектор `bc`, квадрат нормы `nb2`, штраф за неполноту `factor`), считается
# один раз на профессию и лежит в памяти. На запрос остаётся косинус формы
# человека: его среднее по осям и скалярное произведение с `bc`.
# Ключ кэша — имя профессии (уникально во всём каталоге).
_PROF_PREP: dict[str, dict] = {}

# Веса сторон: оси — `AXES_WEIGHT`, RIASEC — все по 1.0. Считаются один раз.
_AXES_WOF = {k: float(AXES_WEIGHT.get(k, 1.0)) for k in AXES}
_AXES_WSUM = sum(_AXES_WOF[k] for k in AXES)
_RIASEC_WOF = {k: 1.0 for k in RIASEC}
_RIASEC_WSUM = float(len(RIASEC))


def _weighted_mean(a: dict, keys: tuple, wof: dict, wsum: float) -> float:
    """Среднее человека по осям (знаменатель — сумма весов всех осей).

    Одинаково для всех профессий: на подбор считается один раз
    (`match`/`_match_scores` передают его в `_centered_cos`), а не
    пересчитывается на каждую из 1134.
    """
    return sum(wof[k] * a.get(k, _NEUTRAL) for k in keys) / wsum


def _prep_side(b: dict, keys: tuple, wof: dict, wsum: float) -> dict:
    """Подготовить одну сторону требований (оси или RIASEC) к косинусу.

    Всё здесь зависит только от профессии. Порядок вычислений сохранён
    прежним (`wk * y * y` для нормы, `wk * x * y` для скалярного
    произведения), чтобы скоринг совпал байт-в-байт с прежним `_centered_cos`.
    """
    filled = [k for k in keys if b.get(k)]
    side: dict = {"filled": filled, "bc": {}, "nb2": 0.0, "factor": 0.0,
                  "keys": keys, "wof": wof, "wsum": wsum}
    if not filled:
        return side
    wf = sum(wof[k] for k in filled)
    mb = sum(wof[k] * b[k] for k in filled) / wf
    bc = {k: b[k] - mb for k in filled}
    side["bc"] = bc
    side["nb2"] = sum(wof[k] * bc[k] * bc[k] for k in filled)
    side["factor"] = 0.85 + 0.15 * len(filled) / len(keys)
    return side


def _prep_profession(p: dict) -> dict:
    """Матрица требований профессии (кэш по имени): оси + RIASEC."""
    prep = _PROF_PREP.get(p["name"])
    if prep is None:
        prep = {
            "axes": _prep_side(p["axes"], tuple(AXES), _AXES_WOF, _AXES_WSUM),
            "riasec": _prep_side(p["riasec"], tuple(RIASEC), _RIASEC_WOF, _RIASEC_WSUM),
            "filled_riasec": len([k for k in RIASEC if p["riasec"].get(k)]),
        }
        _PROF_PREP[p["name"]] = prep
    return prep


def _centered_cos(a: dict, b: dict, keys: tuple,
                  weights: dict[str, float] | None = None,
                  prep: dict | None = None,
                  ma: float | None = None) -> float:
    """Косинус форм: человек центрируется своим средним, профессия — заполненным. -1..1.

    Мягкий штраф за незаполненные оси профессии — см. комментарий выше.
    `weights` — вес каждой оси (по умолчанию 1 у всех): взвешенное среднее
    и взвешенные суммы, чтобы объявленный перевес осей (`AXES_WEIGHT`)
    работал и в «оси», и в «направлениям» одинаково.

    `prep` — подготовленная сторона требований (П14, `_prep_side`): если
    передана, заполненные оси, среднее профессии и норма берутся из неё,
    и на запрос остаётся только косинус формы человека. `ma` — среднее
    человека по этим осям (тоже считается один раз, `_weighted_mean`).
    Без `prep` функция работает как раньше — её зовут внешние проверки
    (`check_groups.py`, `make_profession_groups.py`) и направления.
    """
    if prep is not None:
        if not prep["filled"]:
            return 0.0
        wof = prep["wof"]
        if ma is None:
            ma = _weighted_mean(a, prep["keys"], wof, prep["wsum"])
        bc = prep["bc"]
        dot = na = 0.0
        for k in prep["filled"]:
            x = a.get(k, _NEUTRAL) - ma
            wk = wof[k]
            dot += wk * x * bc[k]
            na += wk * x * x
        if na <= 0 or prep["nb2"] <= 0:
            return 0.0
        cos = dot / (na ** 0.5 * prep["nb2"] ** 0.5)
        if cos <= 0:
            return cos
        return cos * prep["factor"]

    filled = [k for k in keys if b.get(k)]
    if not filled:
        return 0.0
    w = weights or {}

    def _wof(k: str) -> float:
        return float(w.get(k, 1.0))

    # Среднее человека — по всем осям (у человека они заполнены),
    # среднее профессии — только по заданным: незаполненные оси не
    # должны тянуть её личное среднее к нейтральным 50.
    wsum = sum(_wof(k) for k in keys)
    ma = sum(_wof(k) * a.get(k, _NEUTRAL) for k in keys) / wsum
    wf = sum(_wof(k) for k in filled)
    mb = sum(_wof(k) * b[k] for k in filled) / wf
    dot = na = nb = 0.0
    for k in filled:
        x = a.get(k, _NEUTRAL) - ma
        y = b[k] - mb
        wk = _wof(k)
        dot += wk * x * y
        na += wk * x * x
        nb += wk * y * y
    if na <= 0 or nb <= 0:
        return 0.0
    cos = dot / (na ** 0.5 * nb ** 0.5)
    if cos <= 0:
        return cos
    return cos * (0.85 + 0.15 * len(filled) / len(keys))


def _sim_percent(cos: float) -> int:
    """Косинус форм -1..1 → 0..97 %, без «100 %».

    Линейно: 0 → 50 %, 0,8 → 90 %, 0,92 → 96 %, 1 → 97 % (потолок).
    Один процент — одна и та же разница похожести на всём диапазоне.
    Низкие числа — норма, а не ошибка.
    """
    v = (cos + _SIM_SPAN) / (2 * _SIM_SPAN) * 100.0
    return int(round(max(0.0, min(float(_SIM_MAX), v))))


def _match_scores(axes: dict, riasec: dict | None, prof: dict,
                  ma_axes: float | None = None,
                  ma_riasec: float | None = None) -> tuple[int, int, int | None]:
    """(итог, оси, RIASEC) в процентах 0..97 по косинусу форм.

    Оси считаются взвешенным косинусом (`AXES_WEIGHT` — шесть осей,
    связанных с интересами, весят вдвое больше остальных), и это одинаково
    в обоих режимах: «по дате» и «с тестами». Формула одна:

        итог = (1 − RIASEC_WEIGHT) · оси + RIASEC_WEIGHT · RIASEC,

    где RIASEC — только тест интересов (доля `RIASEC_WEIGHT` = 0.1).
    `riasec_score = None`, если у человека нет теста интересов
    (`riasec is None`) или у профессии описано меньше `_RIASEC_MIN_FILLED`
    шкал RIASEC (после `_fill_riasec` так почти не бывает — проверка
    оставлена на случай укороченного RIASEC). Тогда итог только по осям.

    `ma_axes`/`ma_riasec` — среднее человека по осям/шкалам (П14). На весь
    подбор считается один раз в `match` и передаётся сюда, чтобы не
    пересчитывать его на каждую из 1134 профессии; без них считается здесь
    (одна профессия — `match_by_name`).
    """
    prep = _prep_profession(prof)
    ca = _centered_cos(axes, prof["axes"], tuple(AXES), AXES_WEIGHT,
                       prep=prep["axes"], ma=ma_axes)
    a_pct = _sim_percent(ca)
    if riasec is not None and prep["filled_riasec"] >= _RIASEC_MIN_FILLED:
        cr = _centered_cos(riasec, prof["riasec"], tuple(RIASEC),
                           prep=prep["riasec"], ma=ma_riasec)
        r_pct: int | None = _sim_percent(cr)
    else:
        r_pct = None
    if prof["axes"] and r_pct is not None:
        total = round((1.0 - RIASEC_WEIGHT) * a_pct + RIASEC_WEIGHT * r_pct)
    elif prof["axes"]:
        total = a_pct
    else:
        total = r_pct or 0
    return total, a_pct, r_pct


# Поля строки списка подбора (П11). Всё остальное — детали карточки:
# их отдаёт `/api/professions/compare` по одному запросу на открытую
# карточку. Список на 1134 профессии с `duties`/`axes_breakdown`/
# `riasec_breakdown` весил 1.16 МБ; на легком — 200 КБ.
LIST_FIELDS = ("name", "name_en", "group", "direction", "direction_name",
               "score")

# Согласованность слоёв ниже этого порога значит: слои говорят разное,
# и список — гипотеза, а не вывод (П10). В таком случае список короче:
# длинный список из несогласованных слоёв выглядит как точность.
# Порог — из реальных анкет: согласованность лежит в диапазоне 60…91,
# медиана около 89. Значение 70 — это средний взвешенный разброс осей 30
# баллов, то есть случаи, где слои расходятся заметно сильнее большинства;
# у остальных оговорка не показывается.
AGREEMENT_LOW = 70
SHORT_LIMIT = 10


def match(profile: dict, direction_id: str | None = None,
          limit: int = 50, with_tests: bool = True,
          slim: bool = False) -> list[dict]:
    """Match a profile against all professions, return top matches.

    For each profession we compute cosine similarity between the person's
    axis vector and the profession's requirement vector (веса осей —
    `AXES_WEIGHT`). RIASEC similarity is computed separately from the test
    of interests only (доля `RIASEC_WEIGHT`) и входит в итог только когда
    тест есть; без него итог идёт только по осям. Формула одна для обоих
    режимов: переключатель меняет данные, а не веса.

    `with_tests=False` — чтение «по дате рождения»: оси берутся без тестов
    (`traits_base`), RIASEC не считается.

    Условия работы в итог не входят: это описание среды в карточке
    (`conditions_detail`), а не измерение похожести. Раньше они смешивались
    с базовым скором (`blend_with_base`), и у 645 из 1194 профессий догадка
    по названию (`confidence` 0.417…0.917) правила тем же числом, которое
    человек читает как измерение.

    Returns list of {name, direction, direction_name, score, axes_score,
                     riasec_score, axes_breakdown, riasec_breakdown}.

    `slim=True` — строка только из `LIST_FIELDS` (П11): список для
    интерфейса. Остальные поля приходят в карточке (`match_by_name`),
    а держать их в каждой из 1134 строк значило бы качать 1.16 МБ там,
    где нужно 200 КБ.
    """
    axes = _profile_axes(profile, with_tests)
    riasec = _profile_riasec(profile, with_tests)
    # Среднее человека по осям/шкалам (П14): одинаково для всех профессий,
    # поэтому считается один раз на подбор, а не на каждую из 1134.
    ma_axes = _weighted_mean(axes, tuple(AXES), _AXES_WOF, _AXES_WSUM)
    ma_riasec = (_weighted_mean(riasec, tuple(RIASEC), _RIASEC_WOF, _RIASEC_WSUM)
                 if riasec is not None else None)

    results: list[dict] = []

    for p in PROFESSIONS:
        if direction_id and p["direction"] != direction_id:
            continue

        pa = p["axes"]
        pr = p["riasec"]

        total, axes_score, riasec_score = _match_scores(axes, riasec, p,
                                                        ma_axes, ma_riasec)

        row = {
            "name": p["name"],
            "name_en": p.get("name_en", ""),
            # Группа дублей: каноническое имя, если профессия — вариант
            # названия (П6). Для остальных — само имя.
            "group": group_of(p["name"]),
            "direction": p["direction"],
            "direction_name": DIRECTION_MAP.get(p["direction"], {}).get("name", ""),
            "score": total,
        }
        if not slim:
            row.update({
                "axes_score": axes_score,
                "riasec_score": riasec_score,
                "axes_breakdown": {k: pa.get(k, 0) for k in pa},
                "riasec_breakdown": {k: pr.get(k, 0) for k in pr},
                "duties": p.get("duties", []),
                # Откуда обязанности (П16): роль / запись каталога / шаблон
                # направления. Карточка подписывает блок честно.
                "duties_source": p.get("duties_source", "direction"),
            })
        results.append(row)

    results.sort(key=lambda x: -x["score"])
    return results[:limit]


def match_response(profile: dict, direction_id: str | None = None,
                   limit: int = 50, with_tests: bool = True,
                   slim: bool = False) -> dict:
    """Список подбора вместе с меткой согласованности (П10 + П11).

    Одно место, где решается «сколько строк отдавать и с какой оговоркой»:
    сервер, выгрузка и проверка зовут её, а не дублируют правило.

    При низкой согласованности (`agreement_of` ниже `AGREEMENT_LOW`) список
    режется до `SHORT_LIMIT`: длинный список из расходящихся слоёв читается
    как точность, хотя это гипотеза. Ограничение действует только для
    лёгкого списка — выгрузке нужны все профессии.
    """
    agreement = agreement_of(profile, with_tests)
    agreement_low = agreement < AGREEMENT_LOW
    if slim and agreement_low:
        limit = min(limit, SHORT_LIMIT)
    return {"agreement": agreement, "agreement_low": agreement_low,
            "limit": limit}


def agreement_of(profile: dict, with_tests: bool = True) -> int:
    """Согласованность слоёв того же чтения, что и подбор (0..100).

    Берётся из тех же traits, что и оси подбора: `with_tests=False` —
    `traits_base` (только дата и имя), иначе — `traits` (с тестами).
    Ниже `AGREEMENT_LOW` слои говорят разное, и список — гипотеза.
    """
    traits = _profile_traits(profile, with_tests)
    return int(traits.get("confidence") or 0)


def _profile_traits(profile: dict, with_tests: bool = True) -> dict:
    """Traits того же чтения, что и оси подбора."""
    if with_tests:
        return profile.get("traits") or profile.get("traits_base") or {}
    return profile.get("traits_base") or profile.get("traits") or {}


def directions_match(profile: dict, with_tests: bool = True) -> list[dict]:
    """Направления как объект расчёта: похожесть формы на типовой профиль.

    Сравнивается 12 осей человека с `DIRECTION_AXES[направление]` — тем же
    взвешенным центрированным косинусом (`AXES_WEIGHT`), что и профессии.
    Типовой вектор направления
    один и не зависит от того, сколько профессий в него положили: максимум
    по профессиям (`profDirBest` в интерфейсе) рос с размером выборки, и у
    267 инженерных направлений он почти всегда был выше, чем у 12 «красоты»,
    при одном и том же человеке. Перекос каталога на эту оценку не влияет.

    Возвращает список по убыванию похожести: {id, name, count, score, cos}.
    `score` — тот же процент 0..97 (`_sim_percent`), что и у профессий;
    интерфейс показывает оценку полосой, без числа.
    """
    axes = _profile_axes(profile, with_tests)
    out: list[dict] = []
    for d in DIRECTIONS:
        did = d["id"]
        vec = DIRECTION_AXES.get(did)
        if not vec:
            continue
        cos = _centered_cos(axes, vec, tuple(AXES), AXES_WEIGHT)
        out.append({
            "id": did,
            "name": d["name"],
            "count": len(DIRECTION_MAP.get(did, {}).get("professions", [])),
            "score": _sim_percent(cos),
            "cos": round(cos, 4),
        })
    out.sort(key=lambda x: -x["cos"])
    return out


def directions_divergence(profile: dict) -> dict | None:
    """Расхождение «дата против ответов» (П8).

    Два чтения — по дате рождения (`traits_base`) и с тестами (`traits`) —
    считаются одной формулой, и расхождение между ними не ошибка: это два
    способа описания одного человека. Но человек вправе знать, что они
    говорят разное: иначе он видит в переключателе два разных списка и не
    понимает, какому верить.

    Возвращает None, если тестов нет (сравнивать нечего) или топ-3
    направлений в обоих чтениях совпали (включая порядок). Иначе —
    `{leader_differs, base, tests, base_top, tests_top, text}`: лидеры и
    тройки направлений в обоих чтениях плюс готовый текст для интерфейса.

    Правило ответа одно: если ответы ближе — верить ответам, они про тебя
    сейчас; дата и имя — то, что было до них.
    """
    if not (profile.get("tests") or {}):
        return None
    base = directions_match(profile, with_tests=False)
    with_t = directions_match(profile, with_tests=True)
    if not base or not with_t:
        return None
    b3 = [d["id"] for d in base[:3]]
    t3 = [d["id"] for d in with_t[:3]]
    if b3 == t3:
        return None

    leader_differs = base[0]["id"] != with_t[0]["id"]
    b_names = [d["name"] for d in base[:3]]
    t_names = [d["name"] for d in with_t[:3]]
    if leader_differs:
        text = (
            f"По дате рождения первым идёт «{base[0]['name']}», а по твоим "
            f"ответам — «{with_t[0]['name']}». Если «{with_t[0]['name']}» "
            "ближе, верь ответам: они про тебя сейчас."
        )
    else:
        text = (
            "По дате рождения в тройке — " + ", ".join(b_names) +
            "; по твоим ответам — " + ", ".join(t_names) +
            ". Если ответы ближе, верь им: они про тебя сейчас."
        )
    return {
        "leader_differs": leader_differs,
        "base": {"id": base[0]["id"], "name": base[0]["name"]},
        "tests": {"id": with_t[0]["id"], "name": with_t[0]["name"]},
        "base_top": b_names,
        "tests_top": t_names,
        "text": text,
    }


def match_by_name(profile: dict, profession_name: str,
                  with_tests: bool = True) -> dict | None:
    """Match a single profession against the profile."""
    prof = get_profession(profession_name)
    if not prof:
        return None

    axes = _profile_axes(profile, with_tests)
    riasec = _profile_riasec(profile, with_tests)

    total, axes_score, riasec_score = _match_scores(axes, riasec, prof)

    return {
        "name": profession_name,
        "name_en": prof.get("name_en", ""),
        "direction": prof["direction"],
        "direction_name": DIRECTION_MAP.get(prof["direction"], {}).get("name", ""),
        "score": total,
        "axes_score": axes_score,
        "riasec_score": riasec_score,
        "axes_breakdown": {k: prof["axes"].get(k, 0) for k in prof["axes"]},
        "riasec_breakdown": {k: prof["riasec"].get(k, 0) for k in prof["riasec"]},
        "duties": prof.get("duties", []),
        "duties_source": prof.get("duties_source", "direction"),
        # Дерево роста считаем только для одной профессии — оно дороже.
        "tree": tree_for(profession_name),
    }


def conditions_detail(profile: dict, profession_name: str) -> dict | None:
    """Детали условий работы для карточки профессии: векторы человека и профессии.

    Условия — описание среды, а не процент подбора: в `match` они не входят.
    Возвращается число совпавших шкал (`matched` из `total`) и полосы
    «профессия / вы» — по ним человек сам видит, где среда его, а где нет.

    Возвращает None, если профессии нет. Если условий нет у человека или
    профессии — {"name": ..., "available": False}.
    """
    prof = get_profession(profession_name)
    if not prof:
        return None

    from .work_conditions import build_conditions, matched_scales, CONDITIONS_AXES

    pcond = _prof_conditions(prof["name"])
    person_conf = _person_conditions_confidence(profile)
    if not pcond or not pcond.get("conditions") or person_conf <= 0:
        return {"name": prof["name"], "available": False}

    full = {ax: pcond["conditions"].get(ax, 50.0) for ax in CONDITIONS_AXES}
    person = build_conditions(profile)
    conf = min(person_conf, pcond.get("confidence", 1.0))

    return {
        "name": prof["name"],
        "available": True,
        "matched": matched_scales(person, full),
        "total": len(CONDITIONS_AXES),
        "confidence": round(conf, 2),
        "axes": {
            ax: {
                "name": CONDITIONS_AXES[ax]["name"],
                "low": CONDITIONS_AXES[ax]["low"],
                "high": CONDITIONS_AXES[ax]["high"],
            }
            for ax in CONDITIONS_AXES
        },
        "person": {ax: round(person[ax]) for ax in CONDITIONS_AXES},
        "prof": {ax: round(full[ax]) for ax in CONDITIONS_AXES},
        "source": pcond.get("source"),
        "onet_code": pcond.get("onet_code"),
    }
