# -*- coding: utf-8 -*-
"""Парсинг O*NET: Work Values, Work Context, Work Styles, Interests -> 12 шкал условий.

Читает TXT файлы из data/onet/db_29_1_text/ и создаёт data/profession_conditions.json.

Маппинг O*NET -> наши шкалы:
  Work Values (EX scale, 0..7):
    - Achievement -> motive_knowledge
    - Independence -> freedom_regulation
    - Recognition -> motive_status
    - Relationships -> team_solo
    - Support -> motive_service
    - Working Conditions -> risk_stability

  Work Context (CX scale, 0..5):
    - Work With Work Group or Team -> team_solo
    - Public Speaking -> publicity
    - Contact With Others -> team_solo
    - Deal With External Customers -> publicity
    - Freedom to Make Decisions -> freedom_regulation
    - Structured versus Unstructured Work -> structure_pref
    - Level of Competition -> motive_challenge
    - Coordinate or Lead Others -> motive_status
    - Importance of Repeating Same Tasks -> structure_pref

  Work Styles (IM scale, 1..5):
    - Achievement/Effort -> motive_challenge
    - Innovation -> motive_creation
    - Independence -> freedom_regulation
    - Leadership -> motive_status
    - Attention to Detail -> structure_pref
    - Cooperation -> team_solo
    - Concern for Others -> motive_service
    - Analytical Thinking -> motive_knowledge

  Interests (OI scale, 1..7):
    - Artistic -> motive_creation
    - Enterprising -> motive_money (частично) + motive_status
    - Social -> motive_service
    - Investigative -> motive_knowledge
    - Conventional -> structure_pref

Запуск:
  python tools/parse_onet.py
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent
ONET_DIR = ROOT / "data" / "onet" / "db_29_1_text"
OUTPUT = ROOT / "data" / "profession_conditions.json"

CONDITION_AXES = [
    "team_solo", "freedom_regulation", "risk_stability", "publicity",
    "structure_pref", "motive_service", "motive_status", "motive_knowledge",
    "motive_money", "motive_creation", "motive_challenge", "motive_lifestyle",
]

# ---------------------------------------------------------------------------
# Маппинги O*NET -> наши шкалы
# ---------------------------------------------------------------------------

WORK_VALUES_MAPPING = {
    "Achievement": "motive_knowledge",
    "Independence": "freedom_regulation",
    "Recognition": "motive_status",
    "Relationships": "team_solo",
    "Support": "motive_service",
    "Working Conditions": "risk_stability",
}

WORK_CONTEXT_MAPPING = {
    "Work With Work Group or Team": "team_solo",
    "Public Speaking": "publicity",
    "Contact With Others": "team_solo",
    "Deal With External Customers": "publicity",
    "Freedom to Make Decisions": "freedom_regulation",
    "Structured versus Unstructured Work": "structure_pref",
    "Level of Competition": "motive_challenge",
    "Coordinate or Lead Others": "motive_status",
    "Importance of Repeating Same Tasks": "structure_pref",
}

WORK_STYLES_MAPPING = {
    "Achievement/Effort": "motive_challenge",
    "Innovation": "motive_creation",
    "Independence": "freedom_regulation",
    "Leadership": "motive_status",
    "Attention to Detail": "structure_pref",
    "Cooperation": "team_solo",
    "Concern for Others": "motive_service",
    "Analytical Thinking": "motive_knowledge",
}

INTERESTS_MAPPING = {
    "Artistic": "motive_creation",
    "Enterprising": "motive_money",
    "Social": "motive_service",
    "Investigative": "motive_knowledge",
    "Conventional": "structure_pref",
}


def _load_scaled(path: Path, scale_id: str, lo: float, hi: float,
                 mapping: dict[str, str]) -> dict[str, dict[str, list[float]]]:
    """Загрузить файл O*NET и вернуть {soc_code: {axis: [values...]}}."""
    result: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            if row["Scale ID"] != scale_id:
                continue
            name = row["Element Name"].strip()
            if name not in mapping:
                continue
            axis = mapping[name]
            value = float(row["Data Value"])
            # нормализуем в 0..100
            value_100 = (value - lo) / (hi - lo) * 100.0
            result[row["O*NET-SOC Code"]][axis].append(value_100)
    return result


def _avg(values: list[float]) -> float:
    return sum(values) / len(values) if values else 50.0


def load_work_values() -> dict[str, dict[str, list[float]]]:
    return _load_scaled(ONET_DIR / "Work Values.txt", "EX", 0.0, 7.0,
                        WORK_VALUES_MAPPING)


def load_work_context() -> dict[str, dict[str, list[float]]]:
    return _load_scaled(ONET_DIR / "Work Context.txt", "CX", 0.0, 5.0,
                        WORK_CONTEXT_MAPPING)


def load_work_styles() -> dict[str, dict[str, list[float]]]:
    return _load_scaled(ONET_DIR / "Work Styles.txt", "IM", 1.0, 5.0,
                        WORK_STYLES_MAPPING)


def load_interests() -> dict[str, dict[str, list[float]]]:
    return _load_scaled(ONET_DIR / "Interests.txt", "OI", 1.0, 7.0,
                        INTERESTS_MAPPING)


def load_occupations() -> dict[str, str]:
    result = {}
    with open(ONET_DIR / "Occupation Data.txt", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            result[row["O*NET-SOC Code"]] = row["Title"]
    return result


def main():
    print("Парсинг O*NET...")

    if not ONET_DIR.exists():
        print("ОШИБКА: Папка data/onet/db_29_1_text/ не найдена.")
        return

    work_values = load_work_values()
    work_context = load_work_context()
    work_styles = load_work_styles()
    interests = load_interests()
    occupations = load_occupations()

    print(f"  Work Values:  {len(work_values)}")
    print(f"  Work Context: {len(work_context)}")
    print(f"  Work Styles:  {len(work_styles)}")
    print(f"  Interests:    {len(interests)}")
    print(f"  Occupations:  {len(occupations)}")
    print()

    all_soc_codes = (set(work_values) | set(work_context)
                     | set(work_styles) | set(interests))
    print(f"Всего O*NET профессий: {len(all_soc_codes)}")

    conditions = {
        "version": "2.0",
        "description": "Условия и мотивация профессий из O*NET (Values+Context+Styles+Interests)",
        "source": "O*NET Database 29.1",
        "professions": {},
    }

    for soc_code in sorted(all_soc_codes):
        title = occupations.get(soc_code, f"Unknown {soc_code}")

        # Собираем все значения по каждой шкале из всех источников
        buckets: dict[str, list[float]] = defaultdict(list)

        for src in (work_values, work_context, work_styles, interests):
            for axis, vals in src.get(soc_code, {}).items():
                buckets[axis].extend(vals)

        vec = {}
        for axis in CONDITION_AXES:
            if axis in buckets:
                vec[axis] = round(_avg(buckets[axis]), 1)
            else:
                vec[axis] = 50.0

        filled_axes = len([a for a in CONDITION_AXES if a in buckets])
        confidence = filled_axes / len(CONDITION_AXES)

        conditions["professions"][soc_code] = {
            "title": title,
            "conditions": vec,
            "confidence": round(confidence, 3),
            "filled_axes": filled_axes,
            "source": "O*NET",
        }

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(conditions, f, ensure_ascii=False, indent=2)

    print(f"Сохранено: {OUTPUT}")
    print(f"  Профессий: {len(conditions['professions'])}")
    print()

    # Пример
    first_soc = next(iter(conditions["professions"]))
    first = conditions["professions"][first_soc]
    print(f"Пример: {first_soc} — {first['title']}")
    print(f"  Confidence: {first['confidence']:.2f} ({first['filled_axes']}/12)")
    for axis, value in first["conditions"].items():
        print(f"    {axis:25s} {value:6.1f}")


if __name__ == "__main__":
    main()
