r"""Запустить все наборы проверок одной командой.

Зачем: перед деплоем приходилось помнить восемь-десять имён файлов и
запускать их по очереди руками. Здесь они все, с итоговой сводкой и без
остановки на первом провале: один упавший набор не должен прятать
состояние остальных.

Наборы идут параллельно (по умолчанию 4 за раз): каждый поднимает свой
сервер на свободном порту и в своей папке данных, поэтому мешать друг другу
им нечем. Выше четырёх не поднимаем — браузерные наборы делят процессор с
headless WebGL, и на тесной машине они начинают мерить собственные тормоза.

Запуск:
    .venv\Scripts\python.exe tools\check_all.py
    .venv\Scripts\python.exe tools\check_all.py --only auth,limits
    .venv\Scripts\python.exe tools\check_all.py --ui        # + браузерные
    .venv\Scripts\python.exe tools\check_all.py --jobs 1    # по очереди
    .venv\Scripts\python.exe tools\check_all.py --list
"""
from __future__ import annotations

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
JOBS = 4

# Без браузера: секунды-минуты. Порядок — от быстрых к медленным.
FAST = [
    "check_birth_dates.py",
    "check_security.py",
    "check_agents.py",
    "check_i18n.py",
    "check_symbols.py",
    "check_algorithm.py",
    "check_directions.py",
    "check_match_stability.py",
    "check_groups.py",
    "check_steps.py",
    "check_payload.py",
    "check_list_ui.py",
    "check_compare.py",
    "check_export.py",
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
    "check_beget.py",
    "check_alerts.py",
    "check_admin.py",
]

# Браузер (playwright): ~минута каждый.
UI = [
    "check_code_ui.py",
    "check_auth_ui.py",
    "check_pay_ui.py",
    "check_family.py",
    "check_kid_tests.py",
    "check_ux.py",
    "check_guest.py",
    "check_refresh.py",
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


def run(name: str) -> tuple[bool, float, str]:
    """Один набор: код возврата, время и его собственный вывод.

    Вывод копим, а не льём в общий поток: при параллельном запуске строки
    разных наборов иначе перемешиваются и читать сводку невозможно.
    """
    path = HERE / name
    if not path.exists():
        return False, 0.0, f"  нет файла {name}\n"
    started = time.time()
    proc = subprocess.run([python(), str(path)], cwd=str(ROOT),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0, time.time() - started, out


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
    jobs = JOBS
    for i, arg in enumerate(argv):
        if arg == "--only" and i + 1 < len(argv):
            wanted = [w.strip() for w in argv[i + 1].split(",") if w.strip()]
            names = []
            for w in wanted:
                name = w if w.endswith(".py") else f"check_{w}.py"
                names.append(name)
        if arg == "--jobs" and i + 1 < len(argv):
            try:
                jobs = max(1, int(argv[i + 1]))
            except ValueError:
                print("--jobs ждёт число")
                return 2

    print("=" * 60)
    print(f"  проверок: {len(names)}, одновременно: {min(jobs, len(names))}")
    print("=" * 60)

    failed: list[tuple[str, float]] = []
    passed = 0
    started = time.time()
    # Блоки печатаем по мере готовности: ждать последнего набора, чтобы
    # показать первые, незачем — сводка идёт отдельно в конце.
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {pool.submit(run, name): name for name in names}
        for fut in as_completed(futures):
            name = futures[fut]
            try:
                good, seconds, out = fut.result()
            except Exception as exc:                      # набор упал целиком
                good, seconds, out = False, 0.0, f"  {exc}\n"
            print(f"\n--- {name} ---")
            print(out.rstrip())
            if good:
                passed += 1
                print(f"  {name}: ok  ({seconds:.1f} с)")
            else:
                failed.append((name, seconds))
                print(f"  {name}: ПРОВАЛ  ({seconds:.1f} с)")

    print()
    print("=" * 60)
    print(f"  прошло: {passed} из {len(names)}  ({time.time() - started:.0f} с)")
    for name, seconds in failed:
        print(f"    ПРОВАЛ  {name}  ({seconds:.1f} с)")
    print("=" * 60)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
