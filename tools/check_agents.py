"""Сверка `AGENTS.md` с кодом: карта не должна врать.

Зачем. `AGENTS.md` — входная точка для ассистента: он открывает файл сразу
по имени функции из карты. Переименовали `renderMatrix` → `paintMatrix`, и
карта молча начинает указывать в пустоту: правка уходит не туда, а ошибка
вылезает только глазами. Эта проверка читает таблицы карты и убеждается, что
каждое имя в них действительно есть в названном файле, а каждый путь — на
диске.

Проверяется:
    1. «Ключевые функции» — модуль из первой колонки, имена из второй;
    2. «Индекс JS-файлов» — имена против `web/app.js` / `web/cosmos.js`
       (файл берётся из заголовка над таблицей);
    3. «Куда смотреть (якоря)» — имена в скобках против файла из той же строки;
    4. все упомянутые в карте пути (`core/*.py`, `web/*.js`, …) существуют;
    5. каждая функция из `web/*.js` упомянута в карте (карта — полный индекс
       интерфейса) и каждая функция, добавленная последним коммитом в
       `core/*.py` или `app.py`, тоже.

Запуск:
    python tools/check_agents.py
    python tools/check_agents.py --verbose

Код возврата 0 — карта сходится с кодом; 1 — есть расхождения.
Запускается из `tools/smoke.py` вместе с остальными быстрыми проверками.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MAP = ROOT / "AGENTS.md"

SEC_ENTRY = "## Ключевые функции"
SEC_JS = "## Индекс JS-файлов"
SEC_ANCHORS = "## Куда смотреть"

TICK = re.compile(r"`([^`]+)`")
HEADING_FILE = re.compile(r"`((?:web|core|tools|deploy)/[^`]+\.(?:js|py|css|html))`")
# Путь, который обязан существовать: без глобов, шаблонов и абсолютных адресов.
PATH_LIKE = re.compile(r"^(?:core|web|tools|deploy|data)/[\w./-]+\.(?:py|js|css|html|json|sh|md|bat)$")
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _sections(text: str) -> dict[str, list[str]]:
    """Разбить файл на разделы по заголовкам `## ...`."""
    out: dict[str, list[str]] = {}
    current = ""
    for line in text.splitlines():
        if line.startswith("## "):
            current = line.strip()
            out[current] = []
        elif current:
            out[current].append(line)
    return out


def _section(sec: dict[str, list[str]], prefix: str) -> list[str]:
    """Раздел по началу заголовка: «## Ключевые функции (точки входа)»."""
    for title, lines in sec.items():
        if title.startswith(prefix):
            return lines
    return []


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _is_header(cells: list[str]) -> bool:
    return bool(cells) and set(cells[0]) <= set("-: ")


def _declared(path: Path, name: str) -> bool:
    """Есть ли `name` в файле как объявление, а не случайное слово.

    Ищем `def name`, `class name`, `function name`, `name =`, `name:` и
    импорт этого имени — этого хватает и для функций, и для констант вроде
    `PAGES` или `CITIES`, не давая ложных срабатываний на прозе.
    """
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    patterns = [
        rf"\bdef\s+{name}\b",
        rf"\bclass\s+{name}\b",
        rf"\bfunction\s+{name}\b",
        rf"\b{name}\s*=(?!=)",
        rf"\b{name}\s*:",
        rf"\bimport\b[^\n]*\b{name}\b",
        rf"\b{name}\b\s*,",
    ]
    return any(re.search(p, text) for p in patterns)


JS_FN = re.compile(r"^(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)", re.M)


def check_js_complete(text: str, bad: list[str]) -> int:
    """Обратная проверка: функция в `web/*.js` обязана быть в карте.

    Прямые проверки выше ловят только обратное — «карта обещала, кода нет».
    Но карта гниёт иначе: добавили `loadPlans` в `app.js`, не вписали в
    таблицу, и в следующий раз функция ищется grep'ом с нуля. Здесь карта
    трактуется как полный индекс скриптов интерфейса: каждая функция
    верхнего уровня обязана быть упомянута.
    """
    seen = 0
    for path in sorted((ROOT / "web").glob("*.js")):
        names = sorted(set(JS_FN.findall(path.read_text(encoding="utf-8",
                                                       errors="replace"))))
        for name in names:
            if name.startswith("_"):
                continue
            seen += 1
            if not re.search(rf"`{re.escape(name)}`", text):
                bad.append(f"функция {name} есть в {path.name}, но её нет в карте")
    return seen


def check_new_python(text: str, bad: list[str]) -> int:
    """Функции, добавленные последним коммитом, обязаны быть в карте.

    Полный индекс `core/` не держим: там ~190 публичных функций, и список
    из них сделал бы карту нечитаемой. Держим то, что задевает карту —
    то, что добавили прямо сейчас: это и есть момент, когда о новой точке
    входа забывают.
    """
    diff = _git_diff("HEAD~1", "HEAD", "--", "core", "app.py")
    if diff is None:
        return 0
    seen = 0
    # [ \t]*, а не \s*: \s* переходит через перевод строки, и пустая
    # добавленная строка «+» перед контекстной « def …» делала старую
    # функцию новой (ложный провал на сервере).
    for name in sorted(set(re.findall(r"^\+[ \t]*def[ \t]+([A-Za-z_]\w*)", diff, re.M))):
        if name.startswith("_"):
            continue
        seen += 1
        if not re.search(rf"`{re.escape(name)}`", text):
            bad.append(f"новая функция {name} добавлена в код, но её нет в карте")
    return seen


def _git_diff(*args: str) -> str | None:
    """Вывод `git diff`, или None — если git недоступен (архив, сервер без истории)."""
    import subprocess

    try:
        proc = subprocess.run(["git", "-C", str(ROOT), "diff", *args],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def check_entry_points(sec: dict[str, list[str]], bad: list[str]) -> int:
    """Таблица «модуль → функции»."""
    seen = 0
    for line in _section(sec, SEC_ENTRY):
        if not line.startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) < 2 or _is_header(cells):
            continue
        m = TICK.search(cells[0])
        if not m:
            continue
        path = ROOT / m.group(1)
        if not path.exists():
            bad.append(f"«Ключевые функции»: файла {m.group(1)} нет")
            continue
        for name in TICK.findall(cells[1]):
            if not IDENT.fullmatch(name):
                continue  # это не имя, а пояснение
            seen += 1
            if not _declared(path, name):
                bad.append(f"«Ключевые функции»: {name} нет в {m.group(1)}")
    return seen


def check_js_index(sec: dict[str, list[str]], bad: list[str]) -> int:
    """Таблицы «область → функции»; файл берётся из заголовка над таблицей."""
    seen = 0
    target: Path | None = None
    for line in _section(sec, SEC_JS):
        h = HEADING_FILE.search(line)
        if h:
            target = ROOT / h.group(1)
            if not target.exists():
                bad.append(f"«Индекс JS»: файла {h.group(1)} нет")
                target = None
            continue
        if not line.startswith("|") or target is None:
            continue
        cells = _cells(line)
        if len(cells) < 2 or _is_header(cells):
            continue
        for name in TICK.findall(cells[1]):
            if not IDENT.fullmatch(name):
                continue
            seen += 1
            if not _declared(target, name):
                bad.append(f"«Индекс JS»: {name} нет в {target.name}")
    return seen


def check_anchors(sec: dict[str, list[str]], bad: list[str]) -> int:
    """«Что меняем → файлы»: имена в скобках проверяются против файла строки."""
    seen = 0
    for line in _section(sec, SEC_ANCHORS):
        if not line.startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) < 2 or _is_header(cells):
            continue
        m = HEADING_FILE.search(cells[1])
        if not m:
            continue
        path = ROOT / m.group(1)
        if not path.exists():
            bad.append(f"«Якоря»: файла {m.group(1)} нет")
            continue
        for group in re.findall(r"\(([^)]*)\)", cells[1]):
            for name in TICK.findall(group):
                if not IDENT.fullmatch(name):
                    continue
                seen += 1
                if not _declared(path, name):
                    bad.append(f"«Якоря»: {name} нет в {m.group(1)}")
    return seen


def _prose_lines(text: str) -> list[str]:
    """Строки вне блоков ``` … ```: внутри них — команды, а не карта."""
    out: list[str] = []
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            out.append(line)
    return out


def check_paths(text: str, bad: list[str]) -> int:
    """Каждый упомянутый в карте путь существует на диске."""
    seen = 0
    for line in _prose_lines(text):
        for token in TICK.findall(line):
            if not PATH_LIKE.match(token):
                continue
            seen += 1
            if not (ROOT / token).exists():
                bad.append(f"путь {token} из карты не существует")
    return seen


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Сверка AGENTS.md с кодом.")
    ap.add_argument("--verbose", action="store_true", help="перечислить, что проверено")
    args = ap.parse_args(argv)

    if not MAP.exists():
        print("AGENTS.md не найден — карты проекта нет")
        return 1
    text = MAP.read_text(encoding="utf-8")
    sec = _sections(text)
    bad: list[str] = []

    names = check_entry_points(sec, bad)
    names += check_js_index(sec, bad)
    names += check_anchors(sec, bad)
    names += check_js_complete(text, bad)
    names += check_new_python(text, bad)
    paths = check_paths(text, bad)

    if bad:
        print(f"Карта AGENTS.md расходится с кодом ({len(bad)}):")
        for item in bad:
            print(f"  - {item}")
        print("\nПоправьте AGENTS.md: имя переименовано или файл переехал.")
        return 1

    if args.verbose:
        print(f"Проверено имён: {names}, путей: {paths}")
    print(f"AGENTS.md сходится с кодом: имён {names}, путей {paths}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
