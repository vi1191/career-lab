# -*- coding: utf-8 -*-
"""Перепись обязанностей: откуда они взялись и сколько реально работы (П16).

Каждая профессия получает `duties_source` при сборке каталога
(`_merge_catalog`):
  role      — набор по роли из названия (`ROLE_DUTIES`);
  catalog   — своя запись каталога (ручная база, hh, O*NET);
  direction — шаблон направления (`DUTIES_BY_DIRECTION`) — запасной вариант.

Скрипт печатает:
  * сколько профессий в каждой группе;
  * сколько из `catalog` на деле повторяют шаблон направления (то есть
    тоже «беспризорные» — шаблон выдают за описание конкретной работы);
  * список беспризорных по направлениям — по нему видно, где работа
    даст больше всего.

Запуск:
    python tools/role_audit.py
    python tools/role_audit.py --list     # имена беспризорных профессий
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import professions as prof  # noqa: E402


def orphan(professions: list[dict]) -> list[dict]:
    """Профессии, у которых обязанности — шаблон направления.

    Это и `direction`, и те `catalog`, чей набор совпал с шаблоном: по сути
    они тоже беспризорные.
    """
    out: list[dict] = []
    for p in professions:
        src = p.get("duties_source", "direction")
        if src == "role":
            continue
        tpl = prof.DUTIES_BY_DIRECTION.get(p["direction"], [])
        if src == "direction" or p.get("duties") == tpl:
            out.append(p)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Перепись обязанностей (П16)")
    ap.add_argument("--list", action="store_true", help="имена беспризорных")
    args = ap.parse_args()

    allp = prof.PROFESSIONS
    src = Counter(p.get("duties_source") for p in allp)
    cat_same = sum(1 for p in allp
                   if p.get("duties_source") == "catalog"
                   and p.get("duties") == prof.DUTIES_BY_DIRECTION.get(p["direction"], []))
    cat_diff = src.get("catalog", 0) - cat_same
    orphans = orphan(allp)
    dmap = {d["id"]: d["name"] for d in prof.get_directions()}

    print(f"Всего профессий: {len(allp)}")
    print(f"  role      — набор по роли:            {src.get('role', 0)}")
    print(f"  catalog   — своя запись каталога:      {src.get('catalog', 0)}"
          f" (из них совпали с шаблоном: {cat_same}, свои: {cat_diff})")
    print(f"  direction — шаблон направления:        {src.get('direction', 0)}")
    print(f"Беспризорных (шаблон вместо своей работы): {len(orphans)}")
    print()

    by_dir = Counter(p["direction"] for p in orphans)
    for did, n in by_dir.most_common():
        print(f"  {dmap.get(did, did)}: {n}")
        if args.list:
            for p in orphans:
                if p["direction"] == did:
                    print(f"      - {p['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
