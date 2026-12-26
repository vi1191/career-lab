# -*- coding: utf-8 -*-
"""Подача подбора: словесная метка вместо процента (П3) и первый экран (П9).

Зачем. Замер П12 (`tools/check_match_stability.py`) показал: набор топ-20
держится при шатании ответов теста (17–20 из 20), но разброс процента — до
1 балла, а между чтениями «по дате» и «с тестами» — до 7; позиция 1 и
позиция 17 меняются местами. Число такого разброса не выдерживает, поэтому
в списке — словесная метка и полоса, а само число живёт в карточке вместе
с объяснением, из чего оно сложилось. Второе: 1129 карточек подряд не
читаются — первый экран это начало списка, полный каталог за кнопкой.

Проверяет:
  1. Метки: пороги по шкале похожести, 50 — нейтрально, потолок 97.
  2. В списке нет процента: только метка, полоса и подсказка с числом.
  3. Первый экран — 10 карточек и кнопка «показать все»; после нажатия —
     весь срез; поиск и смена направления сбрасывают раскрытие.
  4. Карточка объясняет, из чего сложился процент; без теста интересов
     второго слагаемого нет.
  5. Сервер: лёгкий список не зависит от того, как список подписан.

Запуск:
    python tools/check_list_ui.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from _harness import Server, born_aged, call, check, set_base, summary  # noqa: E402

from core import professions as prof  # noqa: E402
from core.profile import build, recompute_traits  # noqa: E402

ADULT = {"name": "Сергей", "date": born_aged(41), "time": "14:30",
         "place": "Москва", "lat": 55.7558, "lon": 37.6173, "utc": 3}


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _labels() -> list[tuple[int, str]]:
    """Пороги меток — как они объявлены в `web/app.js`."""
    js = _js()
    block = re.search(r"SCORE_LABELS\s*=\s*\[(.*?)\];", js, re.S)
    check(block is not None, "в app.js объявлены пороги меток (SCORE_LABELS)")
    if not block:
        return []
    pairs = re.findall(r"\[\s*(\d+)\s*,\s*\"([^\"]+)\"\s*\]", block.group(1))
    return [(int(n), t) for n, t in pairs]


def check_labels() -> None:
    """1. Пороги меток: по шкале похожести, порядок строгий."""
    labels = _labels()
    check(len(labels) >= 3, f"меток несколько ({len(labels)})")
    nums = [n for n, _ in labels]
    check(nums == sorted(nums, reverse=True),
          "пороги меток убывают — иначе первая попавшаяся выигрывает")
    check(nums[-1] == 0, "последний порог 0: метка есть у любой похожести")
    check(any(n == 50 for n in nums),
          "50 — нейтрально: это ноль шкалы, а не «половина подходит»")
    texts = " ".join(t for _, t in labels).lower()
    for banned in ("поздно", "плохо", "не годен", "ошибка"):
        check(banned not in texts, f"в метках нет «{banned}»")


def check_no_percent_in_list() -> None:
    """2. В списке нет процента: метка, полоса, число — в подсказке."""
    js = _js()
    body = re.search(r"function renderProfMatches\(matches\).*?\n\}\n", js, re.S)
    check(body is not None, "рендер списка найден")
    if not body:
        return
    text = body.group(0)
    check("scoreLabel(m.score)" in text, "в строке списка — словесная метка")
    check("${m.score}%" not in text,
          "процент убран из видимой части строки списка (П3)")
    check("title=" in text and "m.score" in text,
          "точное число осталось в подсказке карточки")
    check("profBar" in text, "полоса на месте: она и есть оценка")


def check_first_screen() -> None:
    """3. Первый экран: начало списка, полный каталог за кнопкой."""
    js = _js()
    check("PROF_PAGE" in js, "длина первого экрана объявлена (PROF_PAGE)")
    m = re.search(r"const PROF_PAGE\s*=\s*(\d+)", js)
    if m:
        page = int(m.group(1))
        # Замер П12: дальше ~20 позиций порядок становится нерепрезентативным.
        check(3 <= page <= 20, f"первый экран короткий ({page})")
    check("profShowAll" in js, "есть состояние «показать все»")
    check("profMoreBtn" in js, "кнопка полного каталога есть")
    check("Показать все" in js, "кнопка подписана по-человечески")
    # Раскрытие сбрасывается: поиск и смена направления — другой срез.
    checks = js.count("profShowAll = false")
    check(checks >= 3,
          f"раскрытие сбрасывается при смене среза ({checks} мест)")
    css = _css()
    check(".profMore" in css, "кнопка есть в style.css")
    check(".profLabel" in css, "метка есть в style.css")


def check_card_source() -> None:
    """4. Карточка объясняет, из чего сложился процент."""
    js = _js()
    check("function scoreSource" in js, "в app.js есть расчёт «из чего сложилось»")
    check("profSource" in js and ".profSource" in _css(),
          "строка «из чего сложилось» рисуется и оформлена")
    # Доли — в процентах подбора, а не веса слоёв анкеты: смешать шкалы
    # значило бы сказать человеку, что тесты почти не важны.
    fn = re.search(r"function scoreSource\(m\).*?\n\}\n", js, re.S)
    if fn:
        text = fn.group(0)
        check("axes_score" in text and "riasec_score" in text,
              "доли считаются из похожести формы и интересов")
        check("1.0" not in text and "0.25" not in text,
              "в строке нет весов слоёв анкеты: это другая шкала")
        check("пересдать" in text, "сказано, что тесты — состояние на сегодня")


def check_card_score_kept() -> None:
    """5. Сервер: число остаётся там, где его читают."""
    p = build(ADULT)
    p["tests"] = {"riasec": {"R": 30, "I": 70, "A": 60, "S": 80,
                             "E": 55, "C": 40},
                  "bigfive": {"E": 60, "A": 70, "C": 55, "N": 40, "O": 75}}
    p = recompute_traits(p)
    slim = prof.match(p, None, 10, True, slim=True)
    check(bool(slim) and "score" in slim[0],
          "в лёгкой строке есть score: по нему рисуется полоса и метка")
    card = prof.match_by_name(p, slim[0]["name"])
    check(card is not None and card.get("riasec_score") is not None,
          "в карточке есть interests: без них строка «из чего сложилось» врёт")
    check(card["axes_score"] > 0, "в карточке есть похожесть формы")

    with Server("list_ui", multiuser=False) as srv:
        set_base(srv.base)
        code, created, _ = call("/api/profiles", {
            "name": ADULT["name"], "date": ADULT["date"], "time": ADULT["time"],
            "place": ADULT["place"], "lat": ADULT["lat"], "lon": ADULT["lon"],
            "utc": ADULT["utc"]})
        pid = (created or {}).get("id")
        check(code == 200 and pid, f"анкета создана (код {code})")
        if not pid:
            return
        code, d, _ = call(f"/api/professions/match?profile={pid}&limit=30&slim=1")
        rows = (d or {}).get("matches") or []
        check(code == 200 and rows, "лёгкий список отвечает")
        if rows:
            check(all(r.get("score") is not None for r in rows),
                  "у всех строк есть score: полоса рисуется у каждой")
        code, grouped, _ = call(f"/api/professions/match?profile={pid}&limit=20&grouped=1")
        grows = (grouped or {}).get("groups") or []
        check(bool(grows) and all(g.get("score") is not None for g in grows),
              "в групповом списке score тоже есть")


def main() -> int:
    check_labels()
    check_no_percent_in_list()
    check_first_screen()
    check_card_source()
    check_card_score_kept()
    return summary("подача подбора: метки вместо процентов и первый экран")


if __name__ == "__main__":
    raise SystemExit(main())