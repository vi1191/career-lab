"""Взрослые и дети: аналитика регистраций и оплат по отдельности.

Зачем разделять. Детские аккаунты бесплатны (школьный тариф), и в общей
цифре «зарегистрировались 20 человек» не видно главного: сколько пришло
взрослых, готовых платить, и сколько из них заплатили. Школьные классы
могут дать всплеск регистраций без единой оплаты — это не провал продаж,
но и не рост выручки, и путать одно с другим в консоли нельзя.

Взрослый — 18 лет и старше по дате рождения аккаунта; дата не задана
или кривая — считаем взрослым, как и в `accounts.needs_parent`: опечатка
не должна записывать человека в дети.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from core import accounts, billing

# Доля оплативших среди взрослых ниже этой считается поводом присмотреться.
LOW_CONVERSION = 10.0


def _bucket(rows: list[dict]) -> dict:
    today = date.today()
    today_iso = today.isoformat()
    week_ago = (today - timedelta(days=7)).isoformat()
    out = {
        "total": len(rows),
        "new_today": sum(1 for u in rows
                         if str(u.get("created_at") or "")[:10] == today_iso),
        "new_week": sum(1 for u in rows
                        if str(u.get("created_at") or "")[:10] >= week_ago),
        "paid": sum(1 for u in rows if u.get("paid")),
        "active_paid": sum(1 for u in rows if u.get("paid") and u.get("active")),
        "expired_paid": sum(1 for u in rows if u.get("paid") and not u.get("active")),
        "free": sum(1 for u in rows if not u.get("paid")),
        "school": sum(1 for u in rows if (u.get("plan") or "") == "school"),
    }
    out["conversion"] = (round(100.0 * out["paid"] / out["total"], 1)
                         if out["total"] else 0.0)
    return out


def summary(days: int = 30, users: list[dict] | None = None) -> dict:
    """Разбивка аккаунтов на взрослых и детей плюс регистрации по дням.

    users — уже прочитанный список `accounts.visitors()`: обзор всё равно
    его читает, и второй проход по базе здесь не нужен.
    """
    users = users if users is not None else accounts.visitors()
    people = [u for u in users if (u.get("role") or "user") != "owner"]
    adults = [u for u in people if not u.get("child")]
    kids = [u for u in people if u.get("child")]

    # По дням: новые взрослые, новые дети и оплаты (боевые, без тестовых —
    # комиссия и «на руки» считаются в кассе, здесь важно число продаж).
    today = date.today()
    since = (today - timedelta(days=days - 1)).isoformat()
    by_day = defaultdict(lambda: {"adults": 0, "kids": 0, "paid_count": 0,
                                  "paid_sum": 0})
    for u in adults:
        day = str(u.get("created_at") or "")[:10]
        if day >= since:
            by_day[day]["adults"] += 1
    for u in kids:
        day = str(u.get("created_at") or "")[:10]
        if day >= since:
            by_day[day]["kids"] += 1
    state = billing.latest_state(billing.read_range(days))
    for o in state.values():
        if o.get("status") != "paid" or o.get("test"):
            continue
        if str(o.get("plan") or "") not in ("adult", "family"):
            continue
        day = str(o.get("t") or "")[:10]
        if day >= since:
            by_day[day]["paid_count"] += 1
            by_day[day]["paid_sum"] += int(o.get("price") or 0)
    series = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        row = by_day.get(d) or {"adults": 0, "kids": 0, "paid_count": 0,
                                "paid_sum": 0}
        series.append({"date": d, **row})

    # Взрослые без оплаты: зарегистрировались, но ни разу не платили.
    # Именно этот список отвечает на вопрос «вдруг начнутся регистрации
    # без оплат»: видно, кто пришёл и не купил, и когда.
    unpaid = []
    for u in adults:
        if u.get("paid"):
            continue
        created = str(u.get("created_at") or "")[:10]
        try:
            days_ago = (today - date.fromisoformat(created)).days
        except ValueError:
            days_ago = 0
        unpaid.append({"email": u.get("email") or "", "name": u.get("name") or "",
                       "created_at": str(u.get("created_at") or "")[:16].replace("T", " "),
                       "days_ago": days_ago})
    unpaid.sort(key=lambda x: x["created_at"], reverse=True)

    return {
        "days": days,
        "adults": _bucket(adults),
        "kids": _bucket(kids),
        "all": _bucket(people),
        "series": series,
        "unpaid": unpaid[:100],
        "unpaid_total": len(unpaid),
    }
