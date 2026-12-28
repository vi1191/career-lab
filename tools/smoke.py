"""Быстрая проверка после любой правки: синтаксис + расчёт без браузера.

Зачем: `py_compile` и `calc.py` ловят почти все ошибки правки за секунды, а
браузерные наборы `tools/check_*.py` идут минуту и нужны только когда менялся
интерфейс. Раньше эти две команды набирали руками (и иногда пропускали),
теперь одна:

    python tools/smoke.py            # синтаксис + расчёт, секунды
    python tools/smoke.py --ui       # плюс tools/check.py tabs в браузере
    python tools/smoke.py --ui matrix interact   # конкретные наборы check.py

Проверка не только «не упало»: расчёт сверяется с эталонными числами профиля
1989-11-18 (центр 13, день 18, год 9). Если формула матрицы сломается, smoke
это покажет — в отличие от простого «код выхода 0».

Требования: быстрая часть — чистая stdlib, работает любым Python 3.10+.
Браузерная часть (--ui) — `.venv` с playwright, как у остальных проверок.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"

# Эталон: профиль из README. Числа матрицы считаются по правилу свёртки,
# поэтому они стабильны и служат сторожем формул, а не снимком вывода.
CALC_ARGS = ["--name", "Алексей", "--date", "1989-11-18", "--place", "Москва"]
CALC_EXPECT = [
    (r"МАТРИЦА СУДЬБЫ", "раздел матрицы"),
    (r"День:\s+18\b", "день = 18"),
    (r"Год:\s+9\b", "год = 9 (1989 → 27 → 9)"),
    (r"Карма:\s+11\b", "карма = 11 (18+11+9 = 38 → 11)"),
    (r"Центр:\s+13\b", "центр = 13 (38+11 = 49 → 13)"),
    (r"НЕБО", "раздел неба"),
    (r"КИТАЙСКИЙ КАЛЕНДАРЬ", "раздел китайского календаря"),
    (r"СВОДКА ЧЕРТ", "раздел черт"),
]


def _env() -> dict[str, str]:
    """Дочерний Python пишет в пайп в UTF-8, а не в кодировке консоли."""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_env(),
        timeout=timeout,
    )

def _stage(name: str, fn) -> bool:
    started = time.perf_counter()
    try:
        ok, detail = fn()
    except subprocess.TimeoutExpired:
        ok, detail = False, "превышено время ожидания"
    except Exception as exc:  # noqa: BLE001 — проверка не должна падать трейсом
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    spent = time.perf_counter() - started
    print(f"  {'OK  ' if ok else 'FAIL'}  {name}  ({spent:.1f} с){detail}")
    return ok


# ------------------------------------------------------------------ синтаксис


def check_syntax() -> tuple[bool, str]:
    """py_compile всех модулей: ловит опечатки и битые отступы до запуска."""
    files = [ROOT / "app.py", ROOT / "calc.py", ROOT / "launcher.py"]
    files += sorted((ROOT / "core").glob("*.py"))
    # tools/_*.py — временные скрипты отладки, их в репозитории нет.
    files += [p for p in sorted((ROOT / "tools").glob("*.py")) if not p.name.startswith("_")]

    res = _run([sys.executable, "-m", "py_compile", *map(str, files)], timeout=120)
    if res.returncode == 0:
        return True, f"  {len(files)} файлов"
    tail = (res.stderr or res.stdout).strip().splitlines()
    return False, "\n      " + "\n      ".join(tail[-8:])


# -------------------------------------------------------------------- расчёт


def check_calc() -> tuple[bool, str]:
    """Полный расчёт без сервера: сверка ключевых чисел, а не только кода 0."""
    res = _run([sys.executable, "calc.py", *CALC_ARGS], timeout=180)
    if res.returncode != 0:
        tail = (res.stderr or res.stdout).strip().splitlines()
        return False, "\n      " + "\n      ".join(tail[-8:])

    out = res.stdout
    missing = [why for pattern, why in CALC_EXPECT if not re.search(pattern, out)]
    if missing:
        return False, "  нет в выводе: " + ", ".join(missing)
    return True, f"  {len(CALC_EXPECT)} проверок вывода"


# ---------------------------------------------------------------------- карта


def check_map() -> tuple[bool, str]:
    """AGENTS.md сходится с кодом: имена функций и пути существуют.

    Карта — входная точка для ассистента; устаревшее имя в ней уводит правку
    не туда. Проверка ловит переименование сразу, а не через полгода.
    """
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import check_agents  # локальный модуль из tools/

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = check_agents.main(["--verbose"])
    report = buf.getvalue().strip()
    if code == 0:
        summary = report.splitlines()[-1].replace("AGENTS.md сходится с кодом: ", "")
        return True, "  " + summary
    return False, "\n      " + "\n      ".join(report.splitlines()[:12])


# ------------------------------------------------------------------ наборы

# Наборы, которые ловят то, что не видно в синтаксисе и расчёте: паспорт
# смысла (слова и числа символов не разошлись), права на анкеты, лимиты
# тарифа и приём оплаты. Идут секунды, поэтому запускаются по умолчанию —
# иначе расхождение живёт до ближайшего ручного прогона.
QUICK_SUITES = ["check_symbols.py", "check_auth.py", "check_limits.py",
                "check_payments.py", "check_groups.py", "check_steps.py",
                "check_payload.py", "check_list_ui.py", "check_compare.py",
                "check_export.py"]


def check_suites() -> tuple[bool, str]:
    py = VENV_PY if VENV_PY.exists() else Path(sys.executable)
    failed: list[str] = []
    for name in QUICK_SUITES:
        res = _run([str(py), f"tools/{name}"], timeout=300)
        if res.returncode != 0:
            failed.append(name)
            tail = (res.stderr or res.stdout).strip().splitlines()
            print(f"      --- {name} ---")
            print("      " + "\n      ".join(tail[-10:]))
    if failed:
        return False, "  упали: " + ", ".join(failed)
    return True, f"  наборов: {len(QUICK_SUITES)}"


# ----------------------------------------------------------------- браузер


def check_ui(suites: list[str]) -> tuple[bool, str]:
    """tools/check.py в настоящем браузере: только когда менялся интерфейс."""
    py = VENV_PY if VENV_PY.exists() else Path(sys.executable)
    if not VENV_PY.exists():
        print("      .venv не найден — запускаю системным Python "
              "(playwright может быть не установлен)")

    failed: list[str] = []
    for suite in suites:
        res = _run([str(py), "tools/check.py", suite], timeout=900)
        if res.returncode != 0:
            failed.append(suite)
            tail = (res.stderr or res.stdout).strip().splitlines()
            print(f"      --- {suite} ---")
            print("      " + "\n      ".join(tail[-12:]))
    if failed:
        return False, "  упали: " + ", ".join(failed)
    return True, f"  наборов: {len(suites)}"


# ---------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser(description="Быстрая проверка Career Lab после правки.")
    ap.add_argument(
        "--ui",
        nargs="*",
        metavar="НАБОР",
        help="дополнительно tools/check.py в браузере; без значения — tabs",
    )
    ap.add_argument(
        "--skip-suites",
        action="store_true",
        help="без наборов auth/limits/payments (когда правился только текст)",
    )
    args = ap.parse_args()

    print("Быстрые проверки (секунды):")
    ok = _stage("синтаксис", check_syntax)
    ok = _stage("карта AGENTS.md", check_map) and ok
    ok = _stage("расчёт calc.py", check_calc) and ok
    if not args.skip_suites:
        ok = _stage("наборы: символы, права, лимиты, оплата", check_suites) and ok

    if args.ui is not None:
        suites = args.ui or ["tabs"]
        print("Браузерные проверки (минута):")
        ok = _stage("интерфейс: " + ", ".join(suites), lambda: check_ui(suites)) and ok

    print("\nИтог:", "всё хорошо" if ok else "есть ошибки")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
