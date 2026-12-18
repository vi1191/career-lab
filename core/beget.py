"""Кабинет провайдера сервера (Beget) в консоли — без походов по ссылкам.

Зачем модуль. Всё про сервер разбросано: тариф и оплату владелец отмечает
сам (core/hosting.py), а настоящее состояние аккаунта — баланс, цену тарифа,
занятый диск, сервер и его нагрузку — видно только в личном кабинете Beget.
Консоль открывается, чтобы понять «всё ли в порядке», а не чтобы логиниться
в третий кабинет за минуту.

Как устроено. Запрос в чужой API из обработчика запроса недопустим: страница
консоли ждала бы секунды, а при недоступности висела до таймаута. Поэтому
снимок делает фоновый поток (core/ext.py):

    data/ext/beget.json   {"fetched_at": "...", "ok": true, "data": {...}}

Ключи — из окружения, в git и в снимок не попадают:

    KL_BEGET_LOGIN    логин аккаунта Beget
    KL_BEGET_PASS     пароль того же аккаунта
    KL_BEGET_API      адрес API (подменяется только в проверках)

Пароль уходит запросом, как требует Beget.API, поэтому соединение только
HTTPS и по адресу провайдера; в консоль наружу отдаются поля, названные в
`FIELDS`, а не весь ответ.
"""
from __future__ import annotations

import json
import os
import ssl
import urllib.parse
import urllib.request

API = "https://api.beget.com/api/user"
# Beget.API отвечает то JSON, то строкой вида "status:success" — разбор
# терпит оба, иначе один метод ломал бы весь снимок.
STATUS = "status"

# Поля, которые идут в консоль. Всё остальное (версии PHP, Apache, путь до
# bash) владельца не интересует и наружу не отдаётся. Подписи к карточкам
# живут в web/admin.js — здесь только список того, что вообще можно показать.
FIELDS = (
    "plan_name", "user_rate_month", "user_rate_year", "user_rate_current",
    "user_is_year_plan", "user_balance", "user_days_to_block",
    "user_quota", "plan_quota", "user_sites", "plan_site",
    "user_mail", "plan_mail", "server_name", "server_loadaverage",
    "server_uptime", "server_memory", "server_memorycurrent",
)


def _api_base() -> str:
    """Адрес API. KL_BEGET_API подменяет его только в проверках: без этого
    блок кабинета нельзя прогнать локально, не трогая настоящий аккаунт."""
    return (os.environ.get("KL_BEGET_API") or API).rstrip("/")


def configured() -> bool:
    return bool(os.environ.get("KL_BEGET_LOGIN")
                and os.environ.get("KL_BEGET_PASS"))


def _request(method: str) -> dict:
    """Один вызов Beget.API: `method` — имя метода (`getAccountInfo`).

    Бросает исключение — снимок помечается ошибкой, а прежние данные
    остаются. В это место сеть ходит только фоновый поток.
    """
    q = {
        "login": os.environ.get("KL_BEGET_LOGIN") or "",
        "passwd": os.environ.get("KL_BEGET_PASS") or "",
        "output_format": "json",
    }
    url = _api_base() + "/" + method.lstrip("/") + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        raw = r.read().decode("utf-8", "replace")
    try:
        return json.loads(raw)
    except ValueError:
        # Строковый ответ вида "status:success" или "error:..." — тоже ответ.
        return {"status": raw.strip()[:200]}


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def account_info() -> dict:
    """Тариф, баланс, диск и сервер аккаунта — всё, что отдаёт getAccountInfo."""
    doc = _request("getAccountInfo")
    if isinstance(doc, dict) and doc.get(STATUS) == "error":
        raise ValueError(str(doc.get("error") or doc.get(STATUS) or "аккаунт отказал"))
    # Beget вкладывает данные по-разному: то сам объект, то в `answer`, то
    # в `result`. Разворачиваем столько слоёв, сколько нужно: иначе снимок
    # выходил пустым при ответе вида {"answer": {"result": {…}}}.
    src = doc
    for _ in range(4):
        if not isinstance(src, dict):
            break
        nxt = None
        for key in ("answer", "result", "data"):
            if isinstance(src.get(key), dict):
                nxt = src[key]
                break
        if nxt is None:
            break
        src = nxt
    if not isinstance(src, dict):
        raise ValueError("неожиданный ответ API")
    # Пустые поля отбрасываем: в снимке не должно быть ключей без значения.
    return {k: src.get(k) for k in FIELDS if src.get(k) not in (None, "")}


def _money(v) -> float | None:
    n = _num(v)
    return None if n is None else round(n, 2)


def _int(v) -> int | None:
    n = _num(v)
    return None if n is None else int(n)


def _limit(v) -> int | None:
    """Лимит тарифа. 2147483647 у Beget означает «лимита нет», 0 — что
    параметр тарифом не поддерживается: ни то, ни другое владельцу не
    полезно, поэтому отдаём None."""
    n = _int(v)
    return None if n is None or n <= 0 or n > 2147483646 else n


def snapshot() -> dict:
    """Снимок кабинета для консоли. Вызывается только из фонового потока."""
    info = account_info()
    used = _int(info.get("user_quota"))
    total = _limit(info.get("plan_quota"))
    quota = None
    if used is not None and total:
        quota = round(used * 100.0 / total, 1)
    return {
        "plan_name": str(info.get("plan_name") or ""),
        "price_month": _money(info.get("user_rate_month")),
        "price_year": _money(info.get("user_rate_year")),
        "price_day": _money(info.get("user_rate_current")),
        "year_plan": str(info.get("user_is_year_plan") or "") == "1",
        "balance": _money(info.get("user_balance")),
        # Сколько дней провайдер даёт до отключения: своя дата у него и она
        # честнее записанной вручную, поэтому показываем рядом.
        "days_to_block": _int(info.get("user_days_to_block")),
        "server": str(info.get("server_name") or ""),
        "load": _num(info.get("server_loadaverage")),
        "uptime": str(info.get("server_uptime") or ""),
        "memory_mb": _int(info.get("server_memory")),
        "memory_used_mb": _int(info.get("server_memorycurrent")),
        "disk_used_mb": used,
        "disk_total_mb": total,
        "disk_percent": quota,
        "sites": _int(info.get("user_sites")),
        "sites_limit": _limit(info.get("plan_site")),
        "mail": _int(info.get("user_mail")),
        "mail_limit": _limit(info.get("plan_mail")),
    }