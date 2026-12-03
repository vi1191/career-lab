"""Сопроводительные письма: короткий, деловой текст под конкретную вакансию.

Вход — профиль (черты, тесты, матрица) и уже посчитанная вакансия.
Выход — 2–4 абзаца, которые читает HR и понимает, чем человек полезен.

Главное ограничение метода: в тексте нет источников. Ни слова про тесты,
якоря, RIASEC, матрицу судьбы, транзиты и «приложение проанализировало».
Есть только профессиональные утверждения: «собирал команду», «сводил
расхождения учёта до нуля». Данные профиля превращаются вClaimы, а не в
отчёт о диагностике.

Письмо собирается из четырёх слотов:
    1. приветствие + одна причина отклика (берётся из strongest-сигналов
       вакансии: запрос, family, ключевые оси);
    2. 1–3 строки пользы — формулировки под топ-оси человека, усиленные
       цифрами пользователя (achievements), если они переданы;
    3. строка про условия — зарплата/формат/локация, только если они
       реально совпали (иначе не выпрашиваем);
    4. закрытие с понятным следующим шагом.

Выбор формулировок детерминирован: один и тот же профиль + та же вакансия
дают одно и то же письмо. Ключ ротации — id вакансии, чтобы письма не
повторялись от отклика к отклику.
"""
from __future__ import annotations

import re

import hashlib

# --------------------------------------------------------------------- pools
#
# Одна ось -> набор готовых профессиональных формулировок. Формулировки
# намеренно глагольные и без атрибуции: они читаются как опыт, а не как
# результат опросника.

AXIS_CLAIMS: dict[str, list[str]] = {
    "leadership": [
        "отвечал за команду и итоговый результат, а не только за свою задачу",
        "собирал людей вокруг задачи и держал срок, когда план сыпался",
        "принимал решения без долгого согласования и объяснял их команде",
    ],
    "communication": [
        "легко выстраиваю контакт — от мастера в цехе до подрядчика и заказчика",
        "умею договориться: спорные вопросы закрываю разговором, а не перепиской",
        "объясняю сложное просто, поэтому меня берут на стык подразделений",
    ],
    "structure": [
        "навожу порядок там, где процессы шли «на честном слове»",
        "привожу хаос в регламент: понятные роли, сроки, зоны ответственности",
        "работает со справочниками, маршрутами и нормативами без потери качества",
    ],
    "analysis": [
        "считаю причинно-следственные связи: где теряются деньги и время",
        "разбираюсь в данных глубже отчёта — ищу, почему цифра такая",
        "сравниваю варианты и показываю, что дороже: сделать или не сделать",
    ],
    "detail": [
        "свожу фактические данные с отчётными до нуля расхождений",
        "замечаю дыры в учёте раньше, чем они становятся потерями",
        "аккуратен в цифрах и документах: подпись под каждым числом держу",
    ],
    "learning": [
        "быстро вхожу в новую область: инструмент, учётная система, отрасль",
        "не боюсь незнакомых задач — за неделю выхожу на рабочий уровень",
        "осваиваю софт и оборудование сам, без долгого сопровождения",
    ],
    "autonomy": [
        "сам ставлю себе задачи и довожу их до результата без надзирателя",
        "работаю без микроменеджмента: нужен горизонт и право решать",
        "беру участок целиком и закрываю его своими силами",
    ],
    "empathy": [
        "слышу людей: с коллективом и заказчиком иду на контакт без конфликта",
        "умею объяснять «зачем», поэтому за мной идут, а не терпят",
        "в работе с людьми для меня важен результат обеих сторон",
    ],
    "physical": [
        "не сижу в кабинете: объект, цех, маршрут — там, где решается вопрос",
        "готов к разъездам и полевым условиям, а не только к монитору",
        "техническая работа руками и на месте мне понятна",
    ],
    "risk": [
        "не боюсь менять то, что «работало годами», если вижу выигрыш",
        "быстро решаю в нештатных ситуациях, когда инструкция молчит",
        "беру на себя решение там, где другие ждут указаний",
    ],
    "stability": [
        "держу ритм: рутинные участки не разваливаются на мне",
        "предсказуем в сроках — обещанное сдаю в обещанный день",
        "доделываю длинные скучные хвосты до конца",
    ],
    "creativity": [
        "придумываю обходные решения, когда прямой путь перекрыт",
        "ищу способ сделать дешевле и проще без потери качества",
        "не мыслю шаблонами: предлагаю вариант, которого не было в инструкции",
    ],
}

# Что важно подчеркнуть в зависимости от направления вакансии.
FAMILY_EMPHASIS: dict[str, list[str]] = {
    "management": ["leadership", "communication", "structure"],
    "office": ["structure", "detail", "analysis"],
    "it": ["analysis", "learning", "detail"],
    "engineering": ["analysis", "physical", "structure"],
    "service": ["communication", "empathy", "stability"],
    "people": ["empathy", "communication", "learning"],
    "creative": ["creativity", "communication", "detail"],
    "transport": ["autonomy", "physical", "risk"],
    "other": ["communication", "learning", "structure"],
}

CLOSINGS = [
    "Готов обсудить задачи детальнее на встрече в удобное вам время.",
    "Буду рад короткому разговору: за пять минут станет ясно, подходим ли друг другу.",
    "Открыт к тестовому заданию — так быстрее, чем переписка.",
    "Если формат совпадает — напишите, созвонимся когда вам удобно.",
]

# -------------------------------------------------------------------- helpers


def _pick(seq: list, key: str, salt: str = "") -> object:
    """Детерминированный выбор из списка: один ключ -> один элемент."""
    if not seq:
        return None
    h = hashlib.sha1((key + "|" + salt).encode("utf-8")).hexdigest()
    return seq[int(h[:8], 16) % len(seq)]


_STOP = set("""и в во не что он на я с со как а все она то его ее мы вы их
этом этот для над под без до про уже ещё тоже самый такая этот когда где
буду буду есть будет наши наш ваш ваш наш мой мне нас вас вас них них""".split())


def _tokens(text: str) -> list[str]:
    """Значимые слова для сравнения текста вакансии и строки резюме."""
    return [w for w in re.findall(r"[а-яёa-z]{4,}", (text or "").lower())
            if w not in _STOP]


# Предел длины одной строки-достижения в письме. 150 знаков — примерно две
# строки на экране телефона; длиннее HR уже пролистывает.
FACT_MAX = 150


def _fit(text: str, limit: int = FACT_MAX) -> tuple[str, int]:
    """Сжать достижение в одну строку письма, вернув (строка, качество).

    0 — строка целиком помещается; 1 — взяты целые предложения; 2 — пришлось
    резать внутри предложения. Достижения в резюме Валерия по 200–500 знаков,
    поэтому без этого шага письмо превращалось в обрывок с многоточием.
    """
    s = re.sub(r"\s+", " ", str(text or "")).strip(" .—·-")
    if len(s) <= limit:
        return s, 0
    sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", s) if x.strip()]
    acc = ""
    for sent in sents:
        cand = f"{acc} {sent}".strip()
        if len(cand) > limit:
            break
        acc = cand
    if len(acc) >= 70:
        return acc.rstrip("."), 1
    # Первое предложение само длиннее лимита — режем по последней запятой,
    # чтобы осталась законченная мысль, а не «…система классифицирует каждую…».
    first = sents[0] if sents else s
    head = first[:limit]
    i = head.rfind(", ")
    if i > 70:
        return head[:i].strip().rstrip(",."), 2
    j = head.rfind(" ")
    return head[:j].rstrip(" ,;:—-·/(«»\"") + "…", 2


def _shorten(text: str, limit: int = FACT_MAX) -> str:
    """Обрезать по границе предложения/клаузы, а не посреди слова."""
    return _fit(text, limit)[0]


# Достижения в резюме Валерия оформлены как «· Категория. Суть дела». Сам
# префикс — внутренняя разметка резюме, в письме он выглядит как ярлык.
# Режем только форму «Слово...слово. Далее» (точка + пробел + большая буква):
# «Гранитная мастерская полного цикла: приём заказа → ...» и «Результат: ...»
# — это часть смысла, их не трогаем.
RE_CATEGORY = re.compile(
    r"^[А-ЯЁA-Z0-9][^.:;!?]{2,38}\.\s+(?=[А-ЯЁA-Z])")


def _clean_fact(s: str) -> str:
    """«· Цифра и ИИ (ключевое). Автоматизировал…» -> «автоматизировал…».

    Убираем маркер списка и категорию, после чего понижаем регистр первой
    буквы — но не у аббревиатур (ИИ, QGIS, 1С, БНСО), иначе получается «иИ».
    """
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = s.lstrip("·•-— ").strip()
    prev = None
    while prev != s:
        prev = s
        s = RE_CATEGORY.sub("", s, count=1).strip()
    s = re.sub(r"^\(ключевое\)\s*[.:]?\s*", "", s)
    # «Результат: прозрачный учёт топлива» — слово «результат» в письме
    # не несёт информации, сама строка и есть результат.
    s = re.sub(r"^(?:результат|итог|эффект)\s*[.:—–-]\s*", "", s,
               flags=re.IGNORECASE)
    if s and s[0].isupper():
        first = re.match(r"[^\s,.:;]+", s)
        word = first.group(0) if first else ""
        is_acronym = len(word) <= 5 and word.upper() == word
        if not is_acronym:
            s = s[0].lower() + s[1:]
    return s


def _top_axes(profile: dict, limit: int = 3) -> list[tuple[str, float, int]]:
    """[(axis, value, agreement)] по убыванию значения.

    agreement нужен, чтобы не строитьclaim на осе, где источники спорят:
    при spread 58+ и agreement < 50 утверждение звучало бы как выдумка.
    """
    traits = profile.get("traits") or profile.get("traits_base") or {}
    rows = []
    for item in traits.get("axes", []):
        rows.append((item.get("axis", ""), float(item.get("mean", 0)),
                     int(item.get("agreement", 0))))
    rows = [r for r in rows if r[0] in AXIS_CLAIMS]
    rows.sort(key=lambda r: (-r[1], -r[2]))
    return rows[:limit]


def _usable_axes(profile: dict, wanted: list[str], limit: int) -> list[str]:
    """Оси для письма: сначала то, что ценно в этой вакансии, затем — всё
    сильное, что ещё не использовано. Слабые и «шумные» оси не берём.
    """
    ranked = _top_axes(profile, limit=12)
    strong = [a for a, v, ag in ranked if v >= 60 and ag >= 55]
    order = [a for a in wanted if a in strong]
    for a in strong:
        if a not in order:
            order.append(a)
    return order[:limit]


OPENINGS = [
    "Ваша вакансия совпала с тем, что я сейчас ищу и умею.",
    "Прочитал описание — задачи из него это то, чем я занимался последние годы.",
    "Откликнулся, потому что задачи в описании мне знакомы по практике.",
    "Узнал в описании свои задачи: то, что вы описали, я уже делал.",
]


def _strength_note(vacancy: dict, key: str = "") -> str:
    """Одна строка про то, почему отклик именно на эту вакансию.

    Имя должности в первой строке отличает живой отклик от рассылки: HR
    видит, что читали именно его объявление, а не все подряд.
    """
    notes = vacancy.get("notes") or []
    role = (vacancy.get("name") or "").strip()
    pool = list(OPENINGS)
    if role:
        named = [
            f"Откликаюсь на «{role}»: задачи из описания — то, чем я занимался "
            "последние годы.",
            f"Ваша вакансия «{role}» совпала с тем, что я умею и ищу.",
            f"Читал описание «{role}» — узнал свои задачи: это то, что я делал "
            "на производстве.",
        ]
        pool = named + pool
    for n in notes:
        if n.startswith("совпадает с запросом"):
            pool.insert(0, "Ваша вакансия совпала с тем, что я сейчас ищу и умею.")
            break
    if int(vacancy.get("score") or 0) >= 80:
        pool.insert(0, "Прочитал описание — задачи из него это то, чем я занимался последние годы.")
    return _pick(pool, key, salt="open")


def _conditions_line(vacancy: dict, salary_given: bool = False) -> str:
    """Строка про условия: упоминаем только то, что реально названо.

    Если пользователь явно задал свой ожидание (salary_given), вилку вакансии
    не повторяем — иначе в письме окажется две строки про деньги.
    """
    if salary_given:
        return ""
    sal = vacancy.get("salary")
    if not sal:
        return ""
    return f"Ваша вилка {sal} мне подходит." if sal else ""


def _claims(axes: list[str], key: str, limit: int = 3) -> list[str]:
    out = []
    for i, axis in enumerate(axes[:limit]):
        pool = AXIS_CLAIMS.get(axis) or []
        claim = _pick(pool, key, salt=axis + str(i))
        if claim:
            out.append(claim)
    return out


def _achievements(extra: list[str] | None) -> list[str]:
    """Цифры пользователя: они всегда важнее общих формулировок."""
    if not extra:
        return []
    out = []
    for line in extra:
        s = str(line or "").strip().rstrip(".")
        if len(s) >= 12:
            out.append(s[0].lower() + s[1:])
    return out[:3]


def _resume_facts(profile: dict, vacancy: dict | None = None,
                  limit: int = 3, variant: int = 0) -> list[str]:
    """Факты из резюме, подобранные под ЭТУ вакансию.

    Прежняя версия брала первые три строки резюме — из-за этого в письме на
    «операционного директора» и на «начальника участка» текст был одинаковый,
    а строки обрывались на середине слова. Теперь:
      * релевантность — пересечение слов вакансии и строки резюме;
      * из короткого списка берём разное в зависимости от variant, чтобы
        десять писем за прогон не выглядели копипастой.
    """
    resume = profile.get("resume") or {}
    lines = []
    for raw in resume.get("achievements") or []:
        s = _clean_fact(raw)
        if len(s) >= 25:
            lines.append(s)
    if not lines:
        return []

    if vacancy:
        vtext = " ".join([
            vacancy.get("name") or "",
            vacancy.get("snippet") or "",
            " ".join(vacancy.get("skills") or []),
            str(vacancy.get("description") or "")[:1500],
            vacancy.get("family_name") or "",
        ])
        vt = set(_tokens(vtext))
        name_words = set(_tokens(vacancy.get("name") or ""))

        def rel(line: str) -> float:
            lt = _tokens(line)
            if not lt:
                return 0.0
            hit = sum(1 for w in lt if w in vt)
            strong = sum(1 for w in lt if w in name_words)
            return hit / len(lt) + 0.4 * strong + 0.1 * min(len(lt), 10) / 10

        lines = sorted(lines, key=rel, reverse=True)

    # Каждое достижение ужимаем до строки письма и запоминаем цену ужима:
    # целое (<0>) лучше целых предложений (<1>), они лучше обрывка (<2>).
    cands = []
    for rank, raw in enumerate(lines):
        text, quality = _fit(raw)
        if len(text) < 45:
            continue
        cands.append((quality, rank, text))

    pool = cands[:max(limit + 4, 8)]
    start = int(variant or 0) % max(1, len(pool))
    ordered = pool[start:] + pool[:start]

    # Сначала то, что помещается без потерь; обрезанные по слову строки —
    # только если целых не хватило.
    clean = [t for q, _, t in ordered if q < 2]
    rough = [t for q, _, t in ordered if q == 2]
    out: list[str] = []
    for s in clean + rough:
        if s in out:
            continue
        out.append(s)
        if len(out) >= limit:
            break
    return out


# ------------------------------------------------------------------ builder


def build(profile: dict, vacancy: dict, achievements: list[str] | None = None,
          name: str | None = None, salary: int | None = None,
          variant: int = 0) -> dict:
    """Собрать письмо. Возвращает {subject, text, blocks, chars}.

    profile    — карточка человека из storage;
    vacancy    — уже посчитанная вакансия (score_vacancy/rank), нужен family
                 и notes, чтобы не писать абстракцию;
    achievements — 1–3 строки с цифрами от пользователя, если они переданы;
    salary     — если задан, добавляем expectation-строку;
    variant    — сдвиг ротации формулировок: кнопка «другая формулировка»
                 увеличивает его на 1, текст меняется целиком, смысл тот же.
    """
    person = name or (profile.get("birth") or {}).get("name") or ""
    base = str(vacancy.get("id") or vacancy.get("url") or vacancy.get("name") or "")
    key = f"{base}#{int(variant or 0)}"
    role = (vacancy.get("name") or "вашу вакансию").strip()
    employer = (vacancy.get("employer") or "").strip()

    emphasis = FAMILY_EMPHASIS.get(vacancy.get("family") or "other",
                                   FAMILY_EMPHASIS["other"])
    axes = _usable_axes(profile, emphasis, limit=3)

    # 1. Причина отклика.
    opening = _strength_note(vacancy, key)

    # 2. Польза: сначала цифры пользователя, затем факты из резюме,
    #    и только если и их нет — общие формулировки по осям.
    facts = _achievements(achievements)
    if not facts:
        facts = _resume_facts(profile, vacancy, 3, variant)
    claims = _claims(axes, key, limit=3)

    blocks = [opening]

    if facts:
        # Достижения — прошедшее время, их подаём как сделанное, а не как
        # «умею вообще». Claim'ы добавляем только если цифр мало.
        extra = claims[:max(0, 2 - len(facts))]
        parts = [b.rstrip(".") for b in facts + extra]
        lead = "За последние годы:" if len(parts) > 1 else "Сделал: "
        # Точка после многоточия («….») выглядит как опечатка.
        tail = "" if parts[-1].endswith("…") else "."
        blocks.append(lead + "\n— " + "\n— ".join(parts) + tail)
    elif claims:
        # Формулировки осей намеренно нейтральные по времени: часть читается
        # как настоящее («умею договориться»), часть как привычный опыт
        # («отвечал за команду»). Обводящая фраза должна подходить обоим.
        # Список построчно: внутри формулировок есть двоеточия, запятые и
        # точки с запятой в одну строку читаются тяжело.
        parts = [b.rstrip(".") for b in claims]
        blocks.append("Мой вклад в такую работу:\n— " + "\n— ".join(parts) + ".")

    cond = _conditions_line(vacancy, salary_given=bool(salary))
    if cond:
        blocks.append(cond)

    if salary and salary > 0:
        pretty = f"{int(salary):,}".replace(",", " ")
        blocks.append(f"Ориентир по доходу — от {pretty} ₽ на руки, "
                      "дальше обсуждаем по итогам разговора.")

    # 3. Закрытие + подпись.
    closing = _pick(CLOSINGS, key, salt="close")
    tail = closing + (f"\n\n{person}" if person else "")
    blocks.append(tail)

    salutation = "Здравствуйте" + (f"! Меня зовут {person}." if person else "!")
    text = salutation + "\n\n" + "\n\n".join(blocks)

    subject = f"Отклик на вакансию «{role}»" + (f" — {employer}" if employer else "")

    return {
        "subject": subject,
        "text": text,
        "blocks": blocks,
        "chars": len(text),
        "axes_used": axes,
        "facts_used": len(facts),
        # Сколько слов — HR читает письмо ~15 секунд.
        "words": len(text.split()),
    }
