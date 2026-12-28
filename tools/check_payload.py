# -*- coding: utf-8 -*-
"""Пейлоад подбора (П11) и согласованность в выдаче (П10).

Зачем. Список на 1129 профессий с обязанностями и разбивками по осям весил
1.16 МБ — это 200 КБ данных, которые человек не читает: обязанности и
разбивки нужны только в открытой карточке. Теперь список приходит лёгким
(`slim=1`), а детали — по одному запросу на карточку. Второе: если слои
профиля расходятся, длинный список читается как точность, хотя это
гипотеза, — при низкой согласованности список короче и с оговоркой.

Проверяет:
  1. Лёгкая строка содержит только `LIST_FIELDS`; полного формата — все поля.
  2. Карточка (`match_by_name`) отдаёт детали: duties, разбивки, уровень входа.
  3. Лёгкий ответ меньше полного и укладывается в бюджет.
  4. Правило П10: при низкой согласованности лёгкий список режется до
     `SHORT_LIMIT`, полный — не режется; метки согласны с порогом.
  5. Сервер: `slim=1` даёт лёгкие строки, `agreement`/`agreement_low` есть
     в обычном и в групповом ответе; фронт рисует оговорку.
  6. Элементы O*NET в карточке переведены: словарь покрывает всю базу,
     подпись — «рус (англ)», заголовки блоков разведены с обязанностями.

Запуск:
    python tools/check_payload.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from _harness import Server, born_aged, call, check, set_base, summary  # noqa: E402

from core import professions as prof  # noqa: E402
from core.profile import build, recompute_traits  # noqa: E402

ADULT = {"name": "Сергей", "date": born_aged(41), "time": "14:30",
         "place": "Москва", "lat": 55.7558, "lon": 37.6173, "utc": 3}

# Поля, которые человек читает только в открытой карточке.
# `duties_source` (П16) — откуда обязанности; без него карточка подписывает
# шаблон направления как «что делаете каждый день». `entry` (Job Zone) убран
# из карточки в П15 — это не наша мера.
DETAIL_FIELDS = ("duties", "duties_source", "axes_breakdown",
                 "riasec_breakdown", "axes_score", "riasec_score")

# Бюджет лёгкого ответа на весь каталог, КБ. Замер: 200 КБ.
SLIM_BUDGET_KB = 400


def _profile() -> dict:
    p = build(ADULT)
    p["tests"] = {"riasec": {"R": 30, "I": 70, "A": 60, "S": 80,
                             "E": 55, "C": 40},
                  "bigfive": {"E": 60, "A": 70, "C": 55, "N": 40, "O": 75}}
    return recompute_traits(p)


def check_slim_fields() -> None:
    """1. Лёгкая строка — только LIST_FIELDS; полный формат — всё."""
    p = _profile()
    slim = prof.match(p, None, 40, True, slim=True)
    full = prof.match(p, None, 40, True)
    check(len(slim) == 40 and len(full) == 40, "оба формата отдают запрошенное число")
    if not slim or not full:
        return
    keys = set(slim[0])
    check(keys == set(prof.LIST_FIELDS),
          f"лёгкая строка — только LIST_FIELDS (получено {sorted(keys)})")
    leaked = [f for f in DETAIL_FIELDS if f in keys]
    check(not leaked, f"в лёгкой строке нет деталей карточки ({leaked})")
    missing = [f for f in DETAIL_FIELDS if f not in full[0]]
    check(not missing, f"в полном формате детали на месте ({missing})")
    # Порядок и проценты совпадают: лёгкий формат — это тот же расчёт.
    check([m["name"] for m in slim] == [m["name"] for m in full],
          "лёгкий и полный подбор — тот же порядок")
    check(all(a["score"] == b["score"] for a, b in zip(slim, full)),
          "проценты в лёгком и полном подборе совпадают")


def check_card_details() -> None:
    """2. Карточка одной профессии отдаёт то, чего нет в списке."""
    p = _profile()
    name = prof.match(p, None, 1, True, slim=True)[0]["name"]
    card = prof.match_by_name(p, name)
    check(card is not None, "карточка профессии находится по имени")
    if not card:
        return
    missing = [f for f in ("duties", "duties_source", "axes_breakdown",
                           "riasec_breakdown", "axes_score", "riasec_score")
               if f not in card]
    check(not missing, f"в карточке есть детали ({missing})")
    check(card.get("duties_source") in ("role", "catalog", "direction"),
          f"источник обязанностей назван ({card.get('duties_source')})")
    check("entry" not in card, "уровня входа (Job Zone) в карточке нет (П15)")
    check(card["name"] == name, "карточка — та же профессия, что в списке")


def check_size() -> None:
    """3. Лёгкий ответ меньше полного и укладывается в бюджет."""
    p = _profile()
    slim = prof.match(p, None, len(prof.PROFESSIONS), True, slim=True)
    full = prof.match(p, None, len(prof.PROFESSIONS), True)

    def size_kb(rows: list[dict]) -> float:
        return len(json.dumps(rows, ensure_ascii=False).encode("utf-8")) / 1024

    s_slim, s_full = size_kb(slim), size_kb(full)
    check(s_slim < s_full, f"лёгкий ответ меньше полного ({s_slim:.0f} < {s_full:.0f} КБ)")
    check(s_slim <= SLIM_BUDGET_KB,
          f"лёгкий ответ на весь каталог в бюджете ({s_slim:.0f} КБ ≤ {SLIM_BUDGET_KB})")


def check_agreement_rule() -> None:
    """4. Правило П10: низкая согласованность режет только лёгкий список."""
    p = _profile()
    a = prof.agreement_of(p)
    check(0 <= a <= 100, f"согласованность в диапазоне 0..100 ({a})")

    # Правило проверяется на подменённом пороге: реальные анкеты почти все
    # выше порога, и ждать PROFILE с низкой согласованностью часами.
    real = prof.AGREEMENT_LOW
    try:
        prof.AGREEMENT_LOW = 101  # любой профиль становится «расходящимся»
        pick = prof.match_response(p, None, 50, True, slim=True)
        check(pick["agreement_low"] is True, "при низкой согласованности метка стоит")
        check(pick["limit"] == prof.SHORT_LIMIT,
              f"лёгкий список режется до SHORT_LIMIT ({pick['limit']})")
        pick = prof.match_response(p, None, 50, True, slim=False)
        check(pick["limit"] == 50,
              "полный список не режется: выгрузке нужны все профессии")
        pick = prof.match_response(p, None, 8, True, slim=True)
        check(pick["limit"] == 8,
              "короткий запрос остаётся коротким: порог только уменьшает")
    finally:
        prof.AGREEMENT_LOW = real

    pick = prof.match_response(p, None, 50, True, slim=True)
    check(pick["agreement_low"] == (pick["agreement"] < real),
          "метка low согласована с порогом")
    check(prof.SHORT_LIMIT < 50,
          "короткий список действительно короче обычного")


def check_api() -> None:
    """5. Сервер и фронт."""
    with Server("payload", multiuser=False) as srv:
        set_base(srv.base)
        code, created, _ = call("/api/profiles", {
            "name": ADULT["name"], "date": ADULT["date"], "time": ADULT["time"],
            "place": ADULT["place"], "lat": ADULT["lat"], "lon": ADULT["lon"],
            "utc": ADULT["utc"]})
        pid = (created or {}).get("id")
        check(code == 200 and pid, f"анкета создана (код {code})")
        if not pid:
            return

        code, slim, _ = call(f"/api/professions/match?profile={pid}&limit=30&slim=1")
        check(code == 200 and slim, "slim=1 отвечает")
        if slim:
            check("agreement" in slim and "agreement_low" in slim,
                  "в подборе есть метки согласованности")
            rows = slim.get("matches") or []
            check(bool(rows) and set(rows[0]) == set(prof.LIST_FIELDS),
                  "slim=1 отдаёт только строки списка")

        code, full, _ = call(f"/api/professions/match?profile={pid}&limit=5")
        check(code == 200 and full, "без slim подбор отвечает")
        if full:
            rows = full.get("matches") or []
            check(bool(rows) and "duties" in rows[0],
                  "без slim=1 формат прежний: детали на месте")

        code, grouped, _ = call(f"/api/professions/match?profile={pid}&limit=20&grouped=1")
        check(code == 200 and grouped, "grouped=1 отвечает")
        if grouped:
            check("agreement" in grouped and "agreement_low" in grouped,
                  "в групповом ответе метки согласованности есть")

        first = ((slim or {}).get("matches") or [{}])[0].get("name", "")
        code, card, _ = call(
            f"/api/professions/compare?profile={pid}&name={quote(first)}")
        check(code == 200 and card, "карточка профессии отвечает")
        if card:
            check("duties" in card and "axes_breakdown" in card,
                  "детали карточки приходят из compare")

    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    check("slim=1" in js, "фронт просит лёгкий список")
    check("loadProfCard" in js, "карточка грузит детали отдельным запросом")
    check(".profAgreement" in css, "оговорка о расхождении слоёв есть в style.css")
    check("profAgreementLow" in js, "фронт показывает оговорку при низкой согласованности")


def check_onet_ru() -> None:
    """6. Элементы O*NET в карточке — по-русски, с оригиналом в скобках.

    Зачем. Деятельность и навыки приходят из базы Минтруда США по-английски,
    и человек их не читает. Перевод ручной (`data/onet_ru.json`), поэтому за
    ним надо следить: новый элемент базы без перевода молча остался бы
    английским, а переименованный в базе — потерялся бы совсем.
    """
    ru = prof._load_onet_ru()
    check(len(ru) >= 72, f"словарь перевода на месте ({len(ru)} элементов)")

    # Покрытие: каждый элемент, который встречается в базе, переведён.
    need: set[str] = set()
    for row in prof._load_onet_extras().values():
        for key in ("activities", "skills"):
            need.update(row.get(key) or [])
    missing = sorted(x for x in need if x not in ru)
    check(not missing, f"все элементы базы переведены ({missing[:3]})")

    # Форма подписи: русское и оригинал, оригинал не потерялся.
    label = prof.onet_ru_label("Analyzing Data or Information")
    check("Разбор данных" in label and "Analyzing Data or Information" in label,
          f"подпись — «рус (англ)» ({label})")
    check(prof.onet_ru_label("Не из базы") == "Не из базы",
          "без перевода элемент отдаётся как есть, а не пропадает")

    # Дерево профессии отдаёт переведённые список и навыки. Профессия берётся
    # та, у которой данные O*NET действительно есть: у профессий без
    # `onet_code` дерева занятий в карточке нет по устройству.
    with_data = next((p["name"] for p in prof.PROFESSIONS
                      if (prof.onet_extras(p["name"]) or {}).get("activities")), None)
    check(with_data is not None, "есть профессии с деятельностью из O*NET")
    tree = prof.tree_for(with_data) if with_data else None
    check(tree is not None, "дерево профессии строится")
    if tree:
        items = (tree.get("activities") or []) + (tree.get("skills") or [])
        check(bool(items), "в дереве есть деятельность и навыки")
        untranslated = [x for x in items if not any(
            x.endswith(f" ({en})") or x == en for en in ru)]
        check(not untranslated,
              f"в дереве нет непокрытых переводом элементов ({untranslated[:2]})")

    # Заголовки в карточке разведены с блоком обязанностей: «каждый день»
    # остаётся за обязанностями из каталога, база говорит про состав работы.
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check("Что делать каждый день" not in js,
          "заголовок «Что делать каждый день» переформулирован")
    check("Из чего состоит работа" in js and "Что нужно уметь" in js,
          "новые заголовки блоков O*NET на месте")


def main() -> int:
    check_slim_fields()
    check_card_details()
    check_size()
    check_agreement_rule()
    check_api()
    check_onet_ru()
    return summary("пейлоад подбора и согласованность в выдаче")


if __name__ == "__main__":
    raise SystemExit(main())