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
    import core.birth as birth
    import core.cosmos as cosmos
    import core.name as nm
    import core.space as space
    import core.symbols as symbols
    import core.tests as tests
    import core.typology as typology

    # 1. Каталог и словари ролей — те числа, которые названы в документе.
    check("1129 профессий" in flat,
          f"в документе 1129 профессий (в коде {len(prof.PROFESSIONS)})")
    check(len(prof.PROFESSIONS) == 1129,
          f"каталог всё ещё 1129 (стало {len(prof.PROFESSIONS)}) — правьте ALGORITHM.md")
    check(len(prof.get_directions()) == 21,
          f"направлений 21 (стало {len(prof.get_directions())})")
    check("803 ключей" in flat and len(prof.ROLE_DUTIES) == 803,
          f"ролевых ключей обязанностей 803 (стало {len(prof.ROLE_DUTIES)})")
    check("812 ключей" in flat and len(prof.ROLE_PATHS) == 812,
          f"ключей роста 812 (стало {len(prof.ROLE_PATHS)})")
    distinct = len({tuple(p.get("duties", [])) for p in prof.PROFESSIONS})
    check("658 разных наборов" in flat and distinct == 658,
          f"разных наборов обязанностей 658 (стало {distinct})")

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
    # Веса осей и доля теста интересов: формула одна для обоих режимов,
    # перевес осей объявлен, RIASEC — только тест (без проекции осей).
    heavy = [a for a, w in prof.AXES_WEIGHT.items() if w == 2.0]
    light = [a for a, w in prof.AXES_WEIGHT.items() if w == 1.0]
    check(len(heavy) == 6 and len(light) == 6,
          f"6 осей весят 2, 6 — 1 (стало {len(heavy)}/{len(light)})")
    check(set(heavy) == set(prof.AXIS_TO_RIASEC),
          "вес 2 у осей, связанных с RIASEC (AXIS_TO_RIASEC)")
    check(prof.RIASEC_WEIGHT == 0.1 and "RIASEC_WEIGHT = 0.1" in flat,
          f"доля теста интересов 0.1 (стало {prof.RIASEC_WEIGHT})")
    check(not hasattr(prof, "_RIASEC_TEST_SHARE"),
          "проекция осей в RIASEC убрана (нет _RIASEC_TEST_SHARE)")
    check("AXES_WEIGHT" in flat, "веса осей названы в документе")
    check(len(wc.CONDITIONS_AXES) == 12 and "12 шкал" in flat,
          f"шкал условий 12 (стало {len(wc.CONDITIONS_AXES)})")
    check(len(traits.AXES) == 12 and "12 осей" in flat,
          f"осей 12 (стало {len(traits.AXES)})")
    check(prof._SIM_SPAN == 1.0 and "_SIM_SPAN = 1.0" in flat,
          f"линейная шкала _SIM_SPAN = 1.0 (стало {prof._SIM_SPAN})")
    check(len(wc.HOUSE_RULERS) == 12 and "12 домов" in flat,
          f"домов гороскопа 12 (стало {len(wc.HOUSE_RULERS)})")

    # 4b. Символические слои, тесты и сцена: числа, которые названы в
    # документе, обязаны совпадать с кодом.
    for label, doc, actual in (
            ("арканов", "22 аркана", len(symbols.ARCANA)),
            ("знаков зодиака", "12 знаков", len(symbols.ZODIAC)),
            ("фаз Луны", "8 фаз Луны", len(symbols.MOON_PHASES)),
            ("планет паспорта", "8 планет", len(symbols.PLANETS)),
            ("животных", "12 животных", len(symbols.ANIMALS)),
            ("стихий", "5 стихий", len(symbols.ELEMENTS)),
            ("полярностей", "2 полярности", len(symbols.YIN_YANG)),
            ("сезонов", "4 сезона", len(symbols.SEASONS)),
            ("чисел имени", "11 чисел имени", len(symbols.NAME_NUMBERS))):
        check(doc in flat, f"документ называет: {doc}")
        check(str(actual) in doc, f"{label}: {doc} против {actual} в коде")
    check(len(space.PLANETS) == 8, f"планет в сцене 8 (стало {len(space.PLANETS)})")

    check(len(birth.ASPECT_POINTS) == 12 and "12 точек" in flat,
          f"точек карты 12 (стало {len(birth.ASPECT_POINTS)})")
    check(len(birth.ASPECTS) == 5 and "5 аспектов" in flat,
          f"аспектов 5 (стало {len(birth.ASPECTS)})")

    check(len(typology.SIGNALS) == 5 and "5 признаков" in flat,
          f"признаков типологии 5 (стало {len(typology.SIGNALS)})")
    check(len(typology.PERSONAS) == 9 and "9 персонажей" in flat,
          f"персонажей 9 (стало {len(typology.PERSONAS)})")

    check(len(tests.BIGFIVE_ITEMS) == 50 and "50 вопросов" in flat,
          f"вопросов Big Five 50 (стало {len(tests.BIGFIVE_ITEMS)})")
    check(len(tests.RIASEC_ITEMS) == 60 and "60 занятий" in flat,
          f"занятий RIASEC 60 (стало {len(tests.RIASEC_ITEMS)})")
    check(len(tests.ANCHORS_ITEMS) == 24 and len(tests.TEMPERAMENT_ITEMS) == 24
          and "24 пункта" in flat,
          f"пунктов якорей/темперамента по 24 (стало {len(tests.ANCHORS_ITEMS)}/"
          f"{len(tests.TEMPERAMENT_ITEMS)})")
    check(len(tests.LEARNING_ITEMS) == 12 and "12 задач" in flat,
          f"задач обучаемости 12 (стало {len(tests.LEARNING_ITEMS)})")
    kid_sizes = tuple(len(tests.KID_ITEMS[k])
                      for k in ("riasec_k0", "riasec_k1", "riasec_k2"))
    check(kid_sizes == (24, 30, 36) and "24, 30 и 36" in flat,
          f"детские наборы 24/30/36 (стало {kid_sizes})")

    check(len(nm.LETTER_VALUE) == 33 and "33 буквы" in flat,
          f"букв в таблице имени 33 (стало {len(nm.LETTER_VALUE)})")
    check(len(nm.ETYMOLOGY) == 137 and "137 имён" in flat,
          f"имён в этимологии 137 (стало {len(nm.ETYMOLOGY)})")

    check(len(cosmos.stars()) == 820 and "820 звёзд" in flat,
          f"звёзд в каталоге 820 (стало {len(cosmos.stars())})")
    check(len(cosmos.sky_lines()) == 41 and "41 фигура" in flat,
          f"фигур созвездий 41 (стало {len(cosmos.sky_lines())})")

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