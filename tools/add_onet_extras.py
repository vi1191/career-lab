# -*- coding: utf-8 -*-
"""Дополнительные данные O*NET: уровень входа, соседние профессии, навыки.

Зачем. Каталог Career Lab знал про профессию только «оси + RIASEC + условия».
Чего в нём не хватало:

  * **Job Zone** — сколько нужно учиться. Для школьника это важнее процентов
    совпадения: «после 9 класса» и «после вуза» — разные ответы на один и тот
    же запрос. O*NET делит профессии на 5 зон по требуемому образованию
    и опыту.
  * **Related Occupations** — соседние профессии. Человек смотрит «Программист»
    и не знает, что рядом «Аналитик данных» и «Тестировщик». Это единственный
    способ показать переходы между профессиями, не выдумывая их.
  * **Skills / Abilities / Work Activities / Knowledge** — чем человек реально
    занят в профессии. Топ-5 элементов по оценке O*NET: это то, что можно
    показать в карточке словами, а не числами.

Читает TXT из `data/onet/db_29_1_text/`, пишет `data/onet_extras.json`.

Запуск:
  python tools/add_onet_extras.py
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent
ONET_DIR = ROOT / "data" / "onet" / "db_29_1_text"
OUTPUT = ROOT / "data" / "onet_extras.json"

# Уровень входа: зона O*NET -> что нужно человеку по-русски. Числа зон —
# данные O*NET, а формулировки наши: номер зоны сам по себе человеку ничего
# не говорит, а «нужен вуз» было бы упрощением — поэтому формулировка
# называет и образование, и срок.
JOB_ZONES = {
    1: "Без подготовки: научат на месте",
    2: "Немного подготовки: курс или несколько месяцев учёбы",
    3: "Среднее профессиональное образование или курсы",
    4: "Бакалавриат: 4–6 лет учёбы",
    5: "Магистратура или специалитет: 6+ лет, часто с лицензией",
}

# Топ-N элементов на категорию: в карточке больше пяти строк не читают.
TOP_N = 5

# Категории, которые берём из файлов с оценками (шкала IM, 1..5).
ELEMENT_FILES = (
    ("skills", "Skills.txt"),
    ("abilities", "Abilities.txt"),
    ("knowledge", "Knowledge.txt"),
    ("activities", "Work Activities.txt"),
)


def _rows(name: str):
    """Строки TXT-файла O*NET как словари."""
    with open(ONET_DIR / name, encoding="utf-8-sig") as f:
        yield from csv.DictReader(f, delimiter="\t")


def load_zones() -> dict[str, int]:
    """Код профессии -> зона входа (1..5)."""
    out: dict[str, int] = {}
    for row in _rows("Job Zones.txt"):
        try:
            out[row["O*NET-SOC Code"]] = int(row["Job Zone"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def load_related(limit: int = 6) -> dict[str, list[str]]:
    """Код профессии -> соседние профессии по близости (Primary-короткие).

    Берём только `Primary-Short`: это самые близкие соседи. `Supplemental` —
    «иногда пересекаются», и в карточке они выглядели бы как синонимы.
    """
    out: dict[str, list[str]] = defaultdict(list)
    for row in _rows("Related Occupations.txt"):
        if row.get("Relatedness Tier") != "Primary-Short":
            continue
        code = row.get("O*NET-SOC Code")
        rel = row.get("Related O*NET-SOC Code")
        if not code or not rel:
            continue
        try:
            idx = int(row.get("Index") or 99)
        except ValueError:
            idx = 99
        out[code].append((idx, rel))
    return {code: [rel for _idx, rel in sorted(pairs)[:limit]]
            for code, pairs in out.items()}


def load_elements() -> dict[str, dict[str, list[str]]]:
    """Код профессии -> топ-N элементов по навыкам, способностям, знаниям, деятельности.

    Берём **только** шкалу IM (важность элемента для профессии). В тех же
    файлах лежат шкалы LQ (уровень, который имеют работающие) и CR (нужно ли
    для профессии), и без отбора один и тот же элемент приходил дважды:
    «Monitoring» и «Social Perceptiveness» повторялись в топе.
    """
    out: dict[str, dict[str, list[tuple[float, str]]]] = defaultdict(
        lambda: defaultdict(list))
    for key, filename in ELEMENT_FILES:
        for row in _rows(filename):
            if row.get("Scale ID") != "IM":
                continue
            code = row.get("O*NET-SOC Code")
            name = (row.get("Element Name") or "").strip()
            value = row.get("Data Value")
            if not code or not name or value in (None, "", "n/a"):
                continue
            try:
                num = float(value)
            except ValueError:
                continue
            if row.get("Recommend Suppress") == "Y":
                continue  # O*NET сам говорит: оценка ненадёжна
            out[code][key].append((num, name))
    return {code: {k: _top_names(vals) for k, vals in cats.items()}
            for code, cats in out.items()}


def _top_names(pairs: list[tuple[float, str]]) -> list[str]:
    """Топ-N имён по убыванию оценки, без повторов."""
    out: list[str] = []
    for _value, name in sorted(pairs, key=lambda p: -p[0]):
        if name in out:
            continue
        out.append(name)
        if len(out) >= TOP_N:
            break
    return out


def main() -> int:
    if not ONET_DIR.exists():
        print(f"ОШИБКА: нет каталога {ONET_DIR}")
        return 1

    zones = load_zones()
    related = load_related()
    elements = load_elements()

    codes = sorted(set(zones) | set(related) | set(elements))
    extras = {}
    for code in codes:
        row: dict = {}
        if code in zones:
            row["zone"] = zones[code]
            row["zone_ru"] = JOB_ZONES.get(zones[code], "")
        if code in related:
            row["related"] = related[code]
        if code in elements:
            row.update(elements[code])
        if row:
            extras[code] = row

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"version": "1.0", "source": "O*NET Database 29.1",
                   "codes": extras}, f, ensure_ascii=False)

    with_zone = sum(1 for r in extras.values() if r.get("zone"))
    with_rel = sum(1 for r in extras.values() if r.get("related"))
    with_el = sum(1 for r in extras.values() if r.get("skills"))
    print(f"Сохранено: {OUTPUT}")
    print(f"  кодов: {len(extras)}, с зоной входа: {with_zone}, "
          f"с соседями: {with_rel}, с навыками: {with_el}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())