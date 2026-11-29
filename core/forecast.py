"""Daily almanac forecast: deterministic, no network, 100+ years.

For a given profile and a target date it computes the real sky (via core.space)
and compares today's transits with the natal chart, then builds an honest,
readable text. The same date always produces the same text — no randomness.
"""
from __future__ import annotations

from datetime import date

from core import space

# Traditional (cultural) meanings, kept short. These are descriptions of what
# astrology traditionally says, not claims of physical causation.
PLANET_MEANING = {
    "sun":    ("Солнце", "☉", "воля, витальность, фокус дня"),
    "moon":   ("Луна", "☽", "эмоции, реакция, потребность в покое"),
    "mercury": ("Меркурий", "☿", "речь, договоры, обучение, логистика"),
    "venus":  ("Венера", "♀", "симпатии, деньги, комфорт, вкус"),
    "mars":   ("Марс", "♂", "действие, напор, спорт, конфликты"),
    "jupiter": ("Юпитер", "♃", "рост, возможности, масштаб"),
    "saturn": ("Сатурн", "♄", "дисциплина, границы, ответственность"),
    "uranus": ("Уран", "♅", "внезапность, свобода, техника"),
    "neptune": ("Нептун", "♆", "воображение, чувствительность, иллюзии"),
    "pluto":  ("Плутон", "♇", "глубинные сдвиги, власть, трансформация"),
}

ASPECTS = [
    (0, "соединение", 8.0, "усиливает тему планеты и переплетает её с натальной картой"),
    (60, "секстиль", 4.0, "даёт мягкую возможность — используйте её осознанно"),
    (90, "квадрат", 6.0, "напряжение и трение: тема требует работы над собой"),
    (120, "трин", 6.0, "поддержка и лёгкость в этой сфере"),
    (180, "оппозиция", 8.0, "противостояние двух тем: ищите баланс, а не победителя"),
]

# Instrumental case, so transit sentences read as Russian, not jargon.
PLANET_INST = {
    "sun": "Солнцем", "moon": "Луной", "mercury": "Меркурием",
    "venus": "Венерой", "mars": "Марсом", "jupiter": "Юпитером",
    "saturn": "Сатурном", "uranus": "Ураном", "neptune": "Нептуном",
    "pluto": "Плутоном",
}

# Prepositional case: "в Весах", not "в Весы".
SIGN_PREP = {
    "Овен": "Овне", "Телец": "Тельце", "Близнецы": "Близнецах",
    "Рак": "Раке", "Лев": "Льве", "Дева": "Деве", "Весы": "Весах",
    "Скорпион": "Скорпионе", "Стрелец": "Стрельце", "Козерог": "Козероге",
    "Водолей": "Водолее", "Рыбы": "Рыбах",
}

# Accusative after "делает": "делает оппозицию".
ASPECT_ACC = {
    "соединение": "соединение", "секстиль": "секстиль", "квадрат": "квадрат",
    "трин": "трин", "оппозиция": "оппозицию",
}


def _in_sign(lon: float) -> str:
    name = _sign_of(lon)
    return f"в {SIGN_PREP.get(name, name)}"


def _angle_diff(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def build(prof: dict, on_date: date | None = None) -> dict:
    """Return a forecast dict for `on_date` (default: today)."""
    if on_date is None:
        on_date = date.today()

    b = prof["birth"]
    d = on_date
    # Noon local time for a stable daily reading
    today = space.scene(prof, date_iso=d.isoformat(), time_str="12:00")

    # Natal chart at the exact birth moment
    natal = space.scene(prof)

    body_today = {"sun": today["sun"], "moon": today["moon"]}
    body_natal = {"sun": natal["sun"], "moon": natal["moon"]}
    for p in today["planets"]:
        body_today[p["key"]] = p
    for p in natal["planets"]:
        body_natal[p["key"]] = p

    # --- transits: today's fast/medium bodies vs natal bodies ---
    transit_keys = ("sun", "moon", "mercury", "venus", "mars",
                    "jupiter", "saturn", "uranus", "neptune", "pluto")
    natal_keys = ("sun", "moon", "mercury", "venus", "mars",
                  "jupiter", "saturn")
    t_lines = []
    seen = set()
    for t_key in transit_keys:
        if t_key not in body_today:
            continue
        t_lon = body_today[t_key]["lon"]
        best = None
        for n_key in natal_keys:
            if n_key not in body_natal:
                continue
            n_lon = body_natal[n_key]["lon"]
            for ang, name, orb, note in ASPECTS:
                d2 = _angle_diff(t_lon, n_lon)
                sep = abs(d2 - ang)
                if sep <= orb:
                    cand = (sep, t_key, n_key, name, orb - sep, note)
                    if best is None or cand[0] < best[0]:
                        best = cand
        if best is None:
            continue
        sep, t_key, n_key, name, exact, note = best
        pair = (t_key, n_key, name)
        if pair in seen:
            continue
        seen.add(pair)
        ru, sym, mean = PLANET_MEANING[t_key]
        t_lines.append((exact, t_key, name,
            f"{sym} {ru} {_in_sign(t_lon)} делает {ASPECT_ACC[name]} "
            f"с натальным {PLANET_INST[n_key]} ({mean}). "
            f"Традиция трактует это так: {note}."))
    t_lines.sort(key=lambda x: -x[0])
    transit_lines = [line for _, _, _, line in t_lines[:6]]
    active = [(t_key, name, exact) for exact, t_key, name, _ in t_lines]

    # --- Moon sign & phase (changes daily, the most tangible "day" signal) ---
    moon = today["moon"]
    moon_sign = moon.get("sign", "")
    phase = moon.get("phase", "")
    illum = moon.get("illum", 0)

    # --- retrograde planets ---
    retro = [p for p in today["planets"] if p.get("retro")]
    retro_keys = {p["key"] for p in retro}

    # --- Day's "weather": dominant element among bodies above horizon ---
    elements = {"огонь": 0, "земля": 0, "воздух": 0, "вода": 0}
    for p in today["planets"]:
        el = _element_of(p.get("sign", ""))
        if p.get("alt", -1) > 0:
            elements[el] += 2
        else:
            elements[el] += 1
    for s in (today["sun"], today["moon"]):
        el = _element_of(s.get("sign", ""))
        elements[el] += 2 if s.get("alt", -1) > 0 else 1
    dom_el = max(elements, key=elements.get)

    # --- honest summary ---
    summary = (
        f"{d.strftime('%d.%m.%Y')}: Луна в знаке {moon_sign}, фаза «{phase}», "
        f"освещённость {illum:.0%}. "
        f"Сильнее всего в дне элемент «{dom_el}». "
    )
    if active:
        top = sorted(active, key=lambda x: -x[2])[:3]
        summary += (f"Самые заметные транзиты: "
                    + ", ".join(f"{PLANET_MEANING[k][0]} — {a}" for k, a, _ in top) + ". ")
    if retro_keys:
        order = list(PLANET_MEANING)
        names = ", ".join(PLANET_MEANING[k][0]
                          for k in sorted(retro_keys, key=order.index))
        summary += f"Ретроградны: {names} — традиционно советуют перепроверять, а не начинать новое. "
    summary += (
        "Это перевод традиционной астрологии на язык дня, а не предсказание: "
        "реальные причины вашей усталости или успехов лежат в сне, здоровье и решениях."
    )

    return {
        "date": d.isoformat(),
        "summary": summary,
        "moon": {"sign": moon_sign, "phase": phase, "illum": illum},
        "dominant_element": dom_el,
        "transits": transit_lines[:6],
        "retrograde": sorted(retro_keys),
        "disclaimer": (
            "Прогноз рассчитан локально по реальным эфемеридам (JPL для планет, "
            "Meeus для Луны) и переводится в текст по фиксированным традиционным "
            "правилам. Он одинаков для одной и той же даты и не зависит от интернета. "
            "Астрология не является научным методом: используйте текст как повод "
            "для рефлексии, а не как инструкцию."
        ),
    }


def _sign_of(lon: float) -> str:
    return space.ZODIAC_SIGNS[int(lon // 30) % 12][0]


def _element_of(sign: str) -> str:
    order = ["огонь", "земля", "воздух", "вода"]
    for i, (s, _, _) in enumerate(space.ZODIAC_SIGNS):
        if s == sign:
            return order[i % 4]
    return "огонь"
