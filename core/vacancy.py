"""Vacancy scoring: how well a job fits the person's profile.

Five blocks, weighted:
    interest    35%  — RIASEC interests vs the type of work
    learning    20%  — how much growth the job demands vs the person's capacity
    traits      20%  — personality axes the job actually uses
    conditions  15%  — salary, schedule, work format
    archetype   10%  — matrix centre vs the role's style

Result is 0..100. 100 means "the job asks for exactly what this person is".
Experience is deliberately NOT scored — the user asked to keep it out.

Every number comes with a breakdown so the UI can explain itself.

On top of the score, every vacancy is classified into one of nine direction
families (:func:`classify`). :func:`rank` uses it to cap how much of the visible
list one family may take (a third by default), and :func:`suggest_queries` uses
it to keep the generated search queries one-per-family — otherwise a profile
with a high creative score turns the whole tab into videographers.
"""
from __future__ import annotations

import math
import re

# ---------------------------------------------------------------------------
# Keyword rules: regex -> signals.
#
# Signals use the 12 trait axes plus the six RIASEC codes. A weight of 1.0
# means "this word is a strong sign of that axis"; 0.4 means "a hint".
# ---------------------------------------------------------------------------

AXES = ("structure", "analysis", "creativity", "communication", "leadership",
        "empathy", "risk", "detail", "autonomy", "learning", "stability",
        "physical")

RIASEC = ("R", "I", "A", "S", "E", "C")

RULES: list[tuple[str, dict[str, float]]] = [
    # ---- software / data
    (r"\bpython\b|\bjava\b|\bc\+\+\b|\bgo\b|\brust\b|\bphp\b|\bjs\b|javascript|typescript",
     {"I": 1.0, "analysis": 0.8, "learning": 0.6, "structure": 0.3}),
    (r"разработчик|программист|developer|engineer|инженер-программист",
     {"I": 0.9, "analysis": 0.7, "learning": 0.5, "structure": 0.3}),
    (r"backend|бэкенд|серверн", {"I": 0.9, "analysis": 0.8, "autonomy": 0.5, "structure": 0.4}),
    (r"frontend|фронтенд|верстк|вёрстк", {"A": 0.6, "I": 0.6, "detail": 0.7, "creativity": 0.5}),
    (r"аналитик|analyst|данн|data|bi\b|sql", {"I": 1.0, "analysis": 1.0, "detail": 0.8, "structure": 0.5}),
    (r"машинн|ml\b|ai\b|нейросет|llm|искусственн", {"I": 1.0, "analysis": 0.9, "learning": 0.9, "creativity": 0.5}),
    (r"тестиров|qa\b|quality assurance|автотест", {"C": 0.8, "detail": 0.9, "analysis": 0.6, "structure": 0.6}),
    (r"devops|sre\b|администр|системн.*админ|инфраструктур", {"I": 0.7, "structure": 0.8, "detail": 0.7, "autonomy": 0.6}),
    (r"архитектор|architect|tech lead|тимлид|team lead|руководител.*разработ",
     {"E": 0.9, "leadership": 1.0, "analysis": 0.7, "communication": 0.6}),

    # ---- management / business
    (r"руководител|директор|head of|chief|управляющ", {"E": 1.0, "leadership": 1.0, "communication": 0.7, "risk": 0.5}),
    (r"менеджер проект|project manager|проджект|pm\b", {"E": 0.8, "leadership": 0.8, "communication": 0.9, "structure": 0.7}),
    (r"продаж|sales|менеджер по работе с клиент|account manager", {"E": 1.0, "communication": 1.0, "risk": 0.7, "empathy": 0.4}),
    (r"маркет|marketing|smm|реклам", {"E": 0.7, "A": 0.8, "creativity": 0.8, "communication": 0.7}),
    (r"hr\b|рекрут|подбор персонал|кадр", {"S": 0.8, "E": 0.6, "communication": 0.9, "empathy": 0.8}),
    (r"бухгалт|финанс|аудит|экономист|налог", {"C": 1.0, "structure": 0.9, "detail": 0.9, "analysis": 0.5}),
    (r"юрист|юридическ|правов", {"C": 0.8, "analysis": 0.8, "detail": 0.9, "structure": 0.7}),
    (r"логист|закупк|снабжен|склад", {"C": 0.9, "structure": 0.8, "communication": 0.6, "detail": 0.6}),

    # ---- creative
    (r"дизайн|design|ux|ui\b|графическ", {"A": 1.0, "creativity": 1.0, "detail": 0.5, "empathy": 0.4}),
    (r"копирайт|редактор|журналист|текст|контент", {"A": 1.0, "creativity": 0.9, "communication": 0.7, "detail": 0.5}),
    (r"видео|монтаж|фото|съемк|съёмк|анимац", {"A": 1.0, "creativity": 1.0, "physical": 0.5, "detail": 0.5}),

    # ---- people / education / care
    (r"преподават|учител|тренер|обучени|наставник|репетитор", {"S": 1.0, "communication": 0.9, "empathy": 0.8, "learning": 0.7}),
    (r"поддержк|support|helpdesk|клиентск", {"S": 0.9, "communication": 0.9, "empathy": 0.8, "stability": 0.5}),
    (r"медицин|врач|фельдшер|медсестр|уход|пациент", {"S": 1.0, "empathy": 1.0, "detail": 0.7, "stability": 0.6}),
    (r"психолог|коуч|терапевт", {"S": 1.0, "empathy": 1.0, "analysis": 0.5, "communication": 0.8}),
    (r"социальн|помощь семь|опек", {"S": 1.0, "empathy": 0.9, "communication": 0.7, "stability": 0.6}),

    # ---- engineering / physical
    (r"механик|электрик|слесарь|монтажник|сварщик|токарь", {"R": 1.0, "physical": 1.0, "detail": 0.6, "structure": 0.4}),
    (r"водител|машинист|экспедитор|курьер", {"R": 1.0, "physical": 0.9, "autonomy": 0.7, "stability": 0.5}),
    (r"строител|прораб|объект|смет", {"R": 0.8, "structure": 0.7, "leadership": 0.5, "physical": 0.6}),
    (r"производств|завод|цех|технолог", {"R": 0.8, "structure": 0.8, "detail": 0.6, "physical": 0.5}),

    # ---- growth signals
    (r"обучени|развити|рост|менторств|наставничеств|курс|сертификац", {"learning": 0.8}),
    (r"новые технологи|современн| cutting.edge|инновац", {"learning": 0.7, "risk": 0.4}),
    (r"стажировк|junior|начинающ|без опыта", {"learning": 0.9}),

    # ---- conditions
    (r"удаленн|удалённ|remote|из дома", {"autonomy": 0.8, "stability": 0.3}),
    (r"гибрид|hybrid", {"autonomy": 0.5, "communication": 0.3}),
    (r"офис|в офисе", {"communication": 0.5, "structure": 0.4}),
    (r"командировк|разъезд|мобильн", {"risk": 0.6, "physical": 0.5, "autonomy": 0.5}),
    (r"ночн|сменн|вахт|посменн", {"stability": 0.6, "physical": 0.5}),

    # ---- seniority / responsibility
    (r"senior|ведущ|старш|главн", {"leadership": 0.6, "analysis": 0.5, "autonomy": 0.7}),
    (r"middle|специалист", {"structure": 0.3}),
    (r"самостоятельн|автономн|инициатив", {"autonomy": 1.0, "leadership": 0.6, "risk": 0.5}),
    (r"команд|коллектив|вместе|совместн", {"communication": 0.8, "empathy": 0.5, "leadership": 0.3}),
]

# ---------------------------------------------------------------- archetypes
#
# Matrix centre (1..22) -> the axes this archetype naturally leans on.
# Used only for the 10% archetype block, never for hard filtering.

ARCANA_AXES: dict[int, dict[str, float]] = {
    1: {"leadership": .9, "risk": .7, "communication": .6},
    2: {"empathy": .9, "analysis": .6, "autonomy": .5},
    3: {"creativity": .9, "empathy": .7, "communication": .6},
    4: {"structure": .9, "leadership": .8, "detail": .6},
    5: {"learning": .9, "analysis": .7, "communication": .5},
    6: {"empathy": .8, "communication": .8, "creativity": .5},
    7: {"leadership": .8, "risk": .7, "autonomy": .6},
    8: {"structure": .9, "detail": .8, "leadership": .6},
    9: {"analysis": .9, "autonomy": .9, "detail": .6},
    10: {"risk": .7, "learning": .6, "stability": .4},
    11: {"leadership": .9, "stability": .7, "empathy": .5},
    12: {"analysis": .7, "autonomy": .7, "empathy": .6},
    13: {"risk": .8, "autonomy": .7, "analysis": .5},
    14: {"stability": .8, "detail": .7, "empathy": .5},
    15: {"leadership": .8, "risk": .7, "communication": .6},
    16: {"risk": .9, "autonomy": .7, "structure": .4},
    17: {"creativity": .9, "communication": .7, "learning": .6},
    18: {"creativity": .8, "empathy": .8, "analysis": .5},
    19: {"leadership": .8, "communication": .8, "creativity": .6},
    20: {"empathy": .8, "stability": .7, "structure": .6},
    21: {"structure": .8, "analysis": .7, "leadership": .7},
    22: {"risk": .9, "autonomy": .8, "creativity": .7},
}

# ---------------------------------------------------------------- directions
#
# Catalog of profession directions: (family, hh-query, {signal_weight}).
# Used to derive non-IT search suggestions from the user's profile.
# Family ensures diversity — only one direction per family is returned.

DIRECTIONS: list[tuple[str, str, dict[str, float]]] = [
    # IT / data
    ("it", "разработчик", {"I": 1.0, "analysis": .9, "learning": .6}),
    ("it", "аналитик данных", {"I": 1.0, "analysis": 1.0, "detail": .8}),
    ("it", "системный аналитик", {"I": .9, "analysis": .9, "structure": .8}),
    ("it", "тестировщик", {"C": .9, "detail": 1.0, "structure": .7}),
    ("it", "системный администратор", {"C": .8, "structure": .8, "detail": .7}),
    # management
    ("management", "руководитель проектов", {"E": .9, "leadership": 1.0, "communication": .8, "structure": .6}),
    ("management", "директор", {"E": 1.0, "leadership": 1.0, "risk": .7}),
    ("management", "менеджер по продажам", {"E": 1.0, "communication": 1.0, "risk": .6}),
    ("management", "менеджер по закупкам", {"C": .8, "structure": .8, "communication": .6}),
    # creative
    ("creative", "дизайнер", {"A": 1.0, "creativity": 1.0, "detail": .5}),
    ("creative", "маркетолог", {"E": .7, "A": .8, "creativity": .9, "communication": .7}),
    ("creative", "копирайтер", {"A": 1.0, "creativity": .9, "communication": .7}),
    ("creative", "видеограф", {"A": 1.0, "creativity": 1.0, "physical": .4}),
    # people
    ("people", "преподаватель", {"S": 1.0, "communication": .9, "empathy": .8, "learning": .6}),
    ("people", "психолог", {"S": 1.0, "empathy": 1.0, "analysis": .5}),
    ("people", "hr-менеджер", {"S": .8, "E": .6, "communication": .9, "empathy": .8}),
    ("people", "врач", {"S": 1.0, "empathy": 1.0, "detail": .8, "stability": .6}),
    ("people", "социальный работник", {"S": 1.0, "empathy": .9, "stability": .6}),
    # office / finance
    ("office", "бухгалтер", {"C": 1.0, "structure": 1.0, "detail": .9}),
    ("office", "юрист", {"C": .8, "analysis": .8, "detail": .9}),
    ("office", "финансовый аналитик", {"C": .7, "I": .8, "analysis": .9, "detail": .7}),
    ("office", "логист", {"C": .9, "structure": .8, "communication": .6}),
    ("office", "офис-менеджер", {"C": .7, "communication": .7, "structure": .7}),
    # engineering / physical
    ("engineering", "инженер", {"R": .9, "I": .7, "analysis": .7, "physical": .6}),
    ("engineering", "механик", {"R": 1.0, "physical": 1.0, "detail": .6}),
    ("engineering", "электрик", {"R": 1.0, "physical": .9, "detail": .8}),
    ("engineering", "прораб", {"R": .8, "leadership": .6, "structure": .7, "physical": .6}),
    ("engineering", "технолог", {"R": .7, "structure": .8, "detail": .7}),
    # service / transport
    ("service", "менеджер по работе с клиентами", {"S": .8, "E": .6, "communication": 1.0, "empathy": .6}),
    ("service", "администратор", {"C": .6, "communication": .8, "structure": .7}),
    ("transport", "водитель", {"R": 1.0, "physical": .8, "autonomy": .8}),
]

FAMILY_LABELS: dict[str, str] = {
    "it": "IT и данные",
    "management": "Управление и продажи",
    "creative": "Творчество и медиа",
    "people": "Люди и обучение",
    "office": "Офис и финансы",
    "engineering": "Инженерия и производство",
    "service": "Сфера услуг",
    "transport": "Транспорт и логистика",
    "other": "Другое",
}

FAMILY_DESCRIPTIONS: dict[str, str] = {
    "it": "Разработка, аналитика данных, тестирование, администрирование и другие цифровые роли.",
    "management": "Руководство командами и проектами, продажи, развитие бизнеса и управленческие решения.",
    "creative": "Дизайн, контент, маркетинг, фото/видео и другие роли, где важны идея и подача.",
    "people": "Обучение, медицина, психология, HR и помощь людям в прямом контакте.",
    "office": "Бухгалтерия, финансы, юриспруденция, логистика и операционная офисная работа.",
    "engineering": "Инженерия, производство, техника, монтаж и работа с оборудованием или объектами.",
    "service": "Клиентский сервис, администрирование и роли с постоянным взаимодействием с клиентами.",
    "transport": "Перевозки, доставка, вождение и мобильная работа в дороге.",
    "other": "Роли, которые не попали в основные направления или требуют отдельного разбора.",
}

# Keywords used as fallback when DIRECTIONS name matching is weak.
_FAMILY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "it": (
        "разработ", "программист", "developer", "engineer", "backend", "frontend",
        "фронтенд", "бэкенд", "devops", "аналитик данных", "data", "sql", "python",
        "тестиров", "qa", "системн", "админ", "ml", "ai", "нейросет",
    ),
    "management": (
        "руководител", "директор", "head", "chief", "менеджер проект", "project manager",
        "продаж", "sales", "коммерческ", "бизнес", "управляющ", "проджект", "проект",
    ),
    "creative": (
        "дизайн", "маркет", "smm", "копирайт", "контент", "видео", "монтаж",
        "фото", "съемк", "съёмк", "анимац", "редактор", "журналист", "креатив",
        "иллюстратор", "худож",
    ),
    "people": (
        "преподават", "учител", "тренер", "психолог", "врач", "медицин", "hr",
        "рекрут", "социальн", "наставник", "репетитор", "педагог",
    ),
    "office": (
        "бухгалт", "финанс", "юрист", "логист", "офис-менеджер", "делопроизвод",
        "документооборот", "аудит", "экономист", "закупк",
    ),
    "engineering": (
        "инженер", "механик", "электрик", "прораб", "технолог", "строител",
        "производств", "сварщик", "слесарь", "монтажник", "цех",
    ),
    "service": (
        "поддержк", "клиент", "оператор", "администратор", "продавец-консультант",
        "сервис", "helpdesk", "кассир",
    ),
    "transport": (
        "водител", "курьер", "экспедитор", "логист доставк", "машинист", "перевозк",
    ),
}

def _family_signature() -> dict[str, dict[str, float]]:
    """Family -> the signals its directions ask for.

    Aggregated from :data:`DIRECTIONS`, i.e. from the same vocabulary the
    scoring :data:`RULES` write into — so :func:`classify` can group the
    signals of a vacancy by family without a second hand-written table.
    """
    agg: dict[str, dict[str, float]] = {}
    for family, _query, sig in DIRECTIONS:
        d = agg.setdefault(family, {})
        for k, w in sig.items():
            d[k] = max(d.get(k, 0.0), w)
    return agg


_FAMILY_SIGS = _family_signature()

_RE_WORD = re.compile(r"[\w\-]+", re.UNICODE)


def _stem(word: str) -> str:
    """Crude Russian stem: the first five letters cover the case endings
    ("менеджер" -> "менед", "логист" -> "логис") without inflection tables."""
    return word if len(word) <= 5 else word[:5]


def _kw(prefix: str) -> "re.Pattern[str]":
    r"""A keyword that only fires at the START of a word.

    Plain substring matching classifies "Руководитель проекта" as a driver:
    "водител" sits inside "руководител". Anchoring on a word boundary keeps
    the stems useful for Russian endings ("разработ*" -> "разработчики") while
    stopping that kind of false positive. ``\w`` under UNICODE covers Cyrillic.
    """
    return re.compile(r"(?<!\w)" + re.escape(prefix), re.I)


# direction -> compiled title words, prepared once: :func:`classify` runs per
# vacancy over the whole search result.
_DIRECTIONS_RE: list[tuple[str, str, list["re.Pattern[str]"]]] = [
    (family, query, [_kw(_stem(w)) for w in _RE_WORD.findall(query) if len(w) > 2])
    for family, query, _sig in DIRECTIONS
]

_FAMILY_KEYWORDS_RE: dict[str, list[tuple[str, "re.Pattern[str]"]]] = {
    family: [(kw, _kw(kw)) for kw in keywords]
    for family, keywords in _FAMILY_KEYWORDS.items()
}


def classify(vacancy: dict) -> tuple[str, str]:
    """Determine ``(family, label_ru)`` of a vacancy from its own text.

    Looks at name + skills + snippet only (not the full description — the
    family must be readable from what the card shows).

    * Pass 1 matches the text against the job titles in :data:`DIRECTIONS`;
      the closest direction wins when its word overlap is at least 0.6. A title
      hit is decisive: "видеограф" is creative whatever the blurb says.
      Directions are tried in catalog order, so on equal overlap the earlier
      (more specific) family wins.
    * Pass 2 sums family keyword hits and, on top of them, the vacancy's
      :data:`RULES` signals projected onto what each family asks for
      (:data:`_FAMILY_SIGS`, aggregated from the DIRECTIONS signatures).
    * Below a confidence of 1.0 — a single faint word or a stray signal —
      the answer is ``("other", "Другое")``.
    """
    name = (vacancy.get("name") or "").lower()
    skills = " ".join(vacancy.get("skills") or []).lower()
    snippet = (vacancy.get("snippet") or "").lower()
    text = f"{name} {skills} {snippet}"

    # --- Pass 1: DIRECTIONS query matching ---
    best_dir_score = 0.0
    best_dir_family = "other"
    for family, _query, pats in _DIRECTIONS_RE:
        if not pats:
            continue
        hits = 0.0
        for pat in pats:
            if pat.search(name):
                hits += 1.0
            elif pat.search(skills):
                hits += 0.7
            elif pat.search(snippet):
                hits += 0.35
        dir_score = min(1.0, hits / len(pats))
        if dir_score > best_dir_score:
            best_dir_score = dir_score
            best_dir_family = family

    # Two thirds of the title words: "менеджер" alone must not claim the
    # "менеджер по продажам" direction and drag every SMM role into management.
    if best_dir_score >= 0.6:
        return best_dir_family, FAMILY_LABELS.get(best_dir_family, best_dir_family)

    # --- Pass 2: family keywords, then RULES signals grouped by family ---
    family_scores: dict[str, float] = {}
    for family, kws in _FAMILY_KEYWORDS_RE.items():
        score = 0.0
        for _prefix, pat in kws:
            if pat.search(name):
                score += 1.5
            elif pat.search(skills):
                score += 1.0
            elif pat.search(snippet):
                score += 0.5
        if score > 0:
            family_scores[family] = score

    # The vacancy's own RULES signals, projected onto what each family asks
    # for. Catches roles whose title carries no family keyword at all.
    sig = _normalise_signals(_signals(text)[0])
    if sig:
        for family, want in _FAMILY_SIGS.items():
            common = {k: w for k, w in want.items() if k in sig}
            if not common:
                continue
            val = sum(sig[k] * w for k, w in common.items()) / sum(common.values())
            family_scores[family] = family_scores.get(family, 0.0) + val * 1.5

    if not family_scores:
        return "other", "Другое"

    best_family = max(family_scores, key=family_scores.get)
    # Unreachable confidence: one faint snippet word or a stray signal.
    if family_scores[best_family] < 1.0:
        return "other", "Другое"
    return best_family, FAMILY_LABELS.get(best_family, best_family)


RIASEC_NAMES = {
    "R": "Реалист", "I": "Исследователь", "A": "Художник",
    "S": "Помощник", "E": "Организатор", "C": "Систематизатор",
}

AXIS_RU = {
    "structure": "структура", "analysis": "анализ", "creativity": "творчество",
    "communication": "общение", "leadership": "лидерство", "empathy": "эмпатия",
    "risk": "риск", "detail": "точность", "autonomy": "самостоятельность",
    "learning": "обучаемость", "stability": "устойчивость", "physical": "движение",
}

# Axis -> RIASEC, used when the person has no RIASEC test yet.
AXIS_TO_RIASEC = {
    "physical": "R", "analysis": "I", "creativity": "A",
    "empathy": "S", "leadership": "E", "structure": "C",
}


def suggest_queries(profile: dict, limit: int = 5) -> list[str]:
    """Suggest hh.ru search queries from the person's profile.

    Scores every direction in :data:`DIRECTIONS` against the person's
    RIASEC and trait axes, then returns the top *limit* with family
    diversity.

    Diversity contract: at most ONE query per family, so a creative-heavy
    profile can never turn the whole search into videographers and designers.
    With the default limit of 5 the result covers 5 different families
    (never less than 4). ``limit`` stays a positional parameter so existing
    callers such as ``suggest_queries(prof, 3)`` keep working unchanged.
    """
    axes = _profile_axes(profile)
    riasec = _profile_riasec(profile)

    axes_ranks = _ranks(axes)
    riasec_ranks = _ranks(riasec)

    scored: list[tuple[float, str, str]] = []
    for family, query, sig in DIRECTIONS:
        total: float = 0.0
        wsum: float = 0.0
        for k, w in sig.items():
            if k in RIASEC:
                total += _strength(riasec_ranks.get(k, 0)) * w
            else:
                total += _strength(axes_ranks.get(k, 0)) * w
            wsum += w
        score = (total / wsum * 100) if wsum else 0
        scored.append((score, family, query))

    scored.sort(key=lambda x: -x[0])

    out: list[str] = []
    used_families: set[str] = set()
    for _score, family, query in scored:
        if len(out) >= limit:
            break
        if family not in used_families:
            out.append(query)
            used_families.add(family)

    # There are 8 families in DIRECTIONS, so any limit <= 8 is filled with
    # distinct families. If the catalog ever shrinks below 4 families, top up
    # with the best remaining directions so the search is never starved.
    if len(used_families) < min(4, limit):
        for _score, family, query in scored:
            if len(out) >= limit:
                break
            if query not in out:
                out.append(query)
                used_families.add(family)

    return out

WEIGHTS = {
    "interest": 0.35,
    "learning": 0.20,
    "traits": 0.20,
    "conditions": 0.15,
    "archetype": 0.10,
}


# --------------------------------------------------------------------- utils

def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _signals(text: str) -> tuple[dict[str, float], list[str]]:
    """Extract axis/RIASEC signals from a vacancy text."""
    sig: dict[str, float] = {}
    hits: list[str] = []
    for pattern, weights in RULES:
        if re.search(pattern, text, re.I):
            hits.append(pattern)
            for key, w in weights.items():
                sig[key] = sig.get(key, 0.0) + w * 0.7
    return sig, hits


def _profile_axes(profile: dict) -> dict[str, float]:
    """12 axes 0..100 from the profile (tests included when present)."""
    traits = profile.get("traits") or profile.get("traits_base") or {}
    out = {a: 50.0 for a in AXES}
    for item in traits.get("axes", []):
        if item.get("axis") in out:
            out[item["axis"]] = float(item.get("mean", 50))
    return out


def _profile_riasec(profile: dict) -> dict[str, float]:
    """RIASEC 0..100. Falls back to a projection of the trait axes."""
    tests = profile.get("tests") or {}
    riasec = tests.get("riasec") or {}
    out = {k: 0.0 for k in RIASEC}
    if riasec:
        for k in RIASEC:
            out[k] = float(riasec.get(k, 0))
        return out

    axes = _profile_axes(profile)
    for axis, code in AXIS_TO_RIASEC.items():
        out[code] = axes.get(axis, 50.0)
    return out


def _normalise_signals(sig: dict[str, float]) -> dict[str, float]:
    """Scale signals so the strongest becomes 1.0."""
    if not sig:
        return {}
    top = max(sig.values())
    if top <= 0:
        return {}
    return {k: v / top for k, v in sig.items()}


def _ranks(scores: dict[str, float]) -> dict[str, float]:
    """Percentile rank 0..1 for each key (1.0 = the person's strongest).

    Comparing a vacancy against where an axis stands *within this person's
    own profile* is what makes the top of the scale reachable. Comparing raw
    levels is not: a profile whose axes sit at 56..79 can never average 100,
    and every job ends up in a narrow 70..85 band that tells you nothing.
    """
    if not scores:
        return {}
    items = sorted(scores.items(), key=lambda kv: kv[1])
    n = len(items)
    if n == 1:
        return {items[0][0]: 1.0}
    return {k: i / (n - 1) for i, (k, _v) in enumerate(items)}


def _strength(rank: float) -> float:
    """Turn a rank into credit, saturating in the person's top third.

    Plain averaging can never reach 100 unless every demanded axis is the
    person's best. Saturating means: "if the job asks for axes from your
    strong half, you are fully covered" — which is how people actually read
    a fit score. 100 stays reachable; asking for weak axes still costs.
    """
    return min(1.0, rank * 1.5)


# -------------------------------------------------------------------- blocks

def _query_relevance(vacancy: dict, queries: list[str]) -> tuple[float, str]:
    """Best match across all search queries, and the query that won (0..1).

    The search query is the person's own statement of interest, so it must
    weigh as much as the computed RIASEC profile. Otherwise a leadership-heavy
    profile ranks sales above the jobs the person actually asked for.
    """
    if not queries:
        return 0.5, ""

    title = (vacancy.get("name") or "").lower()
    skills = " ".join(vacancy.get("skills") or []).lower()
    snippet = (vacancy.get("snippet") or "").lower()
    desc = (vacancy.get("description") or "").lower()

    best = 0.0
    best_query = ""
    for q in queries:
        words = [w.lower() for w in _RE_WORD.findall(q or "") if len(w) > 2]
        if not words:
            continue
        hits = 0.0
        for w in words:
            if w in title:
                hits += 1.0
            elif w in skills:
                hits += 0.7
            elif w in snippet:
                hits += 0.35
            elif w in desc:
                hits += 0.25
        rel = min(1.0, hits / len(words))
        if rel > best:
            best, best_query = rel, q
    return best, best_query


def _block_interest(sig: dict[str, float], profile: dict,
                    relevance: float = 0.5, best_query: str = "") -> tuple[float, list[str]]:
    """RIASEC match blended with how well the job matches the search query."""
    job = {k: v for k, v in sig.items() if k in RIASEC}

    notes: list[str] = []
    if relevance >= 0.75:
        notes.append(f"совпадает с запросом «{best_query}»" if best_query
                     else "название и навыки совпадают с запросом")
    elif relevance <= 0.2:
        notes.append("смежная роль: запрос в вакансии почти не встречается")

    profile_part = 60.0
    if job:
        person = _profile_riasec(profile)
        ranks = _ranks(person)
        total_w = sum(job.values())
        profile_part = sum(_strength(ranks[k]) * w
                           for k, w in job.items()) / total_w * 100.0

        top = max(job, key=job.get)
        notes.append(f"работа ближе всего к типу «{RIASEC_NAMES[top]}»")
        if top == max(person, key=person.get):
            profile_part = min(100.0, profile_part + 8)
            notes.append("это ведущий интерес профиля")

    # The search query is what the person typed themselves — a stronger
    # statement of interest than a RIASEC projection from birth data.
    score = 0.65 * relevance * 100 + 0.35 * profile_part
    return _clamp(score), notes


def _block_learning(sig: dict[str, float], profile: dict) -> tuple[float, list[str]]:
    """Does the job's learning demand match this person's capacity?

    A vacancy with no growth words is unknown, not dead-end — search cards
    carry little text — so absence is scored neutral. Only an explicit demand
    above the person's capacity, or an explicit junior/dead-end framing for a
    strong profile, costs points.
    """
    axes = _profile_axes(profile)
    person = axes["learning"]
    raw = sig.get("learning", 0.0)

    if raw <= 0:
        return 100.0, []

    demand = min(1.0, raw) * 100.0
    score = 100.0 - max(0.0, demand - person) * 1.4

    notes = []
    if demand > person + 15:
        notes.append("рост здесь потребует больше, чем профиль показывает сейчас")
    else:
        notes.append("вакансия предполагает рост и новые инструменты")
    return _clamp(score), notes


def _block_traits(sig: dict[str, float], profile: dict) -> tuple[float, list[str]]:
    """How much the job uses the axes this person is strong in."""
    job = {k: v for k, v in sig.items() if k in AXES}
    if not job:
        return 60.0, []

    axes = _profile_axes(profile)
    ranks = _ranks(axes)
    total_w = sum(job.values())
    score = sum(_strength(ranks[k]) * w for k, w in job.items()) / total_w * 100.0

    # Top three axes the job asks for
    top = sorted(job.items(), key=lambda kv: -kv[1])[:3]
    notes = ["вакансия опирается на " + ", ".join(AXIS_RU[k] for k, _ in top)]
    return _clamp(score), notes


def _block_conditions(vacancy: dict, prefs: dict) -> tuple[float, list[str]]:
    """Salary and work format against the person's stated preferences."""
    notes: list[str] = []
    parts: list[float] = []

    want_salary = int(prefs.get("min_salary") or 0)
    if want_salary:
        lo = vacancy.get("salary_from")
        hi = vacancy.get("salary_to")
        top = hi or lo
        if top is None:
            parts.append(55.0)
            notes.append("зарплата не указана")
        elif top < want_salary:
            parts.append(_clamp(100.0 * top / want_salary, 0, 99))
            notes.append("зарплата ниже желаемой")
        else:
            parts.append(100.0)

    want_format = (prefs.get("work_format") or "").strip().lower()
    if want_format and want_format != "any":
        text = (vacancy.get("schedule") or "") + " " + (vacancy.get("name") or "")
        is_remote = bool(re.search(r"удал|remote", text, re.I))
        is_hybrid = bool(re.search(r"гибрид|hybrid", text, re.I))
        actual = "remote" if is_remote else "hybrid" if is_hybrid else "office"
        if actual == want_format:
            parts.append(100.0)
            notes.append("формат работы совпадает")
        else:
            parts.append(35.0)
            notes.append("формат работы отличается")

    if not parts:
        return 100.0, ["условия не заданы — ограничений нет"]
    return _clamp(sum(parts) / len(parts)), notes


def _block_archetype(sig: dict[str, float], profile: dict) -> tuple[float, list[str]]:
    """Matrix centre vs the style the role demands."""
    centre = int(((profile.get("matrix") or {}).get("raw") or {}).get("center") or 0)
    want = ARCANA_AXES.get(centre)
    if not want:
        return 60.0, []

    job = {k: v for k, v in sig.items() if k in want}
    if not job:
        return 60.0, []

    axes = _profile_axes(profile)
    ranks = _ranks(axes)
    total_w = sum(want[k] for k in job)
    score = sum(_strength(ranks[k]) * want[k] for k in job) / total_w * 100.0
    return _clamp(score), []

# --------------------------------------------------------------------- public

def score_vacancy(vacancy: dict, profile: dict, prefs: dict | None = None,
                  queries: list[str] | None = None) -> dict:
    """Return a scored copy of the vacancy with a full breakdown."""
    prefs = prefs or {}
    queries = queries or []

    text = " ".join([
        vacancy.get("name", ""),
        vacancy.get("employer", ""),
        " ".join(vacancy.get("skills") or []),
        vacancy.get("snippet", ""),
        vacancy.get("schedule", ""),
        vacancy.get("description", ""),
    ])
    raw_sig, hits = _signals(text)
    sig = _normalise_signals(raw_sig)

    relevance, best_query = _query_relevance(vacancy, queries)
    interest, n1 = _block_interest(sig, profile, relevance, best_query)
    learning, n2 = _block_learning(sig, profile)
    traits, n3 = _block_traits(sig, profile)
    conditions, n4 = _block_conditions(vacancy, prefs)
    archetype, n5 = _block_archetype(sig, profile)

    total = (WEIGHTS["interest"] * interest
             + WEIGHTS["learning"] * learning
             + WEIGHTS["traits"] * traits
             + WEIGHTS["conditions"] * conditions
             + WEIGHTS["archetype"] * archetype)

    notes = n1 + n2 + n3 + n4
    family, family_label = classify(vacancy)
    return {
        **vacancy,
        "score": int(round(_clamp(total))),
        "breakdown": {
            "interest": int(round(interest)),
            "learning": int(round(learning)),
            "traits": int(round(traits)),
            "conditions": int(round(conditions)),
            "archetype": int(round(archetype)),
        },
        "notes": notes[:4],
        "signals": sorted(sig, key=sig.get, reverse=True)[:6],
        "family": family,
        "family_label": family_label,
    }


def _family_quota(counts: dict[str, int], cap_share: float) -> int:
    """Largest per-family quota whose primary block still obeys *cap_share*.

    With a quota ``c`` the primary block holds ``sum(min(n_f, c))`` items, so
    the cap holds only while ``c <= cap_share * that``. Scanning downwards from
    the pool-relative bound returns the biggest block that satisfies it. 0
    means "the pool cannot be diversified" — fewer families than 1/cap_share,
    so capping would only hide good matches without adding variety.
    """
    if not counts or cap_share <= 0 or cap_share >= 1:
        return 0
    pool = sum(counts.values())
    for c in range(int(math.floor(pool * cap_share)), 0, -1):
        if c <= cap_share * sum(min(n, c) for n in counts.values()):
            return c
    return 0


def rank(vacancies: list[dict], profile: dict, prefs: dict | None = None,
         min_score: int = 60, max_score: int = 100,
         queries: list[str] | None = None,
         cap_share: float = 0.34) -> list[dict]:
    """Score every vacancy, keep those in [min_score, max_score], sort desc.

    Every vacancy carries ``family`` / ``family_label`` (see :func:`classify`)
    and ``demoted``. ``cap_share`` limits how much of the *primary* block one
    family may occupy — 0.34 by default, i.e. no more than a third, so a
    creative-heavy profile never sees a wall of videographers. The vacancies
    that miss the cap are appended at the end with ``"demoted": True``; the UI
    shows them collapsed as "ещё N из тех же направлений".

    The primary block stays sorted by score desc, the demoted tail likewise.
    When the pool simply has too few different families to fill a third each,
    nothing is demoted — the cap would hide matches without buying variety.
    Pass ``cap_share=0`` to switch the limit off entirely.
    """
    scored = [score_vacancy(v, profile, prefs, queries) for v in vacancies]
    kept = [v for v in scored if min_score <= v["score"] <= max_score]
    kept.sort(key=lambda v: (-v["score"], v.get("salary_to") or v.get("salary_from") or 0))

    counts: dict[str, int] = {}
    for v in kept:
        counts[v["family"]] = counts.get(v["family"], 0) + 1

    quota = _family_quota(counts, cap_share) if kept else 0
    if not quota:
        for v in kept:
            v["demoted"] = False
        return kept

    primary: list[dict] = []
    demoted: list[dict] = []
    taken: dict[str, int] = {}
    for v in kept:
        fam = v["family"]
        if taken.get(fam, 0) < quota:
            taken[fam] = taken.get(fam, 0) + 1
            v["demoted"] = False
            primary.append(v)
        else:
            v["demoted"] = True
            demoted.append(v)
    return primary + demoted


def family_summary(ranked: list[dict]) -> list[dict]:
    """Aggregate a ranked list by family — data source for the UI chips.

    ``[{"family": "creative", "label": "Творчество и медиа",
       "count": 12, "in_view": 8, "demoted": 4, "best_score": 87}, ...]``
    sorted by ``count`` desc, then ``best_score`` desc. ``count`` covers both
    blocks; ``in_view`` counts only the vacancies that passed the cap, so a
    chip can render "8 + 4 скрытых".
    """
    summary: dict[str, dict] = {}
    for v in ranked:
        fam = v.get("family") or "other"
        entry = summary.setdefault(fam, {
            "family": fam,
            "label": v.get("family_label") or FAMILY_LABELS.get(fam, fam),
            "count": 0, "in_view": 0, "demoted": 0, "best_score": 0,
        })
        entry["count"] += 1
        if v.get("demoted"):
            entry["demoted"] += 1
        else:
            entry["in_view"] += 1
        score = int(v.get("score") or 0)
        if score > entry["best_score"]:
            entry["best_score"] = score
    return sorted(summary.values(),
                  key=lambda e: (-e["count"], -e["best_score"], e["label"]))


def explain_families() -> dict:
    """What each direction family is — for the UI legend and tooltips.

    ``{"creative": {"label": "Творчество и медиа",
                    "description": "Дизайн, контент, ..."}, ...}`` for the
    eight families plus ``"other"``.
    """
    return {fam: {"label": FAMILY_LABELS[fam], "description": desc}
            for fam, desc in FAMILY_DESCRIPTIONS.items()}


def distribution(vacancies: list[dict]) -> dict:
    """Count vacancies by score bucket — used for the histogram in the UI."""
    buckets = {f"{lo}-{lo + 9}": 0 for lo in range(60, 100, 10)}
    buckets["100"] = 0
    for v in vacancies:
        s = v.get("score", 0)
        if s >= 100:
            buckets["100"] += 1
        elif s >= 60:
            buckets[f"{s // 10 * 10}-{s // 10 * 10 + 9}"] += 1
    return buckets


def explain_weights() -> dict:
    """Human-readable weights for the UI tooltip."""
    return {
        "interest": "35% — насколько тип работы совпадает с интересами (RIASEC)",
        "learning": "20% — требует ли работа роста и хватает ли запаса обучаемости",
        "traits": "20% — использует ли работа сильные черты характера",
        "conditions": "15% — зарплата и формат работы против ваших пожеланий",
        "archetype": "10% — совпадение стиля роли с центром матрицы",
    }
