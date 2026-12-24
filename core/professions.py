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

# Ось -> шкала интересов. Используется дважды:
#  * при дополнении неполного RIASEC профессии (см. `_fill_riasec`);
#  * как основа для смешивания с тестом интересов у человека
#    (`_profile_riasec`): без теста интересов RIASEC-составляющую не
#    считаем вовсе — иначе проекция тех же осей на 6 шкал давала бы
#    второй раз тот же косинус, и 40 % итога дублировали бы 60 %.
AXIS_TO_RIASEC = {
    "physical": "R", "analysis": "I", "creativity": "A",
    "empathy": "S", "leadership": "E", "structure": "C",
}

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
    {"id": "hospitality",  "name": "Гостиницы и туризм"},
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
    "Прораб / Строительный мастер": {"physical": 65},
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
# Гостиницы и туризм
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
                "Собирать и обрабатывать данные измерений",
                "Читать и разбирать публикации по теме",
                "Описывать методика и результаты в отчёте",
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
                   "Собирать отчётность и считать результат команды",
                   "Проводить встречи и согласовывать приоритеты",
                   "Нанять и адаптировать новых сотрудников",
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
               "Вести учёт cases и отчётность",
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
# Уровень входа и рост по направлению (собственные формулировки).
# start — с чего начинают, up — вертикаль и экспертная ветка.
# ---------------------------------------------------------------------------

CAREER_PATHS: dict[str, dict[str, list[str]]] = {
    "it": {"start": ["Стажёр", "Junior-специалист"],
           "up": ["Team Lead направления", "Архитектор / эксперт"]},
    "science": {"start": ["Лаборант", "Аспирант"],
                "up": ["Руководитель лаборатории", "Ведущий научный сотрудник"]},
    "engineering": {"start": ["Инженер-стажёр", "Техник"],
                    "up": ["Главный инженер проекта", "Ведущий инженер"]},
    "medicine": {"start": ["Фельдшер / медсестра", "Ординатор"],
                 "up": ["Заведующий отделением", "Врач-эксперт высшей категории"]},
    "beauty": {"start": ["Помощник мастера", "Стажёр салона"],
               "up": ["Топ-мастер / арт-директор", "Владелец салона / студии"]},
    "management": {"start": ["Специалист отдела", "Координатор"],
                   "up": ["Руководитель подразделения", "Директор направления"]},
    "finance": {"start": ["Ассистент", "Экономист первой линии"],
                "up": ["Финансовый директор", "Ведущий аналитик"]},
    "law": {"start": ["Помощник юриста", "Секретарь с юридическим профильем"],
            "up": ["Руководитель юридической службы", "Узкий специалист по практике"]},
    "education": {"start": ["Ассистент преподавателя", "Педагог-стажёр"],
                  "up": ["Завуч / руководитель метода", "Методист, автор программ"]},
    "arts": {"start": ["Стажёр-ассистент", "Ученик мастера"],
             "up": ["Руководитель творческой группы", "Признанный автор"]},
    "design": {"start": ["Junior-дизайнер", "Ассистент дизайнера"],
               "up": ["Арт-директор", "Эксперт по продукту / дизайн-системе"]},
    "marketing": {"start": ["Младший маркетолог", "Ассистент по рекламе"],
                  "up": ["Head of marketing", "Стратег / владелец направления"]},
    "sales": {"start": ["Менеджер по работе с клиентами", "Оператор входящей линии"],
              "up": ["Руководитель отдела продаж", "Ключевые клиенты (KA)"]},
    "logistics": {"start": ["Диспетчер", "Оператор склада"],
                  "up": ["Руководитель логистики", "Планировщик цепочек поставок"]},
    "construction": {"start": ["Ученик мастера", "Подсобный рабочий"],
                     "up": ["Главный инженер проекта", "Собственная бригада / подряд"]},
    "agriculture": {"start": ["Подсобный рабочий", "Агроном-стажёр"],
                    "up": ["Главный агроном", "Руководитель хозяйства"]},
    "security": {"start": ["Сотрудник охраны", "Дежурный"],
                 "up": ["Начальник службы безопасности", "Аудит и защита объектов"]},
    "hospitality": {"start": ["Портье", "Специалист службы приёма"],
                    "up": ["Управляющий объектом", "Региональный стандарт-менеджер"]},
    "social": {"start": ["Помощник специалиста", "Специалист первой линии"],
               "up": ["Руководитель службы", "Методист, автор программы"]},
    "sports": {"start": ["Инструктор-стажёр", "Помощник тренера"],
               "up": ["Старший тренер", "Подготовка сборов и резерва"]},
    "culinary": {"start": ["Помощник повара (кухарь)", "Стажёр на заготовках"],
                 "up": ["Шеф-повар", "Технолог / свой проект"]},
}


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


def _merge_catalog() -> list[dict]:
    """Один собственный каталог: классификатор + ручная база + дополнения.

    При коллизии имени остаётся первая запись: ручная база даёт больше полей.
    """
    from ._professions_gen import PROFESSIONS_HH  # крупные веса вынесены отдельно
    try:
        from ._professions_onet import PROFESSIONS_ONET
    except ImportError:
        PROFESSIONS_ONET = []

    seen: set[str] = set()
    out: list[dict] = []
    for source in (PROFESSIONS_MANUAL, PROFESSIONS_EXTRA, PROFESSIONS_HH,
                   PROFESSIONS_ONET):
        for p in source:
            key = p["name"].strip().lower()
            if key in seen:
                continue
            seen.add(key)
            row = dict(p)
            if not row.get("duties"):
                row["duties"] = DUTIES_BY_DIRECTION.get(row["direction"], [])
            out.append(_fill_riasec(_fill_axes(row)))
    return out


PROFESSIONS: list[dict] = _merge_catalog()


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

    Вызывается один раз; результат кэшируется. Для 1194 профессий —
    ~200 000 пар, выполняется ~2 секунды.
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

    start / up — типовые формулировки входа и роста по направлению;
    lateral — соседние роли внутри того же направления;
    similar — профессии из других сфер с похожими требованиями к складу.
    Всё считается из собственного каталога, без внешних данных.
    """
    prof = get_profession(name)
    if not prof:
        return None

    path = CAREER_PATHS.get(prof["direction"], {"start": [], "up": []})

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

    return {
        "start": path["start"],
        "now": name,
        "up": path["up"],
        "lateral": lateral,
        "similar": similar,
    }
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


# Тестовый RIASEC смешивается с проекцией осей, а не подменяет её: оси дают
# форму профиля (направление задают символы), тест добавляет свою долю —
# формат и темп на сегодня. 25 % дают тестам около 20 % итогового процента:
# 0,6 · ~0,18 (вклад тестов в оси) + 0,4 · 0,25 (вклад тестов в RIASEC).
_RIASEC_TEST_SHARE = 0.25

# Какой тест интересов считать: взрослый RIASEC или школьный набор
# (k1 — 5–8 класс, k2 — 9–11 класс, k0 — младший набор 1–4 класс).
RIASEC_TEST_KEYS = ("riasec", "riasec_k1", "riasec_k2", "riasec_k0")


def _profile_riasec(profile: dict, with_tests: bool = True) -> dict[str, float] | None:
    """RIASEC 0..100 или None, если теста интересов нет.

    С тестом — проекция осей, скорректированная тестом (75/25). Без теста
    возвращаем None: RIASEC-составляющая тогда не считается, и итог идёт
    только по осям (см. `_match_scores`). `with_tests=False` — чтение
    «по дате рождения»: тесты не берём, значит и RIASEC нет.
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

    axes = _profile_axes(profile, with_tests)
    out = {k: float(axes.get(axis, _NEUTRAL))
           for axis, k in AXIS_TO_RIASEC.items()}
    share = _RIASEC_TEST_SHARE
    for k in RIASEC:
        out[k] = out[k] * (1.0 - share) + float(riasec.get(k, 0)) * share
    return out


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


def _person_conditions_confidence(profile: dict) -> float:
    """Уверенность в векторе условий человека 0..1.

    Есть якоря Шейна -> 1.0. Только матрица (без тестов) -> 0.6.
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



def _centered_cos(a: dict, b: dict, keys: tuple) -> float:
    """Косинус форм: человек центрируется своим средним, профессия — заполненным. -1..1.

    Мягкий штраф за незаполненные оси профессии — см. комментарий выше.
    """
    filled = [k for k in keys if b.get(k)]
    if not filled:
        return 0.0
    # Среднее человека — по всем осям (у человека они заполнены),
    # среднее профессии — только по заданным: незаполненные оси не
    # должны тянуть её личное среднее к нейтральным 50.
    ma = sum(a.get(k, _NEUTRAL) for k in keys) / len(keys)
    mb = sum(b[k] for k in filled) / len(filled)
    dot = na = nb = 0.0
    for k in filled:
        x = a.get(k, _NEUTRAL) - ma
        y = b[k] - mb
        dot += x * y
        na += x * x
        nb += y * y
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


def _match_scores(axes: dict, riasec: dict | None, prof: dict) -> tuple[int, int, int | None]:
    """(итог, оси, RIASEC) в процентах 0..97 по косинусу форм.

    `riasec_score = None`, если у человека нет теста интересов
    (`riasec is None`) или у профессии описано меньше `_RIASEC_MIN_FILLED`
    шкал RIASEC (после `_fill_riasec` так почти не бывает — проверка
    оставлена на случай укороченного RIASEC). Тогда итог только по осям.
    """
    ca = _centered_cos(axes, prof["axes"], tuple(AXES))
    a_pct = _sim_percent(ca)
    filled_riasec = len([k for k in RIASEC if prof["riasec"].get(k)])
    if riasec is not None and filled_riasec >= _RIASEC_MIN_FILLED:
        cr = _centered_cos(riasec, prof["riasec"], tuple(RIASEC))
        r_pct: int | None = _sim_percent(cr)
    else:
        r_pct = None
    if prof["axes"] and r_pct is not None:
        total = round(0.6 * a_pct + 0.4 * r_pct)
    elif prof["axes"]:
        total = a_pct
    else:
        total = r_pct or 0
    return total, a_pct, r_pct


def match(profile: dict, direction_id: str | None = None,
          limit: int = 50, with_tests: bool = True) -> list[dict]:
    """Match a profile against all professions, return top matches.

    For each profession we compute cosine similarity between the person's
    axis vector and the profession's requirement vector. RIASEC similarity
    is computed separately and blended (60% axes + 40% RIASEC) только когда
    есть тест интересов; без него итог идёт только по осям.

    `with_tests=False` — чтение «по дате рождения»: оси берутся без тестов
    (`traits_base`), RIASEC не считается.

    Returns list of {name, direction, direction_name, score, axes_score,
                     riasec_score, axes_breakdown, riasec_breakdown}.
    """
    axes = _profile_axes(profile, with_tests)
    riasec = _profile_riasec(profile, with_tests)

    # Условия работы: отдельный канал скоринга (см. core/work_conditions.py).
    # Считаем только если у человека есть данные (якоря или матрица).
    from .work_conditions import build_conditions, conditions_score, blend_with_base
    person_conf = _person_conditions_confidence(profile)
    person_cond = build_conditions(profile) if person_conf > 0 else None

    results: list[dict] = []

    for p in PROFESSIONS:
        if direction_id and p["direction"] != direction_id:
            continue

        pa = p["axes"]
        pr = p["riasec"]

        total, axes_score, riasec_score = _match_scores(axes, riasec, p)

        # Условия: смешиваем с базовым скором мягко (lambda = 0.25 * confidence)
        cond_score = None
        if person_cond is not None:
            pcond = _prof_conditions(p["name"])
            if pcond and pcond.get("conditions"):
                from .work_conditions import CONDITIONS_AXES
                full_cond = {ax: pcond["conditions"].get(ax, 50.0) for ax in CONDITIONS_AXES}
                conf = min(person_conf, pcond.get("confidence", 1.0))
                cond_score = conditions_score(person_cond, full_cond, conf)
                total = blend_with_base(total, cond_score, conf)

        results.append({
            "name": p["name"],
            "name_en": p.get("name_en", ""),
            "direction": p["direction"],
            "direction_name": DIRECTION_MAP.get(p["direction"], {}).get("name", ""),
            "score": total,
            "axes_score": axes_score,
            "riasec_score": riasec_score,
            "conditions_score": cond_score,
            "axes_breakdown": {k: pa.get(k, 0) for k in pa},
            "riasec_breakdown": {k: pr.get(k, 0) for k in pr},
            "duties": p.get("duties", []),
        })

    results.sort(key=lambda x: -x["score"])
    return results[:limit]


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
        # Дерево роста считаем только для одной профессии — оно дороже.
        "tree": tree_for(profession_name),
    }


def conditions_detail(profile: dict, profession_name: str) -> dict | None:
    """Детали канала условий для карточки профессии: векторы человека и профессии.

    Возвращает None, если профессии нет. Если условий нет у человека или
    профессии — {"name": ..., "available": False}.
    """
    prof = get_profession(profession_name)
    if not prof:
        return None

    from .work_conditions import build_conditions, conditions_score, CONDITIONS_AXES

    pcond = _prof_conditions(prof["name"])
    person_conf = _person_conditions_confidence(profile)
    if not pcond or not pcond.get("conditions") or person_conf <= 0:
        return {"name": prof["name"], "available": False}

    full = {ax: pcond["conditions"].get(ax, 50.0) for ax in CONDITIONS_AXES}
    person = build_conditions(profile)
    conf = min(person_conf, pcond.get("confidence", 1.0))
    score = conditions_score(person, full, conf)

    return {
        "name": prof["name"],
        "available": True,
        "score": round(score),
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
