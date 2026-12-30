# -*- coding: utf-8 -*-
"""«С чего начать» по возрасту (П7) и расхождение «дата против ответов» (П8).

Зачем. Профиль описывает человека, но не говорит, с чего начать; а два
чтения — «по дате рождения» и «с тестами» — иногда дают разные топ-3
направлений, и человек не знает, какому верить. Теперь у портрета есть
раздел «С чего начать» (школьнику — пробовать, взрослому — переложить опыт),
а подбор показывает расхождение чтений, когда оно реально есть.

Проверяет:
  1. Школьнику — «попробовать в этом году»: шаги из `typology.KID_STEPS`
     (тот же список, что в «Темп и сила»), год назван.
  2. Взрослому — «переложить опыт»: шаги из `PORTABLE`, возраст не приговор.
  3. Ни в одном тексте шагов нет «поздно» и «упущено»: в расчёте возраста
     нет, и в тексте его быть не должно.
  4. Возраст не фильтр: при одинаковых осях и разной дате рождения подбор
     совпадает.
  5. Раздел есть в портрете (группа `career`) и не ломает выгрузку разбора.
  6. Расхождение: без тестов — None; с тестами — есть, когда топ-3
     читаются по-разному, и содержит ответ «верить ответам».
  7. Сервер и фронт: поле `directions_divergence` приходит, плашка рисуется.
  8. «Что попробовать»: 4–5 шагов, каждый с осью и отклонением; таблица
     покрывает оба полюса всех осей; список детерминированный.
  9. «Что помогает» (REST_TEXT) не повторяет «что попробовать»
     (ACTION_TEXT): у блоков рядом не должно быть общих фраз.

Запуск:
    python tools/check_steps.py
"""
from __future__ import annotations

import copy
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from _harness import Server, born_aged, call, check, set_base, summary  # noqa: E402

from core import (exporter, portrait, professions as prof, steps, tests,  # noqa: E402
                  typology)
from core.profile import build, recompute_traits  # noqa: E402

KID = {"name": "Миша", "date": born_aged(14), "time": "12:00",
       "place": "Москва", "lat": 55.7558, "lon": 37.6173, "utc": 3}
ADULT = {"name": "Сергей", "date": born_aged(41), "time": "14:30",
         "place": "Москва", "lat": 55.7558, "lon": 37.6173, "utc": 3}

BANNED = ("поздно", "упущено", "не успеваешь", "уже поздно")


def check_steps_kid() -> None:
    """1. Школьнику: попробовать в этом году, шаги из «Темп и сила»."""
    p = build(KID)
    s = steps.build(p)
    check(s is not None, "школьнику «первый шаг» показан")
    if not s:
        return
    check(s["group"] == "career", "«первый шаг» лежит в группе «Тесты и направления»")
    check(len(s["steps"]) >= 2, "у школьника есть конкретные шаги")
    top = typology.build(p)["rows"][0]["id"]
    check(s["steps"] == typology.KID_STEPS[top][:3],
          "шаги школьника — те же, что в «Темп и сила»")
    check(bool(s["note"]), "год школьника назван")
    check(str(typology._age_years(p)) in s["lead"],
          "возраст в лиде назван")


def check_steps_adult() -> None:
    """2. Взрослому: переложить опыт, а не начинать с нуля."""
    p = build(ADULT)
    s = steps.build(p)
    check(s is not None, "взрослому «первый шаг» показан")
    if not s:
        return
    check(len(s["steps"]) >= 2, "у взрослого есть конкретные шаги")
    check(all(t in steps.PORTABLE.values() for t in s["steps"]),
          "шаги взрослого — про переносимые навыки")
    # Подводки у взрослого нет: «меняется не профессия, а способ» дублировала
    # то, что и так сказано в самих шагах, только длиннее. Смысл переноса
    # опыта держат строки PORTABLE — их и проверяет проверка выше.
    check(not s["lead"], "у взрослого подводки нет: раздел начинается со списка")
    check(not s["note"], "взрослому класс не называют")


def check_no_late() -> None:
    """3. Ни одного «поздно»: возраст — горизонт, а не приговор."""
    texts = list(steps.PORTABLE.values()) + list(steps.YEAR_NOTE.values())
    texts += list(steps.KID_DEFAULT) + list(steps.ADULT_DEFAULT)
    for data in (KID, ADULT):
        s = steps.build(build(data))
        if s:
            texts += [s["lead"], s["note"] or ""] + s["steps"]
    bad = [t for t in texts if any(b in t.lower() for b in BANNED)]
    check(not bad, f"в текстах шагов нет «поздно»/«упущено» ({bad[:1]})")


def check_age_not_filter() -> None:
    """4. Возраст не фильтр: при одинаковых осях подбор совпадает."""
    p = build(ADULT)
    young = copy.deepcopy(p)
    young["birth"] = dict(p["birth"], date=born_aged(16))
    a = prof.match(p, None, 60, True)
    b = prof.match(young, None, 60, True)
    check([m["name"] for m in a] == [m["name"] for m in b],
          "при одинаковых осях и разной дате рождения подбор тот же")
    check(steps.build({"name": "Без даты"}) is None,
          "без даты рождения «первый шаг» не показывается")


def check_portrait_section() -> None:
    """5. Раздел в портрете и в выгрузке."""
    for data in (KID, ADULT):
        p = build(data)
        pt = portrait.build(p)
        secs = [s for s in pt["sections"] if s["title"] == "С чего начать"]
        check(len(secs) == 1, f"портрет «{data['name']}»: раздел «С чего начать» один")
        if secs:
            s = secs[0]
            check(s.get("group") == "career", "раздел в группе «Тесты и направления»")
            check(len(s.get("bullets") or []) >= 2, "у раздела есть шаги")
        # Взрослому подводка не нужна: список говорит сам за себя, а фраза
        # «меняется не профессия, а способ» повторяла его же длиннее.
        if data is ADULT and secs:
            check(not (secs[0].get("paragraphs") or []),
                  "у взрослого у раздела «С чего начать» нет подводки")
        doc = exporter.to_full_html(p)
        check(len(doc) > 1000,
              f"выгрузка разбора для «{data['name']}» собирается")


def check_actions() -> None:
    """8. «Что попробовать»: 4–5 шагов, каждый начинается с названия оси.

    Список собирается из фиксированной таблицы по отклонению осей, поэтому
    проверяется и покрытие таблицы (иначе часть выборок уходит в пустоту),
    и детерминированность: тот же профиль — тот же список, без случайных
    чисел и ссылок на текущую неделю.

    Пояснения «— 66, выше твоего среднего (58)» в шагах нет: владелец просил
    убрать, потому что оно объясняет метод, а не совет. Отклонение по-прежнему
    решает, какие оси попали в список, — просто не печатается. Поэтому здесь
    проверяется обратное: ось названа в начале шага, а числа отклонения в
    тексте нет — иначе пояснение вернётся, и никто этого не заметит.
    """
    axes = {a["axis"]: a["label"]
            for a in build(ADULT)["traits"]["axes"]}
    thin = [k for k in axes
            if not (portrait.ACTION_TEXT.get(k, {}).get("high")
                    and portrait.ACTION_TEXT.get(k, {}).get("low"))]
    check(not thin, f"ACTION_TEXT покрывает high и low по всем осям ({thin})")

    for data in (KID, ADULT):
        acts = portrait.build(build(data))["actions"]
        check(4 <= len(acts) <= 5,
              f"«{data['name']}»: шагов 4–5 (получено {len(acts)})")
        check(all(any(t.startswith(lb + ".") for lb in axes.values())
                  for t in acts),
              f"«{data['name']}»: каждый шаг начинается с названия оси")
        check(not any(re.search(r"\d+, (выше|ниже) твоего среднего", t)
                      for t in acts),
              f"«{data['name']}»: в шагах нет числа и отклонения от среднего")
        check(portrait.build(build(data))["actions"] == acts,
              f"«{data['name']}»: список детерминированный")
        check(not any("неделе" in t.lower() for t in acts),
              f"«{data['name']}»: в шагах нет привязки к неделе")

    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    doc = (ROOT / "core" / "exporter.py").read_text(encoding="utf-8")
    check("Что попробовать" in js and "на этой неделе" not in js,
          "заголовок блока в интерфейсе — «Что попробовать»")
    check("Что попробовать" in doc,
          "тот же заголовок в выгрузке разбора")


_STOP = {"это", "что", "как", "для", "или", "не", "на", "в", "с", "из", "по",
         "и", "а", "то", "но", "он", "она", "они", "ты", "я", "мы", "вы", "его",
         "её", "их", "мой", "твой", "свой", "весь", "один", "такой", "где",
         "когда", "если", "чтобы", "уже", "ещё", "тоже", "бы", "же", "ли", "ни",
         "у", "к", "за", "от", "до", "при", "про", "чем", "так", "всё", "там"}


def _roots(text: str) -> set:
    """Корни содержательных слов фразы: первые шесть букв, без окончаний.

    Служебные слова и короткие («шаг», «три») отбрасываются: они есть
    почти в любой фразе. Сравнение идёт по корню, иначе «шага» и «шаг»
    считаются разными словами и дубль не ловится.
    """
    out = set()
    for w in re.findall(r"[а-яёa-z0-9]+", text.lower()):
        if len(w) < 5 or w in _STOP:
            continue
        out.add(w[:6])
    return out


def check_rest_vs_action() -> None:
    """9. «Что помогает» не повторяет «что попробовать».

    Блок «Что забирает силы — и что помогает» и блок «Что попробовать»
    стоят рядом в портрете: если опора (REST_TEXT) заимствует фразу
    действия (ACTION_TEXT), человек читает один и тот же совет дважды.
    Дублём считается два и более общих содержательных слова — одно
    общее слово у разных фраз бывает случайно.
    """
    dup = []
    for axis, rest in portrait.REST_TEXT.items():
        roots = _roots(rest)
        for side, phrase in portrait.ACTION_TEXT.get(axis, {}).items():
            if phrase and len(roots & _roots(phrase)) >= 2:
                dup.append(f"{axis} ({side})")
    check(not dup, f"REST_TEXT не повторяет ACTION_TEXT ({dup})")


def check_divergence() -> None:
    """6. Расхождение «дата против ответов»."""
    plain = build(ADULT)
    check(prof.directions_divergence(plain) is None,
          "без тестов расхождение не показывают")

    # Разные перекосы интересов: у части наборов топ-3 сходятся (тогда
    # расхождения нет — и это правильнее, чем показывать его всегда),
    # у части расходятся. Обязаны быть оба случая, иначе проверка не
    # различает «нет расхождения» и «расхождение не считается».
    seen_split = None
    for label, riasec in (("люди и идеи", {"R": 40, "I": 70, "A": 55,
                                          "S": 80, "E": 75, "C": 30}),
                          ("дело и порядок", {"R": 85, "I": 20, "A": 15,
                                              "S": 20, "E": 45, "C": 85})):
        p = build(ADULT)
        p["tests"] = {"riasec": riasec,
                      "bigfive": {"E": 80, "A": 55, "C": 60, "N": 35, "O": 70}}
        p = recompute_traits(p)
        base = prof.directions_match(p, with_tests=False)
        with_t = prof.directions_match(p, with_tests=True)
        same = [x["id"] for x in base[:3]] == [x["id"] for x in with_t[:3]]
        d = prof.directions_divergence(p)
        check((d is None) == same,
              f"набор «{label}»: расхождение показано ровно когда топ-3 разошлись")
        if not same:
            seen_split = (d, base, with_t)

    check(seen_split is not None,
          "среди наборов есть хотя бы один с расхождением топ-3")
    if not seen_split:
        return
    d, base, with_t = seen_split
    check(d["base"]["id"] == base[0]["id"] and d["tests"]["id"] == with_t[0]["id"],
          "лидеры расхождения — из обоих чтений")
    check(len(d["base_top"]) == 3 and len(d["tests_top"]) == 3,
          "в расхождении — тройки направлений")
    check("верь ответам" in d["text"] or "верь им" in d["text"],
          "расхождение говорит, чему верить")
    check("поздно" not in d["text"].lower(), "в расхождении нет «поздно»")


def check_api() -> None:
    """7. Сервер: поле приходит; фронт: плашка рисуется."""
    with Server("steps", multiuser=False) as srv:
        set_base(srv.base)
        code, created, _ = call("/api/profiles", {
            "name": ADULT["name"], "date": ADULT["date"], "time": ADULT["time"],
            "place": ADULT["place"], "lat": ADULT["lat"], "lon": ADULT["lon"],
            "utc": ADULT["utc"]})
        pid = (created or {}).get("id")
        check(code == 200 and pid, f"анкета создана (код {code})")
        if not pid:
            return
        code, plain, _ = call(f"/api/professions/match?profile={pid}&limit=20")
        check(code == 200, "подбор отвечает")
        check("directions_divergence" in (plain or {}),
              "в подборе есть поле directions_divergence")
        check((plain or {}).get("directions_divergence") is None,
              "без тестов поле directions_divergence пустое")

        code, saved, _ = call(f"/api/profiles/{pid}/tests",
                              {"riasec": [4] * len(tests.RIASEC_ITEMS)})
        check(code == 200, f"тест интересов сохранён (код {code})")
        code, with_t, _ = call(f"/api/professions/match?profile={pid}&limit=20")
        check("directions_divergence" in (with_t or {}),
              "после теста поле directions_divergence на месте")
        code, grouped, _ = call(f"/api/professions/match?profile={pid}&limit=1300&grouped=1")
        check("directions_divergence" in (grouped or {}),
              "в compact-ответе поле directions_divergence на месте")

    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    check("profDirSplit" in js, "app.js показывает расхождение чтений")
    check(".profDirSplit" in css, "плашка расхождения есть в style.css")
    check("n.steps" not in js,
          "из «Темп и сила» убран дубль шагов (они в «С чего начать»)")
    ty = typology.build(build(KID))
    check("steps" not in (ty.get("kid_notes") or {}),
          "kid_notes больше не отдаёт шаги: они в разделе «С чего начать»")


def main() -> int:
    check_steps_kid()
    check_steps_adult()
    check_no_late()
    check_age_not_filter()
    check_portrait_section()
    check_actions()
    check_rest_vs_action()
    check_divergence()
    check_api()
    return summary("первый шаг по возрасту и расхождение «дата против ответов»")


if __name__ == "__main__":
    raise SystemExit(main())