"""Короткие личные выводы по слоям анкеты: матрица, небо, имя.

Один текст на два места: вкладку «Профиль» (приходит вместе с анкетой) и
выгрузку в Word (core/exporter.py). В exporter свой набор фраз держать
нельзя — документ обязан совпадать с сайтом.

Смыслы берутся из паспорта (core/symbols.py), а не пишутся здесь заново:
поменяли смысл знака или числа — вывод подтянется сам.
"""
from __future__ import annotations

from core import symbols as _symbols

_ZODIAC = _symbols.ZODIAC
_NAME_NUMBERS = _symbols.NAME_NUMBERS


def _matrix(prof: dict) -> str:
    """Что говорят главные точки матрицы: центр, комфорт, занятость."""
    mat = prof.get("matrix") or {}
    raw = mat.get("raw") or {}
    labels = mat.get("labels") or {}
    parts = []
    for key, lead in (("center", "Центр"), ("comfort", "Комфорт"),
                      ("career", "Занятость")):
        a = labels.get(key) or {}
        if not isinstance(a, dict) or not a:
            continue
        value = raw.get(key, a.get("value"))
        name = str(a.get("name") or "").strip()
        meaning = str(a.get("meaning") or "").strip()
        line = f"{lead} — {value}"
        if name:
            line += f", «{name}»"
        if meaning:
            line += f": {meaning}"
        parts.append(line)
    return ". ".join(parts) + "." if parts else ""


def _sky(prof: dict) -> str:
    """Что говорят Солнце и Луна — самые читаемые точки неба."""
    sky = prof.get("sky") or {}
    parts = []
    for key, lead in (("sun", "Солнце"), ("moon", "Луна")):
        point = sky.get(key) or {}
        sign = str(point.get("sign") or "").strip()
        if not sign:
            continue
        meaning = str((_ZODIAC.get(sign) or {}).get("meaning") or "").strip()
        line = f"{lead} в знаке {sign}"
        if meaning:
            line += f" — {meaning}"
        parts.append(line)
    return ". ".join(parts) + "." if parts else ""


def _name(prof: dict) -> str:
    """Что означает имя и его число."""
    n = prof.get("name") or {}
    et = n.get("etymology") or {}
    st = n.get("stats") or {}
    out = []
    nm = str(n.get("name") or "").strip()
    meaning = str(et.get("meaning") or "").strip()
    origin = str(et.get("origin") or "").strip()
    if nm and meaning:
        tail = f" ({origin})" if origin else ""
        out.append(f"Имя «{nm}» означает «{meaning}»{tail}.")
    total = st.get("total_r")
    if total is not None:
        item = _NAME_NUMBERS.get(total) or {}
        m = str(item.get("meaning") or "").strip()
        out.append(f"Число имени — {total}" + (f" ({m})" if m else "") + ".")
    return " ".join(out)


def build(prof: dict) -> dict:
    """Выводы по трём слоям. Пустая строка — слоя в анкете нет."""
    return {
        "matrix": _matrix(prof),
        "sky": _sky(prof),
        "name": _name(prof),
    }
