"""Сводная таблица посетителей для консоли владельца.

Объединяет три источника:
  * аккаунты (таблица users) — почта, тариф, оплата, дата рождения;
  * события аналитики (data/analytics/*.jsonl) — визиты по дням, клики,
    вкладки, источники, устройства, IP и User-Agent;
  * заказы (data/orders/*.jsonl) — сколько и когда заплатил.

Один ряд — один посетитель. Зарегистрированный человек собирается по
аккаунту (события его cookie связываются через uid из события), гость —
по номеру в cookie (cid). Боты и ИИ-краулеры помечаются по User-Agent:
человеком считается только браузер, а не сканер.

Персональные данные (IP, почта) отдаются только этому модулю и только
в консоль владельца — в открытом API их нет.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime

from core import accounts, analytics, billing

# Кого считать «настоящей статистикой»: зарегистрированные люди разных
# возрастов и гости-люди. Боты, ИИ и скрипты (проверки деплоя, мониторинг)
# в неё не входят — они видны по отдельным фильтрам и в счётчики людей
# не попадают.
HUMAN_KINDS = ("child", "teen", "adult", "unknown_age", "human")

# Подписи для колонки «тип». Ключи короткие — их понимает и интерфейс.
KIND_LABELS = {
    "child": "ребёнок (до 14)",
    "teen": "подросток (14–18)",
    "adult": "взрослый",
    "unknown_age": "человек (возраст не указан)",
    "human": "человек (гость)",
    "bot": "бот",
    "ai": "ИИ-бот",
    "scanner": "сканер",
    "other": "неизвестно",
}

# Сканер, который ходит под разными User-Agent, — всё равно не человек.
# Признаки собраны на живых данных консоли: Censys, мониторинг хостинга
# Beget, один сканер с одной /24 под шестью разными Android-версиями,
# «iPhone OS 13_2_3» из 2019 года у трёх разных адресов.
_RE_SCANNER = re.compile(
    r"(censys|zgrab|nmap|nikto|masscan|sqlmap|nessus|acunetix|shodan|"
    r"binaryedge|onyphe|leakix|c99|morado|deckris|research-scanner|"
    r"internet-scanner|uptimecheck|beget-status|scrapy|python-requests|"
    r"go-http-client|curl|wget|httpie|postman|insomnia|node-fetch|"
    r"powershell|winhttp|axios|undici|reqwest|aiohttp|httpx/|libwww|"
    r"httpclient|java/|okhttp|phantomjs|selenium|headlesschrome)", re.I)

# Версии iOS и Android, которых в 2026 году не бывает у живого человека:
# сканеры берут готовые старые строки из справочника.
_RE_OLD_OS = re.compile(
    r"(iphone os (?:[0-9]|1[0-5])[_ ]|ipad;?[) ]*os (?:[0-9]|1[0-5])[_ ]|"
    r"android (?:[1-6][.;)]|7\.[01]))", re.I)

# Сколько разных User-Agent с одного /24 выдаёт «человека» — это сканер.
_UA_PER_NET_MAX = 3


def _empty_stats() -> dict:
    """Накопитель событий одного cid."""
    return {
        "visits": 0, "visits_today": 0, "clicks": 0,
        "events": Counter(), "dates": set(), "daily": Counter(),
        "sources": Counter(), "devices": Counter(), "tabs": Counter(),
        "click_targets": Counter(), "paths": Counter(),
        "ips": [], "ua": "", "uid": "", "first": "", "last": "",
        "last_cid": "",
    }


def _collect(events: list[dict], today_iso: str) -> dict[str, dict]:
    """Собрать события по cid. Журнал читается хронологически."""
    stats: dict[str, dict] = {}
    for row in events:
        cid = row.get("cid") or ""
        if not cid:
            continue
        s = stats.setdefault(cid, _empty_stats())
        t = row.get("t") or ""
        ev = row.get("ev") or ""
        s["events"][ev] += 1
        if t:
            if not s["first"] or t < s["first"]:
                s["first"] = t
            if t > s["last"]:
                s["last"] = t
                s["last_cid"] = cid
        day = t[:10]
        if ev == "visit":
            s["visits"] += 1
            if day:
                s["dates"].add(day)
                s["daily"][day] += 1
                if day == today_iso:
                    s["visits_today"] += 1
            if row.get("src"):
                s["sources"][row["src"]] += 1
            if row.get("dev"):
                s["devices"][row["dev"]] += 1
        ip = row.get("ip")
        if ip and (not s["ips"] or s["ips"][-1] != ip):
            s["ips"].append(ip)
        if row.get("ua"):
            s["ua"] = row["ua"]
        if row.get("uid"):
            s["uid"] = str(row["uid"])
        if ev == "tab" and row.get("tab"):
            s["tabs"][row["tab"]] += 1
        if ev == "click":
            s["clicks"] += 1
            el = row.get("el") or ""
            if el:
                s["click_targets"][(el, row.get("tab") or "")] += 1
            if row.get("path"):
                s["paths"][row["path"]] += 1
    return stats


def _merge(stats: dict[str, dict], cids: set[str]) -> dict:
    """Слить события нескольких cid одного аккаунта в один набор."""
    out = _empty_stats()
    main_last = ""
    seen_ips: set[str] = set()
    for cid in sorted(cids):
        s = stats.get(cid)
        if not s:
            continue
        out["visits"] += s["visits"]
        out["visits_today"] += s["visits_today"]
        out["clicks"] += s["clicks"]
        out["events"].update(s["events"])
        out["dates"] |= s["dates"]
        out["daily"].update(s["daily"])
        out["sources"].update(s["sources"])
        out["devices"].update(s["devices"])
        out["tabs"].update(s["tabs"])
        out["click_targets"].update(s["click_targets"])
        out["paths"].update(s["paths"])
        for ip in s["ips"]:
            if ip not in seen_ips:
                seen_ips.add(ip)
                out["ips"].append(ip)
        if s["first"] and (not out["first"] or s["first"] < out["first"]):
            out["first"] = s["first"]
        if s["last"] and s["last"] >= main_last:
            main_last = s["last"]
            out["last"] = s["last"]
            out["last_cid"] = cid
            if s["ua"]:
                out["ua"] = s["ua"]
        if s["uid"]:
            out["uid"] = s["uid"]
    return out


def _list(counter: Counter, key: str, limit: int = 40) -> list[dict]:
    return [{key: k, "n": v}
            for k, v in counter.most_common(limit) if k]


def _kind_account(account: dict) -> str:
    """Возрастная группа зарегистрированного человека."""
    age = account.get("age")
    if age is None:
        return "unknown_age"
    if age < 14:
        return "child"
    if age < 18:
        return "teen"
    return "adult"


def _net(ip: str) -> str:
    """Первые три octета IPv4 — «подсеть» для группировки сканеров.

    Сканер ходит с одного адреса и подставляет разные User-Agent. Живой
    человек меняет сеть редко, поэтому много разных UA с одной /24 —
    признак сканера, а не толпы людей. Для IPv6 (/24 не claro) берём
    первые 4 символа — грубо, но достаточно, чтобы не смешать сети.
    """
    s = (ip or "").strip()
    if ":" in s:
        return s[:4]
    parts = s.split(".")
    return ".".join(parts[:3]) if len(parts) == 4 else s


def _kind_guest(ua: str, ip: str = "", ua_per_net: dict | None = None) -> str:
    """Кто гость: человек, бот, ИИ, сканер или неизвестно.

    Пустой UA — старые события без User-Agent: в люди не засчитываем,
    но и не выбрасываем — фильтр «Прочие» их покажет. Отдельно отсеиваем
    сканеры: те, что присылают «настоящий» браузерный UA (Censys,
    мониторинг, поддельные iPhone/Android), но узнаются по названию,
    по нереалистично старой ОС или по тому, что с их подсети ходит
    слишком много разных User-Agent.
    """
    k = analytics.ua_kind(ua)
    if k in ("bot", "ai"):
        return k
    if k == "other":
        return "other"
    # k == "human": браузерный UA — проверим, не сканер ли он на самом деле.
    if _RE_SCANNER.search(ua) or _RE_OLD_OS.search(ua):
        return "scanner"
    if ua_per_net:
        net = _net(ip)
        if net and ua_per_net.get(net, 0) > _UA_PER_NET_MAX:
            return "scanner"
    return "human"

def _order_view(o: dict) -> dict:
    plan = o.get("plan") or ""
    return {
        "t": o.get("t") or "",
        "order": o.get("order") or "",
        "plan": plan,
        "plan_name": billing.PLANS.get(plan, {}).get("name", plan),
        "price": int(o.get("price") or 0),
        "status": o.get("status") or "",
        "test": bool(o.get("test")),
        "upgrade": bool(o.get("upgrade")),
    }


def _order_money(orders: list[dict]) -> dict:
    """Суммы по заказам одного посетителя.

    Тестовые оплаты (1–2 ₽) считаются отдельно: в кассе они настоящие, но
    «сколько заплатил человек» ими искажать нельзя.
    """
    paid = [o for o in orders if o["status"] == "paid" and not o["test"]]
    test = [o for o in orders if o["status"] == "paid" and o["test"]]
    paid_sum = sum(o["price"] for o in paid)
    return {
        "paid_sum": paid_sum,
        "paid_count": len(paid),
        "test_sum": sum(o["price"] for o in test),
        "last_payment_at": max((o["t"] for o in paid), default=""),
    }


def _match_who(kind: str, registered: bool, who: str) -> bool:
    if not who:
        # «Все» — только люди: боты, ИИ и скрипты в настоящую статистику
        # не входят, но остаются по фильтрам «Боты», «ИИ», «Прочие».
        return kind in HUMAN_KINDS
    if who == "adult":
        return kind in ("adult", "unknown_age")
    if who == "child":
        return kind in ("child", "teen")
    if who == "under14":
        return kind == "child"
    if who == "teen":
        return kind == "teen"
    if who == "bot":
        return kind == "bot"
    if who == "ai":
        return kind == "ai"
    if who == "scanner":
        return kind == "scanner"
    if who == "other":
        return kind == "other"
    if who == "guest":
        return not registered and kind in HUMAN_KINDS
    if who == "human":
        return kind in HUMAN_KINDS
    return True


def build(since: str = "", until: str = "", who: str = "") -> dict:
    """Таблица всех посетителей: аккаунты и гости, с полной аналитикой.

    since/until — границы периода активности или регистрации («ГГГГ-ММ-ДД»,
    включительно). who — фильтр по типу: adult | child | under14 | teen |
    bot | ai | scanner | other | guest | human. Пустое значение — только
    люди: боты, ИИ, сканеры и скрипты в «настоящую статистику» не входят,
    но видны по фильтрам. Входы владельца не учитываются никогда: его
    cookie связываются с аккаунтом по uid, и такие cid не появляются гостями.
    """
    frm = (since or "").strip()[:10]
    till = (until or "").strip()[:10]
    who = (who or "").strip().lower()
    today_iso = datetime.now().strftime("%Y-%m-%d")

    events = analytics.read_all()
    stats = _collect(events, today_iso)
    state = billing.latest_state(billing.read_all())

    accts = [a for a in accounts.visitors()
             if (a.get("role") or "user") != "owner"]
    by_id = {int(a["id"]): a for a in accts if a.get("id") is not None}
    by_email = {(a.get("email") or "").lower(): a for a in accts
                if a.get("email")}

    # Связь cid → аккаунт: из событий (uid) и из заказов (user_id/email/cid).
    uid_cids: dict[str, set[str]] = defaultdict(set)
    for cid, s in stats.items():
        if s["uid"]:
            uid_cids[s["uid"]].add(cid)

    # Входы владельца — не статистика: его cid не должны появляться гостями,
    # а его заказы — строками посетителей.
    owner_ids = {int(o["id"]) for o in accounts.owners()
                 if o.get("id") is not None}
    owner_cids: set[str] = set()
    for uid, cids in uid_cids.items():
        if uid.isdigit() and int(uid) in owner_ids:
            owner_cids |= cids

    orders_by_key: dict[str, list[dict]] = defaultdict(list)
    for o in state.values():
        acct = None
        if o.get("user_id"):
            try:
                uid_o = int(o["user_id"])
            except (TypeError, ValueError):
                uid_o = None
            if uid_o is not None and uid_o in owner_ids:
                continue
            acct = by_id.get(uid_o) if uid_o is not None else None
        if not acct and o.get("email"):
            acct = by_email.get(str(o["email"]).lower())
        cid = str(o.get("cid") or "")
        if acct is not None:
            aid = int(acct["id"])
            if cid:
                uid_cids[str(aid)].add(cid)
            orders_by_key[f"u{aid}"].append(_order_view(o))
        elif cid and cid in stats:
            orders_by_key[f"c{cid}"].append(_order_view(o))

    rows: list[dict] = []
    used_cids: set[str] = set()
    cid_key: dict[str, str] = {}

    for a in accts:
        aid = int(a["id"])
        key = f"u{aid}"
        cids = uid_cids.get(str(aid), set()) & set(stats)
        used_cids |= cids
        agg = _merge(stats, cids)
        created = a.get("created_at") or ""
        dates = set(agg["dates"])
        if created:
            dates.add(created[:10])
        if frm and (not dates or max(dates) < frm):
            continue
        if till and (not dates or min(dates) > till):
            continue

        kind = _kind_account(a)
        if not _match_who(kind, True, who):
            continue

        order_list = sorted(orders_by_key.get(key, []),
                            key=lambda o: o["t"], reverse=True)
        money = _order_money(order_list)
        last_seen = max([x for x in (agg["last"], a.get("last_seen") or "",
                                     created) if x], default="")
        first_visit = agg["first"] or created
        last_visit = agg["last"] or a.get("last_seen") or created
        days = len(agg["dates"])
        row = {
            "key": key,
            "id": aid,
            "cid": agg["last_cid"],
            "cids": len(cids),
            "name": a.get("name") or "",
            "email": a.get("email") or "",
            "registered": True,
            "role": a.get("role") or "user",
            "ip": agg["ips"][-1] if agg["ips"] else "",
            "ips": agg["ips"][:10],
            "ua": agg["ua"],
            "kind": kind,
            "kind_label": KIND_LABELS[kind],
            "age": a.get("age"),
            "birth_date": a.get("birth_date") or "",
            "email_confirmed": bool(a.get("email_confirmed")),
            "plan": a.get("plan") or "free",
            "plan_name": a.get("plan_name") or "",
            "plan_until": a.get("plan_until") or "",
            "paid": bool(a.get("paid")) or money["paid_sum"] > 0,
            "active": bool(a.get("active")),
            "price": a.get("price") or 0,
            "created_at": created,
            "first_visit": first_visit,
            "last_visit": last_visit,
            "last_seen": last_seen,
            "visits": agg["visits"],
            "visits_today": agg["visits_today"],
            "days": days,
            "per_day": round(agg["visits"] / days, 1) if days else 0,
            "daily": dict(sorted(agg["daily"].items())),
            "clicks": agg["clicks"],
            "click_targets": [
                {"el": el, "tab": tab, "n": n}
                for (el, tab), n in agg["click_targets"].most_common(40)],
            "tabs": _list(agg["tabs"], "tab"),
            "sources": _list(agg["sources"], "src"),
            "devices": _list(agg["devices"], "dev"),
            "paths": _list(agg["paths"], "path", 10),
            "events": dict(agg["events"]),
            "orders": order_list[:20],
            "child": bool(a.get("child")),
            **money,
        }
        row["paid"] = row["paid"] or money["paid_sum"] > 0
        rows.append(row)
        for cid in cids:
            cid_key[cid] = key

    # Сканер ходит с одной подсети и подставляет разные User-Agent:
    # считаем, сколько «браузерных» UA пришло с каждой /24. Дальше строка
    # с подсети, где их больше трёх, помечается сканером — даже если UA
    # выглядит как настоящий Chrome.
    ua_by_net: dict[str, set[str]] = defaultdict(set)
    for s in stats.values():
        if analytics.ua_kind(s["ua"]) == "human":
            for ip in s["ips"]:
                net = _net(ip)
                if net and s["ua"]:
                    ua_by_net[net].add(s["ua"])
    ua_per_net = {net: len(uas) for net, uas in ua_by_net.items()}

    # Гости без аккаунта — по номеру в cookie. Счётчики ботов и ИИ считаются
    # по всем гостям периода, независимо от фильтра: карточка «Боты и ИИ»
    # должна показывать правду и в списке людей.
    guest_all: list[dict] = []
    for cid in sorted(set(stats) - used_cids - owner_cids):
        agg = stats[cid]
        dates = set(agg["dates"])
        if frm and (not dates or max(dates) < frm):
            continue
        if till and (not dates or min(dates) > till):
            continue
        last_ip = agg["ips"][-1] if agg["ips"] else ""
        kind = _kind_guest(agg["ua"], last_ip, ua_per_net)
        key = f"c{cid}"
        order_list = sorted(orders_by_key.get(key, []),
                            key=lambda o: o["t"], reverse=True)
        money = _order_money(order_list)
        days = len(agg["dates"])
        row = {
            "key": key,
            "id": None,
            "cid": cid,
            "cids": 1,
            "name": "",
            "email": "",
            "registered": False,
            "role": "",
            "ip": agg["ips"][-1] if agg["ips"] else "",
            "ips": agg["ips"][:10],
            "ua": agg["ua"],
            "kind": kind,
            "kind_label": KIND_LABELS[kind],
            "age": None,
            "birth_date": "",
            "email_confirmed": False,
            "plan": "",
            "plan_name": "",
            "plan_until": "",
            "paid": money["paid_sum"] > 0,
            "active": money["paid_sum"] > 0,
            "price": 0,
            "created_at": "",
            "first_visit": agg["first"],
            "last_visit": agg["last"],
            "last_seen": agg["last"],
            "visits": agg["visits"],
            "visits_today": agg["visits_today"],
            "days": days,
            "per_day": round(agg["visits"] / days, 1) if days else 0,
            "daily": dict(sorted(agg["daily"].items())),
            "clicks": agg["clicks"],
            "click_targets": [
                {"el": el, "tab": tab, "n": n}
                for (el, tab), n in agg["click_targets"].most_common(40)],
            "tabs": _list(agg["tabs"], "tab"),
            "sources": _list(agg["sources"], "src"),
            "devices": _list(agg["devices"], "dev"),
            "paths": _list(agg["paths"], "path", 10),
            "events": dict(agg["events"]),
            "orders": order_list[:20],
            "child": False,
            **money,
        }
        guest_all.append(row)
        if _match_who(kind, False, who):
            rows.append(row)
            cid_key[cid] = key

    rows.sort(key=lambda r: (r.get("last_seen") or "",
                             r.get("created_at") or ""), reverse=True)

    accounts_n = sum(1 for r in rows if r["registered"])
    paid_n = sum(1 for r in rows if r["paid"])
    return {
        "items": rows,
        "total": len(rows),
        "paid": paid_n,
        "free": len(rows) - paid_n,
        "accounts": accounts_n,
        "guests": len(rows) - accounts_n,
        "bots": sum(1 for r in guest_all if r["kind"] == "bot"),
        "ai": sum(1 for r in guest_all if r["kind"] == "ai"),
        "scanners": sum(1 for r in guest_all if r["kind"] == "scanner"),
        "other": sum(1 for r in guest_all if r["kind"] == "other"),
        "visits": sum(r["visits"] for r in rows),
        "visits_today": sum(r["visits_today"] for r in rows),
        "clicks": sum(r["clicks"] for r in rows),
        "money": sum(r["paid_sum"] for r in rows),
        "who": who,
        "from": frm,
        "to": till,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
