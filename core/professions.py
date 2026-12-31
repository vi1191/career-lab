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
from ._role_data import ROLE_DUTIES, ROLE_PATHS

# ---------------------------------------------------------------------------
# 12 осей и их подписи
# ---------------------------------------------------------------------------

AXES = (
    "structure", "analysis", "creativity", "communication", "leadership",
    "empathy", "risk", "detail", "autonomy", "learning", "stability",
    "physical",
)

# AXES_RU — дубликат traits.AXES (находка А8 аудита). Используем один источник.
from .traits import AXES as AXES_RU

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
# «магия»: добавили профессию с новой ролью — добавьте строку в data/role_duties.json,
# иначе сработает шаблон направления.
# ROLE_DUTIES и ROLE_PATHS теперь в data/role_duties.json и data/role_paths.json,
# импортируются из core/_role_data.py.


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
# ROLE_PATHS теперь в data/role_paths.json, импортируется из core/_role_data.py.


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


# Построить список смежных профессий на старте (находка П5 аудита:
# _build_adjacency строился в потоке первого запроса ~2 с — первый клик
# «дерево роста» после старта висит).
_build_adjacency()
