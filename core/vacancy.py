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


def suggest_queries(profile: dict, limit: int = 3) -> list[str]:
    """Suggest hh.ru search queries from the person's profile.

    Scores every direction in :data:`DIRECTIONS` against the person's
    RIASEC and trait axes, then returns the top *limit* with family
    diversity.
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
        if family not in used_families and len(out) < limit:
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


_RE_WORD = re.compile(r"[\w\-]+", re.UNICODE)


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
    }


def rank(vacancies: list[dict], profile: dict, prefs: dict | None = None,
         min_score: int = 60, max_score: int = 100,
         queries: list[str] | None = None) -> list[dict]:
    """Score every vacancy, keep those in [min_score, max_score], sort desc."""
    scored = [score_vacancy(v, profile, prefs, queries) for v in vacancies]
    kept = [v for v in scored if min_score <= v["score"] <= max_score]
    kept.sort(key=lambda v: (-v["score"], v.get("salary_to") or v.get("salary_from") or 0))
    return kept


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
