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

# --- short daily advice, one line per signal, tone colors the UI line:
# good = green, warn = amber, info = blue. Traditional phrasing, practical
# wording — a reason to plan the day, not an instruction.
ASPECT_ADVICE = {
    "соединение": ("info", "{ru} сливается с вашей натальной картой: тема «{mean}» "
                           "выходит на первый план — займитесь ею осознанно, а не по инерции."),
    "soft":       ("good", "{ru} мягко поддерживает ваше натальное положение: «{mean}» "
                           "сегодня даётся легче обычного — используйте это."),
    "hard":       ("warn", "{ru} напрягает вашу натальную карту: в теме «{mean}» легче "
                           "конфликт, сегодня давите на себя, а не на других."),
}

RETRO_ADVICE = {
    "mercury": "договоры, тексты и цифры сверяйте дважды — техника и формулировки путаются",
    "venus":   "крупные покупки и «серьёльный разговор» о деньгах лучше отложить",
    "mars":    "не мчите на первой эмоции: возврат к старому спору дороже, чем кажется",
    "jupiter": "не раздувайте обещания и планы — масштаб сегодня обманчив",
    "saturn":  "вернитесь к отложенному: сегодня доделывается лучше, чем начинается",
    "uranus":  "не ломайте устойчивое ради новизны — эксперименты на мелком",
    "neptune": "перепроверяйте факты и чужие заверения — сегодня легко додумать",
    "pluto":   "не давите в переговорах: ответный удар будет сильнее запроса",
    "sun":     "снизьте яркость: сегодня полезнее быть в роли наблюдателя",
    "moon":    "эмоции читаются с задержкой — не решайте на свежих чувствах",
}

PHASE_ADVICE = {
    "Новолуние":          ("good", "точка старта: задуманное сегодня задаёт тон на месяц"),
    "Молодая растущая":   ("good", "разгон: первые шаги новых проектов идут легче"),
    "Первая четверть":    ("warn", "первое сопротивление: план проверяется делом — правьте на ходу, не бросайте"),
    "Растущая":           ("good", "набор силы: дожимайте то, что начали на этой неделе"),
    "Полнолуние":         ("warn", "пик эмоций: важные разговоры — во второй половине дня, на остывшую голову"),
    "Убывающая":          ("info", "финиши и разбор: наводите порядок, доводите старое"),
    "Последняя четверть": ("warn", "последний рубеж: что не доделано — доделайте, новое не зовите"),
    "Старая убывающая":   ("info", "замедление: планируйте, а не начинайте — ресурс на исходе"),
}

ELEMENT_ADVICE = {
    "огонь":  ("good", "Огненный день: инициатива считывается лучше обычного — смелый разговор поставьте в первую половину"),
    "земля":  ("info", "Земной день: порядок, деньги, быт и документы идут хорошо; за идеями — в другой день"),
    "воздух": ("good", "Воздушный день: переговоры, переписка, учёба и поездки — в связке, один звонок решает"),
    "вода":   ("warn", "Водный день: буксует техника и давление, зато слышно интуицию — не толкайтесь, обходите"),
}

# --- Simple human-readable version for the main forecast area ---
SIMPLE_DAY = {
    "огонь":  ("день для инициативы",
               ["говорить первым и предлагать", "начать то, что откладывали",
                "показать, что умеете"],
               ["ждать у моря погоды", "молчать о своей идее"]),
    "земля":  ("день для порядка и дел",
               ["разобрать бумаги, деньги, быт", "довести начатое", "навести порядок"],
               ["затевать «давайте всё переделаем»", "искать вдохновение и мечтать"]),
    "воздух": ("день для общения и учёбы",
               ["один звонок, который решит дело", "переписка и переговоры",
                "разобраться в новом"],
               ["толкаться, спорить, требовать ответа сейчас"]),
    "вода":   ("день, когда лучше не толкаться, а обходить",
               ["послушать интуицию", "разобраться в отношениях", "отдохнуть"],
               ["давить и требовать", "спорить на эмоциях"]),
}

SIMPLE_PHASE = {
    "Новолуние":          "задумайте новое — задаст тон на месяц",
    "Молодая растущая":   "сделайте первый шаг",
    "Первая четверть":    "поправьте план на ходу, не бросайте",
    "Растущая":           "доводите начатое на этой неделе",
    "Полнолуние":         "важные разговоры — на остывшую голову",
    "Убывающая":          "наведите порядок и доведите старое",
    "Последняя четверть": "доделайте, новое не начинайте",
    "Старая убывающая":   "планируйте, а не начинайте",
}

SIMPLE_RETRO = {
    "mercury": "дважды сверяйте тексты, договоры и цифры",
    "venus":   "крупные покупки лучше отложить",
    "mars":    "не решайте на первой эмоции",
    "jupiter": "не обещайте больше, чем потянете",
    "saturn":  "сегодня доделывается лучше, чем начинается",
    "uranus":  "не ломайте устойчивое ради новизны",
    "neptune": "перепроверяйте чужие слова",
    "pluto":   "не давите в переговорах",
    "sun":     "снизьте яркость",
    "moon":    "не решайте на свежих чувствах",
}


# --- Personal layer: what the day means for THIS person -------------------
# День одинаков для всех, а вот натальная карта — у каждого своя. Эти словари
# переводят персональные сигналы (транзит к натальной Луне/Солнцу, натальная
# Луна) в простые человеческие фразы.

# Натальная Луна = что человеку нужно для самочувствия.
NATAL_MOON = {
    "Овен":     ("нужно действие", "тебе важно двигаться и решать самому; если день "
                                   "не даёт движения — ты засиживаешься и злишься на ровном месте"),
    "Телец":    ("нужна стабильность", "тебе важно доводить до сытого, тёплого, понятного "
                                        "результата; спешка и хаос выбивают тебя из колеи"),
    "Близнецы": ("нужно общение и новое", "тебе важно говорить и узнавать; день в одиночестве "
                                          "или одна и та же рутина даются тяжело"),
    "Рак":      ("нужно чувство своего круга", "тебе важно быть среди своих и знать, что тебя "
                                                "прикроют; холод и резкость бьют по тебе сильнее, чем по другим"),
    "Лев":      ("нужно признание", "тебе важно, чтобы сделанное заметили; работать «в стол» "
                                    "и слышать обесценивание — самый тяжёлый для тебя сценарий"),
    "Дева":     ("нужен понятный порядок", "тебе важно, чтобы всё было разложено по полочкам; "
                                           "непонятные задачи и грязная работа выматывают"),
    "Весы":     ("нужен диалог", "тебе важно договариваться и быть в паре; одиночное решение "
                                 "даётся тяжелее, чем то же самое вместе с кем-то"),
    "Скорпион": ("нужна глубина", "тебе важно делать по-настоящему, до дна; поверхностные "
                                  "разговоры и полумеры раздражают"),
    "Стрелец":  ("нужен простор", "тебе важно видеть перспективу и иметь свободу; жёсткие рамки "
                                  "и мелкий контроль душат"),
    "Козерог":  ("нужна внятная цель", "тебе важно понимать, ради чего ты стараешься, и видеть "
                                        "результат; пустые разговоры без дела отнимают силы"),
    "Водолей":  ("нужна свобода и своя тема", "тебе важно делать по-своему и не тонуть в чужих "
                                              "ожиданиях; давление «как у всех» вызывает протест"),
    "Рыбы":     ("нужен тихий берег", "тебе важно успевать восстанавливаться и не брать чужих "
                                       "эмоций; шумный плотный день без паузы тебя выматывает"),
}

# Транзит к натальной карте -> простая человеческая формулировка.
# Сказуемые — только настоящего времени, а натальная планета стоит в кавычках:
# иначе русская грамматика требует согласования по роду (Солнце — оно,
# Меркурий — он, Луна — она) и текст рассыпается.
SIMPLE_ASPECT = {
    "соединение": "совпадает с твоим натальным «{natal}» — тема «{mean}» сегодня "
                  "прямо про тебя: она выйдет на первый план, займись ею осознанно",
    "секстиль":   "даёт мягкий контакт с твоим натальным «{natal}» — в теме «{mean}» "
                  "сегодня есть возможность, которую легко не заметить",
    "трин":       "в гармонии с твоим натальным «{natal}» — тема «{mean}» сегодня "
                  "идёт легко, можно не напрягаться",
    "квадрат":    "создаёт напряжённый угол с твоим натальным «{natal}» — в теме "
                  "«{mean}» сегодня будет трение: не дави ни на себя, ни на других",
    "оппозиция":  "оппонирует твоему натальному «{natal}» — тема «{mean}» сегодня "
                  "вытянет на баланс: ищи компромисс, а не победу",
}


def _personal_lines(t_lines, natal_moon_sign, dom_el, theme) -> list:
    """2-3 фразы, которых нет ни у кого другого: транзиты к личной карте
    плюс потребность натальной Луны."""
    out = []

    for row in t_lines[:2]:
        exact, t_key, n_key, aname, _line = row
        ru, _sym, mean = PLANET_MEANING[t_key]
        natal_ru = PLANET_MEANING[n_key][0]
        tmpl = SIMPLE_ASPECT.get(aname)
        if not tmpl:
            continue
        out.append(f"{ru} сегодня {tmpl.format(natal=natal_ru, mean=mean)}.")

    if natal_moon_sign in NATAL_MOON:
        need, why = NATAL_MOON[natal_moon_sign]
        # Это не про конкретный день, а про человека вообще — поэтому без
        # «сегодня»: иначе строка выглядит как прогноз, хотя она постоянная.
        out.append(f"По твоей натальной Луне (знак «{natal_moon_sign}») тебе "
                  f"в целом {need}: {why}.")

    return out[:3]


def _simple_forecast(dom_el, phase, retro_keys, theme_ru, personal=None) -> dict:
    """Короткие человеческие фразы для главного экрана: без астрологического
    жаргона и без внутренних противоречий (тема дня и цикл луны — отдельно)."""
    if dom_el not in SIMPLE_DAY:
        return {"lead": "Сегодня обычный день: делайте то, что обычно",
                "easy": [], "avoid": [], "phase": "", "retro": "",
                "personal": personal or []}
    lead, easy, avoid = SIMPLE_DAY[dom_el]

    out = {"lead": f"Сегодня {lead}.", "easy": list(easy), "avoid": list(avoid),
           "phase": "", "retro": "", "personal": personal or []}
    if phase in SIMPLE_PHASE:
        out["phase"] = f"По лунному циклу: {SIMPLE_PHASE[phase]}."
    if retro_keys:
        order = list(PLANET_MEANING)
        rs = sorted(retro_keys, key=order.index)[:2]
        tips = "; ".join(SIMPLE_RETRO.get(k, "") for k in rs if SIMPLE_RETRO.get(k))
        if tips:
            names = " и ".join(PLANET_MEANING[k][0] for k in rs)
            out["retro"] = f"{names} сейчас идут в обратную сторону: {tips}."
    if theme_ru:
        out["lead"] += f" Твоя сильная черта — {theme_ru} — сегодня в подмогу."
    return out

# Person's strongest trait axis -> a phrase that makes the advice personal.
AXIS_THEME = {
    "leadership": "вести за собой", "analysis": "разбираться в цифрах и причинах",
    "creativity": "придумывать обходные решения", "communication": "договариваться",
    "empathy": "чувствовать людей", "structure": "наводить порядок",
    "detail": "ловить ошибки до того, как они подорожают",
    "autonomy": "работать самостоятельно", "learning": "быстро осваивать новое",
    "stability": "держать удар без надрыва", "risk": "идти в смелое",
    "physical": "делать руками и телом",
}


def _in_sign(lon: float) -> str:
    name = _sign_of(lon)
    return f"в {SIGN_PREP.get(name, name)}"


def _angle_diff(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


# --- Расшифровка «почему так»: коротко, по-человечески, по блокам ---------
# Раньше в подробности вываливались сырые транзиты вида «♇ Плутон в Водолее
# делает оппозицию с натальным Юпитером (рост, возможности, масштаб)» —
# человек без подготовки это не разбирает. Здесь тот же смысл, но
# объяснёнными словами: что наблюдено -> что это значит -> что делать.

MOON_DAY_RU = {
    "огонь": "Луна сегодня в огненном знаке — день держит темп: быстрее хочется "
             "начинать, говорить, решать. Это хорошо для инициативы и плохо для "
             "терпения: ждать в такой день тяжело, и это не твоя слабость, а фон дня.",
    "земля": "Луна сегодня в земном знаке — день про конкретику: документы, деньги, "
             "быт, доведение до конца. Вдохновение приходит не само, его надо "
             "искать в другом дне; зато то, что сделано руками, остаётся сделано.",
    "воздух": "Луна сегодня в воздушном знаке — день про слова и связи: разговоры, "
              "переписка, обучение, договорённости. Решения на слух даются легко, "
              "поэтому важно различать, где ты согласился, а где тебя уговорили.",
    "вода": "Луна сегодня в водном знаке — день про чувства и интуицию: сильнее "
            "считывается, что люди думают на самом деле. Техника и давление идут "
            "плохо, зато обходные манёвры работают лучше лобовых.",
}

RETRO_PLAIN = (
    "Несколько планет сейчас выглядят так, будто идут назад. Это оптический "
    "эффект: Земля обгоняет более медленную планету, и на фоне далёких звёзд "
    "она смещается в обратную сторону. Реального разворота нет, но традиция "
    "трактует такие периоды просто: не начинать новое, а перепроверять старое. "
    "Практический смысл в этом есть — в такие недели мы сами склонны спешить "
    "и меньше сверяться, поэтому договоры и цифры стоит читать дважды."
)

HOW_COUNTED = (
    "Приложение берёт реальное положение светил на полдень твоего города "
    "(астрономические таблицы, без интернета) и сравнивает его с твоей "
    "натальной картой — положением тех же светил в момент твоего рождения. "
    "Дальше работает фиксированное правило традиционной астрологии: какое "
    "сочетание что означает. Текст всегда одинаков для одной и той же даты "
    "и не меняется от того, открыл ты его утром или вечером. Астрология — "
    "не научный метод: читай это как повод подумать о дне, а не как "
    "инструкцию к действию."
)

TRANSIT_PLAIN = (
    "«Транзит» — это когда сегодняшняя планета встаёт в интересный угол к той "
    "позиции, которую она занимала в момент твоего рождения. Углы считают по "
    "градусам: 0° — совпадение, 90° — напряжение, 120° — лёгкость, 180° — "
    "противостояние. Именно эти углы и лежат в основе строк блока «Тебе лично»."
)


def _join_ru(names) -> str:
    """"А и Б", "А, Б и В" — вместо «А и Б и В»."""
    names = list(names)
    if len(names) <= 1:
        return names[0] if names else ""
    return ", ".join(names[:-1]) + " и " + names[-1]


def _explain_blocks(moon_sign, phase, illum, dom_el, personal, retro_keys,
                    sky_el) -> list:
    """Структурированная расшифровка: [{title, text}] — чтобы в подробности
    человек шёл читать объяснение, а не разбирать астрономические формулы."""
    blocks = []

    blocks.append({
        "title": "Погода дня",
        "text": MOON_DAY_RU.get(dom_el, "") + (
            f" Сейчас Луна в знаке {moon_sign}, освещена на {illum:.0%}, "
            f"фаза — «{phase.lower()}»." if moon_sign else ""),
    })

    if personal:
        blocks.append({"title": "Что такое «тебе лично»",
                       "text": TRANSIT_PLAIN})

    if retro_keys:
        names = _join_ru(PLANET_MEANING[k][0] for k in
                         sorted(retro_keys, key=list(PLANET_MEANING).index)[:3])
        blocks.append({
            "title": f"Обратный ход: {names}",
            "text": RETRO_PLAIN,
        })

    blocks.append({
        "title": "Фон месяца",
        "text": f"Если считать небо целиком (все планеты, а не только Луну), "
                f"ведущая стихия ближайших недель — {sky_el}. Она задаёт общий "
                f"фон, а Луна дня — конкретную погоду. Если они разные, это "
                f"нормально: месяц может быть про порядок, а сегодня — про разговор.",
    })

    blocks.append({"title": "Откуда цифры", "text": HOW_COUNTED})
    return blocks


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
        t_lines.append((exact, t_key, n_key, name,
            f"{sym} {ru} {_in_sign(t_lon)} делает {ASPECT_ACC[name]} "
            f"с натальным {PLANET_INST[n_key]} ({mean}). "
            f"Традиция трактует это так: {note}."))
    t_lines.sort(key=lambda x: -x[0])
    transit_lines = [line for *_x, line in t_lines[:6]]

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
    sky_el = max(elements, key=elements.get)

    # «Погода дня» должна меняться изо дня в день, иначе прогноз на любой
    # день выглядит одинаково. Небо в целом (медленные планеты) даёт фон на
    # недели, поэтому за сам день считаем стихию знака, в котором Луна, —
    # она меняется каждые 2-3 дня. Фон неба уходит в подробности.
    moon_el = _element_of(moon_sign) if moon_sign else sky_el
    dom_el = moon_el

    # --- short, personal advice lines (tone colors the UI) ---
    advice = []

    if t_lines:
        exact, t_key, n_key, aname, _line = t_lines[0]
        cls = ("соединение" if aname == "соединение"
               else "soft" if aname in ("секстиль", "трин") else "hard")
        tone, tmpl = ASPECT_ADVICE[cls]
        ru, sym, mean = PLANET_MEANING[t_key]
        advice.append({"tone": tone,
                       "text": tmpl.format(ru=f"{sym} {ru}", mean=mean)})

    if retro_keys:
        order = list(PLANET_MEANING)
        rs = sorted(retro_keys, key=order.index)[:2]
        names = " и ".join(PLANET_MEANING[k][0] for k in rs)
        tips = "; ".join(RETRO_ADVICE[k] for k in rs)
        advice.append({"tone": "warn", "text": f"Ретроградны {names}: {tips}."})

    if phase in PHASE_ADVICE:
        tone, txt = PHASE_ADVICE[phase]
        advice.append({"tone": tone, "text": f"Луна: {txt}."})

    tone, txt = ELEMENT_ADVICE[dom_el]
    axes = ((prof.get("traits") or prof.get("traits_base") or {}).get("axes")
            or [])
    theme = ""
    if axes:
        best_axis = max(axes, key=lambda a: a.get("mean", 0))
        theme = AXIS_THEME.get(best_axis.get("axis")) or ""
        if theme:
            txt += f". Ваша сильная черта — {theme}, она сегодня в подмогу."
    advice.append({"tone": tone, "text": txt})

    # --- one-line headline ---
    theme_ru = ""
    if t_lines:
        ru = PLANET_MEANING[t_lines[0][1]][0]
        natal_ru = PLANET_MEANING[t_lines[0][2]][0]
        theme_ru = (f" Главная тема — {ru} против натального «{natal_ru}» "
                    f"({t_lines[0][3]}).")
    headline = (f"Луна: {moon_sign}, {phase.lower()}, {illum:.0%}. "
                f"Стихия дня — {dom_el}, фон месяца по небу — {sky_el}.{theme_ru}")

    # --- personal layer: transits to THIS natal chart + natal Moon need ---
    natal_moon_sign = body_natal.get("moon", {}).get("sign", "")
    personal = _personal_lines(t_lines, natal_moon_sign, dom_el, theme)

    # --- simple version for the main UI area ---
    simple = _simple_forecast(dom_el, phase, retro_keys, theme, personal)

    # --- readable breakdown for the "почему так" section ---
    explain = _explain_blocks(moon_sign, phase, illum, dom_el, personal,
                              retro_keys, sky_el)

    return {
        "date": d.isoformat(),
        "person": b.get("name", ""),
        "headline": headline,
        "advice": advice[:4],
        "simple": simple,
        "personal": personal,
        "explain": explain,
        "natal_moon": natal_moon_sign,
        "moon": {"sign": moon_sign, "phase": phase, "illum": illum},
        "dominant_element": dom_el,
        "transits": transit_lines,
        "retrograde": sorted(retro_keys, key=list(PLANET_MEANING).index),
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
