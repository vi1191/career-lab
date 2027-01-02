"""SQLite-хранилище: профили, пользователи, сессии.

Зачем понадобилось: JSON-файлы при двух одновременных сохранениях молча
затирали друг друга — последний записавший выигрывал, и часть данных
исчезала. Здесь запись идёт в базу с транзакциями, поэтому параллельные
сохранения либо проходят по очереди, либо одно из них ждёт, но ничего
не теряется.

Почему стандартная библиотека, а не ORM: у проекта нет зависимостей и
не должно появиться. sqlite3 входит в Python.

Устройство:
  * WAL-режим — читатели не блокируют писателя, сайт не «замирает»
    на время сохранения;
  * busy_timeout — если база занята, ждём до 5 секунд, а не падаем
    с «database is locked»;
  * соединение на поток — sqlite3 не любит, когда один connection
    дёргают из разных потоков, а у нас поток на каждый запрос.

Файл базы: data/careerlab.db
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(os.path.dirname(HERE), "data")
DB_PATH = os.path.join(DATA, "careerlab.db")

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    id          TEXT PRIMARY KEY,
    name        TEXT,
    birth_date  TEXT,
    birth_time  TEXT,
    place       TEXT,
    confidence  INTEGER,
    has_tests   INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT,
    data        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_profiles_updated ON profiles(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_profiles_name ON profiles(name);

CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    email       TEXT NOT NULL UNIQUE,
    pass_hash   TEXT NOT NULL,
    salt        TEXT NOT NULL,
    name        TEXT,
    plan        TEXT NOT NULL DEFAULT 'free',
    plan_until  TEXT,
    created_at  TEXT NOT NULL,
    last_seen   TEXT,
    -- 'user' или 'owner'. Владелец видит консоль управления и статистику.
    -- Роль меняется только скриптом на сервере, не через API.
    role        TEXT NOT NULL DEFAULT 'user',
    -- Дата рождения аккаунта. Ставится один раз при регистрации (из анкеты,
    -- которую человек уже заполнил) и больше не меняется: по ней подбираются
    -- тесты и считается возраст. Пустая — у аккаунтов, созданных до этого
    -- изменения; заполняется при первом сохранении анкеты.
    birth_date  TEXT,
    -- Подтверждение родителя для аккаунтов младше 14 лет: до этого возраста
    -- согласие на обработку данных даёт законный представитель (ч. 6 ст. 9
    -- 152-ФЗ), с 14 лет человек согласен сам. Почта родителя хранится, чтобы
    -- было видно, кому отправлено письмо, а отметка о подтверждении — когда
    -- он перешёл по ссылке. Пустое значение значит «родитель ещё не
    -- подтвердил» либо «родитель не требуется».
    parent_email TEXT,
    parent_confirmed_at TEXT,
    -- Когда человек подтвердил свою почту кодом из письма. Пусто —
    -- не подтверждена. Для 14+ это и есть активация: пока пусто, доступ
    -- закрыт, а оплата тем более. Младше 14 школьный тариф работает и без
    -- отметки — их активирует код родителя.
    email_confirmed_at TEXT,
    -- Напоминание о продлении тарифа: для какого plan_until уже уходило
    -- письмо. Пусто — не отправлялось. Оплатили новый год — plan_until
    -- изменился, и напоминание снова актуально (см. accounts.renewal_due).
    renewal_reminded TEXT
);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

CREATE TABLE IF NOT EXISTS sessions (
    token       TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_exp ON sessions(expires_at);

-- Привязка профилей к аккаунтам. В локальном режиме owner_id пустой:
-- приложение однопользовательское, и все профили принадлежат владельцу.
CREATE TABLE IF NOT EXISTS profile_owners (
    profile_id  TEXT PRIMARY KEY,
    owner_id    INTEGER,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_owners_user ON profile_owners(owner_id);

-- Одноразовые ссылки восстановления пароля. Хранится отпечаток токена
-- (SHA-256), а не сам токен: утёкшая база не даёт готовых ссылок сброса.
CREATE TABLE IF NOT EXISTS password_resets (
    token       TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    used        INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_resets_user ON password_resets(user_id);

-- Согласие родителя на обработку данных ребёнка. Отдельная таблица, а не
-- колонка: ссылку можно пересоздать, и история прежних писем остаётся.
-- Хранится отпечаток токена, а не сам токен — по той же причине, что и у
-- восстановления пароля.
CREATE TABLE IF NOT EXISTS parent_consents (
    token        TEXT PRIMARY KEY,
    user_id      INTEGER NOT NULL,
    parent_email TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    confirmed_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_parent_user ON parent_consents(user_id);

-- Коды подтверждения для ребёнка младше 14. Два независимых 4-значных кода:
-- child_code_hash подтверждает почту ребёнка (уходит на его почту),
-- parent_code_hash подтверждает согласие родителя (уходит на почту родителя).
-- Хранятся отпечатки, а не сами коды: утёкшая база не даёт готовых кодов.
-- Ребёнок не может подделать подтверждение родителя (нет доступа к его почте)
-- и наоборот. Одна активная строка на пользователя (PRIMARY KEY по user_id).
CREATE TABLE IF NOT EXISTS parent_codes (
    user_id          INTEGER PRIMARY KEY,
    child_code_hash  TEXT,
    parent_code_hash TEXT,
    parent_email     TEXT NOT NULL,
    created_at       TEXT NOT NULL,
    expires_at       TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Реестр писем с кодами подтверждения. Одна строка на отправку, а не на
-- аккаунт: видно историю (сколько раз просили) и видно, что именно
-- подтверждали — собственную почту (purpose='child') или согласие родителя
-- (purpose='parent'). Отсюда же «память»: адрес + назначение, а не адрес
-- целиком, иначе подтверждение одного адреса стирало бы подтверждение
-- другого ящика в той же семье.
-- Токен — отпечаток, а не сам код: утёкшая база не даёт готовых кодов.
CREATE TABLE IF NOT EXISTS email_confirmations (
    token        TEXT PRIMARY KEY,
    user_id      INTEGER NOT NULL,
    email        TEXT NOT NULL,
    purpose      TEXT NOT NULL DEFAULT 'child',
    ip           TEXT,
    created_at   TEXT NOT NULL,
    confirmed_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_email_conf_user ON email_confirmations(user_id);
CREATE INDEX IF NOT EXISTS idx_email_conf_addr ON email_confirmations(email);

-- Связь аккаунтов внутри семьи: у ребёнка может быть свой аккаунт (например,
-- на телефоне), а у родителя — семейный тариф. После подтверждения оба
-- видят анкету и результаты тестов ребёнка. Код — тот же 4-значный, что и у
-- подтверждения почты: родитель отправляет приглашение на почту ребёнка,
-- ребёнок вводит код у себя в аккаунте. Хранится отпечаток кода, а не сам
-- код. Один ребёнок привязан не больше чем к одному родителю.
CREATE TABLE IF NOT EXISTS family_links (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id    INTEGER NOT NULL,
    child_id     INTEGER NOT NULL UNIQUE,
    code_hash    TEXT,
    status       TEXT NOT NULL DEFAULT 'pending',
    created_at   TEXT NOT NULL,
    confirmed_at TEXT,
    FOREIGN KEY (parent_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (child_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_family_parent ON family_links(parent_id);

-- Сколько анкет аккаунт создал за оплаченный период. Удаление анкеты место
-- не возвращает: иначе «создал, удалил, создал следующего» отдавало бы
-- доступ любому числу людей за одну оплату. Счётчик обнуляется, когда
-- тариф выдан или продлён (accounts.grant_plan).
CREATE TABLE IF NOT EXISTS profile_uses (
    user_id    INTEGER PRIMARY KEY,
    used       INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
"""


def _connect() -> sqlite3.Connection:
    """Соединение для текущего потока. Открывается один раз на поток."""
    conn = getattr(_local, "conn", None)
    if conn is not None:
        return conn
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=5.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    # WAL: чтение не ждёт записи. NORMAL — безопасный компромисс
    # «скорость / надёжность»: при сбое питания теряется максимум
    # последняя транзакция, но база не портится.
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    _local.conn = conn
    return conn


def init():
    """Создать схему. Вызывается при старте, повторный вызов безопасен."""
    conn = _connect()
    conn.executescript(SCHEMA)
    _migrate(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    """Довести старую базу до текущей схемы, не теряя данные.

    CREATE TABLE IF NOT EXISTS не добавляет новые колонки в уже
    существующую таблицу, поэтому каждая такая колонка проверяется
    отдельно. Всё, что здесь делается, — безопасно повторять.
    """
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "role" not in cols:
        conn.execute(
            "ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
        # Первый зарегистрированный — владелец: на сервере это аккаунт
        # хозяина, он и должен получить консоль.
        row = conn.execute(
            "SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
        if row:
            conn.execute("UPDATE users SET role='owner' WHERE id=?", (row["id"],))

    # Согласия: дата согласия на обработку данных, отметка «мне нет 14» и
    # необязательная подписка на письма. Хранятся отдельно, потому что
    # отзыв одного согласия не должен стирать другое, а по 152-ФЗ нужно
    # доказать, что согласие было дано и когда.
    # Дата рождения: у старых аккаунтов её нет. Пустое значение означает
    # «ещё не задана» — её ставит первая сохранённая анкета, дальше колонка
    # заблокирована (см. accounts.set_birth_date).
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "birth_date" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN birth_date TEXT")

    cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "consent_at" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN consent_at TEXT")
    if "consent_news" not in cols:
        conn.execute(
            "ALTER TABLE users ADD COLUMN consent_news INTEGER NOT NULL DEFAULT 0")
    if "consent_parent" not in cols:
        conn.execute(
            "ALTER TABLE users ADD COLUMN consent_parent INTEGER NOT NULL DEFAULT 0")

    # Кто подтвердил согласие родителя и когда. Раньше отметка была одной
    # галочкой «мне нет 14», которую ставил сам ребёнок; теперь возраст
    # считается из даты рождения, а подтверждение приходит с почты родителя.
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "parent_email" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN parent_email TEXT")
    if "parent_confirmed_at" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN parent_confirmed_at TEXT")

    # Подтверждение собственной почты. У аккаунтов, созданных раньше, отметки
    # нет — и это правильно: их почту никто не проверял. Появится она после
    # перехода по ссылке из письма.
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "email_confirmed_at" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN email_confirmed_at TEXT")

    # Напоминание о продлении тарифа. У старых аккаунтов колонки нет — и это
    # правильно: напоминание ещё не отправлялось, оно уйдёт при приближении
    # срока (см. accounts.renewal_due).
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "renewal_reminded" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN renewal_reminded TEXT")

    # Коды подтверждения: схема сменилась с одного 4-значного кода на два
    # независимых (ребёнку и родителю). Старая таблица с колонкой code_hash
    # несовместима: код живёт сутки и пересоздаётся при любой отправке,
    # поэтому её безопасно удалить и создать заново.
    pc_cols = {row["name"] for row in conn.execute("PRAGMA table_info(parent_codes)")}
    if pc_cols and "child_code_hash" not in pc_cols:
        conn.execute("DROP TABLE parent_codes")
        conn.executescript(SCHEMA)

    # Реестр писем с кодами: раньше в таблицу писалась одна строка на аккаунт
    # («auto-<id>», при подтверждении). Теперь строка — на отправку, с назначением
    # и адресом. Старые строки читаются как подтверждения собственной почты:
    # purpose='child' проставляется тем же значением по умолчанию.
    ec_cols = {row["name"] for row in conn.execute("PRAGMA table_info(email_confirmations)")}
    if ec_cols and "purpose" not in ec_cols:
        conn.execute("ALTER TABLE email_confirmations ADD COLUMN purpose TEXT"
                     " NOT NULL DEFAULT 'child'")
    if ec_cols and "ip" not in ec_cols:
        conn.execute("ALTER TABLE email_confirmations ADD COLUMN ip TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_email_conf_addr"
                 " ON email_confirmations(email)")

    # Счётчик созданных анкет. У существующих аккаунтов стартуем с того,
    # сколько анкет у них есть сейчас, — иначе они получили бы лишние места.
    # INSERT OR IGNORE безопасен при каждом запуске: у кого строка уже есть,
    # её не трогаем (там идут и удалённые анкеты).
    conn.execute(
        """INSERT OR IGNORE INTO profile_uses (user_id, used, updated_at)
           SELECT owner_id, COUNT(*), ? FROM profile_owners
           WHERE owner_id IS NOT NULL GROUP BY owner_id""",
        (now(),))


def close_thread() -> None:
    """Закрыть соединение текущего потока (нужно в тестах)."""
    conn = getattr(_local, "conn", None)
    if conn is not None:
        conn.close()
        _local.conn = None


def now() -> str:
    """Метка времени с миллисекундами.

    Секундной точности мало: `profile_version` (эта метка) входит в ключ
    кэша портрета и типологии. Анкета и сохранённый тест попадают в одну
    секунду — и кэш отдавал бы ответ, посчитанный до теста.
    """
    return time.strftime("%Y-%m-%dT%H:%M:%S") + ".%03d" % (int(time.time() * 1000) % 1000)


# ------------------------------------------------------------------ профили

def save_profile(prof: dict, owner_id: int | None = None) -> dict:
    """Сохранить профиль. Возвращает его же, с обновлённым saved_at."""
    pid = prof["id"]
    prof["saved_at"] = now()
    b = prof.get("birth") or {}
    conn = _connect()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            """INSERT INTO profiles
                 (id, name, birth_date, birth_time, place, confidence,
                  has_tests, updated_at, data)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 name=excluded.name, birth_date=excluded.birth_date,
                 birth_time=excluded.birth_time, place=excluded.place,
                 confidence=excluded.confidence, has_tests=excluded.has_tests,
                 updated_at=excluded.updated_at, data=excluded.data""",
            (pid, b.get("name"), b.get("date"), b.get("time"), b.get("place"),
             prof.get("confidence"), 1 if prof.get("tests") else 0,
             prof["saved_at"], json.dumps(prof, ensure_ascii=False)))
        # Владелец проставляется один раз: при повторном сохранении
        # существующего профиля не перезаписываем его чужим аккаунтом.
        conn.execute(
            """INSERT INTO profile_owners (profile_id, owner_id, created_at)
               VALUES (?,?,?)
               ON CONFLICT(profile_id) DO NOTHING""",
            (pid, owner_id, prof["saved_at"]))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return prof


def load_profile(pid: str) -> dict | None:
    row = _connect().execute(
        "SELECT data FROM profiles WHERE id=?", (pid,)).fetchone()
    if not row:
        return None
    try:
        return json.loads(row["data"])
    except ValueError:
        return None


def find_profile_id_by_prefix(prefix: str) -> str | None:
    """id первой анкеты, которая начинается с данного префикса.

    Префикс — детерминированная часть id профиля (транслит имени + дата);
    у самого id есть случайный суффикс (находка Б1), поэтому точное
    совпадение по id не работает. Префикс содержит только [a-z0-9-],
    символов-шаблонов LIKE в нём нет.
    """
    row = _connect().execute(
        "SELECT id FROM profiles WHERE id LIKE ? LIMIT 1",
        (prefix + "%",)).fetchone()
    return row["id"] if row else None


def profile_version(pid: str) -> str:
    """Версия анкеты для кэша расчётов: время последнего сохранения.

    Портрет и типология зависят только от анкеты, поэтому кэш сверяет эту
    отметку. Отдельный лёгкий запрос дешевле, чем хранить в памяти копию
    всей анкеты ради сравнения.
    """
    row = _connect().execute(
        "SELECT updated_at FROM profiles WHERE id=?", (pid,)).fetchone()
    return (row["updated_at"] or "") if row else ""


def delete_profile(pid: str) -> bool:
    conn = _connect()
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute("DELETE FROM profiles WHERE id=?", (pid,))
        conn.execute("DELETE FROM profile_owners WHERE profile_id=?", (pid,))
        conn.execute("COMMIT")
        return cur.rowcount > 0
    except Exception:
        conn.execute("ROLLBACK")
        raise


def list_profiles(owner_id: int | None = None) -> list[dict]:
    """Краткий список для переключателя профилей.

    owner_id=None — все профили (локальный режим).
    owner_id=N — только профили этого аккаунта.
    """
    if owner_id is None:
        rows = _connect().execute(
            """SELECT id, name, birth_date, birth_time, place, confidence,
                      has_tests, updated_at
               FROM profiles ORDER BY name, birth_date""").fetchall()
    else:
        rows = _connect().execute(
            """SELECT p.id, p.name, p.birth_date, p.birth_time, p.place,
                      p.confidence, p.has_tests, p.updated_at
               FROM profiles p
               JOIN profile_owners o ON o.profile_id = p.id
               WHERE o.owner_id = ?
               ORDER BY p.name, p.birth_date""", (owner_id,)).fetchall()
    return [{
        "id": r["id"],
        "name": r["name"],
        "date": r["birth_date"],
        "time": r["birth_time"],
        "place": r["place"],
        "confidence": r["confidence"],
        "has_tests": bool(r["has_tests"]),
        "updated_at": r["updated_at"],
    } for r in rows]


def active_profile(owner_id: int | None = None) -> dict | None:
    """Последний сохранённый профиль — его показываем при открытии."""
    items = list_profiles(owner_id)
    if not items:
        return None
    items.sort(key=lambda e: e.get("updated_at") or "", reverse=True)
    return load_profile(items[0]["id"])


def owner_of(pid: str) -> int | None:
    row = _connect().execute(
        "SELECT owner_id FROM profile_owners WHERE profile_id=?", (pid,)).fetchone()
    return row["owner_id"] if row else None


def claim(pid: str, owner_id: int) -> bool:
    """Привязать бесхозный профиль к аккаунту (первый вход)."""
    cur = _connect().execute(
        """UPDATE profile_owners SET owner_id=?
           WHERE profile_id=? AND owner_id IS NULL""", (owner_id, pid))
    # rowcount, а не total_changes: второй считает все правки соединения
    # за время жизни и всегда возвращал бы True.
    return cur.rowcount > 0


# ------------------------------------------------- счётчик анкет аккаунта

def slots_used(user_id: int) -> int:
    """Сколько анкет аккаунт уже создал за оплаченный период."""
    row = _connect().execute(
        "SELECT used FROM profile_uses WHERE user_id=?", (user_id,)).fetchone()
    return int(row["used"]) if row else 0


def use_slot(user_id: int) -> int:
    """Отметить создание анкеты. Удаление место не возвращает."""
    conn = _connect()
    conn.execute(
        """INSERT INTO profile_uses (user_id, used, updated_at)
           VALUES (?, 1, ?)
           ON CONFLICT(user_id) DO UPDATE SET
             used = used + 1, updated_at = excluded.updated_at""",
        (user_id, now()))
    return slots_used(user_id)


def reset_slots(user_id: int) -> None:
    """Новый оплаченный период — новые места (вызывается при выдаче тарифа)."""
    conn = _connect()
    conn.execute(
        """INSERT INTO profile_uses (user_id, used, updated_at)
           VALUES (?, 0, ?)
           ON CONFLICT(user_id) DO UPDATE SET
             used = 0, updated_at = excluded.updated_at""",
        (user_id, now()))


# ------------------------------------------------------------------ миграция

def migrate_json_profiles(folder: str) -> int:
    """Перенести JSON-профили в базу. Повторный запуск безопасен.

    Возвращает число перенесённых файлов. Старые файлы не удаляем:
    если что-то пойдёт не так, данные останутся на месте.
    """
    if not os.path.isdir(folder):
        return 0
    moved = 0
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(folder, name)
        try:
            with open(path, encoding="utf-8") as f:
                prof = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(prof, dict) or "birth" not in prof or not prof.get("id"):
            continue
        # Уже есть в базе — не трогаем: свежая запись важнее старого файла.
        if load_profile(prof["id"]):
            continue
        try:
            save_profile(prof)
            moved += 1
        except Exception:
            continue
    return moved
