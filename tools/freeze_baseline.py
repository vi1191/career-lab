# -*- coding: utf-8 -*-
"""Заморозка эталона подбора профессий перед добавлением слоя условий.

Эталон фиксирует текущие топ-10 для:
  1. Четырёх известных дат (проверенные результаты из advisor-а).
  2. 500 случайных профилей (даты 1950-2005, случайные имена).

Этот файл будет использоваться для проверки, что добавление слоя условий
не ломает существующий подбор. Все будущие изменения будут сравниваться
с этим эталоном.

Запуск:
    python tools/freeze_baseline.py
"""
from __future__ import annotations

import json
import os
import random
import sys
from datetime import date
from pathlib import Path

# Добавляем корень проекта в путь
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from core.profile import build
from core.professions import match

# Четыре известные даты из advisor-а
KNOWN_DATES = [
    date(1980, 3, 13),
    date(1997, 1, 17),
    date(1988, 7, 4),
    date(1963, 12, 25),
]

# Случайные имена для эталона
NAMES = [
    "Анна", "Борис", "Виктор", "Галина", "Дмитрий", "Елена", "Женя", "Иван",
    "Ксения", "Леонид", "Мария", "Николай", "Ольга", "Пётр", "Роман", "Светлана",
    "Татьяна", "Ульяна", "Фёдор", "Харита", "Цици", "Чарльз", "Шарлотта", "Щука",
    "Ыр", "Эмма", "Юрий", "Ярослав",
]

def generate_random_profile() -> dict:
    """Сгенерировать случайный профиль для эталона."""
    year = random.randint(1950, 2005)
    month = random.randint(1, 12)
    day = random.randint(1, 28)  # Упрощённо, без проверки високосных
    name = random.choice(NAMES)
    
    return {
        "name": name,
        "date": f"{year:04d}-{month:02d}-{day:02d}",
        "time": "12:00",  # Среднее время
        "place": "Москва",
    }

def capture_top10(profile_data: dict) -> list[dict]:
    """Получить топ-10 профессий для профиля."""
    profile = build(profile_data)
    results = match(profile, limit=10, with_tests=True)
    
    return [
        {
            "name": r["name"],
            "direction": r["direction"],
            "score": r["score"],
            "axes_score": r["axes_score"],
            "riasec_score": r["riasec_score"],
        }
        for r in results
    ]

def main():
    print("Заморозка эталона подбора профессий...")
    print()
    
    baseline = {
        "version": "1.0",
        "description": "Эталон подбора до добавления слоя условий",
        "known_dates": [],
        "random_profiles": [],
    }
    
    # Известные даты
    print("Известные даты:")
    for d in KNOWN_DATES:
        profile_data = {
            "name": "Тест",
            "date": d.isoformat(),
            "time": "12:00",
            "place": "Москва",
        }
        top10 = capture_top10(profile_data)
        baseline["known_dates"].append({
            "date": d.isoformat(),
            "top10": top10,
        })
        print(f"  {d}: {top10[0]['name']} ({top10[0]['score']}%)")
    
    print()
    
    # 500 случайных профилей
    print("Генерация 500 случайных профилей...")
    random.seed(42)  # Фиксируем seed для воспроизводимости
    for i in range(500):
        profile_data = generate_random_profile()
        top10 = capture_top10(profile_data)
        baseline["random_profiles"].append({
            "profile": profile_data,
            "top10": top10,
        })
        if (i + 1) % 100 == 0:
            print(f"  Обработано {i + 1}/500...")
    
    # Сохраняем
    output_path = ROOT / "data" / "baseline_v1.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(baseline, f, ensure_ascii=False, indent=2)
    
    print()
    print(f"Эталон сохранён: {output_path}")
    print(f"  Известных дат: {len(baseline['known_dates'])}")
    print(f"  Случайных профилей: {len(baseline['random_profiles'])}")
    print()
    print("Готово. Теперь можно добавлять слой условий и проверять,")
    print("что топ-10 не изменился (или изменился только в ожидаемую сторону).")

if __name__ == "__main__":
    main()
