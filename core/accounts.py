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
import threading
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
    keys = row.keys()
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "plan": row["plan"],
        "plan_until": row["plan_until"],
        "created_at": row["created_at"],
        "role": (row["role"] if "role" in keys else "user") or "user",
        # Дата рождения задаётся один раз при регистрации и больше не меняется:
        # по ней подбираются тесты и считается возраст. колонки нет в очень
        # старой базе — тогда значение пустое, и оно ставится при первом
        # сохранении анкеты.
        "birth_date": (row["birth_date"] if "birth_date" in keys else "") or "",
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


# ------------------------------------------------------------------- роли
#
# Роль меняется только скриптом на сервере (tools/set_owner.py), не через
# API. Иначе угнанная сессия владельца могла бы назначить сообщника.

def role_of(user_id: int) -> str:
    row = db._connect().execute(
        "SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
    return (row["role"] if row else "user") or "user"


def is_owner(user: dict | None) -> bool:
    return bool(user) and (user.get("role") or "user") == "owner"


def set_role(email: str, role: str) -> bool:
    """Назначить роль по почте. True — если аккаунт найден."""
    if role not in ("user", "owner"):
        raise ValueError("роль бывает только user или owner")
    cur = db._connect().execute(
        "UPDATE users SET role=? WHERE email=?", (role, (email or "").strip().lower()))
    return cur.rowcount > 0


def owners() -> list[dict]:
    rows = db._connect().execute(
        "SELECT * FROM users WHERE role='owner' ORDER BY id").fetchall()
    return [_row_user(r) for r in rows]


def register(email: str, password: str, name: str = "",
             consent_news: bool = False, consent_parent: bool = False,
             birth_date: str = ""
             ) -> tuple[dict | None, str | None]:
    """Создать аккаунт. Возвращает (пользователь, ошибка).

    consent_news — отдельное согласие на письма о новинках (38-ФЗ «О рекламе»),
    по умолчанию False: молчание не считается согласием.
    consent_parent — отметка «мне нет 14, согласие даёт родитель».
    Согласие на обработку данных обязательно по 152-ФЗ и сохраняется с датой.

    birth_date — дата рождения из уже заполненной анкеты. Человек регистрируется
    не «в пустую», а сразу после того, как ввёл свои данные и увидел результат,
    поэтому дата берётся оттуда и с этого момента зафиксирована.
    """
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
            """INSERT INTO users (email, pass_hash, salt, name, plan, created_at,
                                  role, consent_at, consent_news, consent_parent,
                                  birth_date)
               VALUES (?,?,?,?,'free',?,?,?,?,?,?)""",
            (email, _hash(password, salt), salt, (name or "").strip()[:60],
             _now(), "owner" if first else "user", _now(),
             1 if consent_news else 0, 1 if consent_parent else 0,
             (birth_date or "").strip()[:10]))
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


def delete_account(user_id: int) -> int:
    """Удалить аккаунт вместе со всеми анкетами и сессиями.

    Возвращает число удалённых анкет. Аккаунт владельца удалить нельзя:
    иначе на сайте не останется ни одного владельца и консоль управления
    окажется без доступа.
    """
    conn = db._connect()
    role = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
    if role and (role["role"] or "user") == "owner":
        raise ValueError("аккаунт владельца удалить нельзя")
    conn.execute("BEGIN IMMEDIATE")
    try:
        rows = conn.execute(
            "SELECT profile_id FROM profile_owners WHERE owner_id=?",
            (user_id,)).fetchall()
        for r in rows:
            conn.execute("DELETE FROM profiles WHERE id=?", (r["profile_id"],))
        conn.execute("DELETE FROM profile_owners WHERE owner_id=?", (user_id,))
        conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return len(rows)


# ------------------------------------------------------------------- тариф
#
# Доступ выдаёт только сервер: вебхук платёжной системы или владелец из консоли.
# Браузер менять план не может — иначе «купить» себе полный доступ можно было бы
# через F12.

def grant_plan(user_id: int, plan: str, days: int) -> dict | None:
    """Выдать тариф на days дней. Возвращает пользователя или None."""
    conn = db._connect()
    row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        return None
    # Продление считается от текущего срока, если он ещё не истёк: человек,
    # который купил год дважды, получает два года, а не теряет первый.
    cur = row["plan_until"] or ""
    today = _now()[:10]
    base = cur if cur and cur > today else today
    try:
        until = (datetime.strptime(base, "%Y-%m-%d") + timedelta(days=days)
                 ).strftime("%Y-%m-%d")
    except ValueError:
        until = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    conn.execute("UPDATE users SET plan=?, plan_until=? WHERE id=?",
                 (plan, until, user_id))
    return _row_user(conn.execute("SELECT * FROM users WHERE id=?",
                                  (user_id,)).fetchone())


def set_birth_date(user_id: int, birth_date: str) -> bool:
    """Зафиксировать дату рождения. False — если она уже стоит.

    Дата задаётся один раз: по ней подбираются тесты и считается возраст, а
    менять её потом — значит переписать историю аккаунта. Если человек ошибся
    в годе, это разбирается через поддержку, а не кнопкой в интерфейсе.
    """
    value = (birth_date or "").strip()[:10]
    if not value:
        return False
    conn = db._connect()
    row = conn.execute("SELECT birth_date FROM users WHERE id=?",
                       (user_id,)).fetchone()
    if row and (row["birth_date"] or ""):
        return False
    conn.execute("UPDATE users SET birth_date=? WHERE id=?", (value, user_id))
    return True


# ------------------------------------------------- восстановление пароля
#
# Ссылка живёт час и одноразовая. В базе лежит только отпечаток токена:
# если базу прочитают, готовых ссылок сброса там не будет.

RESET_HOURS = 1


def _reset_hash(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def create_reset(email: str) -> str | None:
    """Создать ссылку восстановления. None — если такой почты нет.

    Возвращать «нет такой почты» наружу нельзя: по ответу можно перебирать,
    кто зарегистрирован. Поэтому вызывающий отвечает одинаково в любом случае.
    """
    user = by_email(email)
    if not user:
        return None
    token = secrets.token_urlsafe(32)
    until = (datetime.now() + timedelta(hours=RESET_HOURS)).strftime(
        "%Y-%m-%dT%H:%M:%S")
    conn = db._connect()
    # Активной остаётся только последняя ссылка: старые гасим.
    conn.execute("UPDATE password_resets SET used=1 WHERE user_id=? AND used=0",
                 (user["id"],))
    conn.execute(
        """INSERT INTO password_resets (token, user_id, created_at, expires_at, used)
           VALUES (?,?,?,?,0)""",
        (_reset_hash(token), user["id"], _now(), until))
    return token


def consume_reset(token: str, new_password: str) -> str | None:
    """Проверить ссылку и сменить пароль. Возвращает ошибку или None."""
    if not token or len(token) > 200:
        return "ссылка недействительна"
    conn = db._connect()
    row = conn.execute(
        "SELECT * FROM password_resets WHERE token=? AND used=0",
        (_reset_hash(token),)).fetchone()
    if not row:
        return "ссылка недействительна или уже использована"
    if row["expires_at"] <= _now():
        return "срок ссылки истёк — запросите новую"
    bad = check_password(new_password)
    if bad:
        return bad
    set_password(row["user_id"], new_password)
    conn.execute("UPDATE password_resets SET used=1 WHERE token=?",
                 (_reset_hash(token),))
    return None


# ------------------------------------------------------------------ сессии

def _token_hash(token: str) -> str:
    """Отпечаток токена сессии.

    Сам токен в базу не пишется: если кто-то прочитает файл базы (бэкап,
    чужая служба, случайный снапшот), он получит список активных сессий, и
    каждая из них — готовый ключ к чужому аккаунту. Хранится только SHA-256
    токена; подобрать по нему исходный строку из 256 случайных бит нельзя.
    PBKDF2 здесь не нужен: токен случайный и перебору не поддаётся, ему
    нужна именно необратимость, а не замедление.
    """
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def new_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    until = (datetime.now() + timedelta(days=SESSION_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
    db._connect().execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?,?,?,?)",
        (_token_hash(token), user_id, _now(), until))
    return token


def drop_session(token: str):
    if not token:
        return
    conn = db._connect()
    conn.execute("DELETE FROM sessions WHERE token=?", (_token_hash(token),))
    # Старые сессии, заведённые до перехода на хэши, лежат открытым текстом.
    conn.execute("DELETE FROM sessions WHERE token=?", (token,))


def user_by_token(token: str) -> dict | None:
    if not token or len(token) > 100:
        return None
    conn = db._connect()
    row = conn.execute(
        """SELECT u.*, s.token AS _tok FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token=? AND s.expires_at > ?""",
        (_token_hash(token), _now())).fetchone()
    if not row:
        # Сессия, заведённая до перехода на хэши. Принимаем её и сразу
        # перезаписываем отпечатком, чтобы открытых токенов в базе
        # оставалось всё меньше.
        row = conn.execute(
            """SELECT u.*, s.token AS _tok FROM sessions s JOIN users u ON u.id = s.user_id
               WHERE s.token=? AND s.expires_at > ?""",
            (token, _now())).fetchone()
        if not row:
            return None
        conn.execute("UPDATE sessions SET token=? WHERE token=?",
                     (_token_hash(token), token))
    return _row_user(row)


def purge_expired() -> int:
    cur = db._connect().execute(
        "DELETE FROM sessions WHERE expires_at <= ?", (_now(),))
    return cur.rowcount


# --------------------------------------------------- защита от подбора
# Без ограничения пароль из 8 символов можно перебирать сутками.
#
# Порог выбран так, чтобы честный человек не упирался в него случайно: 20
# неудачных попыток подряд — это уже не опечатка в пароле. Блокировка короткая
# (5 минут), потому что защита от подбора здесь не главная: пароли лежат как
# PBKDF2 на 200 000 итераций, а первым эшелоном стоит ограничение частоты
# в nginx. Долгая блокировка только мешала бы людям.
_ATTEMPTS: dict[str, list[float]] = {}
_LOCK = threading.Lock()
LOCK_SECONDS = 5 * 60
MAX_TRIES = 20


def locked_out(key: str) -> int:
    now = time.time()
    with _LOCK:
        tries = [t for t in _ATTEMPTS.get(key, []) if now - t < LOCK_SECONDS]
        _ATTEMPTS[key] = tries
        if len(tries) < MAX_TRIES:
            return 0
        return int(LOCK_SECONDS - (now - tries[0])) + 1


def note_attempt(key: str, failed: bool):
    now = time.time()
    with _LOCK:
        if not failed:
            _ATTEMPTS.pop(key, None)
            return
        _ATTEMPTS.setdefault(key, []).append(now)
        # Счётчики нужны только за последние LOCK_SECONDS. Без этой чистки
        # словарь растёт вечно: публичный сервер сканируют круглосуточно, и
        # каждый новый IP добавлял бы строку, которую никто не удалит.
        if len(_ATTEMPTS) > 500:
            for old in [k for k, v in _ATTEMPTS.items()
                        if not v or now - v[-1] > LOCK_SECONDS]:
                _ATTEMPTS.pop(old, None)


def hit(key: str) -> int:
    """Учесть дорогое действие (например, предпросмотр анкеты).

    Возвращает, сколько секунд ждать, или 0 — можно продолжать. Отличается
    от note_attempt тем, что считает и удачные обращения тоже: предпросмотр
    строит профиль и геокодирует город, это дорого даже когда всё прошло.
    """
    now = time.time()
    with _LOCK:
        tries = [t for t in _ATTEMPTS.get(key, []) if now - t < LOCK_SECONDS]
        tries.append(now)
        _ATTEMPTS[key] = tries
        if len(tries) <= MAX_TRIES:
            return 0
        return int(LOCK_SECONDS - (now - tries[0])) + 1
