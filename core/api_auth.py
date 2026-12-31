"""Маршруты входа и регистрации: аккаунт, коды подтверждения, сброс пароля.

Вынесены из `app.py`, где их было ~350 строк рядом с раздачей статики и
профессиями. Логика — здесь, сервер только маршрутизирует: `app.py` зовёт
`api_auth.handle(self, path, data)`.

Что нужно «хосту» (обработчику запроса), чтобы маршрут сработал:
    _json(body, code, extra=…)      — ответ JSON
    _error(текст, код)              — ответ с ошибкой
    _user()                         — текущий аккаунт или None
    _auth_required()                — отказ, если входа нет (иначе None)
    _ip()                           — адрес клиента для лимитов
    _cookie(имя)                    — значение куки
    _session_cookie(токен, макс)    — заголовок Set-Cookie для входа
    multiuser                       — режим с аккаунтами (иначе регистрации нет)

Лимиты попыток считает `accounts` (locked_out/note_attempt/hit) — здесь
только решение: считать попытку неудачной или успешной.
"""
from __future__ import annotations

from core import accounts, analytics, mailer, payments

# Маршруты, которые обрабатываются здесь. Порядок проверки — как в
# обработчике: регистрация и вход первыми, коды и сброс — дальше.
ROUTES = (
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/parent/resend",
    "/api/auth/parent/email",
    "/api/auth/parent/code",
    "/api/auth/email/resend",
    "/api/auth/logout",
    "/api/auth/password",
    "/api/auth/forgot",
    "/api/auth/reset",
)


def handle(host, path: str, data: dict):
    """Один POST-запрос входа/регистрации. Возвращает ответ хоста."""
    if path == "/api/auth/register":
        return _register(host, data)
    if path == "/api/auth/login":
        return _login(host, data)
    if path == "/api/auth/parent/resend":
        return _parent_resend(host)
    if path == "/api/auth/parent/email":
        return _parent_email(host, data)
    if path == "/api/auth/parent/code":
        return _parent_code(host, data)
    if path == "/api/auth/email/resend":
        return _email_resend(host)
    if path == "/api/auth/logout":
        return _logout(host)
    if path == "/api/auth/password":
        return _password(host, data)
    if path == "/api/auth/forgot":
        return _forgot(host, data)
    if path == "/api/auth/reset":
        return _reset(host, data)
    return host._error("неизвестный запрос", 404)


# ------------------------------------------------------------------- вход

def _register(host, data: dict):
    if not host.multiuser:
        return host._error("здесь не нужна регистрация", 400)
    # Регистрация стоит дороже входа: бот, который пройдёт её, оставит
    # запись в базе навсегда. Поэтому лимит отдельный и жёстче, чем для
    # подбора пароля.
    key = "reg:" + host._ip()
    wait = accounts.locked_out(key)
    if wait:
        return host._json(
            {"ok": False,
             "error": f"слишком много регистраций, подождите {wait // 60 + 1} мин"}, 429)
    user, err = accounts.register(str(data.get("email") or ""),
                                  str(data.get("password") or ""),
                                  str(data.get("name") or ""),
                                  consent=bool(data.get("consent_data")),
                                  consent_news=bool(data.get("consent_news")),
                                  consent_parent=bool(data.get("consent_parent")),
                                  birth_date=str(data.get("birth_date") or ""),
                                  parent_email=str(data.get("parent_email") or ""))
    if err:
        accounts.note_attempt(key, failed=True)
        return host._json({"ok": False, "error": err}, 400)
    accounts.note_attempt(key, failed=False)
    # Регистрация как шаг воронки: событие пишет сервер, а не браузер, —
    # иначе в аналитике не видно, сколько людей дошло до аккаунта.
    cid = host._cookie("kl_cid")
    if analytics.valid_cid(cid):
        analytics.record("signup", cid, src="",
                         uid=user.get("id") or "",
                         ip=host._ip(),
                         ua=host.headers.get("User-Agent") or "")
    # Письма сразу после регистрации. Порядок важен: сначала то, без чего
    # регистрация не завершена — коды ребёнку и родителю (младше 14) или код
    # подтверждения почты (14+) — и только потом благодарность, чтобы письмо
    # с кодом не терялось под приветствием.
    parent = accounts.parent_status(user)
    if parent["needed"] and not parent["confirmed"]:
        # Ребёнок младше 14: два кода — ребёнку (его почта) и родителю
        # (согласие). Ребёнок вводит оба в своём аккаунте.
        # Благодарность здесь НЕ отправляем: аккаунт ещё не активирован,
        # пока не введены оба кода, — приветственное письмо уйдёт после
        # их подтверждения (см. _parent_code).
        send_parent_code(user, host._ip())
    else:
        # 14 и старше: единственный шаг — код на свою почту.
        # Благодарность здесь НЕ отправляем: аккаунт активируется вводом
        # кода, и только тогда уходит письмо-спасибо. До кода доступ закрыт.
        send_email_code(user, host._ip())
    # Статус перечитываем: после отправки появились флаги ожидания кодов.
    fresh = accounts.by_id(user["id"])
    return host._json({"ok": True, "user": fresh,
                       "parent": accounts.parent_status(fresh)},
                      extra=[("Set-Cookie",
                              host._session_cookie(accounts.new_session(user["id"])))])


def _login(host, data: dict):
    key = host._ip()
    wait = accounts.locked_out(key)
    if wait:
        return host._json(
            {"ok": False,
             "error": f"слишком много попыток, подождите {wait // 60 + 1} мин"}, 429)
    user = accounts.authenticate(str(data.get("email") or ""),
                                 str(data.get("password") or ""))
    if not user:
        accounts.note_attempt(key, failed=True)
        return host._json({"ok": False, "error": "почта или пароль не подходят"}, 403)
    accounts.note_attempt(key, failed=False)
    return host._json({"ok": True, "user": user},
                      extra=[("Set-Cookie",
                              host._session_cookie(accounts.new_session(user["id"])))])


def _logout(host):
    accounts.drop_session(host._cookie(accounts.COOKIE))
    return host._json({"ok": True},
                      extra=[("Set-Cookie", host._session_cookie("", 0))])


def _password(host, data: dict):
    need = host._auth_required()
    if need:
        return need
    err = accounts.set_password(host._user()["id"], str(data.get("password") or ""))
    if err:
        return host._json({"ok": False, "error": err}, 400)
    return host._json({"ok": True})


# ------------------------------------------------------------------- коды

def _mail_wait(host, *emails: str) -> int:
    """Секунды до следующей отправки письма: 0 — можно.

    Считается по адресу-получателю, а не по аккаунту: у семьи один адрес
    родителя на нескольких детей, и порог «3 письма в час» относится именно
    к нему. По IP — щедро (класс за одним NAT, CGNAT, VPN).
    """
    waits = [accounts.rate_hit("mailip:" + host._ip(),
                               accounts.SEND_IP_HOUR_LIMIT,
                               accounts.SEND_HOUR_WINDOW)]
    for addr in emails:
        addr = (addr or "").strip().lower()
        if not addr:
            continue
        waits.append(accounts.rate_hit("mail:" + addr, 1,
                                       accounts.SEND_MIN_GAP))
        waits.append(accounts.rate_hit("mailhour:" + addr,
                                       accounts.SEND_HOUR_LIMIT,
                                       accounts.SEND_HOUR_WINDOW))
    return max(waits)


def _mail_error(wait: int) -> dict:
    """Текст отказа: одна формулировка на все три порога."""
    if wait < 120:
        return {"ok": False,
                "error": "письмо можно отправить не чаще раза в минуту",
                "wait": wait}
    return {"ok": False,
            "error": f"слишком много писем на этот адрес, "
                     f"подождите {wait // 60 + 1} мин",
            "wait": wait}


def send_email_code(user: dict, ip: str = "") -> bool:
    """Создать код подтверждения почты и отправить его. True — ушло.

    Код — 4 цифры на почту самого владельца: ссылка в письме раньше, но код
    не требует открывать почту ради перехода и не живёт как готовый ключ,
    если письмо перехватят.
    """
    code = accounts.create_email_code(user["id"])
    if not code:
        return False
    # В реестр — до отправки: если письмо не ушло, попытка всё равно видна
    # в консоли, и «сколько раз просили» не врёт.
    accounts.remember_code(user["id"], user.get("email") or "", "child", ip)
    return mailer.send_email_code(user.get("email") or "", code,
                                  user.get("name") or "")


def send_parent_code(user: dict, ip: str = "") -> dict:
    """Создать два кода и отправить: ребёнку — его, родителю — его.

    Возвращает {"child": bool, "parent": bool} — что реально ушло.
    Разделение кодов нужно, чтобы никто не мог подделать чужую половину:
    ребёнок не видит почту родителя, родитель — почту ребёнка.
    """
    codes = accounts.create_parent_codes(user["id"])
    if not codes:
        return {"child": False, "parent": False}
    accounts.remember_code(user["id"], user.get("email") or "", "child", ip)
    accounts.remember_code(user["id"], user.get("parent_email") or "",
                           "parent", ip)
    child_sent = mailer.send_child_code(
        user.get("email") or "", codes["child"], user.get("name") or "")
    parent_sent = mailer.send_parent_code(
        user.get("parent_email") or "", codes["parent"], user.get("name") or "")
    return {"child": child_sent, "parent": parent_sent}


def _parent_resend(host):
    """Письмо с кодом могло не дойти. Пересоздаём и отправляем заново."""
    need = host._auth_required()
    if need:
        return need
    user = host._user()
    if not accounts.needs_parent(user):
        # 14 и старше: подтверждение только почтой, код — на почту владельца.
        # Тот же маршрут, что и у кодов родителя: кнопка «Отправить заново»
        # одна на оба случая.
        if accounts.email_confirmed(user):
            return host._json({"ok": True, "sent": False,
                               "note": "почта уже подтверждена"})
        wait = _mail_wait(host, user.get("email"))
        if wait:
            return host._json(_mail_error(wait), 429)
        sent = send_email_code(user, host._ip())
        return host._json({
            "ok": True, "sent": sent,
            "note": "код отправлен" if sent else
                    "письмо не ушло — проверьте настройки почты",
        })
    if accounts.parent_status(user)["confirmed"]:
        return host._json({"ok": True, "sent": False,
                           "note": "согласие уже подтверждено"})
    if not user.get("parent_email"):
        return host._json({"ok": False,
                           "error": "у аккаунта нет почты родителя"}, 400)
    # Лимит по обоим адресам: письма уходят на два ящика, и считать надо
    # каждый отдельно — иначе три перевыпуска подряд забивают ящик родителя.
    wait = _mail_wait(host, user.get("email"), user.get("parent_email"))
    if wait:
        return host._json(_mail_error(wait), 429)
    sent = send_parent_code(user, host._ip())
    ok = sent["child"] or sent["parent"]
    return host._json({
        "ok": True, "sent": ok, "sent_detail": sent,
        "note": "коды отправлены (ребёнку и родителю)" if ok else
                "письма не ушли — проверьте настройки почты",
    })


def _parent_email(host, data: dict):
    """Исправить почту родителя.

    Опечатка в адресе делала аккаунт младше 14 мёртвым: код согласия уходил
    не туда, а поменять его было негде. Менять можно, пока согласие не
    подтверждено.
    """
    need = host._auth_required()
    if need:
        return need
    user = host._user()
    if not accounts.needs_parent(user):
        return host._json({
            "ok": False,
            "error": "почта родителя нужна только аккаунтам младше "
                     "14 лет — у вас её нет и не требуется",
        }, 400)
    if accounts.parent_status(user)["confirmed"]:
        return host._json({
            "ok": False,
            "error": "согласие родителя уже подтверждено — адрес "
                     "больше не меняется",
        }, 400)
    # Отправка письма стоит денег и времени: лимит на аккаунт, чтобы
    # кнопку не дёргали в цикле.
    key = "pemail:" + str(user["id"])
    wait = accounts.hit(key)
    if wait:
        return host._json({
            "ok": False,
            "error": f"слишком часто, подождите {wait // 60 + 1} мин",
        }, 429)
    new_email = str(data.get("parent_email") or "").strip().lower()
    # Письмо уйдёт на новый адрес — лимит считаем по нему же, а не по
    # аккаунту: чужой ящик через эту форму заливать нельзя.
    wait = _mail_wait(host, new_email)
    if wait:
        return host._json(_mail_error(wait), 429)
    if not accounts.set_parent_email(user["id"], new_email):
        return host._json({
            "ok": False,
            "error": "проверьте адрес: он должен быть вида name@example.ru",
        }, 400)
    fresh = accounts.by_id(user["id"])
    # Новый адрес — новый код: старый ушёл на прежний ящик и должен
    # считаться недействительным.
    sent = send_parent_code(fresh, host._ip())
    return host._json({
        "ok": True, "email": new_email,
        "sent": sent["child"] or sent["parent"],
        "note": "новый код отправлен на почту родителя",
        "parent": accounts.parent_status(fresh),
    })


def _parent_code(host, data: dict):
    """Ввод кодов.

    Младше 14 — два кода: свой (из письма на его почту) и родительский
    (из письма родителю); поля приходят отдельно: code_child и code_parent.
    С 14 лет код один — он подтверждает почту владельца, родительского
    поля в форме нет.
    """
    need = host._auth_required()
    if need:
        return need
    user = host._user()
    # Защита от подбора: код — 4 цифры, без лимита его можно перебирать
    # сутками. Счётчик привязан к отпечатку каждого кода (см. `code_wait`),
    # а не к аккаунту: пять опечаток не должны закрывать ввод нового кода,
    # который человек получил только что. Обход через перевыпуск письма
    # держит лимит отправки — 3 письма в час на адрес.
    waits = {kind: accounts.code_wait(user["id"], kind)
             for kind in ("child", "parent")}
    worst = max(waits.values())
    if worst:
        return host._json({
            "ok": False,
            "error": f"слишком много неверных кодов, подождите "
                     f"{worst // 60 + 1} мин",
        }, 429)
    code_child = str(data.get("code_child") or "").strip()
    code_parent = str(data.get("code_parent") or "").strip()
    if not accounts.needs_parent(user):
        # 14 и старше: принимаем только код почты. Родительского кода
        # у такого аккаунта нет вовсе — его ввод не ждём.
        if not code_child:
            return host._json({
                "ok": False, "error": "введите код из письма",
                "parent": accounts.parent_status(user),
                "email_confirm": accounts.email_status(user)}, 400)
        if accounts.verify_child_code(user["id"], code_child):
            fresh = accounts.by_id(user["id"])
            # Аккаунт активирован кодом: вот теперь и уходит письмо-
            # благодарность. При регистрации его не было — иначе человек
            # получил бы два письма сразу и открыл бы код, не прочитав
            # первое.
            mailer.send_welcome(fresh.get("email") or "",
                                fresh.get("name") or "", activated=True)
            return host._json({
                "ok": True, "note": "почта подтверждена",
                "parent": accounts.parent_status(fresh),
                "email_confirm": accounts.email_status(fresh),
                "access": accounts.access_state(fresh)})
        accounts.note_code_attempt(user["id"], "child", failed=True)
        return host._json({
            "ok": False,
            "error": "код из письма на вашу почту не верен или истёк",
            "parent": accounts.parent_status(user),
            "email_confirm": accounts.email_status(user)}, 400)
    notes = []
    errors = []
    # Код ребёнка: подтверждает почту. Если почта уже подтверждена —
    # просто пропускаем.
    any_ok = False
    tried = {}   # вид кода → введён ли он в этом запросе
    ok_kinds = set()
    if code_child:
        tried["child"] = True
        if accounts.verify_child_code(user["id"], code_child):
            any_ok = True
            ok_kinds.add("child")
            notes.append("почта подтверждена")
        else:
            errors.append("код из письма на вашу почту не верен или истёк")
    # Код родителя: подтверждает согласие.
    if code_parent:
        tried["parent"] = True
        if accounts.verify_parent_code(user["id"], code_parent):
            any_ok = True
            ok_kinds.add("parent")
            notes.append("согласие родителя подтверждено")
        else:
            errors.append("код родителя не верен или истёк")
    # Неудача считается по каждому коду отдельно: отпечатки разные, значит
    # и счётчики — пять опечаток в коде родителя не закрывают ввод кода
    # ребёнка и наоборот.
    for kind in tried:
        accounts.note_code_attempt(user["id"], kind, failed=kind not in ok_kinds)
    fresh = accounts.by_id(user["id"])
    parent = accounts.parent_status(fresh)
    if errors:
        return host._json({"ok": False, "error": "; ".join(errors),
                           "parent": parent,
                           "email_confirm": accounts.email_status(fresh)},
                          400)
    # Аккаунт активирован: почта ребёнка подтверждена и согласие родителя
    # засчитано. Вот теперь и уходит письмо-благодарность — для младше 14
    # регистрация завершена именно в этот момент, а не при создании
    # аккаунта. Условие «код введён в этом запросе» не даёт письмо
    # переотправляться при повторных вызовах с уже пустыми полями.
    if (code_child or code_parent) and parent["confirmed"] \
            and accounts.email_confirmed(fresh):
        mailer.send_welcome(fresh.get("email") or "",
                            fresh.get("name") or "", activated=True)
    return host._json({"ok": True,
                       "note": "; ".join(notes) or "готово",
                       "parent": parent,
                       "email_confirm": accounts.email_status(fresh)})


def _email_resend(host):
    """Письмо с кодом могло не дойти. Пересоздаём и отправляем заново."""
    need = host._auth_required()
    if need:
        return need
    user = host._user()
    if accounts.email_confirmed(user):
        return host._json({"ok": True, "sent": False,
                           "note": "почта уже подтверждена"})
    wait = _mail_wait(host, user.get("email"))
    if wait:
        return host._json(_mail_error(wait), 429)
    sent = send_email_code(user, host._ip())
    return host._json({
        "ok": True, "sent": sent,
        "note": "письмо отправлено" if sent else
                "письмо не ушло — проверьте настройки почты",
    })


# ------------------------------------------------------------- сброс пароля

def _forgot(host, data: dict):
    if not host.multiuser:
        return host._error("здесь нечего восстанавливать", 400)
    # Ссылка сброса — дорогое действие (письмо). Лимит по IP, чтобы через
    # форму нельзя было заваливать чужой ящик письмами.
    key = "forgot:" + host._ip()
    wait = accounts.locked_out(key)
    if wait:
        return host._json(
            {"ok": False,
             "error": f"слишком много запросов, подождите {wait // 60 + 1} мин"}, 429)
    email = str(data.get("email") or "").strip().lower()
    token = accounts.create_reset(email)
    accounts.note_attempt(key, failed=False)
    if token:
        # Ссылка берётся из KL_SITE, а не из заголовка Host: иначе атакующий
        # подменяет Host в своём запросе и получает письмо со ссылкой сброса
        # пароля на свой домен — вместе с токеном. Как у ссылок подтверждения
        # почты и согласия родителя.
        # Токен не в URL (находка Б4 аудита: токен попадает в access-лог nginx).
        # Вместо ссылки в письме — код, который пользователь вводит сам.
        mailer.send_reset(email, token)
    # Ответ одинаков при любой почте: иначе форма превращается в проверялку,
    # кто зарегистрирован на сайте.
    return host._json({"ok": True,
                       "message": "если такая почта есть, код отправлен"})


def _reset(host, data: dict):
    err = accounts.consume_reset(str(data.get("token") or ""),
                                 str(data.get("password") or ""))
    if err:
        return host._json({"ok": False, "error": err}, 400)
    return host._json({"ok": True})
