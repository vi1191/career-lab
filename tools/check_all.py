r"""Запустить все наборы проверок одной командой.

Зачем: перед деплоем приходилось помнить восемь-десять имён файлов и
запускать их по очереди руками. Здесь они все, с итоговой сводкой и без
остановки на первом провале: один упавший набор не должен прятать
состояние остальных.

Запуск:
    .venv\Scripts\python.exe tools\check_all.py
    .venv\Scripts\python.exe tools\check_all.py --only auth,limits
    .venv\Scripts\python.exe tools\check_all.py --ui        # + браузерные
    .venv\Scripts\python.exe tools\check_all.py --list
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# Без браузера: секунды-минуты. Порядок — от быстрых к медленным.
FAST = [
    "check_birth_dates.py",
    "check_security.py",
    "check_agents.py",
    "check_payments.py",
    "check_limits.py",
    "check_audit.py",
    "check_backup.py",
    "check_legal.py",
    "check_email_confirm.py",
    "check_parent_email.py",
    "check_upgrade.py",
    "check_age_block.py",
    "check_auth.py",
    "check_reset.py",
    "check_hosting.py",
    "check_admin.py",
]

# Браузер (playwright): ~минута каждый.
UI = [
    "check_code_ui.py",
    "check_auth_ui.py",
    "check_kid_tests.py",
    "check_tests_label.py",
    "check_guest.py",
    "check_icons.py",
    "check_cosmos_day.py",
    "check_cosmos_fix.py",
    "check_cosmos.py",
    "check_planet_positions.py",
]

# Живой сайт: сеть, поэтому только по явному запросу (--live).
LIVE = ["check_live.py"]


def python() -> str:
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    return str(py) if py.exists() else sys.executable


def run(name: str) -> tuple[bool, float]:
    path = HERE / name
    if not path.exists():
        print(f"  нет файла {name}")
        return False, 0.0
    started = time.time()
    proc = subprocess.run([python(), str(path)], cwd=str(ROOT))
    return proc.returncode == 0, time.time() - started


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    names = FAST[:]
    if "--ui" in argv:
        names += UI
    if "--live" in argv:
        names += LIVE
    if "--list" in argv:
        for name in names:
            print(name)
        return 0
    for i, arg in enumerate(argv):
        if arg == "--only" and i + 1 < len(argv):
            wanted = [w.strip() for w in argv[i + 1].split(",") if w.strip()]
            names = []
            for w in wanted:
                name = w if w.endswith(".py") else f"check_{w}.py"
                names.append(name)

    print("=" * 60)
    print(f"  проверок: {len(names)}")
    print("=" * 60)

    failed: list[tuple[str, float]] = []
    passed = 0
    for name in names:
        print(f"\n--- {name} ---")
        good, seconds = run(name)
        if good:
            passed += 1
            print(f"  {name}: ok  ({seconds:.1f} с)")
        else:
            failed.append((name, seconds))
            print(f"  {name}: ПРОВАЛ  ({seconds:.1f} с)")

    print()
    print("=" * 60)
    print(f"  прошло: {passed} из {len(names)}")
    for name, seconds in failed:
        print(f"    ПРОВАЛ  {name}  ({seconds:.1f} с)")
    print("=" * 60)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
