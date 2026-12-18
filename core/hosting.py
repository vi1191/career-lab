"""Тариф хостинга и его оплата — то, что нужно помнить владельцу.

Зачем отдельный модуль: пороги перегрузки в core/load.py имеют смысл только
вместе с характеристиками машины. «6000 запросов в минуту» — много на двух
ядрах и мало на восьми. Держать эти числа в двух местах (в консоли и в
голове) значит однажды показать владельцу тревогу не про тот сервер.

Поэтому тариф — это данные: id, ядра, память, диск, цена. Меняется одной
кнопкой в консоли, а пороги пересчитываются сами.

Файл состояния: data/hosting.json. Его отсутствие — не ошибка: тариф по
умолчанию считается оплаченным в день установки, иначе консоль с первого
дня кричала бы «оплатите».
"""
from __future__ import annotations

import json
import os
import threading
from datetime import date, timedelta

from core import db, ext

FILE = os.path.join(db.DATA, "hosting.json")
_lock = threading.Lock()

# Тарифы VPS. Цены — ориентир на рынке РФ для Ubuntu-сервера без панели;
# точную сумму владелец всё равно правит в консоли, когда провайдер её
# меняет. Поле `note` — чтобы было видно, откуда взялось число.
PLANS = [
    {"id": "mini2", "title": "Мини", "cpu": 2, "ram_gb": 2, "disk_gb": 40,
     "price_rub": 990, "note": "хватает на первые 100–200 анкет"},
    {"id": "base2", "title": "Базовый", "cpu": 2, "ram_gb": 4, "disk_gb": 60,
     "price_rub": 1490, "note": "до ~500 анкет и 40 человек онлайн"},
    {"id": "std4", "title": "Стандарт", "cpu": 4, "ram_gb": 6, "disk_gb": 80,
     "price_rub": 2190, "note": "текущий тариф: до ~5 000 анкет"},
    {"id": "pro8", "title": "Про", "cpu": 8, "ram_gb": 12, "disk_gb": 160,
     "price_rub": 4390, "note": "если онлайн перевалит за 150 человек"},
    {"id": "max16", "title": "Максимум", "cpu": 8, "ram_gb": 24, "disk_gb": 320,
     "price_rub": 7990, "note": "запас на годы и на несколько сервисов"},
]
DEFAULT_PLAN = "std4"

PERIOD_MONTHS = 1


def plan_by_id(pid: str | None) -> dict:
    for p in PLANS:
        if p["id"] == pid:
            return dict(p)
    return dict(next(p for p in PLANS if p["id"] == DEFAULT_PLAN))


def _default_state() -> dict:
    # Дата установки как «дата оплаты»: консоль не должна ругаться на
    # несуществующий долг в первый же день.
    return {"plan_id": DEFAULT_PLAN,
            "price_rub": plan_by_id(DEFAULT_PLAN)["price_rub"],
            "paid_at": date.today().isoformat(),
            "period_months": PERIOD_MONTHS,
            "note": ""}


def state() -> dict:
    try:
        with open(FILE, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return _default_state()
    if not isinstance(raw, dict):
        return _default_state()
    out = _default_state()
    out.update({k: v for k, v in raw.items() if v is not None})
    return out


def save(st: dict) -> dict:
    with _lock:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        tmp = FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        os.replace(tmp, FILE)
    return st


def _add_months(d: date, months: int) -> date:
    """Дата + N месяцев. 31 января + 1 месяц = 28/29 февраля, а не 3 марта:
    иначе оплата «за февраль» уезжала бы в март."""
    y, m = divmod(d.month - 1 + months, 12)
    year = d.year + y
    month = m + 1
    day = d.day
    while True:
        try:
            return date(year, month, day)
        except ValueError:
            day -= 1


def next_due(st: dict | None = None) -> date:
    s = st or state()
    try:
        paid = date.fromisoformat(str(s.get("paid_at")))
    except (TypeError, ValueError):
        paid = date.today()
    months = int(s.get("period_months") or PERIOD_MONTHS)
    return _add_months(paid, months)


def days_left(st: dict | None = None) -> int:
    return (next_due(st) - date.today()).days


def set_plan(plan_id: str, price_rub: int | None = None) -> dict:
    """Сменить тариф. Оплата не переставляется: тариф — про мощность,
    оплата — про календарь, и смешивать их значит терять дату платежа."""
    plan = plan_by_id(plan_id)
    st = state()
    st["plan_id"] = plan["id"]
    st["price_rub"] = int(price_rub) if price_rub is not None else plan["price_rub"]
    return save(st)


def mark_paid(paid_at: str | None = None, price_rub: int | None = None) -> dict:
    st = state()
    st["paid_at"] = (paid_at or date.today().isoformat())
    if price_rub is not None:
        st["price_rub"] = int(price_rub)
    return save(st)


def compare(snap: dict | None = None) -> dict:
    """Что кабинет провайдера говорит о том, что владелец записал сам.

    Тариф и цену в консоли отмечают руками (`data/hosting.json`), а настоящее
    имя тарифа, его цена и баланс живут в кабинете Beget. Расхождение — не
    ошибка, а повод сверить: консоль показывает обе цифры и говорит, где они
    разошлись. Снимок берётся из кэша фонового потока, сеть здесь не ходится.
    """
    doc = ext.read("beget")
    data = doc.get("data") if doc.get("ok") is not False else None
    if not isinstance(data, dict) or not data:
        return {"ok": False, "matched": None,
                "note": "кабинет ещё не снят или не настроен"}

    st = state()
    plan = plan_by_id(st.get("plan_id"))
    mine = int(st.get("price_rub") or plan["price_rub"])
    theirs = data.get("price_month")
    theirs = None if theirs is None else int(round(float(theirs)))
    diff = None if theirs is None else theirs - mine

    out = {
        "ok": True,
        "fetched_at": doc.get("fetched_at") or "",
        "stale": bool(doc.get("stale")),
        "balance": data.get("balance"),
        "plan_name": data.get("plan_name") or "",
        "price_month": theirs,
        "price_year": data.get("price_year"),
        "price_diff": diff,
        "matched": None if diff is None else diff == 0,
        "disk_percent": data.get("disk_percent"),
        "load": data.get("load"),
        "server": data.get("server") or "",
        # Дата отключения у провайдера своя: она честнее записанной вручную,
        # поэтому отдаём её отдельно и используем как более ранний предел.
        "days_to_block": data.get("days_to_block"),
    }
    # Расхождение цены — то, что владельцу нужно увидеть первым: значит либо
    # тариф сменился в кабинете, либо запись в консоли устарела.
    if diff is None:
        out["note"] = ""
    elif diff == 0:
        out["note"] = "Цена в кабинете совпадает с записанной."
    elif diff > 0:
        out["note"] = (f"В кабинете дороже на {diff} ₽ — обновите цену в блоке "
                       f"«Сервер и оплата», иначе тревога о просрочке врёт.")
    else:
        out["note"] = (f"В кабинете дешевле на {-diff} ₽ — проверьте, не сменился "
                       f"ли тариф.")
    return out


def summary() -> dict:
    """Всё для блока оплаты в консоли: тариф, цена, дата, сколько осталось."""
    st = state()
    plan = plan_by_id(st.get("plan_id"))
    due = next_due(st)
    left = (due - date.today()).days
    price = int(st.get("price_rub") or plan["price_rub"])
    year_full = price * 12
    # Скидка за год вперёд: типичная практика провайдеров — два месяца в
    # подарок. Число показывает ВЫИГРЫШ, а не стоимость: перепутать их в
    # консоли значит решить, что год стоит дешевле месяца.
    year_discount = price * 2

    if left < 0:
        level, hint = "bad", (f"Оплата просрочена на {-left} дн. Провайдер может "
                              f"выключить сервер — сайт перестанет открываться.")
    elif left <= 3:
        level, hint = "bad", f"Оплатить в ближайшие {left} дн., иначе сервер выключат."
    elif left <= 10:
        level, hint = "warn", f"Скоро списание: осталось {left} дн."
    else:
        level, hint = "ok", f"Оплачено до {due.strftime('%d.%m.%Y')}."

    provider = compare()
    # Кабинет провайдера знает срок отключения сам, и он бывает раньше
    # записанной даты (например, оплата ушла в прошлый месяц, а отметку
    # забыли). Тогда тревога поднимается по более раннему сроку: пропустить
    # отключение дороже, чем перестраховаться.
    block = provider.get("days_to_block")
    if isinstance(block, int) and block < left:
        if level == "ok":
            level = "warn" if block > 10 else "bad"
        hint = (f"{hint} Провайдер отключит сервер через {block} дн.")

    return {
        "plan": plan,
        "plans": [dict(p) for p in PLANS],
        "price_rub": price,
        "year_full_rub": year_full,
        "year_discount_rub": year_discount,
        "paid_at": st.get("paid_at"),
        "period_months": int(st.get("period_months") or PERIOD_MONTHS),
        "next_due": due.isoformat(),
        "next_due_human": due.strftime("%d.%m.%Y"),
        "days_left": left,
        "level": level,
        "hint": hint,
        "note": st.get("note") or "",
        # Что о сервере говорит сам провайдер (кабинет Beget). Пусто, если
        # кабинет не настроен или снимок ещё не снят: блок тогда просто не
        # показывается, а тревога о просрочке считается по записанной дате.
        "provider": provider,
    }
