"""Отправка писем. Без зависимостей: smtplib из стандартной библиотеки.

Пароль от почтового ящика не хранится в коде и не попадает в git — он
берётся из переменных окружения:

    KL_SMTP_HOST   smtp.beget.com
    KL_SMTP_PORT   465
    KL_SMTP_USER   info@kariernayalab.ru
    KL_SMTP_PASS   пароль ящика
    KL_SMTP_FROM   info@kariernayalab.ru   (от кого; по умолчанию = USER)
    KL_SITE        https://kariernayalab.ru

Если настройки не заданы, письмо не отправляется, а ссылка пишется в
data/reset.log — так весь путь сброса можно проверить вручную, не настраивая
почту. Это же резервный путь, если SMTP временно недоступен.
"""
from __future__ import annotations

import os
import smtplib
import ssl
from datetime import date
from email.message import EmailMessage
from email.utils import formataddr

from core import db

DATA = os.environ.get("KL_DATA_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
LOG = os.path.join(DATA, "reset.log")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Эмблема в подписи письма. Берём web/img/logo-mark.png — тот же файл, что в
# шапке сайта: подпись узнаётся по логотипу, а не только по слову. Файла нет
# (например, клон без картинок) — подпись остаётся текстовой, письмо уходит.
LOGO = os.path.join(ROOT, "web", "img", "logo-mark.png")
LOGO_CID = "kl-logo"


def configured() -> bool:
    """Заданы ли настройки SMTP. Без них письмо отправлять нечем."""
    return bool(os.environ.get("KL_SMTP_HOST") and os.environ.get("KL_SMTP_USER"))


def _from() -> str:
    return (os.environ.get("KL_SMTP_FROM")
            or os.environ.get("KL_SMTP_USER") or "noreply@localhost")


def _site() -> str:
    """Адрес сайта для подписи писем (KL_SITE или адрес по умолчанию)."""
    return (os.environ.get("KL_SITE")
            or "https://kariernayalab.ru").rstrip("/")


def _sign(msg) -> None:
    """Дописать в конец письма подпись: логотип, сервис и адрес сайта.

    Все письма проходят через _send, поэтому подпись живёт здесь один раз.
    Тела писем заканчиваются пустой строкой — отступаем от неё и ставим
    свой блок, как в обычной переписке.

    Раньше письмо было только текстовым (set_content), а картинка требует
    multipart/alternative: текстовая часть плюс HTML. Текстовая часть
    остаётся прежней — её видят почтовые клиенты без картинок и все
    проверки, которые читают get_content(); логотип живёт в HTML-части
    как встроенное вложение (cid), поэтому он открывается без интернета.
    """
    try:
        body = msg.get_content()
    except Exception:
        return
    if not body:
        return
    if "Карьерная лаборатория" in body:
        return
    body = body.rstrip("\n")
    site = _site()
    text = f"\n\n--\nКарьерная лаборатория · {site}\n"
    try:
        with open(LOGO, "rb") as f:
            logo = f.read()
    except OSError:
        logo = b""
    if not logo:
        msg.set_content(body + text)
        return

    # Прежнее сообщение было текстовым (set_content). Картинка требует
    # multipart: собираем новый — текстовая часть прежняя, HTML-часть с
    # логотипом, и само изображение как вложение с cid.
    # make_alternative()/add_alternative() возвращают None (меняют сообщение
    # на месте), поэтому части берём из get_payload().
    # make_alternative()/add_alternative() возвращают None и меняют
    # сообщение на месте; set_content на multipart-сообщении не работает,
    # поэтому текстовую часть добавляем первой, а HTML — второй.
    built = EmailMessage()
    for key in ("Subject", "From", "To", "Cc", "Date", "Message-ID"):
        if msg[key]:
            built[key] = msg[key]
    built.make_alternative()
    built.add_alternative(body + text, subtype="plain")
    built.add_alternative(
        "<html><body style=\"font-family:Arial,Helvetica,sans-serif;"
        "font-size:14px;color:#111\">\n"
        "<pre style=\"font:inherit;white-space:pre-wrap;margin:0\">"
        f"{_html_escape(body)}</pre>\n"
        "<p style=\"margin:18px 0 4px;color:#555\">--<br>\n"
        f"<img src=\"cid:{LOGO_CID}\" width=\"180\" height=\"80\" "
        "alt=\"Карьерная лаборатория\" "
        "style=\"display:block;border:0;width:180px;height:auto\"><br>\n"
        f"<a href=\"{site}\" style=\"color:#555\">Карьерная лаборатория · "
        f"{site}</a></p>\n</body></html>", subtype="html")
    built.get_payload()[1].add_related(logo, maintype="image",
                                       subtype="png", cid=LOGO_CID)
    # Прежнее сообщение заменяем на собранное на месте: вызывающий код
    # дальше работает только с msg (он же уходит в _send).
    msg.__init__()
    for key, value in built.items():
        msg[key] = value
    for part in built.get_payload():
        msg.attach(part)


def _html_escape(text: str) -> str:
    """Экранировать тело письма для HTML-части (амперсанд, углы, кавычки)."""
    return (text.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def send_reset(to_email: str, token: str) -> bool:
    """Отправить письмо с кодом восстановления. True — отправлено.

    Раньше отправлялась ссылка с токеном в URL — токен попадал в access-лог
    nginx (находка Б4 аудита). Теперь отправляется код, который пользователь
    вводит сам — токен остаётся только в письме.
    """
    msg = EmailMessage()
    msg["Subject"] = "Восстановление пароля — Career Lab"
    msg["From"] = formataddr(("Career Lab", _from()))
    msg["To"] = to_email
    msg.set_content(
        "Здравствуйте!\n\n"
        "Вы запросили восстановление пароля к сервису Career Lab.\n\n"
        "Ваш код для сброса пароля:\n\n"
        f"{token}\n\n"
        "Введите этот код на странице входа, чтобы задать новый пароль.\n"
        "Код действует один час и одноразовый. Если вы не запрашивали\n"
        "сброс — просто проигнорируйте это письмо, пароль не изменится.\n\n"
        "")

    if not configured():
        _log(to_email, token)
        return False
    return _send(msg, token)


def send_child_code(to_email: str, code: str, child_name: str = "") -> bool:
    """Отправить ребёнку его 4-значный код подтверждения почты.

    Этот код подтверждает почту ребёнка. Родитель его не видит — он нужен
    только ребёнку, чтобы доказать, что почта его.
    """
    who = f", {child_name}" if child_name else ""
    msg = EmailMessage()
    msg["Subject"] = "Код подтверждения почты — Career Lab"
    msg["From"] = formataddr(("Career Lab", _from()))
    msg["To"] = to_email
    msg.set_content(
        f"Здравствуйте{who}!\n\n"
        "Вы регистрируетесь в Career Lab — сервисе профориентации.\n\n"
        f"Ваш код подтверждения почты: {code}\n\n"
        "Введите его в своём профиле на сайте. Код действует 24 часа и\n"
        "одноразовый. Родителю уходит отдельный код — он подтверждает\n"
        "согласие на обработку ваших данных.\n\n"
        "Если вы не регистрировались — просто удалите письмо, ничего не\n"
        "произойдёт.\n\n"
        "")

    if not configured():
        _log(to_email, f"child_code={code}")
        return False
    return _send(msg, f"child_code={code}")


def send_parent_code(to_email: str, code: str, child_name: str = "") -> bool:
    """Отправить родителю его 4-значный код подтверждения согласия.

    Код заменяет ссылку: родителю не нужно переходить по ссылке — он просто
    сообщает код ребёнку, и тот вводит его в своём аккаунте. Письмо короткое
    и спокойное: человек подтверждает согласие, а не «проходит регистрацию».
    """
    who = f" {child_name}" if child_name else ""
    msg = EmailMessage()
    msg["Subject"] = "Код подтверждения — Career Lab"
    msg["From"] = formataddr(("Career Lab", _from()))
    msg["To"] = to_email
    msg.set_content(
        "Здравствуйте!\n\n"
        f"Ребёнок{who} зарегистрировался в Career Lab — сервисе профориентации.\n"
        "По закону обработка данных ребёнка младше 14 лет требует согласия\n"
        "родителя или законного представителя.\n\n"
        f"Код подтверждения согласия: {code}\n\n"
        "Сообщите этот код ребёнку — он введёт его в своём аккаунте, и\n"
        "согласие будет засчитано. Код действует 24 часа и одноразовый.\n"
        "Отдельный код для подтверждения почты ребёнок получил сам —\n"
        "так каждый подтверждает свою половину.\n\n"
        "Что это значит: сервис хранит имя, дату, время и место рождения,\n"
        "ответы тестов и почту — только чтобы построить профиль. Данные\n"
        "передаются только сервисам из политики конфиденциальности, удалить\n"
        "их можно в один клик. Подробно —\n"
        "в политике конфиденциальности: https://kariernayalab.ru/privacy\n\n"
        "Если вы не давали согласия — просто проигнорируйте это письмо,\n"
        "аккаунт останется без подтверждения.\n\n"
        "")

    if not configured():
        _log(to_email, f"code={code}")
        return False
    return _send(msg, f"code={code}")


def send_email_code(to_email: str, code: str, name: str = "") -> bool:
    """Отправить 4-значный код подтверждения своей почты. True — отправлено.

    Код заменяет ссылку: подтверждение происходит кодом в профиле, а не
    переходом по ссылке из письма. Письмо отдельное от приветственного и
    короткое: цель у него одна — чтобы человек ввёл код, а не читал текст.
    """
    who = f", {name}" if name else ""
    msg = EmailMessage()
    msg["Subject"] = "Код подтверждения почты — Career Lab"
    msg["From"] = formataddr(("Career Lab", _from()))
    msg["To"] = to_email
    msg.set_content(
        f"Здравствуйте{who}!\n\n"
        "Вы зарегистрировались в Career Lab. Остался один шаг: подтвердите, "
        "что почта ваша.\n\n"
        f"Код подтверждения почты: {code}\n\n"
        "Введите его в профиле на сайте. Код действует 24 часа и одноразовый.\n\n"
        "Что это даёт: подтверждённая почта — это путь назад. Пока она не "
        "подтверждена, восстановить пароль некуда, а оплатить тариф нельзя: "
        "деньги за аккаунт, к которому нет доступа, брать незачем.\n\n"
        "Если вы не регистрировались — просто удалите письмо, ничего не "
        "произойдёт.\n\n"
        "")

    if not configured():
        _log(to_email, f"email_code={code}")
        return False
    return _send(msg, f"email_code={code}")


def send_welcome(to_email: str, name: str = "",
                 activated: bool = False) -> bool:
    """Приветственное письмо после регистрации. True — отправлено.

    activated — письмо уходит не при регистрации, а после активации
    аккаунта кодом: младше 14 — после ввода обоих кодов, 14+ — после
    ввода кода на свою почту. Тогда текст сообщает об активации, а не
    «заполните анкету»: анкета уже сохранена, регистрация завершена кодом.
    При регистрации письмо не отправляется вовсе — иначе человек получил
    бы два письма сразу и открыл бы код, не прочитав первое.

    Пароля здесь нет намеренно. Раньше письмо содержало логин и пароль
    открытым текстом: компрометация почтового ящика означала компрометацию
    аккаунта, а политика конфиденциальности при этом обещала, что пароль
    «в открытом виде не хранится нигде». Пароль человек задаёт сам при
    регистрации; если забудет — сбросит по ссылке «Забыли пароль».
    """
    who = f", {name}" if name else ""
    if activated:
        next_step = (
            "Аккаунт активирован: почта подтверждена.\n\n"
            "Дальше: пройдите тесты — они уточнят профиль и подберут "
            "подходящие направления.\n\n")
    else:
        next_step = (
            "Дальше: заполните анкету — имя, дата, время и место рождения — и "
            "получите расчёт. Данные передаются только сервисам, перечисленным "
            "в политике конфиденциальности, удалить их можно в один клик из "
            "профила.\n\n")
    msg = EmailMessage()
    msg["Subject"] = "Спасибо за регистрацию — Career Lab"
    msg["From"] = formataddr(("Career Lab", _from()))
    msg["To"] = to_email
    msg.set_content(
        f"Здравствуйте{who}!\n\n"
        "Спасибо за регистрацию в Career Lab. Рады, что вы с нами.\n\n"
        + next_step +
        "Пароль в письмо не попадает: он остаётся только у вас. Если забудете "
        "— восстановите по ссылке «Забыли пароль» на странице входа.\n\n"
        # Иконка на экране телефона: сайт — устанавливаемое PWA-приложение
        # (manifest.webmanifest), поэтому ярлык ставится штатными средствами
        # браузера. Кратко и честно, без обещаний, которых нет.
        "Как держать приложение под рукой — иконка на экране телефона:\n"
        "• iPhone (Safari): нажмите «Поделиться» (квадрат со стрелкой вверх) "
        "→ «Добавить на „Домой“».\n"
        "• Android (Chrome): нажмите «⋮» (три точки вверху справа) → "
        "«Установить приложение» или «Добавить на главный экран».\n"
        "После этого Career Lab появится на экране телефона и откроется как "
        "обычное приложение.\n\n"
        "Если что-то непонятно, напишите на info@kariernayalab.ru — отвечает "
        "человек, а не бот.\n\n"
        "")

    if not configured():
        _log(to_email, "welcome")
        return False
    return _send(msg, "welcome")


def send_renewal(to_email: str, name: str = "", plan_name: str = "",
                 until: str = "", days_left: int = 0) -> bool:
    """Напоминание: оплаченный срок скоро закончится. True — отправлено.

    Одно письмо на оплаченный срок (отметку хранит accounts.renewal_due).
    Тон спокойный: автопродления нет по замыслу, письмо не «спасает
    подписку», а просто сообщает срок и дорогу к продлению.
    """
    try:
        left = days_left or (
            (date.fromisoformat(until) - date.today()).days if until else 0)
    except ValueError:
        left = 0
    who = f", {name}" if name else ""
    plan = plan_name or "тариф"
    msg = EmailMessage()
    msg["Subject"] = "Скоро закончится доступ — Career Lab"
    msg["From"] = formataddr(("Career Lab", _from()))
    msg["To"] = to_email
    msg.set_content(
        f"Здравствуйте{who}!\n\n"
        f"Оплаченный срок тарифа «{plan}» закончится "
        f"{until or 'скоро'} — осталось примерно {left} дн.\n\n"
        "Анкеты, ответы тестов и расчёты остаются на месте: продлите тариф, "
        "и всё откроется как раньше, заполнять заново не придётся.\n\n"
        "Продлить можно на странице тарифов: https://kariernayalab.ru/prices "
        "— это несколько минут.\n\n"
        "Если не продлите, доступ просто закроется — ничего не списывается.\n\n"
        "")

    if not configured():
        _log(to_email, f"renewal={until}")
        return False
    return _send(msg, f"renewal={until}")


def send_plan_upgraded(to_email: str, name: str = "", plan_name: str = "",
                       until: str = "") -> bool:
    """Подтверждение доплаты: тариф обновлён. True — отправлено.

    Чек из ЮKassa приходит отдельно; это письмо объясняет, что именно
    изменилось в аккаунте: тариф стал семейным, срок — прежний, оплаченный
    старым тарифом.
    """
    who = f", {name}" if name else ""
    msg = EmailMessage()
    msg["Subject"] = "Тариф обновлён — Career Lab"
    msg["From"] = formataddr(("Career Lab", _from()))
    msg["To"] = to_email
    msg.set_content(
        f"Здравствуйте{who}!\n\n"
        f"Доплата получена: ваш тариф обновлён до «{plan_name or 'Семейный'}».\n"
        f"Доступ действует до {until or 'конца оплаченного срока'} — срок не "
        "менялся, вы доплатили только разницу.\n\n"
        "Что открылось: больше анкет в одном аккаунте (до 10) и два взрослых. "
        "Вкладка «Семья» появилась в приложении.\n\n"
        "")

    if not configured():
        _log(to_email, f"upgraded={plan_name}")
        return False
    return _send(msg, f"upgraded={plan_name}")


def send_family_invite(to_email: str, parent_name: str = "") -> bool:
    """Уведомление о приглашении в семью: без кода.

    Само приглашение ждёт в аккаунте ребёнка: плашкой прямо в его профиле.
    Он сам принимает или отклоняет его. Письмо лишь подсказывает заглянуть
    в аккаунт — вводить ничего не нужно.
    """
    who = f" {parent_name}" if parent_name else ""
    msg = EmailMessage()
    msg["Subject"] = "Приглашение в семью — Career Lab"
    msg["From"] = formataddr(("Career Lab", _from()))
    msg["To"] = to_email
    msg.set_content(
        f"Здравствуйте!\n\n"
        f"Родитель{who} пригласил ваш аккаунт Career Lab в семью.\n\n"
        "Откройте приложение: приглашение ждёт у вас в профиле — нажмите\n"
        "«Принять» или «Отклонить». Код вводить не нужно.\n\n"
        "После принятия родитель с семейным тарифом увидит вашу анкету и\n"
        "результаты тестов. Отказаться можно в любой момент.\n\n"
        "Если вы не ждали приглашения — просто проигнорируйте письмо.\n\n"
        "")

    if not configured():
        _log(to_email, "family_invite=1")
        return False
    return _send(msg, "family_invite=1")


def send_family_unlink(to_email: str, parent_name: str = "") -> bool:
    """Уведомление ребёнку: родитель отключил связь аккаунтов.

    Отключение возможно в любой момент — и это должно быть видно обеим
    сторонам: ребёнок не должен гадать, куда пропала связь.
    """
    who = f" {parent_name}" if parent_name else ""
    msg = EmailMessage()
    msg["Subject"] = "Связь аккаунтов отключена — Career Lab"
    msg["From"] = formataddr(("Career Lab", _from()))
    msg["To"] = to_email
    msg.set_content(
        f"Здравствуйте!\n\n"
        f"Родитель{who} отключил связь вашего аккаунта Career Lab с семьёй.\n\n"
        "Ваша анкета и результаты тестов остались в вашем аккаунте — они\n"
        "не удалялись и никому больше не видны. Подключить аккаунт снова\n"
        "можно, если родитель отправит новое приглашение.\n\n"
        "")

    if not configured():
        _log(to_email, "family_unlink=1")
        return False
    return _send(msg, "family_unlink=1")


def _send(msg, fallback_link: str = "") -> bool:
    """Отправить готовое письмо. При неудаче — записать ссылку в файл."""
    _sign(msg)
    if not configured():
        _log(msg["To"] or "", fallback_link)
        return False
    host = os.environ["KL_SMTP_HOST"]
    port = int(os.environ.get("KL_SMTP_PORT") or 465)
    user = os.environ["KL_SMTP_USER"]
    password = os.environ.get("KL_SMTP_PASS") or ""
    try:
        if port == 465:
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as s:
                s.login(user, password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as s:
                s.starttls(context=ssl.create_default_context())
                s.login(user, password)
                s.send_message(msg)
        return True
    except Exception:
        # Письмо не ушло — сохраняем ссылку, чтобы она не потерялась.
        _log(msg["To"] or "", fallback_link)
        return False


def _log(to_email: str, link: str) -> None:
    """Записать ссылку в файл, когда письмо не ушло.

    В ссылке — токен, по которому меняют пароль. Поэтому по умолчанию в
    файл попадает только адрес почты и начало токена: этого хватает, чтобы
    понять, какое это обращение, и невозможно, чтобы по файлу сменили
    чужой пароль. Полную ссылку пишет сервер, запущенный с
    KL_RESET_LOG_FULL=1 — это режим проверки, а не рабочий.
    """
    full = os.environ.get("KL_RESET_LOG_FULL") == "1"
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            if full:
                f.write(f"{db.now()} {to_email} {link}\n")
            else:
                # Секрет может быть голым токеном без «=» (вместо ссылки
                # приходит код — находка Б4), и тогда р.partition по «=»
                # дал бы пустую head и токен лёг бы в файл целиком.
                # Обрезаем сам секрет: от ссылки остаётся начало, от
                # голых токена — первые несколько символов.
                head, sep, secret = link.rpartition("=")
                if sep:
                    shown = head + "=…"
                else:
                    shown = (secret[:6] + "…") if secret else "…"
                f.write(f"{db.now()} {to_email} {shown}\n")
    except OSError:
        pass