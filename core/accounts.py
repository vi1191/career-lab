"""Аккаунты: регистрация, вход, сессии.

Пароли хранятся как PBKDF2-HMAC-SHA256, 200 000 итераций, своя соль у
каждого. В открытом виде пароль не сохраняется нигде и не пишется в логи.
Подбор такого хэша на обычном компьютере занимает годы, поэтому даже при
утечке базы пароли остаются недоступными.

Сессия — случайный токен в таблице sessions, а не подписанная кука:
так сессию можно отозвать (выход из всех устройств), чего подписанная
кука не позволяет. Токен уходит в cookie HttpOnly — JavaScript его
не видит, значит угнать через XSS нельзя.

Почта приводится к нижнему регистру и проверяется по простому шаблону:
полноценная валидация всё равно возможна только письмом с подтверждением.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from datetime import datetime, timedelta

from core import db

ITERATIONS = 200_000
SESSION_DAYS = 30
COOKIE = "kl_session"

RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Zа-яА-Я]{2,}$")


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt),
        ITERATIONS).hex()


def _now() -> str:
    return db.now()


# ------------------------------------------------------------------ проверки

def check_email(email: str) -> str | None:
    email = (email or "").strip().lower()
    if not email:
        return "нужна почта"
    if len(email) > 120:
        return "почта слишком длинная"
    if not RE_EMAIL.match(email):
        return "почта выглядит неправильно — нужен вид имя@сайт.ру"
    return None


def check_password(password: str) -> str | None:
    if not password or len(password) < 8:
        return "пароль короче 8 символов"
    if len(password) > 200:
        return "пароль слишком длинный"
    if password.isdigit():
        return "пароль из одних цифр подбирается за минуты — добавьте буквы"
    if password.lower() in ("12345678", "password", "qwertyui", "11111111"):
        return "такой пароль стоит первым в списке у взломщиков"
    return None


# ------------------------------------------------------------------ аккаунт

def _row_user(row) -> dict:
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "plan": row["plan"],
        "plan_until": row["plan_until"],
        "created_at": row["created_at"],
    }


def by_email(email: str) -> dict | None:
    row = db._connect().execute(
        "SELECT * FROM users WHERE email=?", ((email or "").strip().lower(),)
    ).fetchone()
    return dict(row) if row else None


def by_id(user_id: int) -> dict | None:
    row = db._connect().execute(
        "SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    return _row_user(row) if row else None


def count_users() -> int:
    row = db._connect().execute("SELECT COUNT(*) AS n FROM users").fetchone()
    return int(row["n"]) if row else 0


def register(email: str, password: str, name: str = "") -> tuple[dict | None, str | None]:
    """Создать аккаунт. Возвращает (пользователь, ошибка)."""
    email = (email or "").strip().lower()
    bad = check_email(email) or check_password(password)
    if bad:
        return None, bad
    if by_email(email):
        return None, "эта почта уже зарегистрирована — войдите"

    salt = secrets.token_hex(16)
    conn = db._connect()
    first = count_users() == 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            """INSERT INTO users (email, pass_hash, salt, name, plan, created_at)
               VALUES (?,?,?,?,'free',?)""",
            (email, _hash(password, salt), salt, (name or "").strip()[:60],
             _now()))
        user_id = cur.lastrowid
        # Первый зарегистрированный — владелец. Профили, созданные до
        # появления аккаунтов, достаются ему: иначе на сервере они станут
        # ничьими и пропадут из интерфейса.
        if first:
            conn.execute(
                "UPDATE profile_owners SET owner_id=? WHERE owner_id IS NULL",
                (user_id,))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return by_id(user_id), None


def authenticate(email: str, password: str) -> dict | None:
    row = by_email(email)
    if not row:
        # Считаем хэш даже для несуществующей почты: иначе по скорости
        # ответа можно узнать, какие адреса зарегистрированы.
        _hash(password or "", "00" * 16)
        return None
    got = _hash(password or "", row["salt"])
    if not hmac.compare_digest(got, row["pass_hash"]):
        return None
    db._connect().execute("UPDATE users SET last_seen=? WHERE id=?",
                          (_now(), row["id"]))
    return _row_user(row)


def set_password(user_id: int, password: str) -> str | None:
    bad = check_password(password)
    if bad:
        return bad
    salt = secrets.token_hex(16)
    conn = db._connect()
    conn.execute("UPDATE users SET pass_hash=?, salt=? WHERE id=?",
                 (_hash(password, salt), salt, user_id))
    # Смена пароля разлогинивает все устройства — на случай, если старый
    # пароль уже кто-то знал.
    conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
    return None


# ------------------------------------------------------------------ сессии

def new_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    until = (datetime.now() + timedelta(days=SESSION_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
    db._connect().execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?,?,?,?)",
        (token, user_id, _now(), until))
    return token


def drop_session(token: str):
    if token:
        db._connect().execute("DELETE FROM sessions WHERE token=?", (token,))


def user_by_token(token: str) -> dict | None:
    if not token or len(token) > 100:
        return None
    row = db._connect().execute(
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token=? AND s.expires_at > ?""",
        (token, _now())).fetchone()
    return _row_user(row) if row else None


def purge_expired() -> int:
    cur = db._connect().execute(
        "DELETE FROM sessions WHERE expires_at <= ?", (_now(),))
    return cur.rowcount


# --------------------------------------------------- защита от подбора
# Без ограничения пароль из 8 символов можно перебирать сутками.
_ATTEMPTS: dict[str, list[float]] = {}
LOCK_SECONDS = 15 * 60
MAX_TRIES = 8


def locked_out(key: str) -> int:
    now = time.time()
    tries = [t for t in _ATTEMPTS.get(key, []) if now - t < LOCK_SECONDS]
    _ATTEMPTS[key] = tries
    if len(tries) < MAX_TRIES:
        return 0
    return int(LOCK_SECONDS - (now - tries[0])) + 1


def note_attempt(key: str, failed: bool):
    if not failed:
        _ATTEMPTS.pop(key, None)
        return
    _ATTEMPTS.setdefault(key, []).append(time.time())
