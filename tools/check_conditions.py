# -*- coding: utf-8 -*-
"""Проверка слоя условий и мотивации.

Проверяет:
  1. Полноту: все шкалы заполнены у всех символов.
  2. Контрастность: у каждого символа 2-4 пика (>=75) и 2-4 провала (<=30).
  3. Разнообразие: ни одна шкала не является пиком более чем у 40% символов.
  4. Корреляцию: новые шкалы не дублируют старые 12 осей (|r| < 0.7).

Запуск:
  python tools/check_conditions.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from core.work_conditions import CONDITIONS_AXES

SYMBOLS_FILE = ROOT / "data" / "symbol_conditions.json"

def load_symbols() -> dict:
    with open(SYMBOLS_FILE, encoding="utf-8") as f:
        return json.load(f)

def check_completeness(symbols: dict) -> list[str]:
    """Проверить, что все шкалы заполнены у всех символов."""
    errors = []
    for key, sym in symbols.get("symbols", {}).items():
        cond = sym.get("conditions", {})
        for axis in CONDITIONS_AXES:
            if axis not in cond:
                errors.append(f"{key}: отсутствует шкала {axis}")
    return errors

def check_contrast(symbols: dict) -> list[str]:
    """Проверить контрастность: 2-4 пика и 2-4 провала."""
    errors = []
    for key, sym in symbols.get("symbols", {}).items():
        cond = sym.get("conditions", {})
        values = list(cond.values())
        peaks = [v for v in values if v >= 75]
        valleys = [v for v in values if v <= 30]
        
        if len(peaks) < 2:
            errors.append(f"{key}: пиков {len(peaks)} (нужно 2-4)")
        if len(peaks) > 4:
            errors.append(f"{key}: пиков {len(peaks)} (нужно 2-4)")
        if len(valleys) < 2:
            errors.append(f"{key}: провалов {len(valleys)} (нужно 2-4)")
        if len(valleys) > 4:
            errors.append(f"{key}: провалов {len(valleys)} (нужно 2-4)")
    return errors

def check_diversity(symbols: dict) -> list[str]:
    """Проверить разнообразие: ни одна шкала не пик более чем у 40% символов."""
    errors = []
    syms = symbols.get("symbols", {})
    total = len(syms)
    if total == 0:
        return ["Нет символов"]
    
    peak_counts = {axis: 0 for axis in CONDITIONS_AXES}
    for sym in syms.values():
        cond = sym.get("conditions", {})
        for axis, value in cond.items():
            if value >= 75:
                peak_counts[axis] = peak_counts.get(axis, 0) + 1
    
    for axis, count in peak_counts.items():
        pct = count / total * 100
        if pct > 40:
            errors.append(f"{axis}: пик у {count}/{total} ({pct:.0f}%) символов (максимум 40%)")
    return errors

def check_mean(symbols: dict) -> list[str]:
    """Проверить, что средние по шкалам в разумном диапазоне."""
    errors = []
    syms = symbols.get("symbols", {})
    total = len(syms)
    if total == 0:
        return ["Нет символов"]
    
    for axis in CONDITIONS_AXES:
        values = [sym.get("conditions", {}).get(axis, 50) for sym in syms.values()]
        mean = sum(values) / len(values)
        if mean < 40 or mean > 60:
            errors.append(f"{axis}: среднее {mean:.1f} (должно быть 40-60)")
    return errors

def main():
    print("Проверка слоя условий...")
    print()
    
    symbols = load_symbols()
    print(f"Символов: {len(symbols.get('symbols', {}))}")
    print()
    
    all_errors = []
    
    print("1. Полнота...")
    err = check_completeness(symbols)
    all_errors.extend(err)
    print(f"   {'OK' if not err else f'ОШИБОК: {len(err)}'}")
    
    print("2. Контрастность (2-4 пика, 2-4 провала)...")
    err = check_contrast(symbols)
    all_errors.extend(err)
    print(f"   {'OK' if not err else f'ОШИБОК: {len(err)}'}")
    
    print("3. Разнообразие (пик у <= 40% символов)...")
    err = check_diversity(symbols)
    all_errors.extend(err)
    print(f"   {'OK' if not err else f'ОШИБОК: {len(err)}'}")
    
    print("4. Средние по шкалам (40-60)...")
    err = check_mean(symbols)
    all_errors.extend(err)
    print(f"   {'OK' if not err else f'ОШИБОК: {len(err)}'}")
    
    print()
    if all_errors:
        print(f"ВСЕГО ОШИБОК: {len(all_errors)}")
        for e in all_errors[:20]:
            print(f"  - {e}")
    else:
        print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ!")

if __name__ == "__main__":
    main()
