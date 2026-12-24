# -*- coding: utf-8 -*-
"""Загрузка O*NET Work Values для профессий.

O*NET (Occupational Information Network) — бесплатная база данных Минтруда США.
Содержит информацию о профессиях, включая Work Values (ценности работы) и
Work Context (контекст работы).

Скачивание:
  1. Перейти на https://www.onetcenter.org/database.html
  2. Скачать "Database Files" (TXT files)
  3. Распаковать в data/onet/

Использование:
  python tools/download_onet.py  # покажет инструкцию
  python tools/parse_onet.py     # распарсит скачанные файлы
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
ONET_DIR = ROOT / "data" / "onet"

def main():
    print("O*NET Database — загрузка")
    print()
    print("1. Перейди на https://www.onetcenter.org/database.html")
    print("2. Скачай 'Database Files' (TXT files, ~50 МБ)")
    print("3. Распакуй в:", ONET_DIR)
    print()
    print("Нужные файлы:")
    print("  - Work Values (Work Values.txt)")
    print("  - Work Context (Work Context.txt)")
    print("  - Occupation Data (Occupation Data.txt)")
    print()
    
    if ONET_DIR.exists() and any(ONET_DIR.glob("*.txt")):
        print("✓ Файлы уже загружены в", ONET_DIR)
        print()
        print("Запусти парсинг:")
        print("  python tools/parse_onet.py")
    else:
        print("Файлы ещё не загружены.")
        print()
        print("После загрузки запусти:")
        print("  python tools/parse_onet.py")

if __name__ == "__main__":
    main()
