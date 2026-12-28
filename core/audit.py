"""Журнал действий владельца: кто, когда и что сделал в консоли.

Зачем отдельно от статистики. `analytics` отвечает на вопрос «сколько людей
зашло», а здесь — «кто из тех, кому можно, менял настройки». Если однажды
куку владельца угонят, именно этот файл покажет, что ночью кто-то вошёл в
консоль и сменил тариф.

Формат тот же, что у статистики: одна строка — одно действие, файл на
месяц, только дописывание.

    data/audit/audit-2026-12.jsonl

    {"t": "2026-12-09T19:04:12", "act": "admin_login", "ip": "1.2.3.4",
     "who": "console", "ok": true}

Пароли, токены и куки сюда не попадают никогда — их отсекает _clean().
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(os.path.dirname(HERE), "data")
AUDIT = os.path.join(DATA, "audit")

# Действия, которые имеет смысл различать в журнале. Всё остальное
# отбрасываем: иначе журнал превратится в свалку и его перестанут читать.
ACTIONS = {
    "admin_login",      # вход в консоль по паролю
    "admin_login_fail", # неудачная попытка
    "admin_logout",
    "admin_password",   # смена пароля консоли
    "backup",           # создание копии вручную
    "hosting_plan",     # смена тарифа
    "hosting_paid",     # отметка об оплате
    "hosting_price",    # ручная цена
    "hosting_note",     # заметка к тарифу
    "role_grant",       # выдача роли owner
    "role_revoke",      # снятие роли owner
    "pay_ok",           # подтверждённая оплата (доступ выдан)
    "pay_upgrade",      # доплата adult → family (срок не меняется)
    "pay_check",        # владелец перепроверил заказ из консоли
    "pay_sync",         # запрошено обновление списка платежей
    "fee_rate",         # ставка комиссии платёжной системы
    "account_delete",   # удаление аккаунта владельцем из консоли
    "restore",          # восстановление из копии
}

# Ключи, которые нельзя писать в журнал ни при каких обстоятельствах.
SECRET_KEYS = ("password", "passwd", "token", "cookie", "secret", "key",
               "authorization")

_LOCK = threading.Lock()


def _clean(value):
    """Оставить от значения короткий безопасный текст."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    s = str(value)
    return s[:120]


def _month_path(when: datetime | None = None) -> str:
    when = when or datetime.now()
    return os.path.join(AUDIT, f"audit-{when:%Y-%m}.jsonl")


def _append(row: dict):
    os.makedirs(AUDIT, exist_ok=True)
    data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
    path = _month_path()
    with _LOCK:
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        flags |= getattr(os, "O_BINARY", 0)
        fd = os.open(path, flags, 0o600)   # журнал читает только владелец
        try:
            os.write(fd, data)
        finally:
            os.close(fd)


def log(action: str, who: str = "", ip: str = "", **details) -> bool:
    """Записать действие. Возвращает False, если действие неизвестно.

    who — «console» (по паролю консоли), email владельца или «server».
    details — любые поля, кроме секретных: они отбрасываются молча.
    """
    if action not in ACTIONS:
        return False
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "act": action}
    if who:
        row["who"] = _clean(who)
    if ip:
        row["ip"] = _clean(ip)
    for key, val in details.items():
        if val is None or val == "":
            continue
        low = str(key).lower()
        if any(bad in low for bad in SECRET_KEYS):
            continue
        row[low[:24]] = _clean(val)
    _append(row)
    return True


# Кэш прочитанного журнала: recent() зовётся и из overview (тревога о
# неудачных входах), и из журнала действий, и после каждого действия.
# Перечитывать два месячных файла на каждый вызов незачем — ключ кэша
# это отпечатки файлов (путь, mtime, размер), поэтому новая запись
# сбрасывает кэш сама, без явного invalidate.
_CACHE: dict = {"key": None, "rows": [], "at": 0.0}
_CACHE_TTL = 5.0


def _month_paths(now: datetime) -> list[str]:
    paths = [_month_path(now)]
    prev_year, prev_month = (now.year, now.month - 1) if now.month > 1 \
        else (now.year - 1, 12)
    paths.append(os.path.join(AUDIT, f"audit-{prev_year:04d}-{prev_month:02d}.jsonl"))
    return paths


def _cache_key(paths: list[str]) -> tuple:
    parts = []
    for path in paths:
        try:
            st = os.stat(path)
            parts.append((path, st.st_mtime_ns, st.st_size))
        except OSError:
            parts.append((path, 0, 0))
    return tuple(parts)


def recent(limit: int = 200) -> list[dict]:
    """Последние записи, свежие сверху. Читает текущий и прошлый месяц."""
    if limit <= 0:
        return []
    paths = _month_paths(datetime.now())
    key = _cache_key(paths)
    with _LOCK:
        c = _CACHE
        if c["key"] == key and time.time() - c["at"] < _CACHE_TTL:
            return c["rows"][:limit]

    rows: list[dict] = []
    for path in paths:
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            continue
    rows.sort(key=lambda r: r.get("t", ""), reverse=True)
    with _LOCK:
        _CACHE.update(key=key, rows=rows, at=time.time())
    return rows[:limit]
