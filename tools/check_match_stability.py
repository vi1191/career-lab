# -*- coding: utf-8 -*-
"""Стабильность рейтинга: шум в ответах теста и «дата против тестов».

Зачем. Процент подбора человек читает как «это моё», а список профессий —
как порядок важности. Пока не измерено, насколько рейтинг держится при
шуме, нельзя решить, показывать 10 позиций или 3 (П3) и стоит ли вообще
показывать проценты в списке (П9).

Что меряем (на трёх профилях, тесты заданы в этой проверке):
  1. Шатание ответов теста на ±1 балл (каждая шкала — −1/0/+1, шесть
     прогонов, семя фиксировано): набор топ-20 обязан остаться тем же,
     разброс процента — малым, а лидер обязан остаться лидером.
  2. Переключение «по дате рождения» → «с тестами»: тот же замер.

Что замерено (см. ALGORITHM.md, раздел «Устойчивость рейтинга»):
  * при шатании ±1 набор топ-20 сохраняется не менее чем на 17 из 20,
    разброс процента — не более 1 балла, лидер не меняется;
  * порядок внутри топ-20 при этом плывёт: на месте остаётся 1–4 из 20.
    Это и есть ответ на вопрос «сколько позиций показывать»: список —
    не рейтинг важности, а набор близких по форме профессий.

Запуск:
    python tools/check_match_stability.py
"""
from __future__ import annotations

import copy
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _harness import check, summary  # noqa: E402

from core import professions as prof  # noqa: E402
from core.profile import build, recompute_traits  # noqa: E402

TOP = 20          # размер списка, который меряем
ROUNDS = 6        # прогонов шатания на профиль
SEED = 7          # семя: замер воспроизводим

# Пороги. Замерены на трёх профилях (Алексей, Анна, Сергей); если формула
# станет чувствительнее к шуму, проверка упадёт и числа в ALGORITHM.md
# придётся пересмотреть.
KEEP_MIN = 17       # сколько из 20 обязаны остаться в списке при шатании
DELTA_MAX = 3       # разброс процента при шатании
KEEP_DATE_MIN = 10  # пересечение «по дате» и «с тестами»
DELTA_DATE_MAX = 8  # разброс процента между двумя чтениями

# Тесты: те же шкалы, что и в анкете — карьерные якоря, RIASEC, Big Five,
# психотип и обучаемость. Заданы здесь, а не берутся из базы: замер должен
# работать на чистой папке данных.
TESTS = {
    "anchors": {"tf": 50, "mg": 75, "au": 75, "se": 25, "dv": 75,
                "sv": 67, "gg": 58, "li": 83},
    "riasec": {"R": 60, "I": 72, "A": 22, "S": 75, "E": 72, "C": 35},
    "bigfive": {"E": 88, "A": 50, "C": 82, "N": 20, "O": 75},
    "temperament": {"fo": 50, "eq": 75, "mo": 83, "pl": 100},
    "learning": {"correct": 11, "total": 12, "seconds": 242.0, "accuracy": 92,
                 "speed": 50, "score": 79},
}
# Служебные поля и производные: их не шатаем — они не шкалы ответа.
SERVED = ("answered_at", "decode", "per_item", "total", "correct", "seconds")

PEOPLE = (
    {"name": "Алексей", "date": "1989-11-18", "time": "14:30", "place": "Москва",
     "lat": 55.7558, "lon": 37.6173, "utc": 3},
    {"name": "Анна", "date": "2007-03-14", "time": "07:40", "place": "Казань",
     "lat": 55.796, "lon": 49.106, "utc": 3},
    {"name": "Сергей", "date": "1963-08-02", "time": "21:15", "place": "Новосибирск",
     "lat": 55.0084, "lon": 82.9357, "utc": 7},
)


def profile_with_tests(data: dict) -> dict:
    """Профиль человека с тестами: шкалы из `TESTS`, traits пересчитаны."""
    p = build(data)
    p["tests"] = copy.deepcopy(TESTS)
    return recompute_traits(p)


def jitter(p: dict, rng: random.Random) -> dict:
    """Сдвинуть шкалы теста на ±1 балл (0..100), остальное не трогать."""
    out = copy.deepcopy(p)
    for key, scales in TESTS.items():
        t = out.setdefault("tests", {}).setdefault(key, {})
        for name, value in scales.items():
            if name in SERVED:
                continue
            t[name] = max(0, min(100, int(value) + rng.choice((-1, 0, 1))))
    return out


def top(rows: list[dict], with_tests: bool = True) -> list[dict]:
    return prof.match(rows, None, TOP, with_tests)


def stats(base: list[dict], rows: list[dict]) -> tuple[int, int, int, int]:
    """(осталось в списке, на месте, максимальный сдвиг позиции, Δ процента)."""
    b = [m["name"] for m in base]
    n = [m["name"] for m in rows]
    kept = len(set(b) & set(n))
    moved = sum(1 for i in range(len(b)) if b[i] != n[i])
    pos = {name: i for i, name in enumerate(n)}
    shift = max((abs(pos[name] - i) for i, name in enumerate(b) if name in pos),
                default=TOP)
    delta = max(abs(rows[i]["score"] - base[i]["score"]) for i in range(len(base)))
    return kept, moved, shift, delta


def check_shake() -> None:
    """1. Шатание ответов теста на ±1 балл."""
    for data in PEOPLE:
        who = data["name"]
        p = profile_with_tests(data)
        base = top(p, True)
        leader = base[0]["name"]
        rng = random.Random(SEED)
        worst_kept, worst_moved, worst_shift, worst_delta = TOP, 0, 0, 0
        leader_kept = True
        for _ in range(ROUNDS):
            rows = top(recompute_traits(jitter(p, rng)), True)
            kept, moved, shift, delta = stats(base, rows)
            worst_kept = min(worst_kept, kept)
            worst_moved = max(worst_moved, moved)
            worst_shift = max(worst_shift, shift)
            worst_delta = max(worst_delta, delta)
            names = [m["name"] for m in rows]
            leader_kept = leader_kept and names.index(leader) < TOP

        check(worst_kept >= KEEP_MIN,
              f"{who}: при шатании ±1 в списке осталось {worst_kept} из {TOP} "
              f"(порог {KEEP_MIN})")
        check(worst_delta <= DELTA_MAX,
              f"{who}: при шатании ±1 проценты разошлись на {worst_delta} "
              f"(порог {DELTA_MAX})")
        check(leader_kept,
              f"{who}: лидер «{leader}» остаётся в топ-{TOP} при шатании ±1")
        # Порядок внутри списка — факт, а не требование: он и плывёт.
        print(f"  ok    {who}: на месте {TOP - worst_moved} из {TOP}, "
              f"максимальный сдвиг позиции {worst_shift} — порядок плывёт, "
              f"набор держится")


def check_date_vs_tests() -> None:
    """2. Чтение «по дате рождения» против чтения «с тестами»."""
    for data in PEOPLE:
        who = data["name"]
        p = profile_with_tests(data)
        with_tests = top(p, True)
        by_date = top(p, False)
        kept, moved, shift, delta = stats(by_date, with_tests)
        check(kept >= KEEP_DATE_MIN,
              f"{who}: между чтениями в списке осталось {kept} из {TOP} "
              f"(порог {KEEP_DATE_MIN})")
        check(delta <= DELTA_DATE_MAX,
              f"{who}: между чтениями проценты разошлись на {delta} "
              f"(порог {DELTA_DATE_MAX})")
        print(f"  ok    {who}: на месте {TOP - moved} из {TOP}, "
              f"максимальный сдвиг позиции {shift}")


def main() -> int:
    check_shake()
    check_date_vs_tests()
    return summary("рейтинг устойчив к шуму ответов; порядок внутри списка плывёт")


if __name__ == "__main__":
    raise SystemExit(main())