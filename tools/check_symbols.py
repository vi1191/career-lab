r"""Паспорт смысла (`core/symbols.py`): слова и числа не разошлись.

Зачем. Раньше смыслы жили в текстах (`core.glossary`), короткие подписи —
в `core.birth`, а числа осей — отдельными таблицами в `core.traits`. Три
источника на один символ: поменяли текст или число в одном месте, и человек
читал одно, а расчёт считал другое. Теперь первоисточник один —
`core/symbols.py`: смысл словами, из него оси, и короткое объяснение «почему
именно они». Проверка следит, чтобы таблицы `core.traits` и `core.birth`
были ровно срезом паспорта, а не второй правдой.

Проверяется:
    1. полнота паспорта: 22 аркана, 12 знаков, 12 животных, 5 стихий,
       11 чисел имени, 8 фаз Луны, 8 планет, 2 полярности, 4 сезона;
       у каждого смысл, оси и объяснение;
    2. оси — из списка `core.traits.AXES`, значения 20..95, 3–12 осей;
    3. `core.traits` берёт оси из паспорта (равенство словарей);
    4. `core.birth.ARCANA` совпадает с именем и подписью паспорта;
    5. `core.glossary` знает те же символы: текст аркана начинается с его
       имени, у знаков/животных/стихий есть short и full, числа имени на месте;
    6. смыслы внутри слоя не повторяются (копипаста видна сразу);
    7. подводки портрета (`portrait.ZODIAC_LEAD`, `portrait.ANIMAL_LEAD`) —
       тот же смысл из паспорта, а не вторая правда.

Запуск:
    python tools\check_symbols.py
    .venv\Scripts\python.exe tools\check_all.py --only symbols
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from _harness import check, summary  # noqa: E402

import core.birth as birth  # noqa: E402
import core.glossary as glossary  # noqa: E402
import core.portrait as portrait  # noqa: E402
import core.space as space  # noqa: E402
import core.symbols as symbols  # noqa: E402
import core.traits as traits  # noqa: E402

NAME_NUMBERS = {1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 22}


def _axes_ok(label: str, axes: dict, min_n: int = 3, max_n: int = 12) -> list[str]:
    """Проверить вектор осей символа; вернуть список замечаний."""
    bad: list[str] = []
    if not isinstance(axes, dict) or not axes:
        return [f"{label}: нет осей"]
    if not (min_n <= len(axes) <= max_n):
        bad.append(f"{label}: осей {len(axes)}, ждём {min_n}..{max_n}")
    for k, v in axes.items():
        if k not in traits.AXES:
            bad.append(f"{label}: неизвестная ось {k}")
        if not isinstance(v, (int, float)) or not (20 <= v <= 95):
            bad.append(f"{label}: {k}={v} вне 20..95")
    return bad


def _meaning_ok(label: str, item: dict) -> list[str]:
    bad: list[str] = []
    if not str(item.get("meaning", "")).strip():
        bad.append(f"{label}: пустой смысл")
    if not str(item.get("why", "")).strip():
        bad.append(f"{label}: не объяснено, откуда оси")
    return bad


def main() -> int:
    # 1. Арканы: 22 штуки, имя, подпись, смысл, оси, объяснение.
    arc = symbols.ARCANA
    check(set(arc) == set(range(1, 23)),
          f"в паспорте 22 аркана (получено {len(arc)})")
    bad: list[str] = []
    for n, item in arc.items():
        for field in ("name", "keywords"):
            if not str(item.get(field, "")).strip():
                bad.append(f"аркан {n}: пустое поле {field}")
        bad += _meaning_ok(f"аркан {n}", item)
        bad += _axes_ok(f"аркан {n}", item.get("axes", {}), 3, 12)
    check(not bad, "арканы: смысл и оси заполнены" + (f" — {bad[:4]}" if bad else ""))

    # 2. Знаки, животные, стихии, числа имени, фазы, планеты, полярность,
    #    сезоны: полные наборы и валидные оси.
    layers = (("знаки", symbols.ZODIAC, set(birth.ZODIAC), 3, 12),
              ("животные", symbols.ANIMALS, set(birth.ANIMALS), 3, 12),
              ("стихии", symbols.ELEMENTS,
               {s.split("-")[1] for s in birth.STEMS_RU}, 3, 12),
              ("числа имени", symbols.NAME_NUMBERS, NAME_NUMBERS, 3, 12),
              ("фазы Луны", symbols.MOON_PHASES,
               {birth.moon_phase_name(x)
                for x in (0, 45, 90, 135, 180, 225, 270, 315)}, 3, 12),
              ("планеты", symbols.PLANETS,
               {p["key"] for p in space.PLANETS}, 3, 12),
              ("полярность", symbols.YIN_YANG, {"ян", "инь"}, 3, 12),
              ("сезоны", symbols.SEASONS,
               set(birth.SEASONS_BY_ANIMAL.values()), 3, 12))
    for title, data, expected, lo, hi in layers:
        check(set(data) == expected,
              f"{title}: набор символов совпадает (расхождение: "
              f"{sorted(set(data) ^ expected)})")
        bad = []
        for key, item in data.items():
            bad += _meaning_ok(f"{title} {key}", item)
            bad += _axes_ok(f"{title} {key}", item.get("axes", {}), lo, hi)
        check(not bad, f"{title}: смысл и оси заполнены"
              + (f" — {bad[:4]}" if bad else ""))

    # 3. Оси: core.traits — ровно срез паспорта, а не вторая правда.
    for title, table, data in (
            ("ARCANA_TRAITS", traits.ARCANA_TRAITS, arc),
            ("SIGN_TRAITS", traits.SIGN_TRAITS, symbols.ZODIAC),
            ("ANIMAL_TRAITS", traits.ANIMAL_TRAITS, symbols.ANIMALS),
            ("ELEMENT_TRAITS", traits.ELEMENT_TRAITS, symbols.ELEMENTS),
            ("NAME_NUMBER_TRAITS", traits.NAME_NUMBER_TRAITS, symbols.NAME_NUMBERS),
            ("MOON_PHASE_TRAITS", traits.MOON_PHASE_TRAITS, symbols.MOON_PHASES),
            ("PLANET_TRAITS", traits.PLANET_TRAITS, symbols.PLANETS),
            ("YINYANG_TRAITS", traits.YINYANG_TRAITS, symbols.YIN_YANG),
            ("SEASON_TRAITS", traits.SEASON_TRAITS, symbols.SEASONS)):
        expected = {k: v["axes"] for k, v in data.items()}
        diff = [k for k in set(table) | set(expected)
                if table.get(k) != expected.get(k)]
        check(not diff, f"traits.{title} = оси из паспорта (расходятся: {diff})")

    # 4. Имя и короткая подпись аркана — из паспорта.
    diff = [n for n in range(1, 23)
            if birth.ARCANA.get(n) != (arc[n]["name"], arc[n]["keywords"])]
    check(not diff, f"birth.ARCANA = имя и подпись из паспорта (расходятся: {diff})")

    # 5. Глоссарий знает те же символы и не спорит с именем аркана.
    check(set(glossary.ARCANA) == set(range(1, 23)),
          "глоссарий: 22 аркана")
    bad = [n for n in range(1, 23)
           if not glossary.ARCANA.get(n, "").startswith(arc[n]["name"] + " —")]
    check(not bad, f"глоссарий: текст аркана начинается с его имени (нет: {bad})")
    for title, gl, data in (("знаки", glossary.ZODIAC, symbols.ZODIAC),
                            ("животные", glossary.ANIMALS, symbols.ANIMALS),
                            ("стихии", glossary.ELEMENTS, symbols.ELEMENTS)):
        check(set(gl) == set(data), f"глоссарий: {title} совпадают с паспортом")
        bad = [k for k in data
               if not (gl.get(k, {}).get("short") and gl.get(k, {}).get("full"))]
        check(not bad, f"глоссарий: {title} — есть short и full (нет: {bad})")
    check(set(glossary.NAME_NUMBERS) == NAME_NUMBERS,
          "глоссарий: числа имени совпадают с паспортом")

    # 6. Смыслы внутри слоя не повторяются.
    for title, data in (("арканы", arc), ("знаки", symbols.ZODIAC),
                        ("животные", symbols.ANIMALS),
                        ("стихии", symbols.ELEMENTS),
                        ("числа имени", symbols.NAME_NUMBERS),
                        ("фазы Луны", symbols.MOON_PHASES),
                        ("планеты", symbols.PLANETS),
                        ("полярность", symbols.YIN_YANG),
                        ("сезоны", symbols.SEASONS)):
        meanings = [str(v.get("meaning", "")).strip() for v in data.values()]
        check(len(meanings) == len(set(meanings)),
              f"{title}: смыслы не повторяются")

    # 7. Подводки портрета — из паспорта, а не вторая правда: смысл словами
    #    из паспорта с заглавной буквы и точкой в конце.
    for title, leads, data in (("знаки", portrait.ZODIAC_LEAD, symbols.ZODIAC),
                               ("животные", portrait.ANIMAL_LEAD, symbols.ANIMALS)):
        bad = []
        for key, item in data.items():
            meaning = str(item.get("meaning", "")).strip()
            want = meaning[:1].upper() + meaning[1:]
            if not want.endswith((".", "!", "?")):
                want += "."
            if str(leads.get(key, "")).strip() != want:
                bad.append(key)
        check(not bad, f"портрет: подводки {title} — из паспорта "
              + (f"(расходятся: {bad})" if bad else ""))

    return summary("паспорт смысла")


if __name__ == "__main__":
    raise SystemExit(main())
