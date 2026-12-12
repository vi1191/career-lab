"""Проверка базы на аккаунты без даты рождения.

Зачем: аккаунт с пустой датой рождения обходит возрастную логику —
accounts.needs_parent() возвращает False, и подтверждение родителя не
требуется. Новая регистрация дату требует, но записи, созданные до внедрения
поля, могли остаться. Перед релизом на боевой базе стоит прогнать проверку.

Запуск на сервере (от пользователя careerlab):

    cd /opt/careerlab
    sudo -u careerlab KL_DATA_DIR=/var/lib/careerlab python3 tools/check_birth_dates.py

Локально (папка data):

    python tools/check_birth_dates.py

Код возврата: 0 — аккаунты с пустой датой не найдены, 1 — найдены.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import db   # noqa: E402


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    db.init()
    rows = db._connect().execute(
        "SELECT id, email, role, plan, created_at FROM users "
        "WHERE birth_date IS NULL OR TRIM(birth_date) = '' ORDER BY id"
    ).fetchall()

    total = db._connect().execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if not rows:
        print(f"Аккаунтов без даты рождения нет (всего в базе: {total}).")
        return 0

    print(f"НАЙДЕНО аккаунтов без даты рождения: {len(rows)} из {total}")
    print("Они обходят возрастную логику: needs_parent() для них False.")
    print("Что делать: у каждого аккаунта заполнить birth_date (или удалить,")
    print("если это тестовая запись).")
    for r in rows:
        mark = "  ← владелец" if r["role"] == "owner" else ""
        print(f"  #{r['id']}  {r['email']}  роль={r['role']}  "
              f"тариф={r['plan']}  создан={r['created_at']}{mark}")
    return 1


if __name__ == "__main__":
    sys.exit(main())