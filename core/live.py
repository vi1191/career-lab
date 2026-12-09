"""Снимок для панели владельца: его цифры одним запросом.

Зачем отдельный модуль, если в консоли всё уже есть. Консоль — большая
страница с графиками; её нельзя встроить в приложение, не перезагружая
интерфейс, и нельзя дёргать часто. Здесь же — маленький словарь, который
страница приложения может обновлять раз в несколько секунд, оставляя
человека на той вкладке, где он работает: и профиль виден, и что
происходит на сайте — тоже.
"""
from __future__ import annotations

import time
from datetime import date

from core import accounts, analytics, hosting, load


def _today_sets() -> dict:
    """Кто был на сайте сегодня: посещения, вкладки, тесты, регистрации."""
    today = date.today().isoformat()
    rows = [r for r in analytics.read_range(1) if r["t"][:10] == today]
    pick = lambda ev: {r["cid"] for r in rows if r["ev"] == ev}
    return {
        "visits": sum(1 for r in rows if r["ev"] == "visit"),
        "people": len(pick("visit")),
        "tabs": len(pick("tab")),
        "tests": len(pick("test")),
        "signups": len(pick("signup")),
        "buy": len(pick("buy_click")),
        "pay": len(pick("pay")),
    }


def snapshot() -> dict:
    """Показания нагрузки + счётчики дня + тариф. Без графиков и списков."""
    lm = load.snapshot()
    st = hosting.state()
    plan = hosting.plan_by_id(st.get("plan_id")) or {}
    today = _today_sets()
    # Из вердикта берём только три поля: целиком он тащит пороги тарифа и
    # описание плана, а панель обновляется каждые десять секунд.
    v = load.verdict(lm)

    return {
        "at": time.strftime("%H:%M:%S"),
        "uptime_human": lm.get("uptime_human"),
        "uptime_sec": lm.get("uptime_sec"),
        "rps": lm.get("rps"),
        "rps_peak": lm.get("rps_peak"),
        "threads": lm.get("threads"),
        "sessions": lm.get("sessions"),
        "profiles": lm.get("profiles"),
        "users": accounts.count_users(),
        "db_human": lm.get("db_human"),
        "data_human": lm.get("data_human"),
        "disk_free_human": lm.get("disk_free_human"),
        "disk_used_pct": lm.get("disk_used_pct"),
        "load1": lm.get("load1"),
        "load5": lm.get("load5"),
        "mem_used_pct": lm.get("mem_used_pct"),
        "plan": plan.get("title") or plan.get("id") or "—",
        "plan_until": hosting.next_due(st).isoformat(),
        "days_left": hosting.days_left(st),
        "today": today,
        "verdict": {"level": v["level"], "title": v["title"],
                    "reasons": v["reasons"], "attn": v["attn"]},
    }
