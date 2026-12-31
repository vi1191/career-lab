"""Вход в консоль администратора: пароль и сессия.

Пароль не хранится в открытом виде — только PBKDF2-SHA256 с солью
(200 000 итераций). Подбор такого хэша на обычном ноутбуке занимает годы.

Сессия — подписанная кука: сервер выдаёт «пропуск» с датой и подписью,
клиент не может его подделать без секрета. Секрет создаётся один раз и
лежит в data/admin_secret.

Первый запуск: если пароля нет, генерируется случайный и печатается в
консоль. Никаких «admin/admin» по умолчанию.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(os.path.dirname(HERE), "data")
ADMIN_FILE = os.path.join(DATA, "admin.json")
SECRET_FILE = os.path.join(DATA, "admin_secret")
# Первый пароль кладём сюда с правами 0600, а не печатаем в stdout:
# на сервере stdout уходит в systemd-journal, и пароль остаётся в логе.
PLAIN_FILE = os.path.join(DATA, "admin_password_first_run.txt")

ITERATIONS = 200_000
SESSION_DAYS = 7
COOKIE = "kl_admin"

_PLAIN_CACHE: str | None = None


# ------------------------------------------------------------------ пароль

def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt),
        ITERATIONS).hex()


def has_password() -> bool:
    if not os.path.isfile(ADMIN_FILE):
        return False
    try:
        with open(ADMIN_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return bool(data.get("salt") and data.get("hash"))
    except (OSError, ValueError):
        return False


def set_password(password: str):
    """Задать пароль. Вызывается при первом запуске и при смене."""
    if len(password) < 8:
        raise ValueError("пароль короче 8 символов")
    os.makedirs(DATA, exist_ok=True)
    salt = secrets.token_hex(16)
    payload = {"salt": salt, "hash": _hash(password, salt),
               "changed_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    tmp = ADMIN_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ADMIN_FILE)
    _try_restrict(ADMIN_FILE)


def check_password(password: str) -> bool:
    if not has_password():
        return False
    try:
        with open(ADMIN_FILE, encoding="utf-8") as f:
            data = json.load(f)
        got = _hash(password or "", data["salt"])
        # Сравнение с постоянным временем: обычное == подсказывает атакующему,
        # сколько символов уже угадано.
        return hmac.compare_digest(got, data["hash"])
    except (OSError, ValueError, KeyError):
        return False


# ------------------------------------------------------- защита от подбора
# Без этого пароль из 8 символов перебирается миллионом запросов за ночь.
_ATTEMPTS: dict[str, list[float]] = {}
LOCK_SECONDS = 15 * 60
MAX_TRIES = 8


def locked_out(key: str) -> int:
    """Сколько секунд ждать, или 0 если можно пробовать."""
    now = time.time()
    # Ключей может накопиться много (по одному на IP). Устаревшие убираем,
    # иначе память долгоиграющего сервера растёт без ограничения.
    if len(_ATTEMPTS) > 256:
        for k in [k for k, v in _ATTEMPTS.items()
                  if not v or now - v[-1] > LOCK_SECONDS]:
            _ATTEMPTS.pop(k, None)
    tries = [t for t in _ATTEMPTS.get(key, []) if now - t < LOCK_SECONDS]
    _ATTEMPTS[key] = tries
    if len(tries) < MAX_TRIES:
        return 0
    return int(LOCK_SECONDS - (now - tries[0])) + 1


def note_attempt(key: str, failed: bool):
    now = time.time()
    if not failed:
        _ATTEMPTS.pop(key, None)
        return
    _ATTEMPTS.setdefault(key, []).append(now)


def ensure_password() -> str | None:
    """Первый запуск: создать пароль, записать в файл 0600 и вернуть его.

    Возвращаемое значение вызывающий НЕ печатает в stdout (на сервере он
    уходит в journal) — только пишет в PLAIN_FILE с правами 0600.
    """
    if has_password():
        return None
    pw = secrets.token_urlsafe(9)          # 12 символов, легко переписать
    set_password(pw)
    os.makedirs(DATA, exist_ok=True)
    try:
        fd = os.open(PLAIN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(pw + "\n")
    except OSError:
        pass
    return pw


def _try_restrict(path: str):
    """По возможности закрыть файл от других пользователей Windows."""
    try:
        import subprocess
        user = os.environ.get("USERNAME")
        if not user:
            return
        subprocess.run(["icacls", path, "/inheritance:r",
                        "/grant:r", f"{user}:F"],
                       capture_output=True, timeout=10)
    except Exception:
        pass


# ------------------------------------------------------------------ сессия

def _secret() -> bytes:
    if os.path.isfile(SECRET_FILE):
        try:
            with open(SECRET_FILE, "rb") as f:
                raw = f.read()
            if len(raw) >= 32:
                return raw
        except OSError:
            pass
    os.makedirs(DATA, exist_ok=True)
    raw = secrets.token_bytes(32)
    with open(SECRET_FILE, "wb") as f:
        f.write(raw)
    _try_restrict(SECRET_FILE)
    return raw


def _sign(payload: str) -> str:
    return hmac.new(_secret(), payload.encode("utf-8"),
                    hashlib.sha256).hexdigest()


def issue_token() -> str:
    """Пропуск на 7 дней: «до какого времени» + время выдачи + подпись.

    Время выдачи нужно, чтобы смена пароля гасила старые сессии: пропуск,
    выданный до смены, перестаёт считаться действительным.
    """
    now = int(time.time())
    until = now + SESSION_DAYS * 86400
    payload = f"admin:{until}:{now}"
    return f"{until}.{now}.{_sign(payload)}"


def _changed_epoch() -> float:
    """Когда пароль меняли последний раз, в секундах epoch.

    Сессии, выданные раньше этого момента, не действительны: если куку
    украли, смена пароля — единственный способ её гасить, а пропуски
    здесь не хранятся в базе и сами о себе не забудут.
    """
    try:
        with open(ADMIN_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return time.mktime(time.strptime(data["changed_at"],
                                         "%Y-%m-%dT%H:%M:%S"))
    except (OSError, ValueError, KeyError, TypeError):
        return 0.0


def token_valid(token: str) -> bool:
    if not token:
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    until_s, iat_s, sig = parts
    try:
        until = int(until_s)
        iat = int(iat_s)
    except ValueError:
        return False
    if until < time.time():
        return False
    if iat < _changed_epoch():
        return False
    return hmac.compare_digest(sig, _sign(f"admin:{until}:{iat}"))


def from_cookie(header: str | None) -> bool:
    """Достать пропуск из заголовка Cookie и проверить."""
    if not header:
        return False
    for part in header.split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            return token_valid(value)
    return False
