"""Покрытие ключей i18n: три локали и разметка не должны разойтись.

Зачем. Перевод интерфейса (волна 7) держится на трёх словарях
(`web/locales/ru.json`, `en.json`, `zh.json`) и на атрибутах `data-i18n`
в разметке. Если ключ есть в `ru`, но пропущен в `en` или `zh`, человек
с другим языком увидит сырой ключ или англо-русскую смесь; если ключ
убрали из разметки, а в словарях он остался — мёртвый груз. Поэтому
проверяется:

    1. все три локали содержат один и тот же набор ключей (паритет);
    2. ни одно значение не пустое (иначе перевод «есть», а текста нет);
    3. каждый ключ, используемый в `data-i18n` (HTML) или `t('…')` (JS),
       присутствует во всех трёх локалях.

Неиспользуемые ключи — не ошибка (словарь может расти вперёд разметки),
они печатаются как справка.

Запуск:
    python tools/check_i18n.py
    python tools/check_i18n.py --verbose

Код возврата 0 — покрытие сходится; 1 — есть расхождения.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LOCALES = ROOT / "web" / "locales"
LANGS = ("ru", "en", "zh")

# data-i18n="ключ" в HTML
HTML_KEY = re.compile(r'data-i18n="([^"]+)"')
# t('ключ') / i18n.t('ключ') / t("ключ") в JS
JS_KEY = re.compile(r"""\bt\(\s*['"]([A-Za-z0-9_.]+)['"]""")


def flatten(d: dict, prefix: str = "") -> dict[str, str]:
    """Вложенный словарь → плоский {ключ.в.путь: значение}."""
    out: dict[str, str] = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, key + "."))
        else:
            out[key] = v
    return out


def load_locale(lang: str, bad: list[str]) -> dict[str, str]:
    path = LOCALES / f"{lang}.json"
    if not path.exists():
        bad.append(f"локаль {lang}.json не найдена")
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        bad.append(f"{lang}.json не читается как JSON: {exc}")
        return {}
    return flatten(data)


def used_keys(bad: list[str]) -> set[str]:
    """Ключи, которые реально где-то применяются (HTML + JS)."""
    used: set[str] = set()
    for html in sorted((ROOT / "web").glob("*.html")):
        used |= set(HTML_KEY.findall(html.read_text(encoding="utf-8",
                                                 errors="replace")))
    for js in sorted((ROOT / "web").glob("*.js")):
        if js.name == "i18n.js":
            continue  # сам модуль: там t(key) — переменная, а не ключ
        used |= set(JS_KEY.findall(js.read_text(encoding="utf-8",
                                                errors="replace")))
    return used


def main(argv: list[str] | None) -> int:
    ap = argparse.ArgumentParser(description="Покрытие ключей i18n.")
    ap.add_argument("--verbose", action="store_true",
                    help="перечислить неиспользуемые ключи")
    args = ap.parse_args(argv)

    bad: list[str] = []
    tables = {lang: load_locale(lang, bad) for lang in LANGS}

    # 1. Паритет наборов ключей между локалями.
    base = LANGS[0]
    for lang in LANGS[1:]:
        missing = set(tables[base]) - set(tables[lang])
        extra = set(tables[lang]) - set(tables[base])
        for key in sorted(missing):
            bad.append(f"ключ {key} есть в {base}, но нет в {lang}")
        for key in sorted(extra):
            bad.append(f"ключ {key} есть в {lang}, но нет в {base}")

    # 2. Пустые значения.
    for lang in LANGS:
        for key, val in tables[lang].items():
            if not isinstance(val, str) or not val.strip():
                bad.append(f"{lang}: ключ {key} — пустое значение")

    # 3. Все используемые ключи есть во всех локалях.
    used = used_keys(bad)
    for key in sorted(used):
        for lang in LANGS:
            if key not in tables[lang]:
                bad.append(f"ключ {key} используется, но нет в {lang}.json")

    if bad:
        print(f"Покрытие i18n расходится ({len(bad)}):")
        for item in bad:
            print(f"  - {item}")
        return 1

    total = len(tables[base])
    unused = sorted(set(tables[base]) - used)
    if args.verbose and unused:
        print(f"Неиспользуемые ключи ({len(unused)}):")
        for key in unused:
            print(f"  - {key}")
    print(f"Покрытие i18n сходится: ключей {total}, "
          f"используется {len(used & set(tables[base]))}, "
          f"локалей {len(LANGS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))