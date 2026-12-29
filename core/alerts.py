"""Тревоги владельца: что требует внимания прямо сейчас.

Зачем отдельно от статистики. Статистика отвечает «сколько людей зашло»,
а здесь — «что сломается, если не сделать сегодня»: кончится оплата
сервера, протухнет резервная копия, перестанут уходить письма.

Своего файла состояния нет: каждая тревога считается по уже собранным
данным (hosting, load, backup, billing, accounts, audit, mailer, payments)
и исчезает сама, как только причина устранена. Поэтому показать её в
консоли можно в любой момент, без «прочитано / не прочитано».
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from core import (accounts, analytics, audit, backup, beget, billing, ext,
                  hosting, load, mailer, payments)
from core import audience

# Пороги. Вынесены сюда, чтобы их было видно рядом с правилом, а не искать
# по коду при жалобе «почему нет тревоги».
BACKUP_WARN_HOURS = 30      # автокопия раз в сутки; 30 ч — уже опоздание
BACKUP_BAD_HOURS = 72
EXPIRING_DAYS = 7           # «скоро закончится» — как окно напоминания о продлении
ABANDONED_HOURS = 24        # заказ, начатый и не оплаченный за сутки
FAILS_WARN = 3              # столько неудачных входов в консоль за сутки — уже шум

_ORDER = {"bad": 0, "warn": 1, "info": 2}


def _item(key: str, level: str, title: str, text: str) -> dict:
    return {"key": key, "level": level, "title": title, "text": text}


def _parse(iso: str) -> datetime | None:
    try:
        return datetime.strptime(str(iso)[:19], "%Y-%m-%dT%H:%M:%S")
    except (TypeError, ValueError):
        return None


def _left(until: str) -> int | None:
    try:
        return (date.fromisoformat(str(until)[:10]) - date.today()).days
    except ValueError:
        return None


# ------------------------------------------------------------- списки людей

def expiring(days: int = EXPIRING_DAYS, users: list[dict] | None = None) -> list[dict]:
    """Оплаченные аккаунты, у которых срок кончается в ближайшие N дней."""
    out = []
    for u in (users if users is not None else accounts.visitors()):
        if (u.get("role") or "user") == "owner" or not u.get("paid"):
            continue
        left = _left(u.get("plan_until") or "")
        if left is not None and 0 <= left <= days:
            out.append({
                "email": u["email"], "name": u.get("name") or "",
                "plan": u.get("plan") or "", "plan_name": u.get("plan_name") or "",
                "plan_until": u.get("plan_until") or "", "days_left": left,
            })
    out.sort(key=lambda x: x["days_left"])
    return out


# -------------------------------------------------------------- заказы

def abandoned(hours: int = ABANDONED_HOURS, days: int = 30) -> list[dict]:
    """Заказы, начатые и не оплаченные: человек ушёл, не дойдя до банка.

    Только старше `hours`: свежий заказ — это тот, кто прямо сейчас платит,
    и показывать его в «брошенных» значило бы пугать владельца зря.
    """
    cut = datetime.now() - timedelta(hours=hours)
    state = billing.latest_state(billing.read_range(days))
    out = []
    for o in state.values():
        if o.get("status") != "created":
            continue
        made = _parse(o.get("t") or "")
        if not made or made > cut:
            continue
        if int(o.get("price") or 0) <= 0:
            continue
        plan = str(o.get("plan") or "")
        out.append({
            "order": o.get("order") or "",
            "t": o.get("t") or "",
            "email": o.get("email") or "",
            "plan": plan,
            "plan_name": billing.PLANS.get(plan, {}).get("name", plan),
            "price": int(o.get("price") or 0),
            "payment": o.get("payment") or "",
        })
    out.sort(key=lambda x: x["t"], reverse=True)
    return out


# -------------------------------------------------------------- тревоги

def alerts(users: list[dict] | None = None) -> list[dict]:
    """Список тревог, самые тяжёлые сверху. Пусто — всё в порядке.

    users — уже прочитанный список аккаунтов, если вызывающий его всё равно
    читает: обзор собирает деньги и людей одним ответом, и три прохода по
    таблице пользователей там не нужны.
    """
    out: list[dict] = []
    people = users if users is not None else accounts.visitors()

    # 1. Оплата сервера — единственное, что выключает сайт целиком.
    h = hosting.summary()
    left = int(h.get("days_left") or 0)
    if left < 0:
        out.append(_item("hosting", "bad", "Сервер не оплачен",
                         f"Просрочено на {-left} дн. Провайдер может выключить "
                         f"машину — сайт перестанет открываться."))
    elif left <= 3:
        out.append(_item("hosting", "bad", "Сервер скоро отключат",
                         f"До оплаты {left} дн. Внесите платёж сегодня."))
    elif left <= 10:
        out.append(_item("hosting", "warn", "Скоро оплата сервера",
                         f"Осталось {left} дн. до следующего платежа "
                         f"({h.get('next_due_human')})."))

    # 2. Сервер не справляется (нагрузка, память, диск).
    v = load.verdict()
    if v.get("level") in ("warn", "bad"):
        text = "; ".join(v.get("reasons") or []) or v.get("title") or ""
        hint = " ".join(v.get("attn") or [])
        out.append(_item("load", v["level"], v.get("title") or "Нагрузка",
                         (text + (" " + hint if hint else "")).strip()))

    # 3. Резервная копия: молча сломавшийся планировщик опаснее всего.
    last = backup.last_backup()
    snap = load.snapshot()
    if last:
        when = _parse(last.get("iso") or "")
        age_h = (datetime.now() - when).total_seconds() / 3600 if when else 0
        if age_h > BACKUP_BAD_HOURS:
            out.append(_item("backup", "bad", "Резервная копия устарела",
                             f"Последняя копия — {last.get('when')} "
                             f"({int(age_h)} ч назад). Автокопия не работает."))
        elif age_h > BACKUP_WARN_HOURS:
            out.append(_item("backup", "warn", "Давно не было копии",
                             f"Последняя копия — {last.get('when')} "
                             f"({int(age_h)} ч назад)."))
    elif int(snap.get("uptime_sec") or 0) > 3600:
        out.append(_item("backup", "warn", "Резервных копий нет",
                         "Сервер работает больше часа, а копий так и нет — "
                         "проверьте, что папка backups доступна на запись."))

    # 4. Почта и касса: без них человек не активирует аккаунт и не заплатит.
    if not mailer.configured():
        out.append(_item("mail", "warn", "Письма не отправляются",
                         "SMTP не настроен: коды подтверждения и ссылки "
                         "сброса не уходят, а пишутся в файл."))
    if not payments.configured():
        out.append(_item("payments", "warn", "Оплата картой не подключена",
                         "ЮKassa не настроена: заказы создаются, но доступ "
                         "выдаётся только вручную из консоли."))

    # 5. Тарифы на исходе и уже истёкшие.
    soon = expiring(EXPIRING_DAYS, people)
    if soon:
        out.append(_item("expiring", "info",
                         f"Скоро закончится тариф: {len(soon)}",
                         "Напоминание о продлении уходит само за 7 дней. "
                         "Список — на вкладке «Обзор»."))
    gone = sum(1 for u in people
               if u.get("paid") and not u.get("active")
               and (u.get("role") or "user") != "owner")
    if gone:
        out.append(_item("expired", "info", f"Тариф истёк: {gone}",
                         "Эти аккаунты закрыты. Можно написать им или "
                         "выдать тариф вручную."))

    # 6. Брошенные заказы.
    lost = abandoned()
    if lost:
        out.append(_item("abandoned", "info",
                         f"Не оплачено заказов: {len(lost)}",
                         "Человек нажал «купить», но до банка не дошёл. "
                         "Заказ можно перепроверить в ЮKassa — вдруг оплата "
                         "прошла без уведомления."))

    # 7. Взрослые регистрируются, но не платят — самый важный сигнал после
    # технических: сайт работает, люди приходят, а продаж нет.
    aud = audience.summary(EXPIRING_DAYS, people)
    a = aud["adults"]
    if a["new_week"] >= 3 and a["conversion"] < audience.LOW_CONVERSION:
        out.append(_item("no_sales", "warn",
                         "Взрослые приходят, но не платят",
                         f"За неделю взрослых: {a['new_week']}, из них платят "
                         f"{a['paid']} (конверсия {a['conversion']}%). "
                         "Стоит проверить цены, экран «Тарифы» и текст оферты."))
    elif a["new_week"] and not a["paid"]:
        out.append(_item("no_sales", "info",
                         "Новые взрослые без оплат",
                         f"За неделю взрослых: {a['new_week']}, оплат пока нет. "
                         "Для первых дней это нормально."))

    # 8. Неудачные попытки входа в консоль.
    day_ago = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
    fails = sum(1 for r in audit.recent(200)
                if r.get("act") == "admin_login_fail"
                and str(r.get("t") or "") >= day_ago)
    if fails >= FAILS_WARN:
        out.append(_item("login_fail", "warn",
                         f"Неудачных входов в консоль: {fails}",
                         "Кто-то подбирает пароль. Если это не вы — "
                         "смените пароль консоли."))

    out.sort(key=lambda a: _ORDER.get(a["level"], 9))
    return out


# -------------------------------------------------------------- лента

EVENT_NAMES = {
    "visit": "заход на сайт", "tab": "открыл вкладку", "test": "прошёл тест",
    "buy_click": "нажал «купить»", "pay": "оплата", "signup": "регистрация",
    "export": "скачал документ",
}


def feed(limit: int = 40) -> list[dict]:
    """Последние события сайта, свежие сверху. Только анонимные метки."""
    from core import analytics
    rows = analytics.read_range(2)
    rows.sort(key=lambda r: r.get("t", ""), reverse=True)
    out = []
    for r in rows[:limit]:
        out.append({"t": r.get("t") or "", "ev": r.get("ev") or "",
                    "name": EVENT_NAMES.get(r.get("ev") or "",
                                            r.get("ev") or ""),
                    "src": r.get("src") or "", "dev": r.get("dev") or "",
                    "tab": r.get("tab") or ""})
    return out


# -------------------------------------------------------------- сводка

def _external(name: str, configured: bool, fields=None) -> dict:
    """Снимок внешнего кабинета для обзора: как /api/admin/<имя>, но без
    списка платежей — на первом экране нужна сводка, а не таблица.

    Обзор собирает экран одним ответом, и раньше консоль дёргала
    /api/admin/beget и /api/admin/payments отдельно: два лишних запроса
    на каждый заход. Здесь — те же файлы кэша фонового потока, без сети.
    """
    doc = ext.read(name)
    data = doc.get("data") if configured else None
    out = {
        "configured": configured,
        "ok": doc.get("ok") is not False,
        "fetched_at": doc.get("fetched_at") or "",
        "stale": bool(doc.get("stale")),
        "error": doc.get("error") or "",
        "summary": (data or {}).get("summary") or {},
    }
    if fields is not None:
        out["data"] = {k: (data or {}).get(k) for k in fields}
    return out


def overview(days: int = 30) -> dict:
    """Всё для первого экрана одним ответом."""
    today = date.today().isoformat()
    day = billing.revenue(1)
    rev = billing.revenue(days)
    people = [u for u in accounts.visitors()
              if (u.get("role") or "user") != "owner"]
    active_paid = sum(1 for u in people if u.get("paid") and u.get("active"))
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    new_today = sum(1 for u in people if str(u.get("created_at") or "")[:10] == today)
    new_week = sum(1 for u in people if str(u.get("created_at") or "")[:10] >= week_ago)
    h = hosting.summary()
    last = backup.last_backup()
    v = load.verdict()

    return {
        "at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "days": days,
        "alerts": alerts(people),
        "feed": feed(40),
        "expiring": expiring(EXPIRING_DAYS, people),
        "abandoned": abandoned()[:30],
        # Посещаемость за период: на первом экране строки «заходов сегодня»
        # и «вернулись». Раньше их рисовали из отдельного /api/admin/stats —
        # второй проход по журналу на каждый заход в консоль.
        "traffic": analytics.summary(days).get("totals") or {},
        "money": {
            "today": int(day.get("sum") or 0),
            "today_count": int(day.get("paid_count") or 0),
            "month": int(rev.get("sum") or 0),
            "month_count": int(rev.get("paid_count") or 0),
            "fee": int(rev.get("fee") or 0),
            "net": int(rev.get("net") or 0),
            "fee_rate": rev.get("fee_rate") or 0,
            "test_count": int(rev.get("test_count") or 0),
            "test_sum": int(rev.get("test_sum") or 0),
        },
        "people": {
            "total": len(people), "active_paid": active_paid,
            "new_today": new_today, "new_week": new_week,
        },
        "audience": audience.summary(days, people),
        "hosting": {
            "plan": (h.get("plan") or {}).get("title") or "",
            "price_rub": int(h.get("price_rub") or 0),
            "days_left": int(h.get("days_left") or 0),
            "next_due_human": h.get("next_due_human") or "",
            "level": h.get("level") or "ok",
        },
        "beget": _external("beget", beget.configured(),
                           fields=("plan_name", "price_month", "balance",
                                   "days_to_block", "disk_percent", "load",
                                   "server")),
        "payments": _external("yookassa", payments.configured()),
        "backup": ({"when": last.get("when"), "size_human": last.get("size_human"),
                    "file": last.get("file"),
                    "count": len(backup.list_backups())} if last else None),
        "load": {"level": v.get("level") or "ok", "title": v.get("title") or ""},
    }
