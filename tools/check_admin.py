"""Проверка консоли владельца в браузере: вход, цифры, копии, удаление.

Зачем: консоль — единственное место, где видно, жив ли бизнес. Если там
ошибка в JavaScript, человек увидит пустую страницу и не поймёт, упало
приложение или только консоль. Отдельно проверяется удаление аккаунта:
это единственная необратимая кнопка в консоли, и нажимается она по просьбе
человека — промах здесь стоит данных.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_admin.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import _harness  # общий каркас: свободный порт, свои данные, улики при провале

PASSWORD = "test-password-123"
EMAIL = "prosy1@test.ru"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
if not os.path.exists(PY):
    PY = sys.executable


def check(cond: bool, msg: str) -> bool:
    return _harness.check(cond, msg)


def set_admin_password(srv: "_harness.Server") -> None:
    """Пароль задаём заранее, чтобы не вытаскивать его из вывода запуска."""
    subprocess.run([PY, "-c", f"from core import adminauth; "
                              f"adminauth.set_password({PASSWORD!r})"],
                   cwd=ROOT, env=srv.env, check=True)


def register_with_profile(srv: "_harness.Server") -> None:
    """Аккаунт с анкетой: удаление проверяем на непустом аккаунте.

    Первым регистрируется владелец: первый аккаунт в базе становится
    владельцем, а в таблице посетителей владельцев сервер не показывает —
    иначе проверяли бы строку, которой там нет.
    """
    code, j, _ = _harness.call(
        "/api/auth/register",
        {"email": "vladelec@test.ru", "password": PASSWORD, "name": "Владелец",
         "birth_date": "1980-01-01", "consent_data": 1})
    check(code == 200 and j.get("user", {}).get("role") == "owner",
          "первый аккаунт — владелец")

    code, j, auth_cookie = _harness.call(
        "/api/auth/register",
        {"email": EMAIL, "password": PASSWORD, "name": "Прося",
         "birth_date": "1995-05-05", "consent_data": 1})
    check(code == 200 and j.get("ok"), f"аккаунт {EMAIL} создан")

    # До подтверждения почты анкета не сохраняется — а проверять удаление
    # нужно на аккаунте, где есть что удалять.
    _harness.activate(srv.db, EMAIL, plan="adult", days=30)
    code, j, cookie = _harness.call(
        "/api/profiles",
        {"name": "Прося", "date": "1995-05-05", "time": "14:00",
         "place": "Москва", "lat": 55.75, "lon": 37.62}, cookie=auth_cookie)
    check(code == 200, f"анкета сохранена (удаляем не пустой аккаунт; код {code})")
    return auth_cookie


def write_fake_events(srv: "_harness.Server", owner_id: int = 0) -> None:
    """Подложить журнал аналитики: бот, ИИ-краулер, сканеры, гость-человек
    с кликом и вход владельца.

    Консоль обязана различать их, а не показывать всех «посетителями»
    подряд: боты, ИИ и сканеры не входят в статистику людей, а входы
    владельца (uid) не появляются строками гостей. Сканеры поданы всеми
    способами, которые бывают в живых логах: «настоящий» браузерный UA
    с одной /24 (их много), поддельная старая iOS, битая строка
    («Mozilla/5.0 (compatible)»), один IP под двумя разными браузерами
    и заходы без единого клика и вкладки. Файл пишется в папку данных
    сервера набора.
    """
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    month = datetime.now().strftime("%Y-%m")
    d = os.path.join(srv.dir, "analytics")
    os.makedirs(d, exist_ok=True)
    human = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
             "AppleWebKit/537.36 Chrome/120.0 Safari/537.36")
    rows = [
        {"t": now, "cid": "aaaaaaaaaaaaaaaa", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.9.1",
         "ua": "Mozilla/5.0 (compatible; YandexBot/3.0)"},
        {"t": now, "cid": "bbbbbbbbbbbbbbbb", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.9.2",
         "ua": "Mozilla/5.0 (compatible; GPTBot/1.0)"},
        {"t": now, "cid": "cccccccccccccccc", "ev": "visit",
         "src": "yandex", "dev": "desktop", "ip": "9.9.9.3", "ua": human,
         "utm": "yandex/cpc/brand", "ref": "partner-1", "path": "/kuda"},
        {"t": now, "cid": "cccccccccccccccc", "ev": "click",
         "src": "direct", "tab": "profile", "ip": "9.9.9.3", "ua": human,
         "el": "button#save «Сохранить профиль»", "path": "/"},
        # Сканер №2: Censys под «настоящим» UA — узнаётся по названию.
        {"t": now, "cid": "3333333333333333", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.7.1",
         "ua": "Mozilla/5.0 (compatible; CensysInspect/1.1)"},
        # Сканер №3: поддельная iOS 13.2.3 — в 2026 году её не бывает.
        {"t": now, "cid": "4444444444444444", "ev": "visit",
         "src": "direct", "dev": "phone", "ip": "9.9.6.1",
         "ua": "Mozilla/5.0 (iPhone; CPU iPhone OS 13_2_3 like Mac OS X) "
               "AppleWebKit/605.1.15 Version/13.0.3 Mobile/15E148 Safari/604.1"},
        # Сканер №4: битая строка — «Mozilla/5.0 (compatible)» без имени
        # браузера. Такой браузер не бывает.
        {"t": now, "cid": "5555555555555555", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.5.1",
         "ua": "Mozilla/5.0 (compatible)"},
        # Сканер №5: один IP под двумя разными браузерами. Живой человек
        # с одного адреса не переключается между Chrome и Firefox — это
        # сканер крутит список UA, и строки должны слиться в одну.
        {"t": now, "cid": "6666666666666666", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.4.1",
         "ua": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
               "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"},
        {"t": now, "cid": "7777777777777777", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.4.1",
         "ua": "Mozilla/5.0 (X11; Linux x86_64; rv:131.0) "
               "Gecko/20100101 Firefox/131.0"},
        # Сканер №6: заход без единого клика — открыл и ушёл. В люди не
        # входит: настоящий посетитель хоть раз нажимает.
        {"t": now, "cid": "8888888888888888", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.3.1", "ua": human},
        # Сканер №7: облачный адрес (Amazon) и два захода только на главную
        # без единого клика. По одному визиту правило «без клика» не
        # срабатывает, поэтому раньше такой шум попадал в люди.
        {"t": now, "cid": "9999999999999991", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "35.254.43.230",
         "ua": human, "path": "/"},
        {"t": now, "cid": "9999999999999992", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "35.254.43.230",
         "ua": human, "path": "/"},
        # Облачный адрес, но живой человек: зашёл на статью и нажал кнопку —
        # взаимодействие есть, значит человек. refint помечает переход
        # внутри сайта: «Прямой заход» распаковывается на «по адресу» и
        # «внутри сайта».
        {"t": now, "cid": "eeeeeeeeeeeeeeee", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "34.120.5.6",
         "ua": human, "path": "/kuda", "refint": "1"},
        {"t": now, "cid": "eeeeeeeeeeeeeeee", "ev": "click",
         "src": "direct", "ip": "34.120.5.6", "ua": human,
         "el": "a#kuda «Куда поступать»", "path": "/kuda"},
        # Тот же браузерный UA, но ни клика, ни вкладки: заходы без
        # взаимодействия — сканер, даже если открывал страницу с текстом.
        {"t": now, "cid": "eeeeeeeeeeeeeeef", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.1.9",
         "ua": human, "path": "/landing"},
        # Живой гость без единого клика, но с открытой вкладкой: переключение
        # вкладок приходит из его браузера — это взаимодействие, человек.
        {"t": now, "cid": "2121212121212121", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.1.10", "ua": human},
        {"t": now, "cid": "2121212121212121", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.1.10", "ua": human},
        {"t": now, "cid": "2121212121212121", "ev": "tab",
         "src": "direct", "dev": "desktop", "ip": "9.9.1.10", "ua": human,
         "tab": "profile"},
        # Три захода и ни клика, ни вкладки — шум (мониторинг, скрипт,
        # чужой парсер): в «Все люди» не входит, виден фильтром «Сканеры»
        # с причиной в строке.
        {"t": now, "cid": "2323232323232323", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.1.11", "ua": human},
        {"t": now, "cid": "2323232323232323", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.1.11", "ua": human},
        {"t": now, "cid": "2323232323232323", "ev": "visit",
         "src": "direct", "dev": "desktop", "ip": "9.9.1.11", "ua": human},
        # Переход с чужого сайта: «Другие сайты» раскрываются в конкретный
        # адрес (refhost в журнале аналитики). Клик — чтобы гость остался
        # человеком, а не сканером «один заход без кликов».
        {"t": now, "cid": "f0f0f0f0f0f0f0f0", "ev": "visit",
         "src": "other", "dev": "desktop", "ip": "9.9.2.1", "ua": human,
         "refhost": "dzen.ru"},
        {"t": now, "cid": "f0f0f0f0f0f0f0f0", "ev": "click",
         "src": "other", "ip": "9.9.2.1", "ua": human,
         "el": "button#go «Поехали»", "path": "/"},
    ]
    # Сканер №1: один IP под четырьмя разными Android-моделями. Сканер не
    # хранит cookie — каждый заход новый cid с тем же адресом, и строки
    # обязаны слиться в одну.
    for i, (model, chrome) in enumerate([
            ("SM-S928B", "131.0.0.0"), ("SM-A546E", "130.0.0.0"),
            ("Redmi Note 9", "129.0.0.0"), ("M2006C3LG", "128.0.0.0")]):
        rows.append({"t": now, "cid": f"a{i+1}" + "0" * 15, "ev": "visit",
                     "src": "direct", "dev": "phone", "ip": "9.9.8.11",
                     "ua": f"Mozilla/5.0 (Linux; Android 14; {model}) "
                           f"AppleWebKit/537.36 Chrome/{chrome} "
                           f"Mobile Safari/537.36"})
    if owner_id:
        # Вход владельца: событие с его uid — в таблицу посетителей
        # попадать не должно, даже если cookie незнакомое.
        rows.append({"t": now, "cid": "dddddddddddddddd", "ev": "visit",
                     "src": "direct", "dev": "desktop", "ip": "9.9.9.4",
                     "ua": human, "uid": str(owner_id)})
    with open(os.path.join(d, f"events-{month}.jsonl"), "a",
              encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    srv = _harness.Server("admin")
    # Пароль — до запуска: иначе сервер напечатает свой временный пароль,
    # и в выводе набора будет два пароля, один из которых не работает.
    set_admin_password(srv)
    with srv:
        _harness.set_base(srv.base)
        return _run(srv)


def _run(srv: "_harness.Server") -> int:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True,
                                     args=["--disable-gpu", "--no-sandbox"])
        page = browser.new_page(bypass_csp=True,
                                viewport={"width": 1280, "height": 900})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        # 403 от /api/admin/login — ожидаемый ответ на неверный пароль
        # ниже; это не ошибка страницы, а проверяемое поведение.
        page.on("console", lambda m: errors.append(m.text)
                if m.type == "error" and "403" not in m.text else None)
        # Подтверждение браузера: без ответа confirm() держит вкладку.
        page.on("dialog", lambda d: d.accept())

        print("=" * 60)
        print("  консоль владельца")
        print("=" * 60)

        page.goto(srv.base + "/admin", wait_until="domcontentloaded")
        page.wait_for_timeout(800)
        check(page.is_visible("#gate"), "без входа показана форма входа")

        page.fill("#pw", "не-тот-пароль")
        page.press("#pw", "Enter")
        page.wait_for_timeout(900)
        check(page.inner_text("#gateErr").strip() != "",
              "неверный пароль объяснён текстом")

        page.fill("#pw", PASSWORD)
        page.press("#pw", "Enter")
        page.wait_for_timeout(1800)
        check(page.is_visible("#app"), "после входа открылась консоль")
        check("обновлено" in page.inner_text("#stamp"),
              "шапка показывает время обновления")

        # Первый экран — «Обзор»: он открыт по умолчанию, и именно на него
        # смотрит владелец. Нагрузка сервера переехала сюда с вкладки
        # «Сейчас» (вкладка удалена по решению владельца).
        check(page.is_visible("#tab-overview"), "первым открыт «Обзор»")
        page.wait_for_function(
            "() => document.querySelectorAll('#loadCards .card').length > 0",
            timeout=15000)
        check(page.locator("#loadCards .card").count() >= 4,
              "на обзоре есть блок «Нагрузка сервера»")
        # Сводка разделов: блоки обзора заполнены, у разделов есть
        # точки статуса — глазом видно, где всё в порядке, а где нет.
        page.wait_for_function(
            "() => document.querySelectorAll('#ovMoney .ovRow').length > 0"
            " && document.querySelectorAll('#ovServer .ovRow').length > 0"
            " && document.querySelectorAll('#ovBeget .ovRow').length > 0",
            timeout=15000)
        for sel, name in [
            ("#ovServer", "сервер"), ("#ovBeget", "кабинет Beget"),
            ("#ovMoney", "деньги"), ("#ovPeople", "люди"),
        ]:
            check(page.inner_text(sel).strip() != "",
                  f"на обзоре есть сводка раздела «{name}»")
        dots = page.eval_on_selector_all(
            "#ovServerDot, #ovBegetDot, #ovMoneyDot, #ovPeopleDot",
            "els => els.map(e => e.className)")
        check(len(dots) == 4 and all(
                  ("ok" in c or "warn" in c or "bad" in c) for c in dots),
              f"у разделов обзора есть точки статуса ({dots})")
        tabs = page.eval_on_selector_all(
            ".tabs button", "els => els.map(e => e.dataset.tab)")
        check(tabs == ["overview", "money", "people", "actions"],
              f"вкладки: обзор, деньги, люди, действия ({tabs})")
        # Удалённые блоки не должны вернуться на экран.
        for gone in ("#ovFeed", "#ovAudience", "#ovAbandoned", "#funnel",
                     "#chart", "#ovAlerts", "#ovExpiring", "#ordersBox",
                     "#ovCards", "#ovPay", "#ovBackup", "#ovAttention",
                     "#tab-now", "#begetPanel", "#bgCards"):
            check(page.locator(gone).count() == 0,
                  f"удалённый блок {gone} отсутствует")
        page.wait_for_function(
            "() => document.querySelectorAll('#hostingRows .ovRow').length > 0",
            timeout=10000)
        check(page.locator("#hostingPlan option").count() >= 3,
              "тариф сервера показан с выбором тарифа")
        check(page.locator("#hostingRows .ovRow").count() >= 2,
              "строки тарифа сервера заполнены")
        page.click('button[data-tab="money"]')
        page.wait_for_function(
            "() => document.querySelectorAll('#cardsMoney .card').length > 0",
            timeout=10000)
        check(page.is_visible("#tab-money"), "вкладка «Деньги» открывается")
        # Комиссия: карточки «комиссия»/«на руки» и поле ставки заполнено
        # значением с сервера, а не пустое.
        money_text = page.inner_text("#cardsMoney").upper()
        check("КОМИССИЯ" in money_text and "НА РУКИ" in money_text,
              f"в деньгах есть комиссия и «на руки» ({money_text[:80]})")
        check(float(page.input_value("#feeRate") or 0) > 0,
              f"ставка комиссии подставлена ({page.input_value('#feeRate')})")
        page.fill("#feeRate", "4")
        page.click("#feeSave")
        page.wait_for_timeout(1200)
        check("ставка 4%" in page.inner_text("#cardsMoney"),
              f"новая ставка пересчитала деньги "
              f"({page.inner_text('#cardsMoney')[:80]})")
        page.fill("#feeRate", "3.5")
        page.click("#feeSave")
        page.wait_for_timeout(1200)

        # Кабинет ЮKassa объединён с деньгами: блок «Платежи в ЮKassa»
        # живёт на той же вкладке «Деньги». Ключей ЮKassa в проверке нет:
        # блок обязан честно сказать об этом, а не показывать пустой экран
        # или вечную загрузку.
        page.wait_for_timeout(600)
        pay_title = page.inner_text("#paySyncTitle").strip()
        check(pay_title not in ("", "Загружаю…"),
              f"блок «Платежи в ЮKassa» на вкладке «Деньги» ответил ({pay_title})")
        check("не настроена" in (pay_title + page.inner_text("#paySyncHint")),
              "без ключей сказано, что кабинет не настроен")

        page.click('button[data-tab="people"]')
        page.wait_for_timeout(400)
        check(page.is_visible("#tab-people"), "вкладка «Люди» открывается")

        # ------------------------------------------------------- удаление
        user_cookie = register_with_profile(srv)
        owner_id = _harness.user_id(srv.db, "vladelec@test.ru")
        # Настоящие визит и клик: сервер обязан записать IP, User-Agent и
        # привязать события к аккаунту по uid, а гостя — к его cid.
        ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
              "AppleWebKit/537.36 Chrome/120.0 Safari/537.36")
        code, _, cid_cookie, _ = _harness.call(
            "/", cookie=user_cookie, forwarded="203.0.113.7",
            headers_extra={"User-Agent": ua}, raw=True)
        check(code == 200 and "kl_cid=" in cid_cookie,
              "главная выдала cookie посетителя")
        _harness.call(
            "/api/track",
            {"ev": "click", "tab": "profile",
             "el": "button#save «Сохранить профиль»", "path": "/"},
            cookie=user_cookie + "; " + cid_cookie,
            forwarded="203.0.113.7", headers_extra={"User-Agent": ua})
        _, _, guest_cookie, _ = _harness.call(
            "/", forwarded="203.0.113.8",
            headers_extra={"User-Agent": ua}, raw=True)
        _harness.call(
            "/api/track",
            {"ev": "click", "tab": "tests",
             "el": "button#start «Начать тест»", "path": "/"},
            cookie=guest_cookie, forwarded="203.0.113.8",
            headers_extra={"User-Agent": ua})
        write_fake_events(srv, owner_id)

        # «Откуда пришли» с подробностями: под полосой — заходы, распаковка
        # «прямого» и адреса сайтов-источников. Считаем на подложенном
        # журнале: до него в папке данных проверок событий нет. Блок
        # переехал с удалённой вкладки «Сейчас» на вкладку «Люди».
        page.click('button[data-tab="people"]')
        page.wait_for_timeout(1200)
        page.evaluate("loadStats()")
        page.wait_for_timeout(900)
        src_text = page.text_content("#sourcesBig") or ""
        check("заходов" in src_text and "по адресу" in src_text,
              "«Откуда пришли» показывает подробности")
        check("внутри сайта" in src_text,
              "«Прямой заход» распакован на адрес и переход внутри сайта")
        check("dzen.ru" in src_text,
              "«Другие сайты» раскрываются в адреса сайтов-источников")
        # Устройства и вкладки — тоже с удалённой вкладки «Сейчас».
        check(page.inner_text("#devices").strip() != "",
              "блок «С каких устройств» на вкладке «Люди»")
        check(page.inner_text("#tabsList").strip() != "",
              "блок «Что смотрят» на вкладке «Люди»")

        check(page.is_visible("#tab-people") and page.is_visible("#visTable"),
              "таблица посетителей на вкладке «Люди»")
        vis = page.inner_text("#visTable")
        check("Не удалось загрузить" not in vis,
              f"таблица посетителей загрузилась ({vis[:60]})")
        check(EMAIL in vis, "аккаунт виден в таблице посетителей")
        check(page.locator(f'button.visDel[data-email="{EMAIL}"]').count() == 1,
              "у строки есть своя кнопка удаления")
        # Пресет «Сегодня» рядом с неделей/месяцем/годом: клик должен
        # отработать и вернуть таблицу, а не зависнуть с ошибкой.
        check(page.locator('#visChips .chip[data-period="today"]').count() == 1,
              "в таблице есть кнопка «Сегодня»")
        page.click('#visChips .chip[data-period="today"]')
        page.wait_for_timeout(800)
        check("Не удалось загрузить" not in page.inner_text("#visTable"),
              "период «Сегодня» загружается без ошибки")
        page.click('#visChips .chip[data-period="all"]')
        page.wait_for_timeout(800)
        # Фильтр по группе: кнопки «Взрослые» и «Дети» переключают таблицу,
        # а не висят без дела.
        page.click('#visWho .chip[data-who="adult"]')
        page.wait_for_timeout(1000)
        check(EMAIL in page.inner_text("#visTable"),
              "взрослый аккаунт виден во взрослых")
        page.click('#visWho .chip[data-who="child"]')
        page.wait_for_timeout(1000)
        check(EMAIL not in page.inner_text("#visTable"),
              "взрослый не попадает в список детей")
        page.click('#visWho .chip[data-who=""]')
        page.wait_for_timeout(1000)

        # ------------------------------------- почты подтверждений
        # Реестр писем с кодами: адрес виден с числом аккаунтов, и один ящик
        # на нескольких детей не выглядит как ошибка.
        check(page.is_visible("#mailTable"),
              "блок «Почты подтверждений» на вкладке «Люди»")
        mail = page.inner_text("#mailTable")
        check("Не удалось загрузить" not in mail,
              f"реестр загрузился ({mail[:60]})")
        check(EMAIL in mail, "адрес из реестра виден")
        check(page.locator("#mailTable table tbody tr").count() >= 1,
              "в реестре есть строки")
        check(page.locator("#mailSearch").count() == 1,
              "у реестра есть поиск по почте")
        # Поиск по почтам не теряет фокус: поле статичное, перерисовывается
        # только таблица. Раньше ввод пересобирал <input> и фокус слетал.
        page.click("#mailSearch")
        page.keyboard.type("prosy", delay=40)
        page.wait_for_timeout(300)
        check(page.evaluate("document.activeElement && document.activeElement.id")
              == "mailSearch",
              "поиск по почтам не теряет фокус при вводе")
        page.fill("#mailSearch", "")
        page.wait_for_timeout(200)

        # --------------------------------------------- полная аналитика
        # Таблица показывает не только аккаунты: бот и ИИ-краулер
        # помечаются по User-Agent, гость виден без регистрации.
        vis = page.inner_text("#visTable")
        check(page.locator('#visTable th.sortable').count() >= 6,
              "колонки таблицы сортируемые")
        check("взрослый" in vis, "возрастная группа видна в колонке «Тип»")
        # Ширина: все столбцы должны влезать без горизонтальной полосы.
        # Раньше это ловили руками через scrollWidth; теперь проверка держит
        # уплотнение таблицы на каждом прогоне (и на узком экране тоже).
        for width in (1024, 1280, 1440, 1920):
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(250)
            box = page.eval_on_selector(
                "#visTable",
                "el => ({sw: el.scrollWidth, cw: el.clientWidth,"
                " cols: el.querySelectorAll('thead th').length})")
            check(box["cols"] >= 14 and box["sw"] <= box["cw"] + 1,
                  f"таблица на {width} px без прокрутки "
                  f"({box['sw']}/{box['cw']}, столбцов {box['cols']})")
        page.set_viewport_size({"width": 1280, "height": 900})
        page.wait_for_timeout(250)
        # Подписи в таблице короткие (полные — в подробностях строки),
        # поэтому тип проверяем по классу пилюли, а не по тексту.
        check(page.locator('#visTable .pill.human').count() >= 1,
              "гость без регистрации виден")
        # Боты и ИИ не входят в «настоящую статистику»: в списке людей
        # их нет, но по фильтрам «Боты» и «ИИ» они видны.
        check("бот" not in vis, "в списке людей ботов и ИИ нет")
        page.click('#visWho .chip[data-who="bot"]')
        page.wait_for_timeout(900)
        check(page.locator('#visTable .pill.bot').count() == 2,
              "боты видны по фильтру «Боты»")
        page.click('#visWho .chip[data-who="ai"]')
        page.wait_for_timeout(900)
        check(page.locator('#visTable .pill.ai').count() == 1,
              "ИИ виден по фильтру «ИИ»")
        # Причина типа видна сразу: в подсказке плашки — имя из строки
        # браузера, а не просто «ИИ».
        ai_title = page.get_attribute('#visTable .pill.ai', "title") or ""
        check("GPTBot" in ai_title,
              f"причина типа видна в плашке ({ai_title})")
        # Причина видна и без наведения мыши: короткая приписка под
        # плашкой типа — её не надо ловить курсором.
        check("GPTBot" in page.inner_text("#visTable"),
              "причина типа видна в таблице (приписка под плашкой)")
        # Поиск находит и по причине типа: «GPTBot» сужает таблицу до
        # ИИ-краулера. Поиск клиентский, поэтому проверяем внутри фильтра
        # «ИИ» — при «Люди» боты и ИИ в список не входят.
        page.fill('#visSearch', "GPTBot")
        page.wait_for_timeout(400)
        check(page.locator('#visTable tr.visRow').count() == 1,
              "поиск находит по причине типа (имя в строке браузера)")
        page.fill('#visSearch', "")
        page.wait_for_timeout(300)
        # Сканеры: поддельная iOS 13.2.3, «один IP под четырьмя разными
        # Android» (сливаются в одну строку), битая строка
        # «Mozilla/5.0 (compatible)», один IP под двумя браузерами (тоже
        # одна строка), заходы без кликов и вкладок (в том числе повторные —
        # три захода и ни одного нажатия) и облачный адрес без кликов.
        # В люди не попадают, но видны по своему фильтру. Censys — это бот,
        # он в фильтре «Боты».
        page.click('#visWho .chip[data-who="scanner"]')
        page.wait_for_timeout(900)
        scanned = page.locator('#visTable tr.visRow').count()
        check(scanned == 8, f"сканеры видны по своему фильтру ({scanned})")
        check("сканер" in page.inner_text("#visTable"),
              "тип «сканер» подписан в колонке «Тип»")
        # Кнопка «Все» показывает абсолютно все посещения: и людей, и ботов,
        # и ИИ, и сканеров — то, что по умолчанию скрыто. Фильтра «Гости»
        # больше нет: люди и так видны в списке по умолчанию. (Плашка
        # сканера носит класс «bot» — см. kindPill, поэтому проверяем
        # текстом.)
        page.click('#visWho .chip[data-who="all"]')
        page.wait_for_timeout(900)
        # Все строки сразу: на первой странице их может не быть.
        page.evaluate("state.visitors.limit = 500; renderVisitors();")
        page.wait_for_timeout(300)
        check(page.locator('#visTable .pill.bot').count() >= 1
              and page.locator('#visTable .pill.ai').count() == 1
              and "сканер" in page.inner_text("#visTable"),
              "кнопка «Все» показывает ботов, ИИ и сканеров")
        check(page.locator('#visWho .chip[data-who="guest"]').count() == 0,
              "кнопки «Гости» в фильтре нет")
        # Один IP под двумя браузерами — одна строка, а не две: сканер
        # не хранит cookie, и каждый заход — новый cid с тем же адресом.
        page.click('#visWho .chip[data-who=""]')
        page.wait_for_timeout(900)
        check(page.locator('#visTable .pill.bot').count() == 0
              and "сканер" not in page.inner_text("#visTable"),
              "в списке людей сканеров нет")
        # Сортировка: клик по заголовку помечает колонку и не ломает таблицу.
        page.click('#visTable th[data-sort="visits"]')
        page.wait_for_timeout(400)
        check(page.locator('#visTable th[data-sort="visits"].on').count() == 1,
              "сортировка по визитам включилась")
        # Первый клик по числу — сверху вниз: значения колонки не возрастают.
        nums = page.evaluate(
            "() => Array.from(document.querySelectorAll('#visTable tr.visRow'))"
            ".map((r) => parseInt(r.children[5].textContent.replace(/\\D/g, ''),"
            " 10) || 0)")
        check(all(nums[i] >= nums[i + 1] for i in range(len(nums) - 1)),
              f"сортировка по визитам сверху вниз ({nums[:6]})")
        # Первый клик по дате «Был» — тоже сверху вниз (свежие первыми),
        # а не снизу вверх: раньше дата попала в текстовый список и
        # сортировалась от старых к новым.
        page.click('#visTable th[data-sort="last_seen"]')
        page.wait_for_timeout(400)
        check(page.evaluate("state.visitors.dir") == "desc"
              and "▼" in page.inner_text('#visTable th[data-sort="last_seen"]'),
              "первый клик по дате сортирует свежие первыми")
        # Текст («Посетитель») — по алфавиту, снизу вверх.
        page.click('#visTable th[data-sort="visitor"]')
        page.wait_for_timeout(400)
        check(page.evaluate("state.visitors.dir") == "asc",
              "текстовый столбец сортируется по алфавиту")
        page.click('#visTable th[data-sort="last_seen"]')
        page.wait_for_timeout(300)
        # Подробности: клик по строке раскрывает визиты, клики и заказы.
        page.click('#visTable tr.visRow')
        page.wait_for_timeout(400)
        det = (page.inner_text('#visTable tr.visDetail')
               if page.locator('#visTable tr.visDetail').count() else "")
        det_up = det.upper()
        check("ВИЗИТЫ ПО ДНЯМ" in det_up and "КЛИКИ" in det_up,
              f"строка раскрывает подробности ({det[:60]})")
        check("ПОЧЕМУ ТАКОЙ ТИП" in det_up,
              "в подробностях строки есть причина типа")
        # Поиск по cid гостя оставляет только его строку.
        page.fill('#visSearch', "cccccccccccccccc")
        page.wait_for_timeout(400)
        searched = page.inner_text('#visTable')
        check(page.locator('#visTable tr.visRow').count() == 1
              and EMAIL not in searched,
              "поиск сужает таблицу до найденного")
        page.fill('#visSearch', "")
        page.wait_for_timeout(300)

        # Экспорт таблицы в CSV: функция visCsv() отдаёт видимые строки
        # с колонкой User-Agent — таблицу можно выгрузить одним нажатием.
        csv = page.evaluate("visCsv()")
        check(EMAIL in csv and "User-Agent" in csv and ";" in csv,
              "таблица посетителей выгружается в CSV")
        # Таблица режет список страницей и добавляет строки по кнопке:
        # рисовать сотни строк сразу — значит тормозить каждый клик.
        page.evaluate("state.visitors.limit = 1; renderVisitors();")
        page.wait_for_timeout(200)
        check(page.locator("#visMoreBtn").count() == 1,
              "таблица показывает страницу строк с кнопкой «показать ещё»")
        page.click("#visMoreBtn")
        page.wait_for_timeout(200)
        check(page.locator("#visTable tr.visRow").count() >= 2,
              "кнопка «показать ещё» добавляет строки")
        page.evaluate("state.visitors.limit = 100; renderVisitors();")

        # API-сверка: визит и клик дошли с IP/UA, аккаунт связан по uid,
        # гость — по cid. Это то, что таблица не покажет текстом строки.
        code, j, _ = _harness.call("/api/admin/visitors",
                                   cookie=admin_cookie(page))
        items = j.get("items", [])
        acc = next((x for x in items if x.get("email") == EMAIL), {})
        check(acc.get("ip") == "203.0.113.7" and acc.get("visits") == 1,
              f"визит аккаунта записал IP и привязался к uid "
              f"({acc.get('ip')}, {acc.get('visits')})")
        tgts = acc.get("click_targets") or []
        check(acc.get("clicks") == 1 and tgts
              and "button#save" in tgts[0].get("el", ""),
              "клик записался с целью и привязался к аккаунту")
        guest = next((x for x in items if not x.get("registered")
                      and x.get("ip") == "203.0.113.8"), {})
        check(guest.get("kind") == "human" and guest.get("clicks") == 1,
              "гость без регистрации записан с IP, кликом и типом «человек»")
        check(not any(x.get("cid") == "dddddddddddddddd"
                      or "9.9.9.4" in (x.get("ips") or [])
                      for x in items),
              "входы владельца не попадают в таблицу")

        # Кампании и страницы: у гостя из подложенного журнала видны
        # utm-метка, ref и страницы, а не только источник.
        fake = next((x for x in items if x.get("cid") == "cccccccccccccccc"),
                    {})
        camps = [c.get("utm") for c in (fake.get("campaigns") or [])]
        refs = [r.get("ref") for r in (fake.get("refs") or [])]
        pages = [p.get("path") for p in (fake.get("visit_pages") or [])]
        check("yandex/cpc/brand" in camps and "partner-1" in refs
              and "/kuda" in pages,
              f"у гостя видны кампания, ref и страница ({camps}, {refs}, "
              f"{pages})")
        # Живой человек с облачного адреса, нажавший кнопку, — не сканер.
        cloud_human = next((x for x in items
                            if "34.120.5.6" in (x.get("ips") or [])), {})
        check(cloud_human.get("kind") == "human",
              f"облачный адрес с кликом остаётся человеком "
              f"({cloud_human.get('kind')})")
        # Заходы без кликов и вкладок — не люди: в списке «Все люди» их нет,
        # но по фильтру «Сканеры» видны, с причиной в строке. Гость с
        # открытой вкладкой — человек: переключение вкладок приходит из
        # его браузера.
        code, j_scan, _ = _harness.call("/api/admin/visitors?who=scanner",
                                        cookie=admin_cookie(page))
        scan_items = j_scan.get("items", [])
        noisy = {x.get("cid"): x for x in scan_items
                 if x.get("cid") in ("2323232323232323",
                                     "eeeeeeeeeeeeeeef")}
        check(len(noisy) == 2
              and all(x.get("kind") == "scanner" for x in noisy.values())
              and all("вкладок" in (x.get("kind_reason") or "")
                      for x in noisy.values())
              and not any(x.get("cid") in noisy for x in items),
              "заходы без кликов и вкладок — сканеры, в люди не входят")
        tab_guest = next((x for x in items
                          if x.get("cid") == "2121212121212121"), {})
        check(tab_guest.get("kind") == "human"
              and tab_guest.get("clicks") == 0,
              f"гость с открытой вкладкой — человек ({tab_guest.get('kind')})")
        # «Все» — абсолютно все посещения: в списке не только люди, но и
        # боты, ИИ и сканеры (по умолчанию они скрыты).
        code, j_all, _ = _harness.call("/api/admin/visitors?who=all",
                                       cookie=admin_cookie(page))
        all_kinds = {x.get("kind") for x in j_all.get("items", [])}
        check(len(j_all.get("items", [])) > len(items)
              and {"bot", "ai", "scanner"} <= all_kinds,
              f"фильтр «Все» отдаёт всех ({sorted(all_kinds)})")
        # Визит считается не только на главной: заход на /kuda с рекламной
        # меткой пишется в журнал с путём, utm и ref.
        code, _, kuda_cookie, _ = _harness.call(
            "/kuda?utm_source=yandex&utm_medium=cpc&utm_campaign=brand"
            "&ref=partner-1", forwarded="198.51.100.9",
            headers_extra={"User-Agent": ua}, raw=True)
        check(code == 200 and "kl_cid=" in kuda_cookie,
              "заход на /kuda выдал cookie посетителя")
        ev = _visit_event(srv, _cid_of(kuda_cookie))
        check(ev.get("path") == "/kuda" and ev.get("src") == "yandex"
              and ev.get("utm") == "yandex/cpc/brand"
              and ev.get("ref") == "partner-1",
              f"визит на /kuda записал путь, источник, utm и ref ({ev})")

        # Удаление спрашивает своим диалогом, а не нативным confirm():
        # сначала отмена — аккаунт остаётся, потом подтверждение.
        page.click(f'button.visDel[data-email="{EMAIL}"]')
        page.wait_for_selector("#modal:not(.hide)", timeout=3000)
        check(EMAIL in page.inner_text("#modal"),
              "диалог удаления называет почту")
        page.click("#modalCancel")
        page.wait_for_timeout(400)
        check(_harness.user_id(srv.db, EMAIL) != 0,
              "отмена в диалоге не удаляет аккаунт")
        page.click(f'button.visDel[data-email="{EMAIL}"]')
        page.wait_for_selector("#modal:not(.hide)", timeout=3000)
        page.click("#modalOk")
        page.wait_for_function(
            f"() => !document.querySelector('#visTable').textContent"
            f".includes('{EMAIL}')", timeout=5000)
        check(EMAIL not in page.inner_text("#visTable"),
              "после удаления строки аккаунта в таблице нет")
        check(_harness.user_id(srv.db, EMAIL) == 0,
              "аккаунта больше нет в базе")

        page.click('button[data-tab="actions"]')
        page.wait_for_function(
            "() => document.querySelector('#auditLog').textContent"
            ".includes('удаление аккаунта')", timeout=10000)
        check("удаление аккаунта" in page.inner_text("#auditLog"),
              "удаление попало в журнал действий")
        page.select_option("#auditFilter", "account_delete")
        page.wait_for_timeout(300)
        filtered = page.inner_text("#auditLog")
        check("удаление аккаунта" in filtered
              and "вход в консоль" not in filtered,
              "журнал фильтруется по типу действия")
        page.select_option("#auditFilter", "")
        page.wait_for_timeout(200)
        check(page.is_visible("#grantPanel"),
              "выдача тарифа — на вкладке «Действия»")

        # Чужой аккаунт: промах по почте не должен удалять кого-то молча.
        code, _, _ = _harness.call("/api/admin/login", {"password": PASSWORD})
        check(code == 200, "вход в консоль по API (для прямой проверки отказа)")
        code, j, _ = _harness.call("/api/admin/delete",
                                   {"email": "net-takoy@test.ru"},
                                   cookie=admin_cookie(page))
        check(code == 404, f"аккаунт с такой почтой не найден — 404 ({code})")

        # ------------------------------------------------------------- копии
        page.click('button[data-tab="actions"]')
        page.wait_for_timeout(400)
        check(page.inner_text("#backups").strip() != "",
              "блок резервных копий не пустой (вкладка «Действия»)")
        page.click("#backupNow")
        page.wait_for_function(
            "document.querySelector('#backups').textContent"
            ".includes('Последняя копия')", timeout=20000)
        check("Последняя копия" in page.inner_text("#backups"),
              "кнопка сделала копию, список обновился")

        page.wait_for_timeout(500)
        audit_text = page.inner_text("#auditLog")
        check("вход в консоль" in audit_text,
              f"в журнале виден вход в консоль ({audit_text[:60]})")
        check(PASSWORD not in page.content(),
              "пароль не попал в разметку журнала")

        check(not errors, f"ошибок в консоли браузера нет ({errors[:3]})")
        browser.close()

    return _harness.summary()


def admin_cookie(page) -> str:
    """Куки консоли из браузера: второй вход не нужен."""
    jar = page.context.cookies()
    return "; ".join(f"{c['name']}={c['value']}" for c in jar)


def _cid_of(cookie: str) -> str:
    """Номер посетителя kl_cid из строки Set-Cookie."""
    for part in (cookie or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == "kl_cid":
            return value
    return ""


def _visit_event(srv: "_harness.Server", cid: str) -> dict:
    """Последнее событие визита гостя с таким cid в журнале аналитики."""
    month = datetime.now().strftime("%Y-%m")
    path = os.path.join(srv.dir, "analytics", f"events-{month}.jsonl")
    found: dict = {}
    if not cid or not os.path.exists(path):
        return found
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("ev") == "visit" and r.get("cid") == cid:
                found = r
    return found


if __name__ == "__main__":
    sys.exit(main())
