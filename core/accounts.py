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
import os
import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta

from core import db
from core import disposable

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
    # Одноразовый ящик не подтверждает ничего: код уходит на адрес, который
    # создан минуту назад и через час недоступен. Проверка здесь, а не в
    # интерфейсе: галочку в браузере можно не отправить.
    if disposable.is_disposable(email):
        return ("укажите постоянную почту: на одноразовый ящик приходит код "
                "подтверждения, а войти в аккаунт потом нужно с этой же почты")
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

# С какого возраста человек считается взрослым: до этого тариф школьный,
# а согласие на обработку данных даёт родитель.
ADULT_AGE = 18

# С какого возраста подросток сам даёт согласие на обработку персональных
# данных (ч. 6 ст. 9 закона № 152-ФЗ, в ред. 266-ФЗ, действует с 01.09.2022):
# до этого срока согласие даёт законный представитель. Школьный тариф при
# этом остаётся до 18 лет — это коммерческое правило, а не требование закона.
PARENT_CONSENT_AGE = 14

# Сервис рассчитан на школьников: тесты, портрет и подбор профессий имеют
# смысл, когда человек уже учится. Младше — анкета заполняется родителем
# «за ребёнка», и получившийся расчёт ничего не объясняет. Границу можно
# поменять здесь, она же проверяется и в браузере, и на сервере.
MIN_AGE = 6
MAX_AGE = 110

# Пороги пометки подозрительности в реестре подтверждений (см.
# `email_suspicious`). Это метка для человека в консоли, а не отказ в доступе:
# у семьи может быть два-три аккаунта с одним адресом родителя, и класс за
# одним NAT даёт один IP на много адресов.
EMAIL_SHARED_ACCOUNTS = 3
EMAIL_SHARED_IP_ADDRESSES = 3


def check_birth_date(value: str) -> str | None:
    """Что не так с датой рождения. None — если всё в порядке.

    Проверяется на сервере, а не только в браузере: атрибут max у поля типа
    date браузер показывает как подсказку, но значение всё равно можно
    вписать руками или отправить мимо формы. Один раз попавшая в базу дата
    больше не меняется — поэтому проверка должна быть строгой.
    """
    raw = (value or "").strip()
    if not raw:
        return "нужна дата рождения"
    if len(raw) != 10:
        return "дата рождения указана неправильно — нужен год, месяц и день"
    try:
        born = date.fromisoformat(raw)
    except ValueError:
        return "дата рождения указана неправильно — нужен год, месяц и день"
    today = date.today()
    if born > today:
        return "дата рождения не может быть в будущем"
    years = today.year - born.year
    if (today.month, today.day) < (born.month, born.day):
        years -= 1
    if years < MIN_AGE:
        return (f"сервис рассчитан на школьников от {MIN_AGE} лет — "
                f"по этой дате получается {years}")
    if years > MAX_AGE:
        return "проверьте год рождения — он выглядит ошибочным"
    return None


def age_of(birth_date: str, today: date | None = None) -> int | None:
    """Полных лет по дате рождения. None — если дата не задана или кривая.

    Считается от текущей даты, а не от года: «2010» без месяца и дня age не
    определить, и тогда человек остаётся взрослым — иначе школьникам
    приходилось бы подтверждать родителя из-за опечатки в анкете.
    """
    value = (birth_date or "").strip()[:10]
    if len(value) != 10:
        return None
    try:
        born = date.fromisoformat(value)
    except ValueError:
        return None
    today = today or date.today()
    if born > today:
        return None
    years = today.year - born.year
    if (today.month, today.day) < (born.month, born.day):
        years -= 1
    return years if years >= 0 else None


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
        # Кто из взрослых подтвердил обработку данных ребёнка и когда.
        "parent_email": (row["parent_email"] if "parent_email" in keys else "") or "",
        "parent_confirmed_at": (row["parent_confirmed_at"]
                                if "parent_confirmed_at" in keys else "") or "",
        # Подтверждена ли его собственная почта. Пустая строка — нет.
        "email_confirmed_at": (row["email_confirmed_at"]
                               if "email_confirmed_at" in keys else "") or "",
        # Для какого plan_until уже уходило напоминание о продлении.
        # Пустая строка — не отправлялось.
        "renewal_reminded": (row["renewal_reminded"]
                             if "renewal_reminded" in keys else "") or "",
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
             consent: bool = False,
             consent_news: bool = False, consent_parent: bool = False,
             birth_date: str = "", parent_email: str = ""
             ) -> tuple[dict | None, str | None]:
    """Создать аккаунт. Возвращает (пользователь, ошибка).

    consent — согласие на обработку персональных данных (152-ФЗ). Обязательно:
    без него нет законного основания обрабатывать данные, поэтому регистрация
    отклоняется. Галочку ставит человек в браузере, но проверить её должен
    сервер: иначе согласие остаётся лишь галочкой в вёрстке, и в споре
    нечем подтвердить, что человек его поставил.

    consent_news — отдельное согласие на письма о новинках (38-ФЗ «О рекламе»),
    по умолчанию False: молчание не считается согласием.
    consent_parent — устаревший параметр: галочки «я родитель» в форме больше
    нет, её убрали как ничего не доказывающую. Согласие младше 14 подтверждает
    сам законный представитель — на его почту уходит 4-значный код, и ребёнок
    вводит его в своём аккаунте (см. verify_parent_code); отметка согласия
    пишется в parent_confirmed_at. Параметр оставлен в API для совместимости,
    форма его не отправляет.

    birth_date — дата рождения из уже заполненной анкеты. Человек регистрируется
    не «в пустую», а сразу после того, как ввёл свои данные и увидел результат,
    поэтому дата берётся оттуда и с этого момента зафиксирована. По ней же
    определяется возраст: до 18 лет аккаунт сразу получает школьный тариф,
    потому что взрослый платный тариф ребёнку просто не подходит.

    parent_email — почта родителя, которому уйдёт письмо со ссылкой
    подтверждения. Обязательна младше 14; с 14 лет — по желанию (для платных
    функций и восстановления доступа). Пустая строка значит «родитель
    не указан и подтверждения нет».
    """
    email = (email or "").strip().lower()
    # Согласие на обработку ПДн — первое, что проверяется: без него
    # аккаунт не создаётся вообще, даже с валидной почтой и паролем.
    if not consent:
        return None, ("нужно согласие на обработку персональных данных — "
                      "отметьте галочку")
    bad = check_email(email) or check_password(password)
    if bad:
        return None, bad
    if by_email(email):
        return None, "эта почта уже зарегистрирована — войдите"

    birth_date = (birth_date or "").strip()[:10]
    bad = check_birth_date(birth_date)
    if bad:
        return None, bad
    age = age_of(birth_date)
    minor = age is not None and age < ADULT_AGE
    # Младше 14: согласие даёт законный представитель — почта родителя
    # обязательна, иначе подтверждать согласие некому.
    # 14 и старше: человек сам даёт согласие на обработку данных
    # (ч. 6 ст. 9 152-ФЗ); почта родителя может быть указана дополнительно
    # — для платных функций и восстановления доступа к аккаунту.
    if age is not None and age < PARENT_CONSENT_AGE:
        p_email = (parent_email or "").strip().lower()
        bad = check_email(p_email)
        if bad:
            return None, "укажите почту родителя — без неё аккаунт ребёнка не создать"
        if p_email == email:
            return None, "почта родителя должна отличаться от почты ребёнка"
    else:
        p_email = (parent_email or "").strip().lower() or None
        if p_email and p_email == email:
            p_email = None
    # consent_parent — устаревший флаг: галочки «я родитель» в форме нет.
    # Значение пишется только если старый клиент всё же прислал параметр
    # вместе с почтой родителя; настоящее согласие фиксируется в
    # parent_confirmed_at после ввода кода родителя.
    stored_parent = 1 if (consent_parent and p_email) else 0

    salt = secrets.token_hex(16)
    conn = db._connect()
    first = count_users() == 0
    # Кому достаётся роль владельца. Раньше им становился первый
    # зарегистрированный — на публичном сервере это значит, что захватить
    # консоль мог любой, кто успеет зарегистрироваться раньше хозяина.
    # Теперь владельца задаёт сервер: KL_OWNER_EMAIL (адрес из env).
    # Правило «первый» остаётся только для локального запуска без env,
    # где за компьютером сидит один человек.
    owner_email = (os.environ.get("KL_OWNER_EMAIL") or "").strip().lower()
    make_owner = (email == owner_email) if owner_email else first
    # Стартовый тариф по возрасту. Незрелому — школьный (бесплатный и
    # подходящий), взрослому — взрослый (платный): «free» в PLANS нет, а
    # access_state считает его бесплатным и без ограничений, из-за чего
    # взрослый получал полный доступ без оплаты. Владелец получает school:
    # за администратора тариф не платят, и блокировать его не за что.
    if make_owner:
        start_plan = "school"
    elif minor:
        start_plan = "school"
    else:
        start_plan = "adult"
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            """INSERT INTO users (email, pass_hash, salt, name, plan, created_at,
                                  role, consent_at, consent_news, consent_parent,
                                  birth_date, parent_email)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (email, _hash(password, salt), salt, (name or "").strip()[:60],
             start_plan, _now(), "owner" if make_owner else "user",
             # consent_at — момент согласия на обработку ПДн, а не момент
             # создания аккаунта: пишется только когда согласие есть.
             _now() if consent else None,
             1 if consent_news else 0, stored_parent,
             birth_date, p_email))
        user_id = cur.lastrowid
        # Владелец забирает профили, созданные до появления аккаунтов:
        # иначе на сервере они станут ничьими и пропадут из интерфейса.
        if make_owner:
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
    # Новый оплаченный период — новые места под анкеты. Удалённые анкеты
    # место не возвращают, поэтому без сброса при оплате человек, удаливший
    # анкету, остался бы без возможности создать новую до конца срока.
    db.reset_slots(user_id)
    return _row_user(conn.execute("SELECT * FROM users WHERE id=?",
                                  (user_id,)).fetchone())


def grant_free_plan(user_id: int, plan: str) -> dict | None:
    """Выдать бесплатный тариф. Возвращает пользователя или None.

    Школьный тариф бесплатен и срока не имеет, поэтому plan_until остаётся
    пустым: у grant_plan есть days, и «бесплатный всегда» с витрины иначе
    разъехались бы с базой. Платные тарифы так не выдаются — их даёт только
    оплата или владелец из консоли.
    """
    conn = db._connect()
    row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        return None
    conn.execute("UPDATE users SET plan=?, plan_until='' WHERE id=?",
                 (plan, user_id))
    return _row_user(conn.execute("SELECT * FROM users WHERE id=?",
                                  (user_id,)).fetchone())


def upgrade_plan(user_id: int, plan: str) -> dict | None:
    """Сменить тариф без продления срока — доплата за разницу цен.

    Покупатель уже оплатил год на старом тарифе; доплата (например,
    взрослый → семейный, 1000 ₽) даёт новый тариф до конца оплаченного
    срока. Срок намеренно не продлевается: иначе доплата 1000 ₽ выдавала бы
    ещё один полный год. Вызывающий код создаёт заказ с пометкой upgrade
    только когда старый тариф активен, так что сюда доплата с пустым или
    истёкшим plan_until не должна приходить.
    """
    conn = db._connect()
    row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        return None
    conn.execute("UPDATE users SET plan=? WHERE id=?", (plan, user_id))
    return _row_user(conn.execute("SELECT * FROM users WHERE id=?",
                                  (user_id,)).fetchone())


def slots_used(user_id: int) -> int:
    """Сколько анкет аккаунт создал за оплаченный период (удалённые считаются)."""
    return db.slots_used(user_id)


def use_slot(user_id: int) -> int:
    """Отметить создание новой анкеты. Место за удалённую не возвращается."""
    return db.use_slot(user_id)


def set_birth_date(user_id: int, birth_date: str) -> bool:
    """Зафиксировать дату рождения. False — если она уже стоит.

    Дата задаётся один раз: по ней подбираются тесты и считается возраст, а
    менять её потом — значит переписать историю аккаунта. Если человек ошибся
    в годе, это разбирается через поддержку, а не кнопкой в интерфейсе.
    """
    value = (birth_date or "").strip()[:10]
    if not value or check_birth_date(value):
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
    # Ссылка приходит в почту, значит владение ящиком доказано. Заодно
    # закрываем вопрос неподтверждённой почты: человек, который забыл пароль
    # и не успел подтвердить адрес, получает доступ обратно и подтверждение
    # сразу — без второго письма и без потери аккаунта.
    conn.execute(
        """UPDATE users SET email_confirmed_at=? WHERE id=? AND email_confirmed_at IS NULL""",
        (_now(), row["user_id"]))
    return None


# ------------------------------------------------------- своя почта
#
# До этого момента проверка почты ограничивалась видом строки: зарегистрироваться
# можно было на любой выдуманный адрес, и никто бы не заметил. Последствия:
# сброс пароля уходит в пустоту, а чек по 54-ФЗ — тоже, и человек теряет
# доступ, за который уже заплатил. Поэтому для 14+ неподтверждённая почта
# закрывает и доступ, и оплату: код из письма — это и есть активация аккаунта.
# Младше 14 школьный тариф работает без отметки — их активирует код родителя.
#
# Подтверждение — 4-значный код на почту владельца (см. create_email_code):
# ссылка в письме раньше, но код короче и не требует открывать почту ради
# перехода по ссылке.


def email_status(user: dict | None) -> dict:
    """Подтверждена ли почта и нужно ли её подтверждать.

    Для ребёнка младше 14 отдельная плашка «подтвердите почту» не нужна:
    аккаунт активирует код родителя, а оплата ребёнку <14 и так закрыта.
    Поэтому needed=False (плашка не показывается). Но confirmed возвращаем
    реально: код родителя подтверждает и почту автоматически, и это должно
    быть видно.

    code_pending — живой ли код подтверждения почты: 4 цифры из письма на
    почту владельца. С 14 лет подтверждение идёт кодом, а не ссылкой, и
    поле ввода показывается, пока код жив.
    """
    if not user:
        return {"needed": False, "confirmed": False, "email": "",
                "confirmed_at": "", "code_pending": False}
    confirmed_at = user.get("email_confirmed_at") or ""
    state = parent_codes_state(user["id"])
    code_pending = bool(state["child"] and not confirmed_at)
    # Младше 14: плашку не показываем (needed=False), но confirmed — честно.
    if needs_parent(user):
        return {"needed": False, "confirmed": bool(confirmed_at),
                "email": user.get("email") or "",
                "confirmed_at": confirmed_at, "code_pending": code_pending}
    return {
        "needed": True,
        "confirmed": bool(confirmed_at),
        "email": user.get("email") or "",
        "confirmed_at": confirmed_at,
        "code_pending": code_pending,
    }


def email_confirmed(user: dict | None) -> bool:
    return bool((user or {}).get("email_confirmed_at"))


def create_email_code(user_id: int) -> str | None:
    """Создать 4-значный код подтверждения почты владельца. None — нет аккаунта
    или почта уже подтверждена.

    Схема та же, что и у кода ребёнка младше 14: код уходит на почту самого
    владельца и вводится в профиле — ссылка не нужна. Хранится он в parent_codes
    как child-отпечаток (parent-отпечаток пуст: с 14 лет согласие родителя не
    подтверждают), поэтому проверка идёт через verify_child_code.
    """
    user = by_id(user_id)
    if not user:
        return None
    if email_confirmed(user):
        return None
    code = _new_4digit()
    now = _now()
    expires = (datetime.now() + timedelta(minutes=PARENT_CODE_MINUTES)
               ).strftime("%Y-%m-%dT%H:%M:%S")
    conn = db._connect()
    # Прежний код гасим: новая отправка не должна конфликтовать со старой.
    conn.execute(
        """INSERT OR REPLACE INTO parent_codes
           (user_id, child_code_hash, parent_code_hash, parent_email,
            created_at, expires_at)
           VALUES (?,?,NULL,'',?,?)""",
        (user_id, _hash_parent_code(user_id, code, "child"), now, expires))
    return code


# ------------------------------------------------------- согласие родителя
#
# Подросток заводит аккаунт сам, а подтверждение приходит со взрослой почты.
# Ребёнку и родителю уходит по 4 цифры (см. create_parent_codes ниже);
# ребёнок вводит оба кода в своём аккаунте — переходить по ссылке не нужно.

def needs_parent(user: dict | None) -> bool:
    """Требуется ли подтверждение родителя этому аккаунту.

    Считается по дате рождения: младше 14 — подтверждает законный
    представитель (ч. 6 ст. 9 152-ФЗ: с 14 лет согласие человек даёт сам).
    Для аккаунтов без даты (созданных до того, как она стала обязательной)
    подтверждение не навязываем: иначе пришлось бы блокировать людей, которые
    уже пользуются сервисом.
    """
    if not user:
        return False
    age = age_of(user.get("birth_date") or "")
    return age is not None and age < PARENT_CONSENT_AGE


def parent_status(user: dict | None) -> dict:
    """Коротко: нужна ли отметка родителя и стоит ли она."""
    if not user:
        return {"needed": False, "email": "", "confirmed": False,
                "child_pending": False, "parent_pending": False}
    confirmed = bool(user.get("parent_confirmed_at"))
    # Какие коды ещё ждут ввода: почта ребёнка и согласие родителя — отдельно.
    email_ok = bool(user.get("email_confirmed_at"))
    state = parent_codes_state(user["id"]) if needs_parent(user) else \
        {"child": False, "parent": False, "active": False}
    return {
        "needed": needs_parent(user),
        "email": user.get("parent_email") or "",
        "confirmed": confirmed,
        "confirmed_at": user.get("parent_confirmed_at") or "",
        # Код ребёнка ждёт ввода, пока почта не подтверждена и код жив.
        "child_pending": bool(state["child"] and not email_ok),
        # Код родителя ждёт ввода, пока согласие не подтверждено и код жив.
        "parent_pending": bool(state["parent"] and not confirmed),
    }


# ------------------------------------------------------- доступ к сервису
#
# Аккаунт может быть закрыт по двум причинам, и обе — не ошибка, а правило:
#
# 1. Человек вырос. Школьный тариф выдаётся по дате рождения, когда на
#    момент регистрации меньше 18 лет. В день восемнадцатилетия основание
#    исчезает: школьный доступ бесплатный именно для школьников. Данные не
#    удаляются — человек выбирает взрослый тариф и продолжает с того же места.
#    Раньше этого не было вовсе: зарегистрировался в 17 — и взрослый человек
#    пользовался бесплатно сколько угодно.
#
# 2. Закончился оплаченный год. plan_until раньше записывался, но нигде не
#    проверялся, то есть «оплата за год» фактически была бессрочной.

def access_state(user: dict | None) -> dict:
    """Можно ли пользователю пользоваться сервисом.

    {"ok": True} — можно.
    {"ok": False, "reason": ..., "message": ..., "action": ...} — нельзя.

    Владелец не блокируется: это администратор сервиса, и закрывать ему
    доступ к собственным анкетам не за что.
    """
    if not user:
        return {"ok": True}
    if (user.get("role") or "user") == "owner":
        return {"ok": True}

    # 0. Почта не подтверждена, а человек уже 14+: доступ закрыт до кода.
    # Младше 14 не трогаем: их активирует код родителя, а до него школьный
    # тариф и так бесплатный. Аккаунты без даты рождения (заведённые до того,
    # как она стала обязательной) тоже не трогаем: возраст не известен, и
    # блокировать таких — значит закрыть людей, которые уже пользуются.
    age = age_of(user.get("birth_date") or "")
    # Школьнику доступ возвращается бесплатно — экран блокировки должен
    # знать об этом, чтобы предложить одну кнопку вместо похода на витрину.
    minor = age is not None and age < ADULT_AGE
    if (age is not None and age >= 14
            and not email_confirmed(user)):
        return {
            "ok": False,
            "reason": "email",
            "message": ("Подтвердите почту кодом из письма — он отправлен на "
                        "вашу почту. Введите его, и доступ откроется."),
            "action": "email",
            "school_ok": minor,
        }

    plan = user.get("plan") or "free"

    # 0. План не из витрины (например, устаревший «free») — это не
    # бесплатное состояние, а «тариф не выбран». Полный доступ без оплаты
    # не даём: иначе взрослый с таким планом пользовался бы сервисом даром.
    try:
        from core import billing as _billing
        known = set(_billing.PLANS)
    except Exception:
        known = {"school", "adult", "family"}
    if plan not in known:
        return {
            "ok": False,
            "reason": "noplan",
            "message": ("Тариф не выбран. Выберите школьный (бесплатно) или "
                        "один из платных, и доступ вернётся."),
            "action": "plan",
            "school_ok": minor,
        }

    # 1. Вырос из школьного тарифа.
    if plan == "school" and age is not None and age >= ADULT_AGE:
        return {
            "ok": False,
            "reason": "adult",
            "message": ("Вам уже 18 — школьный тариф действует до "
                        "совершеннолетия. Анкеты и ответы тестов на месте: "
                        "выберите взрослый или семейный тариф, и доступ "
                        "вернётся."),
            "action": "plan",
            "school_ok": False,
        }

    # 2. Платный тариф без оплаченного срока. Взрослый или семейный тариф
    # доступен только после оплаты: plan_until проставляется при выдаче
    # тарифа (grant_plan) и хранит дату конца оплаченного года. Пустой
    # plan_until значит «тариф не оплачен» — полный доступ без оплаты не
    # даём. Это и есть защита от «аккаунт авторизовался без оплаты».
    until = (user.get("plan_until") or "").strip()
    if plan in ("adult", "family") and not until:
        # Отдельная причина, а не «noplan»: тариф человек выбрал, но не
        # оплатил. На экране блокировки это разные действия — «выберите
        # тариф» и «оплатите», и смешивать их нельзя.
        return {
            "ok": False,
            "reason": "nopay",
            "message": ("Тариф не оплачен. Оплатите взрослый или семейный — "
                        "и доступ вернётся. Анкеты и ответы тестов на месте."),
            "action": "pay",
            "school_ok": minor,
        }

    # 3. Закончился оплаченный год. Школьный тариф срока не имеет —
    # «школьный доступ бесплатный всегда» написано на витрине.
    if plan in ("adult", "family") and until and until < date.today().isoformat():
        return {
            "ok": False,
            "reason": "expired",
            "message": ("Оплаченный год закончился. Анкеты и ответы тестов "
                        "на месте: продлите тариф, и доступ вернётся."),
            "action": "plan",
            "school_ok": minor,
        }

    return {"ok": True}


# ---------------------------------------------------- напоминание о продлении
#
# Автопродления нет — это правило продукта, а не недоделка: подписки не
# оформляются, «забыл отписаться» не бывает. Но и молча терять доступ через
# год нечестно: за неделю до конца оплаченного срока уходит одно письмо,
# а на экране закрытого аккаунта есть кнопка «продлить».

RENEWAL_REMINDER_DAYS = 7


def renewal_due(user: dict | None) -> bool:
    """Пора ли напомнить о продлении тарифа.

    Одно письмо на оплаченный срок: отметка хранит дату plan_until, для
    которой напоминание уже уходило. Оплатили новый год — plan_until
    изменился, и напоминание снова актуально.
    """
    if not user:
        return False
    if (user.get("role") or "user") == "owner":
        return False
    plan = user.get("plan") or ""
    until = (user.get("plan_until") or "").strip()[:10]
    if plan not in ("adult", "family") or not until:
        return False
    if (user.get("renewal_reminded") or "").strip()[:10] == until:
        return False
    try:
        left = (datetime.strptime(until, "%Y-%m-%d").date() - date.today()).days
    except ValueError:
        return False
    return 0 <= left <= RENEWAL_REMINDER_DAYS


def mark_renewal_reminded(user_id: int, until: str) -> None:
    """Запомнить, для какого срока напоминание уже отправлено."""
    conn = db._connect()
    conn.execute("UPDATE users SET renewal_reminded=? WHERE id=?",
                 ((until or "").strip()[:10], user_id))


# -------------------------------------------- коды подтверждения (ребёнок <14)
#
# Схема для младше 14: два независимых 4-значных кода.
#   * child_code  — уходит на почту ребёнка, подтверждает его почту;
#   * parent_code — уходит на почту родителя, подтверждает согласие (152-ФЗ).
# Ребёнок вводит оба в своём аккаунте. Разделение нужно, чтобы никто не мог
# подделать чужую половину: ребёнок не видит почту родителя, родитель — почту
# ребёнка. Оба кода одноразовые и живут сутки.

# Код живёт 15 минут, а не сутки. Сутки — это окно, в котором украденное
# письмо остаётся полезным, и время, за которое код успевают «разблокировать»
# чужим человеком. Письмо приходит сразу, 15 минут на ввод хватает; не успел
# — кнопка «отправить заново» (у неё свой лимит, см. `send_wait`).
PARENT_CODE_MINUTES = 15


def _hash_parent_code(user_id: int, code: str, kind: str) -> str:
    """Отпечаток кода с привязкой к аккаунту и его виду (child/parent).

    Сам код в базу не пишем: 4 цифры подобрать перебором легко, а отпечаток
    с user_id и kind внутри — нет. Привязка не даёт коду ребёнка совпасть
    с кодом родителя при одинаковых цифрах.
    """
    return hashlib.sha256(f"{user_id}:{kind}:{code}".encode("utf-8")).hexdigest()


def _new_4digit() -> str:
    return f"{secrets.randbelow(10000):04d}"


def create_parent_codes(user_id: int) -> dict | None:
    """Создать два кода (ребёнку и родителю). None — нет почты родителя.

    Возвращает {"child": "1234", "parent": "5678"} — вызывающий код сам
    решает, какое письмо куда отправить.
    """
    user = by_id(user_id)
    if not user:
        return None
    parent_email = (user.get("parent_email") or "").strip().lower()
    if not parent_email:
        return None
    child_code = _new_4digit()
    parent_code = _new_4digit()
    now = _now()
    expires = (datetime.now() + timedelta(minutes=PARENT_CODE_MINUTES)
               ).strftime("%Y-%m-%dT%H:%M:%S")
    conn = db._connect()
    # Прежние коды гасим: новая отправка не должна конфликтовать со старой.
    conn.execute(
        """INSERT OR REPLACE INTO parent_codes
           (user_id, child_code_hash, parent_code_hash, parent_email,
            created_at, expires_at)
           VALUES (?,?,?,?,?,?)""",
        (user_id, _hash_parent_code(user_id, child_code, "child"),
         _hash_parent_code(user_id, parent_code, "parent"),
         parent_email, now, expires))
    return {"child": child_code, "parent": parent_code}


def set_parent_email(user_id: int, email: str) -> bool:
    """Исправить почту родителя до подтверждения согласия. True — записано.

    Опечатка в адресе делала аккаунт младше 14 мёртвым: код согласия уходил
    не туда, а поменять его было негде — и ребёнок оставался без доступа.
    Менять адрес можно, пока согласие не подтверждено; после подтверждения
    он уже не нужен и не меняется. Новый код отправляется вызывающим кодом
    (он же пересоздаёт коды в parent_codes).
    """
    value = (email or "").strip().lower()[:120]
    if not value or "@" not in value:
        return False
    local, _, domain = value.partition("@")
    if not local or "." not in domain:
        return False
    # Адрес проверяется строже, чем в `check_email`: он пишется в уже
    # существующий аккаунт, и одноразовый ящик здесь обесценил бы уже
    # выданное согласие родителя.
    if disposable.is_disposable(value):
        return False
    conn = db._connect()
    row = conn.execute("SELECT parent_confirmed_at FROM users WHERE id=?",
                       (user_id,)).fetchone()
    if not row or row["parent_confirmed_at"]:
        # Нет аккаунта — нет и смены; согласие уже подтверждено — поздно.
        return False
    conn.execute("UPDATE users SET parent_email=? WHERE id=?", (value, user_id))
    # Копия адреса живёт в строке кодов: обновляем и её, иначе пересылка
    # ушла бы на старый адрес.
    conn.execute("UPDATE parent_codes SET parent_email=? WHERE user_id=?",
                 (value, user_id))
    return True


# -------------------------------------------------- память подтверждений
#
# Подтверждение привязано к паре (аккаунт, адрес, назначение), а не к
# аккаунту целиком: у одного человека два назначения — своя почта и согласие
# родителя, — и подтверждение одного не должно стирать другое.
#
# Адрес НЕ уникален: у семьи один ящик родителя на нескольких детей, и это
# норма. Поэтому в реестре строка на каждую отправку, а «сколько детей на
# адресе» считается группировкой (см. `email_registry`), а не проверкой
# «свободен ли адрес».
#
# Между аккаунтами память НЕ переносится: другой аккаунт с тем же адресом
# подтверждает заново. Иначе чужой человек, знающий адрес семьи, получил бы
# доступ, назвав его при регистрации.

def remember_code(user_id: int, email: str, purpose: str,
                  ip: str = "") -> None:
    """Отметить отправку письма с кодом: пара (аккаунт, адрес, назначение).

    Вызывается при отправке, а не при подтверждении: если письмо не дошло,
    в реестре видно, что попытка была. `purpose` — "child" (своя почта) или
    "parent" (согласие родителя).
    """
    addr = (email or "").strip().lower()[:120]
    if not addr:
        return
    conn = db._connect()
    conn.execute(
        """INSERT INTO email_confirmations
           (token, user_id, email, purpose, ip, created_at, confirmed_at)
           VALUES (?,?,?,?,?,?,NULL)""",
        (f"{user_id}:{purpose}:{secrets.token_hex(8)}", user_id, addr,
         purpose[:10], (ip or "")[:45], _now()))


def pair_confirmed(user_id: int, email: str, purpose: str) -> bool:
    """Подтверждалась ли эта пара (аккаунт, адрес, назначение) раньше.

    Нужно, чтобы повторная отправка не отправлялась: подтвердил — и код на
    тот же адрес снова не уходит, даже если интерфейс зовёт её ещё раз.
    """
    addr = (email or "").strip().lower()[:120]
    if not addr:
        return False
    conn = db._connect()
    row = conn.execute(
        "SELECT 1 FROM email_confirmations WHERE user_id=? AND email=? "
        "AND purpose=? AND confirmed_at IS NOT NULL LIMIT 1",
        (user_id, addr, purpose)).fetchone()
    return bool(row)


def confirm_pair(user_id: int, email: str, purpose: str) -> None:
    """Отметить последнюю неотмеченную отправку на эту пару как подтверждённую."""
    addr = (email or "").strip().lower()[:120]
    if not addr:
        return
    conn = db._connect()
    conn.execute(
        """UPDATE email_confirmations SET confirmed_at=?
           WHERE user_id=? AND email=? AND purpose=? AND confirmed_at IS NULL""",
        (_now(), user_id, addr, purpose))


def email_registry(limit: int = 200) -> list[dict]:
    """Реестр подтверждений для консоли, сгруппированный по адресу.

    Порядок — по последнему подтверждению (сначала свежие), внутри адреса —
    от старшего аккаунта. Родителю с двумя детьми видно обе строки под одним
    адресом, и это не повод для тревоги: так и задумано.
    """
    conn = db._connect()
    # Сортировка — по времени; колонки `id` в таблице нет (ключ — token).
    rows = conn.execute(
        """SELECT email, user_id, purpose, ip, created_at, confirmed_at,
                  (SELECT email FROM users u WHERE u.id = ec.user_id) AS account,
                  (SELECT name FROM users u WHERE u.id = ec.user_id) AS who,
                  (SELECT birth_date FROM users u WHERE u.id = ec.user_id) AS birth
           FROM email_confirmations ec
           ORDER BY COALESCE(confirmed_at, created_at) DESC, email
           LIMIT ?""", (int(limit),)).fetchall()
    out = []
    for r in rows:
        out.append({
            "email": r["email"],
            "account": r["account"] or "",
            "who": r["who"] or "",
            "birth_date": r["birth"] or "",
            "purpose": r["purpose"] or "child",
            "ip": r["ip"] or "",
            "created_at": r["created_at"],
            "confirmed_at": r["confirmed_at"] or "",
        })
    return out


def email_by_address() -> list[dict]:
    """Сводка по адресам: сколько аккаунтов, когда подтверждено, с какого IP.

    Один адрес на нескольких детей — обычная ситуация, поэтому число
    аккаунтов показывается, а не считается нарушением. Подозрительным оно
    становится только вместе с других признаками (см. `email_suspicious`).
    """
    conn = db._connect()
    rows = conn.execute(
        """SELECT email, COUNT(*) AS sends, COUNT(DISTINCT user_id) AS accounts,
                  SUM(CASE WHEN confirmed_at IS NULL THEN 1 ELSE 0 END) AS pending,
                  MAX(COALESCE(confirmed_at, created_at)) AS last_at,
                  GROUP_CONCAT(DISTINCT purpose) AS purposes
           FROM email_confirmations GROUP BY email
           ORDER BY last_at DESC""").fetchall()
    return [{"email": r["email"], "sends": int(r["sends"]),
             "accounts": int(r["accounts"]), "pending": int(r["pending"]),
             "last_at": r["last_at"], "purposes": r["purposes"] or ""}
            for r in rows]


def email_suspicious() -> list[dict]:
    """Пометка подозрительности, не блокировка.

    Два признака, оба — поведенческие, ни один не запрещён сам по себе:
    один адрес на трёх и более аккаунтов, и один IP на три и более разных
    адреса. Школьный класс за одним NAT даёт второй признак сам по себе,
    поэтому это метка для человека в консоли, а не отказ в доступе.
    """
    conn = db._connect()
    out = []
    for r in conn.execute(
            """SELECT email, COUNT(DISTINCT user_id) AS accounts
               FROM email_confirmations GROUP BY email
               HAVING accounts >= ?""", (EMAIL_SHARED_ACCOUNTS,)):
        out.append({"kind": "shared_address", "value": r["email"],
                    "count": int(r["accounts"]),
                    "note": f"{int(r['accounts'])} аккаунта на одном адресе"})
    for r in conn.execute(
            """SELECT ip, COUNT(DISTINCT email) AS addresses
               FROM email_confirmations
               WHERE ip IS NOT NULL AND ip != '' GROUP BY ip
               HAVING addresses >= ?""", (EMAIL_SHARED_IP_ADDRESSES,)):
        out.append({"kind": "shared_ip", "value": r["ip"],
                    "count": int(r["addresses"]),
                    "note": f"{int(r['addresses'])} адреса с одного IP"})
    return out


def _check_code(user_id: int, code: str, kind: str) -> dict | None:
    """Проверить один код нужного вида. None — неверен, истёк или не нужен."""
    code = (code or "").strip()
    if not code.isdigit() or len(code) != 4:
        return None
    conn = db._connect()
    row = conn.execute("SELECT * FROM parent_codes WHERE user_id=?",
                       (user_id,)).fetchone()
    if not row:
        return None
    if datetime.now() > datetime.strptime(row["expires_at"],
                                          "%Y-%m-%dT%H:%M:%S"):
        return None
    col = "child_code_hash" if kind == "child" else "parent_code_hash"
    stored = row[col]
    if not stored:
        # Этот код уже использован (поле очищено) — повторно не принимаем.
        return None
    # Сравнение через compare_digest: `!=` на строках выходит раньше на
    # первом несовпавшем символе, и время ответа выдаёт начало кода.
    if not hmac.compare_digest(stored, _hash_parent_code(user_id, code, kind)):
        return None
    return {"row": row}


def verify_child_code(user_id: int, code: str) -> dict | None:
    """Подтвердить почту ребёнка его кодом. None — код неверен или истёк."""
    res = _check_code(user_id, code, "child")
    if not res:
        return None
    conn = db._connect()
    now = _now()
    # Почта ребёнка подтверждена; код ребёнка гасим (поле в NULL).
    conn.execute("UPDATE users SET email_confirmed_at=? WHERE id=?",
                 (now, user_id))
    # Строку в реестре не создаём: она написана при отправке письма
    # (`remember_code`), здесь её только отмечают как подтверждённую. Иначе
    # на одно подтверждение приходило бы две строки — «отправка» и «автомат»
    # со старым токеном `auto-<id>`.
    conn.execute("UPDATE parent_codes SET child_code_hash=NULL WHERE user_id=?",
                 (user_id,))
    confirm_pair(user_id, (by_id(user_id) or {}).get("email") or "", "child")
    _cleanup_codes(user_id)
    return {"kind": "child", "confirmed_at": now}


def verify_parent_code(user_id: int, code: str) -> dict | None:
    """Подтвердить согласие родителя его кодом. None — код неверен или истёк."""
    res = _check_code(user_id, code, "parent")
    if not res:
        return None
    conn = db._connect()
    now = _now()
    conn.execute("UPDATE users SET parent_confirmed_at=? WHERE id=?",
                 (now, user_id))
    conn.execute("UPDATE parent_codes SET parent_code_hash=NULL WHERE user_id=?",
                 (user_id,))
    confirm_pair(user_id, res["row"]["parent_email"], "parent")
    _cleanup_codes(user_id)
    return {"kind": "parent", "parent_email": res["row"]["parent_email"],
            "confirmed_at": now}


def _cleanup_codes(user_id: int) -> None:
    """Удалить строку кодов, когда оба уже использованы."""
    conn = db._connect()
    row = conn.execute(
        "SELECT child_code_hash, parent_code_hash FROM parent_codes WHERE user_id=?",
        (user_id,)).fetchone()
    if row and not row["child_code_hash"] and not row["parent_code_hash"]:
        conn.execute("DELETE FROM parent_codes WHERE user_id=?", (user_id,))


def parent_codes_state(user_id: int) -> dict:
    """Что ещё ждёт ввода: {"child": bool, "parent": bool, "active": bool}."""
    conn = db._connect()
    row = conn.execute(
        "SELECT child_code_hash, parent_code_hash, expires_at FROM parent_codes "
        "WHERE user_id=?", (user_id,)).fetchone()
    if not row:
        return {"child": False, "parent": False, "active": False}
    alive = datetime.now() <= datetime.strptime(row["expires_at"],
                                                "%Y-%m-%dT%H:%M:%S")
    return {
        "child": bool(alive and row["child_code_hash"]),
        "parent": bool(alive and row["parent_code_hash"]),
        "active": bool(alive),
    }


# ------------------------------------------------------------------ семья

# Приглашение ждёт в аккаунте ребёнка, пока он его не примет или не
# отклонит: срока у него нет, поэтому «просроченных» приглашений не бывает.

# Сколько чужих аккаунтов можно подключить к одной семье. Тариф обещает
# «до восьми детей», и без счётчика приглашать можно было бесконечно:
# подключить, отключить, подключить следующего — и так любое число людей
# получало данные за одну оплату.
FAMILY_MAX_LINKS = 8


def family_links_count(parent: dict | None) -> int:
    """Сколько аккаунтов уже привязано к семье (приглашённые и принятые)."""
    if not parent:
        return 0
    conn = db._connect()
    row = conn.execute("SELECT COUNT(*) AS n FROM family_links WHERE parent_id=?",
                       (parent["id"],)).fetchone()
    return int(row["n"]) if row else 0


def family_invite(parent: dict, child_email: str) -> dict | None:
    """Пригласить аккаунт ребёнка в семью родителя.

    Приглашение появляется в аккаунте ребёнка (вкладка «Семья»): он сам
    решает — принять или отклонить. Код из письма больше не нужен: согласие
    даёт сам вошедший в аккаунт человек, а не тот, кто знает его почту.

Возвращает {"child_email": ..., "again": bool} или {"error": "..."} —
    нет такого аккаунта, это свой аккаунт, уже подключён или мест в семье
    больше нет.
    """
    email = (child_email or "").strip().lower()
    bad = check_email(email)
    if bad or not parent:
        return None
    # Приглашать может только родитель — аккаунт, который не подключён сам
    # к чужой семье. Иначе семейный тариф на аккаунте ребёнка превращал бы
    # его в «родителя» и позволял бы смотреть чужие анкеты.
    conn = db._connect()
    own_parent = conn.execute(
        """SELECT 1 FROM family_links WHERE child_id=? AND status='confirmed'""",
        (parent["id"],)).fetchone()
    if own_parent:
        return {"error": "этот аккаунт сам подключён к семье как ребёнок "
                         "и приглашать других не может.", "status": 403}
    child = by_email(email)
    if not child:
        return None
    if child["id"] == parent["id"]:
        return {"error": "это ваш собственный аккаунт — пригласить его "
                         "нельзя.", "status": 400}
    row = conn.execute("SELECT * FROM family_links WHERE child_id=?",
                       (child["id"],)).fetchone()
    now = _now()
    if row:
        if row["status"] == "confirmed":
            return {"error": "этот аккаунт уже подключён к вашей семье.",
                    "status": 409}
        # Приглашение уже ждёт ребёнка — повторно его отправлять незачем,
        # но пусть человек знает, что оно на месте.
        if row["parent_id"] != parent["id"]:
            return {"error": "этот аккаунт уже приглашён в другую семью.",
                    "status": 409}
        conn.execute(
            """UPDATE family_links SET status='pending', created_at=?,
               confirmed_at=NULL, code_hash=NULL WHERE child_id=?""",
            (now, child["id"]))
        again = True
    else:
        # Место в семье кончается: иначе «подключить, отключить, подключить
        # следующего» отдавало бы данные любому числу людей за одну оплату.
        if family_links_count(parent) >= FAMILY_MAX_LINKS:
            return {"error": f"в семье уже {FAMILY_MAX_LINKS} подключённых "
                             "аккаунтов — это предел тарифа. Отключите "
                             "лишние, чтобы пригласить другого.",
                    "status": 403}
        conn.execute(
            """INSERT INTO family_links
               (parent_id, child_id, code_hash, status, created_at, confirmed_at)
               VALUES (?,?,NULL,?,?,NULL)""",
            (parent["id"], child["id"], "pending", now))
        again = False
    return {"child_email": email, "again": again}


def family_accept(child: dict) -> dict | None:
    """Ребёнок принимает приглашение, которое ждёт в его аккаунте.

    None — приглашения нет: оно уже подтверждено, отклонено или не было.
    """
    if not child:
        return None
    conn = db._connect()
    row = conn.execute(
        "SELECT * FROM family_links WHERE child_id=? AND status='pending'",
        (child["id"],)).fetchone()
    if not row:
        return None
    now = _now()
    conn.execute(
        """UPDATE family_links SET status='confirmed', confirmed_at=?,
           code_hash=NULL WHERE child_id=?""", (now, child["id"]))
    return {"parent_id": row["parent_id"], "confirmed_at": now}


def family_decline(child: dict) -> bool:
    """Ребёнок отклоняет приглашение. True — приглашение было и убрано."""
    if not child:
        return False
    conn = db._connect()
    cur = conn.execute(
        "DELETE FROM family_links WHERE child_id=? AND status='pending'",
        (child["id"],))
    return cur.rowcount > 0


def family_state(user: dict | None) -> dict:
    """Что видно про связи аккаунта.

    {"parent": {...} | None, "children": [...], "invited": {...} | None}
    """
    out = {"parent": None, "children": [], "invited": None}
    if not user:
        return out
    conn = db._connect()
    row = conn.execute(
        """SELECT u.id, u.email, u.name, l.confirmed_at
           FROM family_links l JOIN users u ON u.id = l.parent_id
           WHERE l.child_id=? AND l.status='confirmed'""",
        (user["id"],)).fetchone()
    if row:
        out["parent"] = {"id": row["id"], "email": row["email"],
                         "name": row["name"] or "",
                         "confirmed_at": row["confirmed_at"]}
    kids = conn.execute(
        """SELECT u.id, u.email, u.name, l.status, l.confirmed_at,
                  u.birth_date
           FROM family_links l JOIN users u ON u.id = l.child_id
           WHERE l.parent_id=? ORDER BY l.status DESC, u.name""",
        (user["id"],)).fetchall()
    for k in kids:
        out["children"].append({
            "id": k["id"], "email": k["email"], "name": k["name"] or "",
            "status": k["status"], "confirmed_at": k["confirmed_at"],
            "birth_date": k["birth_date"] or ""})
    # Своё приглашение: ребёнок видит, что его позвали, и может принять.
    mine = conn.execute(
        """SELECT u.email, u.name, l.created_at FROM family_links l
           JOIN users u ON u.id = l.parent_id
           WHERE l.child_id=? AND l.status='pending'""",
        (user["id"],)).fetchone()
    if mine:
        out["invited"] = {"parent_email": mine["email"],
                          "parent_name": mine["name"] or "",
                          "created_at": mine["created_at"]}
    return out


def family_children(user: dict | None) -> list[dict]:
    """Подтверждённые дети аккаунта: [{"id":..., "email":..., "name":...}]."""
    return [c for c in family_state(user)["children"]
            if c.get("status") == "confirmed"]


def family_can_view(user: dict | None, child_id: int) -> bool:
    """Может ли этот аккаунт видеть данные ребёнка (родитель с семьёй)."""
    if not user:
        return False
    conn = db._connect()
    row = conn.execute(
        """SELECT 1 FROM family_links WHERE parent_id=? AND child_id=?
           AND status='confirmed'""", (user["id"], child_id)).fetchone()
    return bool(row)


def family_unlink(user: dict, child_id: int) -> bool:
    """Родитель убирает связь с ребёнком. True — связь была."""
    conn = db._connect()
    cur = conn.execute("DELETE FROM family_links WHERE parent_id=? AND child_id=?",
                       (user["id"], child_id))
    return cur.rowcount > 0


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
    # Только отпечаток. Сессии, заведённые до перехода на хэши, лежали в
    # базе открытым текстом; приём таких токенов оставлял бы их живыми
    # после утечки базы. Все они уже истекли (сессия живёт 30 дней), а
    # drop_session ниже досчитывает хвост открытых строк при выходе.
    row = conn.execute(
        """SELECT u.*, s.token AS _tok FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token=? AND s.expires_at > ?""",
        (_token_hash(token), _now())).fetchone()
    if not row:
        return None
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

# Ввод кодов подтверждения (4 цифры). Без лимита 10 000 вариантов перебирают
# за часы. Порог — 5 неудач подряд: честный человек опечатывается раз-другой,
# а подбор упирается сразу. Кулдаун час, а не 15 минут: лимит на перевыпуск
# письма (3 в час) важнее лимита попыток, и короткий кулдаун обходился бы
# кнопкой «отправить заново» — новый код, новый счётчик, и подбор продолжается.
CODE_MAX_TRIES = 5
CODE_COOLDOWN_SECONDS = 60 * 60


def _code_key(user_id: int, kind: str, stored: str) -> str:
    """Ключ счётчика неудач: привязан к отпечатку кода, а не к аккаунту.

    Иначе пять опечаток закрывали бы ввод и для нового кода, который человек
    получил только что. С отпечатком связка честная: перевыпуск письма даёт
    новый отпечаток, а лимит отправки (3 письма в час на адрес) остаётся.
    """
    return f"code:{user_id}:{kind}:{stored[:16]}"


def _code_stored(user_id: int, kind: str) -> str:
    """Отпечаток живого кода нужного вида: "" — кода нет или он уже введён."""
    conn = db._connect()
    row = conn.execute("SELECT child_code_hash, parent_code_hash "
                       "FROM parent_codes WHERE user_id=?",
                       (user_id,)).fetchone()
    if not row:
        return ""
    return row["child_code_hash" if kind == "child" else "parent_code_hash"] or ""


def code_wait(user_id: int, kind: str) -> int:
    """Секунды кулдауна ввода кода этого вида: 0 — можно пробовать."""
    stored = _code_stored(user_id, kind)
    if not stored:
        return 0
    return locked_out(_code_key(user_id, kind, stored),
                      limit=CODE_MAX_TRIES, window=CODE_COOLDOWN_SECONDS)


def note_code_attempt(user_id: int, kind: str, failed: bool) -> None:
    """Учесть ввод кода. При успехе счётчик этого кода сбрасывается."""
    stored = _code_stored(user_id, kind)
    if not stored:
        return
    note_attempt(_code_key(user_id, kind, stored), failed=failed)


def locked_out(key: str, limit: int = MAX_TRIES,
               window: int = LOCK_SECONDS) -> int:
    now = time.time()
    with _LOCK:
        tries = [t for t in _ATTEMPTS.get(key, []) if now - t < window]
        _ATTEMPTS[key] = tries
        if len(tries) < limit:
            return 0
        return int(window - (now - tries[0])) + 1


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
            # Порог — самый длинный кулдаун (час), а не LOCK_SECONDS: иначе
            # счётчик подбора кода стирался бы раньше, чем истекал кулдаун.
            for old in [k for k, v in _ATTEMPTS.items()
                        if not v or now - v[-1] > CODE_COOLDOWN_SECONDS]:
                _ATTEMPTS.pop(old, None)


# Письма с кодами. Лимит нужен не только «чтобы не спамили»: без него кулдаун
# за подбор кода обходится кнопкой «отправить заново» — каждый перевыпуск даёт
# новый отпечаток и новый счётчик. Поэтому порог строже, чем у попыток ввода.
SEND_MIN_GAP = 60          # один и тот же адрес — не чаще раза в минуту
SEND_HOUR_LIMIT = 3        # писем на адрес в час
SEND_HOUR_WINDOW = 60 * 60
# По IP — щедро: школьный класс сидит за одним NAT, у мобильных операторов
# CGNAT, у людей в VPN адреса общие. Строгий порог здесь закрывал бы детям
# доступ, а не ботам.
SEND_IP_HOUR_LIMIT = 30


def rate_hit(key: str, limit: int, window: int) -> int:
    """Учесть действие со своим порогом и окном. Секунды ожидания или 0.

    Отличается от `hit` тем, что порог и окно передаются: лимиты писем
    считаются по часам и по одному адресу, а не по общим 20 за 5 минут.
    """
    now = time.time()
    with _LOCK:
        tries = [t for t in _ATTEMPTS.get(key, []) if now - t < window]
        tries.append(now)
        _ATTEMPTS[key] = tries
        if len(tries) <= limit:
            return 0
        return int(window - (now - tries[0])) + 1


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


# --------------------------------------------------------------- посетители
#
# Таблица для консоли: у кого есть аккаунт, когда зарегистрировался,
# оплатил ли и до какого числа действует доступ. Это ответ на вопрос
# «кто у меня на сайте» — раньше консоль знала только суммы и графики,
# а поимённо никого нельзя было увидеть.

def visitors(since: str = "", until: str = "") -> list[dict]:
    """Список аккаунтов с оплатой и сроком доступа, от новых к старым.

    since/until — границы по дате регистрации в виде «ГГГГ-ММ-ДД»
    (обе включительно). Пустая граница значит «без ограничения».
    """
    conn = db._connect()
    sql = "SELECT * FROM users"
    where, args = [], []
    if since:
        where.append("substr(created_at,1,10) >= ?")
        args.append(since[:10])
    if until:
        where.append("substr(created_at,1,10) <= ?")
        args.append(until[:10])
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC, id DESC"
    rows = conn.execute(sql, args).fetchall()

    today = date.today().isoformat()
    out = []
    for row in rows:
        user = _row_user(row)
        plan = user.get("plan") or "free"
        until_plan = (user.get("plan_until") or "").strip()
        # Оплаченный тариф — «adult»/«family» с оплаченным сроком. Пустой
        # plan_until значит «не оплачен»: именно так считает access_state,
        # иначе консоль показывала бы «оплачен» человеку, который на самом
        # деле сидит за экраном блокировки. Школьный и бесплатный денег не
        # приносили, хотя школьный и есть витрина: в таблице он помечен
        # отдельно, не как «оплачено».
        paid = plan in ("adult", "family") and bool(until_plan)
        active = paid and until_plan >= today
        # Взрослый или ребёнок — по дате рождения из аккаунта. Это нужно
        # консоли: детские аккаунты бесплатны (школьный тариф), и мешать их
        # с платными в одной цифре значит не видеть, платят ли взрослые.
        age = age_of(user.get("birth_date") or "")
        out.append({
            "id": user["id"],
            "name": user.get("name") or "",
            "email": user.get("email") or "",
            "role": user.get("role") or "user",
            "plan": plan,
            "plan_name": _plan_name(plan),
            "plan_until": until_plan,
            "paid": paid,
            "active": active,
            "price": _plan_price(plan),
            "created_at": user.get("created_at") or "",
            "last_seen": (row["last_seen"] if "last_seen" in row.keys()
                          else "") or "",
            "email_confirmed": bool(user.get("email_confirmed_at")),
            "birth_date": user.get("birth_date") or "",
            # age=None — дата не задана или кривая: считаем взрослым, как и
            # в needs_parent, чтобы опечатка не записывала человека в детей.
            "age": age,
            "child": age is not None and age < 18,
        })
    return out


def _plan_name(plan: str) -> str:
    try:
        from core import billing
        return billing.PLANS.get(plan, {}).get("name", plan)
    except Exception:
        return plan


def _plan_price(plan: str) -> int:
    try:
        from core import billing
        return billing.price(plan)
    except Exception:
        return 0
