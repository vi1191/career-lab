"""Тарифы и учёт продаж.

Заказы пишутся в тот же журнал, что и статистика: одна строка — одно
событие, append-only. Так две параллельные оплаты не затирают друг друга.

    data/orders/orders-2026-12.jsonl

    {"t": "...", "order": "o_...", "plan": "adult", "amount": 1490,
     "status": "paid", "cid": "...", "email": "...", "provider": "yookassa"}

Доступ выдаётся только по статусу paid, и менять его может только сервер
после вебхука от платёжной системы. Страница возврата платёжки ничего не
решает: её клиент может открыть сам.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(os.path.dirname(HERE), "data")
ORDERS = os.path.join(DATA, "orders")

_LOCK = threading.Lock()

# Тарифы. Цена в рублях, одна цифра — и в кассе, и на экране, и в отчёте.
# «Класс» (до 30 учеников за 9 900 ₽) убран: сводки по классу в приложении
# нет, а школьный доступ и так бесплатный — продавать было нечего.
PLANS = {
    "school": {"name": "Школьный", "price": 0,
               "note": "тесты и портрет без ограничений для одного школьника"},
    "adult": {"name": "Взрослый", "price": 1490,
              "note": "полный разбор, профессии, прогноз, экспорт"},
    "family": {"name": "Семейный", "price": 2490,
               "note": "до десяти человек, разбор совместимости"},
}

STATUSES = {"created", "paid", "failed", "refunded"}

RE_ORDER = re.compile(r"^o_[a-z0-9]{10,20}$")


def price(plan: str) -> int:
    return int(PLANS.get(plan, {}).get("price", 0))


def new_order_id() -> str:
    return "o_" + secrets.token_hex(6)


def _month_path(when: datetime | None = None) -> str:
    when = when or datetime.now()
    return os.path.join(ORDERS, f"orders-{when:%Y-%m}.jsonl")


def _append(row: dict, when: datetime | None = None):
    os.makedirs(ORDERS, exist_ok=True)
    path = _month_path(when)
    data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
    with _LOCK:
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        flags |= getattr(os, "O_BINARY", 0)
        fd = os.open(path, flags, 0o644)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)


def create(plan: str, cid: str = "", email: str = "") -> dict:
    """Завести заказ. Статус created — доступ ещё не выдан."""
    if plan not in PLANS:
        raise ValueError(f"нет такого тарифа: {plan}")
    row = {"t": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
           "order": new_order_id(), "plan": plan, "price": price(plan),
           "status": "created"}
    if cid:
        row["cid"] = cid
    if email:
        row["email"] = str(email)[:80]
    _append(row)
    return row


def mark_paid(order_id: str, provider: str = "", receipt: str = "") -> bool:
    """Пометить заказ оплаченным. Вызывать только из обработчика вебхука."""
    if not RE_ORDER.match(order_id or ""):
        return False
    row = {"t": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
           "order": order_id, "status": "paid"}
    if provider:
        row["provider"] = str(provider)[:20]
    if receipt:
        row["receipt"] = str(receipt)[:60]
    _append(row)
    return True


# ------------------------------------------------------------------ чтение

def _read_month(year: int, month: int) -> list[dict]:
    path = os.path.join(ORDERS, f"orders-{year:04d}-{month:02d}.jsonl")
    if not os.path.isfile(path):
        return []
    rows = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("order"):
                    rows.append(row)
    except OSError:
        return []
    return rows


def read_range(days: int = 90) -> list[dict]:
    today = date.today()
    first = today - timedelta(days=days - 1)
    rows = []
    year, month = first.year, first.month
    while (year, month) <= (today.year, today.month):
        rows.extend(_read_month(year, month))
        month += 1
        if month > 12:
            month, year = 1, year + 1
    return rows


def latest_state(rows: list[dict]) -> dict[str, dict]:
    """Последнее состояние каждого заказа: журнал говорит только «что было»."""
    state: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: r.get("t", "")):
        oid = r["order"]
        cur = state.setdefault(oid, dict(r))
        cur.update({k: v for k, v in r.items() if k != "t"})
    return state


def revenue(days: int = 30) -> dict:
    """Кассовая сводка для консоли."""
    state = latest_state(read_range(days))
    paid = [o for o in state.values() if o.get("status") == "paid"]
    created = [o for o in state.values() if o.get("status") == "created"]

    money = sum(int(o.get("price") or 0) for o in paid)
    by_plan = defaultdict(lambda: {"count": 0, "sum": 0})
    for o in paid:
        plan = o.get("plan") or "?"
        by_plan[plan]["count"] += 1
        by_plan[plan]["sum"] += int(o.get("price") or 0)

    by_day = defaultdict(int)
    for o in paid:
        by_day[o.get("t", "")[:10]] += int(o.get("price") or 0)

    today = date.today()
    series = [{"date": (today - timedelta(days=i)).isoformat(),
               "sum": by_day.get((today - timedelta(days=i)).isoformat(), 0)}
              for i in range(days - 1, -1, -1)]

    orders_list = sorted(paid, key=lambda o: o.get("t", ""), reverse=True)[:100]

    return {
        "days": days,
        "paid_count": len(paid),
        "sum": money,
        "avg": int(money / len(paid)) if paid else 0,
        "unpaid_count": len(created),
        "by_plan": [{"plan": k, "name": PLANS.get(k, {}).get("name", k),
                     "count": v["count"], "sum": v["sum"]}
                    for k, v in sorted(by_plan.items(),
                                       key=lambda kv: -kv[1]["sum"])],
        "series": series,
        "orders": orders_list,
        "plans": [{"id": k, **v} for k, v in PLANS.items()],
    }
