r"""Документ об алгоритме не разошёлся с кодом.

Зачем. `ALGORITHM.md` объясняет человеку, какие данные собираются, что с ними
происходит и как из них получается ответ. Документ живёт отдельно от кода, и
расходиться он начинает молча: каталог пополнили, вес слоя поменяли, версию
черт подняли — а в документе по-прежнему старое число. Проверка сверяет
числа и веса документа с тем, что реально стоит в `core/`, и смотрит, что в
анкете нет полей, которых быть не должно.

Запуск:
    python tools\check_algorithm.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _harness import FAILED, check, summary  # noqa: E402

DOC = ROOT / "ALGORITHM.md"


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    # Фразы в документе рвутся по ширине строки: ищем по нормализованному
    # тексту, иначе проверка ловит перенос, а не расхождение.
    flat = re.sub(r"\s+", " ", text)

    import core.professions as prof
    import core.traits as traits
    import core.work_conditions as wc

    # 1. Каталог и словари ролей — те числа, которые названы в документе.
    check("1129 профессий" in flat,
          f"в документе 1129 профессий (в коде {len(prof.PROFESSIONS)})")
    check(len(prof.PROFESSIONS) == 1129,
          f"каталог всё ещё 1129 (стало {len(prof.PROFESSIONS)}) — правьте ALGORITHM.md")
    check(len(prof.get_directions()) == 21,
          f"направлений 21 (стало {len(prof.get_directions())})")
    check("606 ключей" in flat and len(prof.ROLE_DUTIES) == 606,
          f"ролевых ключей обязанностей 606 (стало {len(prof.ROLE_DUTIES)})")
    check("39 ключей" in flat and len(prof.ROLE_PATHS) == 39,
          f"ключей роста 39 (стало {len(prof.ROLE_PATHS)})")
    distinct = len({tuple(p.get("duties", [])) for p in prof.PROFESSIONS})
    check("478 разных наборов" in flat and distinct == 478,
          f"разных наборов обязанностей 478 (стало {distinct})")

    # 2. Данные O*NET.
    path = ROOT / "data" / "onet_extras.json"
    codes = json.loads(path.read_text(encoding="utf-8"))["codes"] if path.exists() else {}
    check("923 кода" in flat and len(codes) == 923,
          f"кодов O*NET 923 (стало {len(codes)})")

    # 3. Веса слоёв и версия формулы черт.
    check("TRAITS_VERSION` (сейчас 7)" in flat and traits.TRAITS_VERSION == 7,
          f"версия формулы черт 7 (стало {traits.TRAITS_VERSION}) — "
          "старые анкеты пересчитываются по ней")
    for name, value, in_doc in (
            ("SYMBOLIC_WEIGHT", traits.SYMBOLIC_WEIGHT, "1.0"),
            ("MEASURED_WEIGHT", traits.MEASURED_WEIGHT, "0.25"),
            ("PLANET_WEIGHT", traits.PLANET_WEIGHT, "0.25"),
            ("ASPECT_WEIGHT", traits.ASPECT_WEIGHT, "0.15"),
            ("HOUR_BRANCH_WEIGHT", traits.HOUR_BRANCH_WEIGHT, "0.10")):
        check(in_doc in flat, f"вес {name} = {in_doc} назван в документе")
        check(abs(value - float(in_doc)) < 1e-9,
              f"{name} = {in_doc} в документе, {value} в коде")

    # 4. Шкала подбора: потолок, доля теста, смешивание условий.
    check(prof._SIM_MAX == 97 and "97" in flat,
          f"потолок похожести 97 (стало {prof._SIM_MAX})")
    check(prof._RIASEC_TEST_SHARE == 0.25 and "75/25" in flat,
          f"доля тестового RIASEC 0.25 (стало {prof._RIASEC_TEST_SHARE})")
    check(len(wc.CONDITIONS_AXES) == 12 and "12 шкал" in flat,
          f"шкал условий 12 (стало {len(wc.CONDITIONS_AXES)})")
    check(len(traits.AXES) == 12 and "12 осей" in flat,
          f"осей 12 (стало {len(traits.AXES)})")

    # 5. Чего в анкете быть не должно: приложение нужно и школьнику, у которого
    # ни опыта, ни образования, ни дохода ещё нет.
    from core.profile import _default_profile
    src = (ROOT / "core" / "profile.py").read_text(encoding="utf-8")
    forbidden = ("salary", "income", "current_job", "work_experience", "degree")
    leaked = [key for key in forbidden if f'"{key}"' in src]
    check(not leaked, f"в анкете нет полей {forbidden} (найдено {leaked})")
    check("skills" not in (_default_profile().get("tests") or {}),
          "профиль не хранит «навыки и опыт»")
    for word in ("навыки и опыт", "зарплата", "обратная связь"):
        check(word in flat,
              f"документ называет, чего не собирает ({word})")

    # 6. Пути из документа существуют.
    for rel in sorted(set(re.findall(r"`((?:core|tools|data|web)/[A-Za-z0-9_./-]+)`", text))):
        target = rel.split("::")[0]
        if target.endswith(".py") or target.endswith(".json") or target.endswith(".html"):
            check((ROOT / target).exists(), f"путь из документа существует: {target}")

    print()
    return summary()


if __name__ == "__main__":
    sys.exit(main())