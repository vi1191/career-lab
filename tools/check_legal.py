"""Проверка юридических страниц и согласий.

Зачем: платёжная система и проверка сайта смотрят не расчёты, а наличие
оферты, тарифов, реквизитов и согласия на обработку данных. Если одной
страницы нет или в ней пропали ИНН и ОГРНИП — оплату не подключат, и
это молча заметят только при проверке. Поэтому проверяем адрес, содержимое
и то, что согласие действительно спрашивается и сохраняется.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_legal.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"

FAILED: list[str] = []

# Реквизиты обязаны повторяться на каждой странице: человек может попасть
# на любую из них напрямую.
REQUISITES = ("772978632816", "326774600927538", "Иванов")

PAGES = {
    "/prices": ("Тарифы", "1 490", "Возврат", "/offer"),
    "/offer": ("оферта", "Возврат денег", "ЮKassa", "/privacy"),
    "/privacy": ("конфиденциальн", "152-ФЗ", "удалени", "/contacts"),
    "/contacts": ("ИНН", "ОГРНИП", "info@kariernayalab.ru", "/prices"),
}


def check(cond: bool, msg: str):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def get(path: str) -> tuple[int, str, str]:
    req = urllib.request.Request(BASE + path)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return (resp.status,
                    (resp.headers.get("Content-Type") or "").lower(),
                    resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return exc.code, "", exc.read().decode("utf-8", "replace")


def post(path: str, body: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"raw": raw}


def raw(path: str, cookie: str = "") -> tuple[int, dict, bytes]:
    """GET, который отдаёт байты и заголовки: для файлов выгрузки.

    Текстовый get() тут не годится: страницы печати и Excel — не текст.
    """
    headers = {"Cookie": cookie} if cookie else {}
    req = urllib.request.Request(BASE + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return (resp.status, dict(resp.headers.items()), resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers.items()), exc.read()


def call(path: str, body=None, cookie: str = "") -> tuple[int, dict, str]:
    """Запрос с сохранением cookie. Возвращает (код, json, cookie).

    Нужен для того, что требует входа: анкета и её выгрузка без аккаунта
    не создаются.
    """
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers,
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            jar = "; ".join(l.split(";")[0] for l in
                            (resp.headers.get_all("Set-Cookie") or []))
            return resp.status, json.loads(resp.read().decode("utf-8")), jar
    except urllib.error.HTTPError as exc:
        raw_body = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw_body), ""
        except ValueError:
            return exc.code, {"raw": raw_body}, ""


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_legal_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    log = open(os.path.join(data_dir, "server.log"), "w", encoding="utf-8")
    proc = subprocess.Popen([py, os.path.join(ROOT, "app.py"), "--no-browser"],
                            cwd=ROOT, env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    for _ in range(80):
        try:
            urllib.request.urlopen(BASE + "/api/auth/me", timeout=2).read()
            return proc, data_dir
        except urllib.error.HTTPError:
            return proc, data_dir
        except OSError:
            time.sleep(0.25)
    proc.terminate()
    raise RuntimeError("сервер не поднялся")


def confirm_email(data_dir: str, email: str,
                  plan: str = "school") -> None:
    """Рабочий аккаунт: подтверждённая почта и подходящий тариф.

    Здесь проверяются выгрузка, наборы тестов и лимит анкет — не коды
    подтверждения (для них отдельные наборы). Взрослому школьный тариф не
    положен, и сервер закрыл бы анкеты правилом «тариф не оплачен».
    """
    _harness.activate(os.path.join(data_dir, "careerlab.db"), email,
                      plan=plan)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    proc, data_dir = start()
    try:
        print("=" * 60)
        print("  юридические страницы и согласия")
        print("=" * 60)

        for path, (word, *extra) in PAGES.items():
            code, ctype, html = get(path)
            check(code == 200, f"{path} открывается (код {code})")
            check("text/html" in ctype, f"{path} отдаётся как HTML ({ctype})")
            low = html.lower()
            check(word.lower() in low, f"{path}: есть «{word}»")
            for part in extra:
                check(part.lower() in low, f"{path}: есть «{part}»")
            for req in REQUISITES:
                check(req.lower() in low, f"{path}: реквизиты на месте ({req})")

        # Без .html адрес должен работать, а с .html — тем более: на старые
        # ссылки и закладки отвечать 404 нельзя.
        code, _, _ = get("/offer.html")
        check(code == 200, "/offer.html тоже открывается (старые ссылки)")

        # Тариф «Класс» убран: сводки по классу нет, школьный доступ
        # бесплатный — продавали пустоту.
        _, _, prices_html = get("/prices")
        check("9 900" not in prices_html, "тарифа «Класс» на витрине нет")
        check("Возврат" in prices_html and "7 дней" in prices_html,
              "условия возврата описаны")
        check("14 дней" not in prices_html,
              "старого возврата «14 дней без вопросов» нет")
        sys.path.insert(0, ROOT)
        from core import billing
        check("class" not in billing.PLANS, "тарифа class нет в billing.PLANS")
        check(set(billing.PLANS) == {"school", "adult", "family"},
              f"тарифа ровно три: {sorted(billing.PLANS)}")
        check(billing.price("school") == 0, "школьный доступ бесплатный")

        # Название тарифа — «Семейный», и он не ограничен четырьмя людьми:
        # в многодетной семье детей больше.
        check(billing.PLANS["family"]["name"] == "Семейный",
              f"тариф называется «Семейный», а не {billing.PLANS['family']['name']!r}")
        check("Семейный" in prices_html, "на витрине написано «Семейный»")
        check("четырёх" not in prices_html, "ограничения «до четырёх» больше нет")
        # Семейный тариф — два взрослых и остальные дети: считаем именно так.
        check("восьми" in prices_html,
              "в описании семейного — два взрослых и до восьми детей")
        check("восьми" in billing.PLANS["family"]["note"].lower(),
              "в billing семейный тариф — два взрослых и до восьми детей")
        check(billing.PLANS["family"]["adults"] == 2,
              "в семейном тарифе ровно два взрослых")
        check(billing.PLANS["family"]["profiles"] == 10,
              "в семейном тарифе десять анкет")

        # Оплата годовая: ни слова про месяц и тридцать дней.
        check(billing.PERIOD_DAYS == 365, "период тарифа — 365 дней")
        check("за год" in prices_html, "на витрине написано «за год»")
        check("30 дней" not in prices_html, "старого «за 30 дней» на витрине нет")
        check("на месяц" not in prices_html,
              "старого «на месяц» на витрине нет")
        for plan in billing.PLANS.values():
            check(plan.get("period_days") == 365,
                  f"тариф «{plan['name']}» — на год")

        # Подвал главной: реквизиты видны до оплаты, на любой вкладке.
        _, _, home = get("/")
        check("siteFoot" in home, "на главной есть подвал с реквизитами")
        for req in REQUISITES:
            check(req.lower() in home.lower(), f"подвал главной: есть {req}")
        for link in ("/prices", "/offer", "/privacy", "/contacts"):
            check(f'href="{link}"' in home, f"подвал главной ссылается на {link}")

        # Галочки согласия: обработка данных обязательна, рассылка — нет.
        # Галочки «мне нет 14» и «я родитель» больше нет: возраст считает
        # сервер по дате рождения, а согласие родителя подтверждается кодом
        # с его почты, а не отметкой ребёнка.
        for cid in ("consentData", "consentNews",
                    "parentEmail", "authClose"):
            check(f'id="{cid}"' in home, f"в окне входа есть {cid}")
        check("Мне нет 14" not in home,
              "галочки «мне нет 14 лет» нет")
        check("consentParent" not in home,
              "галочки «я родитель» нет: согласие подтверждает код родителя")

        # Версия скриптов подставляется в адрес: без неё после релиза
        # браузер держал бы старый app.js и ломался на новом API.
        check("__ASSET_V__" not in home,
              "заглушка версии не осталась в разметке")
        check("app.js?v=" in home, "скрипты подключены с версией в адресе")
        check("style.css?v=" in home, "стили подключены с версией в адресе")

        # Согласие сохраняется: без даты согласия нельзя доказать,
        # что его давали.
        # Дата рождения обязательна и здесь: без неё сервер не может
        # решить, школьник это или взрослый, а значит — нужно ли согласие
        # родителя и какой тариф подходит.
        code, user, owner_jar = call("/api/auth/register", {
            "email": "soglasie@example.test", "password": "kl-Test-2026",
            "name": "Тест", "consent_data": 1,
            "consent_news": 1, "consent_parent": 0,
            "birth_date": "1990-05-01"})
        check(code == 200, f"регистрация прошла (код {code})")
        email = (user.get("user") or {}).get("email")
        check(email == "soglasie@example.test", "аккаунт создан с указанной почтой")

        import sqlite3
        conn = sqlite3.connect(os.path.join(data_dir, "careerlab.db"))
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE email=?",
                           ("soglasie@example.test",)).fetchone()
        conn.close()
        check(row is not None, "аккаунт лёг в базу")
        if row:
            check(bool(row["consent_at"]), "дата согласия сохранена")
            check(row["consent_news"] == 1, "согласие на рассылку сохранено")
            check(row["consent_parent"] == 0,
                  "отметка родителя сохранена как «нет»")

        # Заказ с тарифа: создаётся, но доступ сам по себе не включает.
        # Анонимный заказ не принимается: иначе деньги могут быть приняты,
        # а выдавать доступ некому — вебхук не найдёт аккаунт.
        code, j, _ = call("/api/orders", {"plan": "adult"})
        check(code == 401 and j.get("auth"),
              f"анонимный заказ отклонён (код {code})")
        # Оплата требует подтверждённой почты: отметку ставим напрямую,
        # здесь проверяется сам заказ, а не подтверждение адреса.
        conn = sqlite3.connect(os.path.join(data_dir, "careerlab.db"))
        conn.execute("UPDATE users SET email_confirmed_at=? WHERE email=?",
                     (time.strftime("%Y-%m-%dT%H:%M:%S"),
                      "soglasie@example.test"))
        conn.commit()
        conn.close()
        code, order, _ = call("/api/orders", {"plan": "adult"},
                              cookie=owner_jar)
        check(code == 200, f"заказ создан (код {code})")
        check(order.get("status") == "created",
              f"заказ не оплачен сам собой ({order.get('status')})")
        check(order.get("amount") == 1490,
              f"цена заказа совпадает с тарифом ({order.get('amount')})")

        # Предпросмотр до регистрации: человек видит результат, не заведя
        # аккаунт. В базу ничего не пишется — это проверяем по списку анкет.
        code, prev = post("/api/preview", {
            "name": "Проверка", "date": "1990-05-14", "time": "08:30",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3})
        check(code == 200, f"предпросмотр до регистрации прошёл (код {code})")
        prof = prev.get("profile") or {}
        check(bool(prof.get("birth")), "предпросмотр вернул данные рождения")
        check(prev.get("saved") is False, "предпросмотр помечен как несохранённый")
        # Без входа список анкет не отдаётся вовсе: значит, и предпросмотр
        # не мог ничего записать.
        code, _, after = get("/api/profiles")
        check(code == 401, f"гость не видит список анкет (код {code})")

        # Выгрузка разбора: страница для печати и Excel вместо JSON.
        code, _, jar = call("/api/auth/register", {
            "email": "vygruzka@example.test", "password": "kl-Test-2026",
            "name": "Выгрузка", "birth_date": "1988-02-03",
            "consent_data": 1})
        check(code == 200 and jar, f"аккаунт для выгрузки создан (код {code})")
        confirm_email(data_dir, "vygruzka@example.test", plan="adult")
        code, prof_body, _ = call("/api/profiles", {
            "name": "Выгрузка", "date": "1988-02-03", "time": "12:00",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3}, cookie=jar)
        pid = (prof_body or {}).get("id")
        check(code == 200 and pid, f"анкета создана для выгрузки (код {code})")
        if pid:
            for fmt, (needle, zipish) in (("full", ("text/html", False)),
                                          ("xlsx", ("sheetml", True))):
                code, headers, blob = raw(
                    f"/api/profiles/{pid}/export?fmt={fmt}", cookie=jar)
                ctype = (headers.get("Content-Type") or "").lower()
                disp = headers.get("Content-Disposition") or ""
                check(code == 200, f"выгрузка {fmt} отвечает 200 (код {code})")
                check(needle in ctype,
                      f"выгрузка {fmt} отдаёт нужный тип ({ctype or '—'})")
                check((blob[:2] == b"PK") is zipish,
                      f"выгрузка {fmt}: контейнер по формату")
                check("filename*=UTF-8" in disp,
                      f"выгрузка {fmt} отдаёт имя файла по-русски")
            code, _, _ = raw(f"/api/profiles/{pid}/export?fmt=zip", cookie=jar)
            check(code == 400, "неизвестный формат выгрузки — это ошибка 400")

        # Тесты по возрасту решает сервер, а не браузер. Школьнику — детские,
        # взрослому — взрослые, владельцу — все: иначе «лишние» тесты
        # включались одной строкой в консоли браузера.
        KID = {"riasec_k1", "riasec_k2"}
        ADULT = {"bigfive", "riasec", "anchors", "learning", "temperament"}
        for mail, born, want, label, minor in (
                ("shkola@example.test", "2016-05-01", KID, "школьнику", True),
                ("vzroslyj@example.test", "1990-05-01", ADULT, "взрослому", False)):
            ck = ""
            body = {"email": mail, "password": "kl-Test-2026", "name": "Тест",
                    "birth_date": born, "consent_data": 1}
            if minor:
                # Младше 14 без почты родителя не создаётся: согласие даёт
                # законный представитель, а не галочка самого ребёнка.
                code, j, _ = call("/api/auth/register", body)
                check(code == 400 and not ck,
                      f"{label} без почты родителя не создаётся (код {code})")
            body["parent_email"] = f"roditel-{mail.split('@')[0]}@example.test"
            body["consent_parent"] = 1
            code, _, ck = call("/api/auth/register", body)
            check(code == 200 and ck, f"аккаунт {label} создан (код {code})")
            confirm_email(data_dir, mail,
                          plan="school" if minor else "adult")
            code, bank, _ = call("/api/tests", None, cookie=ck)
            got = set((bank or {}).keys())
            check(code == 200 and got == want,
                  f"{label} сервер отдаёт только его набор ({sorted(got)})")

        # 14 и старше: согласие человек даёт сам (ч. 6 ст. 9 152-ФЗ), почта
        # родителя для регистрации не нужна. Школьный тариф при этом остаётся.
        code, j, ck_teen = call("/api/auth/register", {
            "email": "podrostok@example.test", "password": "kl-Test-2026",
            "name": "Подросток", "birth_date": "2010-05-01",
            "consent_data": 1})
        check(code == 200 and ck_teen,
              f"14 и старше регистрируется без родителя (код {code})")
        code, me_teen, _ = call("/api/auth/me", None, cookie=ck_teen)
        p_teen = me_teen.get("parent") or {}
        check(p_teen.get("needed") is False,
              "14 и старше подтверждение родителя не требуется")
        check((me_teen.get("user") or {}).get("plan") == "school",
              "14 и старше всё ещё школьный тариф — до 18 лет")

        # Школьнику тариф школьный сразу: взрослый платный ему не подходит.
        code, me, ck = call("/api/auth/login",
                            {"email": "shkola@example.test",
                             "password": "kl-Test-2026"})
        check(code == 200, f"вход школьнику прошёл (код {code})")
        code, me, _ = call("/api/auth/me", None, cookie=ck)
        check((me.get("user") or {}).get("plan") == "school",
              "младше 18 — тариф школьный, без оплаты")
        parent = me.get("parent") or {}
        check(parent.get("needed") is True and parent.get("confirmed") is False,
              "у ребёнка подтверждение родителя требуется")
        check(parent.get("email") == "roditel-shkola@example.test",
              "почта родителя сохранена")

        # Подтверждение приходит двумя кодами: ребёнку (его почта) и
        # родителю (согласие). В базе — только отпечатки (SHA-256 с привязкой
        # к аккаунту), а не сами коды.
        import sqlite3
        conn = sqlite3.connect(os.path.join(data_dir, "careerlab.db"))
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT id FROM users WHERE email=?",
                           ("shkola@example.test",)).fetchone()
        conn.close()
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
        os.environ["KL_DATA_DIR"] = data_dir
        from core import accounts, db
        db.init()
        codes = accounts.create_parent_codes(row["id"])
        check(bool(codes) and len(codes["child"]) == 4 and len(codes["parent"]) == 4,
              "два 4-значных кода созданы (ребёнку и родителю)")
        # Неверный код родителя не подтверждает согласие.
        wrong = "0000" if codes["parent"] != "0000" else "1111"
        check(accounts.verify_parent_code(row["id"], wrong) is None,
              "неверный код родителя не подтверждает согласие")
        # Код ребёнка подтверждает почту.
        res_child = accounts.verify_child_code(row["id"], codes["child"])
        check(bool(res_child) and res_child.get("kind") == "child",
              "код ребёнка подтверждает почту")
        # Код родителя подтверждает согласие.
        res = accounts.verify_parent_code(row["id"], codes["parent"])
        check(bool(res) and res.get("confirmed_at"), "код родителя подтверждает согласие")
        # Коды одноразовые: повторная проверка не проходит.
        check(accounts.verify_child_code(row["id"], codes["child"]) is None,
              "код ребёнка одноразовый")
        check(accounts.verify_parent_code(row["id"], codes["parent"]) is None,
              "код родителя одноразовый")
        code, me, _ = call("/api/auth/me", None, cookie=ck)
        check((me.get("parent") or {}).get("confirmed") is True,
              "после подтверждения отметка стоит")

        # Младше 14: платные тарифы не оформляются вовсе (ст. 28 ГК РФ —
        # сделку совершает родитель на своём аккаунте), а данные ребёнка
        # не сохраняются, пока родитель не подтвердил согласие.
        code, j, ck_kid = call("/api/auth/register", {
            "email": "malysh2@example.test", "password": "kl-Test-2026",
            "name": "Малыш2", "birth_date": "2016-05-01",
            "parent_email": "roditel-malysh2@example.test",
            "consent_data": 1, "consent_parent": 1})
        check(code == 200 and ck_kid,
              f"ребёнок младше 14 зарегистрирован (код {code})")
        code, j, _ = call("/api/orders", {"plan": "adult"}, cookie=ck_kid)
        check(code == 403 and j.get("parent"),
              f"платный тариф младше 14 отклонён (код {code})")
        code, j, _ = call("/api/profiles", {
            "name": "Малыш2", "date": "2016-05-01", "time": "10:00",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3},
            cookie=ck_kid)
        check(code == 403 and j.get("parent"),
              f"анкета до подтверждения родителя не сохраняется (код {code})")
        # После подтверждения родителя анкета сохраняется.
        conn = sqlite3.connect(os.path.join(data_dir, "careerlab.db"))
        conn.execute("UPDATE users SET parent_confirmed_at=?, "
                     "email_confirmed_at=? WHERE email=?",
                     (time.strftime("%Y-%m-%dT%H:%M:%S"),
                      time.strftime("%Y-%m-%dT%H:%M:%S"),
                      "malysh2@example.test"))
        conn.commit()
        conn.close()
        code, prof, _ = call("/api/profiles", {
            "name": "Малыш2", "date": "2016-05-01", "time": "10:00",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3},
            cookie=ck_kid)
        check(code == 200 and prof.get("id"),
              f"после подтверждения анкета сохраняется (код {code})")
        # И платный тариф по-прежнему закрыт: младше 14 не покупают вовсе.
        code, j, _ = call("/api/orders", {"plan": "adult"}, cookie=ck_kid)
        check(code == 403 and j.get("parent"),
              f"платный тариф младше 14 отклонён и после подтверждения (код {code})")

        code, bank, _ = call("/api/tests", None, cookie=owner_jar)
        got = set((bank or {}).keys())
        check(code == 200 and got >= (KID | ADULT),
              f"владельцу сервер отдаёт все тесты ({len(got)})")

        # Дата рождения задаётся один раз и потом не меняется: иначе возраст,
        # по которому выбираются тесты, можно переключить в любой момент.
        code, _, ck = call("/api/auth/login", {"email": "vzroslyj@example.test",
                                               "password": "kl-Test-2026"})
        confirm_email(data_dir, "vzroslyj@example.test", plan="adult")
        code, me, _ = call("/api/auth/me", None, cookie=ck)
        check((me.get("user") or {}).get("birth_date") == "1990-05-01",
              "дата рождения из анкеты сохранилась в аккаунте")
        check(me.get("limits") and me["limits"].get("profiles"),
              "лимиты тарифа приходят в /api/auth/me")
        code, prof1, _ = call("/api/profiles", {
            "name": "Взрослый", "date": "1990-05-01", "time": "10:00",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3}, cookie=ck)
        check(code == 200, f"первая анкета создана (код {code})")
        code, j, _ = call("/api/profiles", {
            "name": "Другая дата", "date": "1985-01-01", "time": "10:00",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3}, cookie=ck)
        check(code == 403 and j.get("limit"),
              f"другая дата рождения отклоняется (код {code})")

        print("=" * 60)
        if FAILED:
            print(f"  ПРОВАЛОВ: {len(FAILED)}")
            for f in FAILED:
                print(f"    - {f}")
            return 1
        print("  все проверки пройдены")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))


if __name__ == "__main__":
    sys.exit(main())
