"""Назначить владельца приложения: кому открыта консоль.

Роль owner даёт доступ к /admin и к живой панели в приложении без второго
пароля. Менять её через сайт нельзя — только этим скриптом на сервере:
иначе угнанная сессия владельца могла бы выдать роль сообщнику.

Запуск на сервере (от пользователя careerlab, у которого есть доступ к базе):

    cd /opt/careerlab
    sudo -u careerlab KL_DATA_DIR=/var/lib/careerlab python3 tools/set_owner.py
    sudo -u careerlab KL_DATA_DIR=/var/lib/careerlab python3 tools/set_owner.py --email a@b.ru

Без аргументов печатает, кто сейчас владелец и какие есть аккаунты.
"""
from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from core import accounts, db, audit   # noqa: E402


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="Роль владельца приложения")
    ap.add_argument("--email", help="почта аккаунта, который становится владельцем")
    ap.add_argument("--revoke", action="store_true",
                    help="снять роль владельца с указанной почты")
    ap.add_argument("--list", action="store_true", help="только показать список")
    args = ap.parse_args()

    db.init()

    if args.email:
        role = "user" if args.revoke else "owner"
        found = accounts.set_role(args.email, role)
        if not found:
            print(f"аккаунт {args.email} не найден")
            return 1
        print(f"{args.email}: роль {role}")
        # Смена роли — событие, которое стоит вспомнить, если в консоли
        # окажется чужой. Пишется в тот же журнал, что и вход по паролю.
        audit.log("role_revoke" if args.revoke else "role_grant",
                  who="server", email=args.email)

    owners = accounts.owners()
    print("\nвладельцы:")
    for u in owners:
        print(f"  #{u['id']}  {u['email']}  (создан {u['created_at']})")
    if not owners:
        print("  — никого. Первый зарегистрированный аккаунт становится")
        print("    владельцем сам; если он уже есть, укажите --email.")

    if not args.list and not args.email:
        print("\nвсе аккаунты:")
        for u in _all_users():
            mark = "  ← владелец" if u["role"] == "owner" else ""
            print(f"  #{u['id']}  {u['email']}  {u['role']}{mark}")
    return 0


def _all_users() -> list[dict]:
    rows = db._connect().execute(
        "SELECT * FROM users ORDER BY id").fetchall()
    return [accounts._row_user(r) for r in rows]


if __name__ == "__main__":
    sys.exit(main())
