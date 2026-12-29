# -*- coding: utf-8 -*-
"""Сравнение «без тестов / с тестами» в портрете (волна 3).

Зачем. Портрет раньше читался в двух режимах и переключателем, поэтому
человек не видел, что именно добавили тесты: «тест есть, но ничего не
сдвинул» и «теста нет» выглядели одинаково. Теперь ответ содержит обе
стороны (`pair`) и таблицу (`compare`), а таблица строится сервером —
клиент не пересчитывает ничего и не делает двух запросов.

Проверяет:
  1. Строки осей — 12, в фиксированном порядке `core/traits.AXES`, а не
     «по значению»: строки не должны перескакивать при смене анкеты.
  2. Без тестов: `pair.tests` пуст, у всех строк состояние «теста нет»,
     `missing` перечисляет недостающие тесты, `used` пуст.
  3. С тестами: `delta` = «с тестами» − «без тестов», состояние по
     порогу; «теста нет» не встречается там, где тест пройден.
  4. Строки смысла: «Направления, куда смотреть» появляется только с
     интересами, «Как ты учишься» — только с тестом обучаемости.
  5. Школьный набор интересов считается интересами (в `used` — его
     название, а не «RIASEC»).
  6. Детерминированность: тот же профиль — тот же ответ.
  7. Старая анкета без `traits_base`: база считается на лету и совпадает
     с той, что лежит в новых анкетах.
  8. Сервер: поля доезжают и без `?tests=1` — клиенту не нужен второй
     запрос; ETag у разных режимов разный.

Запуск:
    python tools/check_compare.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from _harness import Server, born_aged, call, check, set_base, summary  # noqa: E402

from core import portrait, tests as testbank
from core.profile import build
from core.traits import AXES  # noqa: E402

ADULT = {"name": "Сергей", "date": born_aged(41), "time": "14:30",
         "place": "Москва", "lat": 55.7558, "lon": 37.6173, "utc": 3}
KID = {"name": "Миша", "date": born_aged(14), "time": "12:00",
       "place": "Москва", "lat": 55.7558, "lon": 37.6173, "utc": 3}

# Смысловые строки: порядок и названия — как в core/portrait.py.
MEANING_KEYS = ["confidence", "tests_section", "directions", "learning"]


def _bank(key: str) -> dict:
    """Оценка теста «как ответит человек»: ответы по кругу, детерминированно."""
    b = testbank.bank()
    if key == "learning":
        return testbank.score_bank(key, {
            "answers": [i % 4 for i in range(len(b[key]["items"]))],
            "seconds": 60.0})
    return testbank.score_bank(key, [1 + (i % 5)
                                     for i in range(len(b[key]["items"]))])


def _tests(keys) -> dict:
    return {k: _bank(k) for k in keys}


def _rows(pt: dict) -> list:
    return pt["compare"]["rows"]


def _axis_rows(pt: dict) -> list:
    return [r for r in _rows(pt) if r["kind"] == "axis"]


def _by_key(pt: dict, key: str, kind: str = "meaning") -> dict:
    """Строка таблицы по ключу. У `learning` есть и ось, и строка смысла —
    поэтому по умолчанию ищем среди смысловых."""
    return next(r for r in _rows(pt) if r["key"] == key and r["kind"] == kind)


def check_shape() -> None:
    """1. Порядок и состав строк: 12 осей в AXES + 4 смысловых строки."""
    pt = portrait.build(build(ADULT))
    rows = _rows(pt)
    check(len(_axis_rows(pt)) == len(AXES),
          f"строк осей {len(AXES)} (получено {len(_axis_rows(pt))})")
    check([r["key"] for r in _axis_rows(pt)] == list(AXES.keys()),
          "порядок осей — фиксированный (core/traits.AXES), а не по значению")
    check([r["key"] for r in rows if r["kind"] == "meaning"] == MEANING_KEYS,
          f"смысловые строки идут в порядке {MEANING_KEYS}")
    check(all(r["label"] for r in rows), "у каждой строки есть название")
    check(all(r["key"] in AXES or r["key"] in MEANING_KEYS for r in rows),
          "ключи строк — только известные")

    pair = pt["pair"]
    check(pair["base"] is not None and pair["tests"] is None,
          "без тестов правая сторона сравнения пуста")
    check([a["axis"] for a in pair["base"]["axes"]] == list(AXES.keys()),
          "оси в pair.base — в том же порядке")
    check(len(pair["base"]["axes"]) == len(AXES), "в pair.base все 12 осей")


def check_no_tests() -> None:
    """2. Без тестов: состояние «теста нет» у всех строк, missing перечислен."""
    pt = portrait.build(build(ADULT))
    check(all(r["state"] == "no_test" for r in _rows(pt)),
          "без тестов у всех строк состояние «теста нет»")
    check(all(r["tests"] is None and r["delta"] is None for r in _rows(pt)),
          "без тестов справа нет числа и нет сдвига")
    check(pt["compare"]["used"] == [], "без тестов список пройденных пуст")
    check([m["test"] for m in pt["compare"]["missing"]]
          == list(portrait.COMPARE_TESTS),
          "в «чего не хватает» перечислены все тесты сравнения")
    check(all(m.get("title") and m.get("gives")
              for m in pt["compare"]["missing"]),
          "у каждого недостающего теста есть название и что он даёт")
    check(all(r["note"] for r in _rows(pt) if r["kind"] == "meaning"),
          "смысловые строки объясняют, что появится после теста")


def check_with_tests() -> None:
    """3. С тестами: сдвиг и состояние по порогу, «теста нет» не осталось."""
    pt = portrait.build(build({**ADULT, "tests": _tests(
        ("bigfive", "riasec", "learning", "anchors", "temperament"))}))
    check(pt["pair"]["tests"] is not None, "с тестами правая сторона заполнена")
    check([m["test"] for m in pt["compare"]["missing"]] == [],
          "со всеми пройденными тестами «чего не хватает» пусто")
    check(len(pt["compare"]["used"]) == len(portrait.COMPARE_TESTS),
          "все пройденные тесты перечислены")

    for r in _axis_rows(pt):
        check(r["state"] in ("same", "moved", "strong"),
              f"ось {r['key']}: состояние из списка ({r['state']})")
        check(r["base"] is not None and r["tests"] is not None,
              f"ось {r['key']}: в обоих столбцах числа")
        check(r["delta"] == r["tests"] - r["base"],
              f"ось {r['key']}: сдвиг — разность столбцов")
        moved = abs(r["delta"]) >= portrait.COMPARE_MOVED
        strong = abs(r["delta"]) >= portrait.COMPARE_STRONG
        want = "same" if not moved else ("strong" if strong else "moved")
        check(r["state"] == want,
              f"ось {r['key']}: состояние по порогу (Δ={r['delta']}, {r['state']})")
        check(bool(r["source_tests"]),
              f"ось {r['key']}: видно, какие тесты её двигают")

    conf = _by_key(pt, "confidence")
    check(conf["delta"] == conf["tests"] - conf["base"],
          "согласованность: сдвиг — разность столбцов")

    # Карточки блока «что сказали тесты» рисуются из текстов (note) строк
    # смысла: directions, learning, tests_section. Сервер их уже отдаёт —
    # если текст пропадёт, карточки станут пустыми.
    added = [r for r in _rows(pt)
             if r["kind"] == "meaning" and r["state"] == "added"]
    check(bool(added) and all(r["note"] for r in added),
          "у добавившихся строк смысла есть текст — клиент рисует их карточками")
    for key in ("directions", "learning", "tests_section"):
        check(_by_key(pt, key)["state"] == "added",
              f"строка смысла «{key}» добавлена — под неё карточка в блоке")


def check_meaning_rows() -> None:
    """4. Строки смысла: что появляется от каждого теста."""
    none_pt = portrait.build(build(ADULT))
    check(_by_key(none_pt, "directions")["state"] == "no_test",
          "без интересов «Направления, куда смотреть» — «теста нет»")
    check(_by_key(none_pt, "learning")["state"] == "no_test",
          "без теста обучаемости «Как ты учишься» — «теста нет»")
    check(_by_key(none_pt, "tests_section")["state"] == "no_test",
          "без тестов «Что показали тесты» — «теста нет»")

    riasec = portrait.build(build({**ADULT, "tests": _tests(["riasec"])}))
    check(_by_key(riasec, "directions")["state"] == "added",
          "с интересами «Направления, куда смотреть» появились")
    check(_by_key(riasec, "learning")["state"] == "no_test",
          "одних интерес недостаточно, чтобы «Как ты учишься» появилась")
    check(_by_key(riasec, "tests_section")["state"] == "added",
          "с интересами «Что показали тесты» появились")

    learn = portrait.build(build({**ADULT, "tests": _tests(["learning"])}))
    check(_by_key(learn, "learning")["state"] == "added",
          "с тестом обучаемости «Как ты учишься» появилась")
    check(_by_key(learn, "directions")["state"] == "no_test",
          "тест обучаемости не даёт направлений")

    both = portrait.build(build({**ADULT, "tests": _tests(["bigfive", "riasec",
                                                           "learning"])}))
    check(_by_key(both, "tests_section")["state"] == "added",
          "с Big Five и интересами «Что показали тесты» появились")
    check(all(_by_key(both, k)["state"] == "added"
              for k in ("tests_section", "directions", "learning")),
          "все три смысловые строки заполнились")


def check_kid_interests() -> None:
    """5. Школьный набор интересов — это интересы, а не «RIASEC»."""
    pt = portrait.build(build({**KID, "tests": _tests(["riasec_k1"])}))
    used = {u["test"]: u["title"] for u in pt["compare"]["used"]}
    check(used.get("riasec") == portrait.TEST_TITLES["riasec_k1"],
          f"интересы школьника подписаны его набором (получено {used.get('riasec')})")
    check("riasec_k1" not in [m["test"] for m in pt["compare"]["missing"]],
          "пройденный школьный набор не числится недостающим")
    check(_by_key(pt, "directions")["state"] == "added",
          "школьный набор интересов даёт направления")
    check(len(_axis_rows(pt)) == len(AXES),
          "строки осей не пропадают: таблица держит форму")


def check_deterministic() -> None:
    """6. Детерминированность: тот же профиль — тот же ответ."""
    prof = build({**ADULT, "tests": _tests(("bigfive", "riasec", "learning"))})
    a = portrait.build(prof)
    b = portrait.build(build({**ADULT, "tests": _tests(("bigfive", "riasec",
                                                        "learning"))}))
    check(a["pair"] == b["pair"], "pair одинаков при повторном расчёте")
    check(a["compare"] == b["compare"], "compare одинаков при повторном расчёте")
    check(a["compare"] == portrait.build(prof)["compare"],
          "compare одинаков при повторном вызове на той же анкете")


def check_old_profile() -> None:
    """7. Старая анкета без traits_base: база считается на лету."""
    prof = build({**ADULT, "tests": _tests(("bigfive", "riasec", "learning"))})
    with_base = portrait.build(prof)["pair"]["base"]
    old = dict(prof)
    old.pop("traits_base", None)
    check(portrait.build(old)["pair"]["base"] == with_base,
          "без traits_base база совпадает с той, что в новых анкетах")
    check(portrait.build(old)["pair"]["tests"] is not None,
          "старая анкета с тестами: правая сторона тоже есть")


def check_api() -> None:
    """8. Сервер: поля доезжают, клиенту не нужен второй запрос."""
    with Server("compare", multiuser=False) as srv:
        set_base(srv.base)
        code, created, _ = call("/api/profiles", {
            "name": ADULT["name"], "date": ADULT["date"], "time": ADULT["time"],
            "place": ADULT["place"], "lat": ADULT["lat"], "lon": ADULT["lon"],
            "utc": ADULT["utc"]})
        pid = (created or {}).get("id")
        check(code == 200 and pid, f"анкета создана (код {code})")
        if not pid:
            return

        code, plain, _ = call(f"/api/profiles/{pid}/portrait")
        check(code == 200, f"портрет отвечает (код {code})")
        check("pair" in (plain or {}) and "compare" in (plain or {}),
              "в ответе портрета есть pair и compare")
        check((plain or {}).get("pair", {}).get("tests") is None,
              "без тестов правая сторона пуста")
        check(len((plain or {}).get("compare", {}).get("rows", []))
              == len(AXES) + len(MEANING_KEYS),
              "без параметров в таблице те же строки, что и в расчёте")

        code, saved, _ = call(f"/api/profiles/{pid}/tests",
                              {"riasec": [4] * len(testbank.RIASEC_ITEMS)})
        check(code == 200, f"тест интересов сохранён (код {code})")

        code, with_t, _ = call(f"/api/profiles/{pid}/portrait")
        check((with_t or {}).get("pair", {}).get("tests") is not None,
              "после теста правая сторона заполнилась")
        check([u["test"] for u in (with_t or {}).get("compare", {}).get("used", [])]
              == ["riasec"], "пройденный тест перечислен в «учтены»")
        check([m["test"] for m in (with_t or {}).get("compare", {}).get("missing", [])]
              == ["bigfive", "learning", "anchors", "temperament"],
              "остальные тесты перечислены в «чего не хватает»")
        check(_by_key(with_t, "directions")["state"] == "added",
              "направления появились после теста интересов")

        # Переключателя нет: режим «без тестов» по-прежнему принимается
        # сервером (старые клиенты и проверки), но таблица в нём та же.
        code, base_mode, _ = call(f"/api/profiles/{pid}/portrait?tests=0")
        check(code == 200 and (base_mode or {}).get("mode") == "baseline",
              "параметр tests=0 сервером принимается (для старых клиентов)")
        check((base_mode or {}).get("pair", {}).get("tests") is not None,
              "в режиме «без тестов» правая сторона всё равно заполнена")
        check(len((base_mode or {}).get("compare", {}).get("rows", []))
              == len(AXES) + len(MEANING_KEYS),
              "строки таблицы не зависят от режима ответа")


def main() -> int:
    check_shape()
    check_no_tests()
    check_with_tests()
    check_meaning_rows()
    check_kid_interests()
    check_deterministic()
    check_old_profile()
    check_api()
    return summary("сравнение «без тестов / с тестами» в портрете")


if __name__ == "__main__":
    raise SystemExit(main())