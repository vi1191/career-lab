r"""Проверка пути оплаты в браузере: без экранов и окон.

Зачем: оплата — место, где человек теряет и деньги, и доверие. Серверная
проверка (check_payments.py) видит только ответ API; здесь важно, что
происходит у человека на экране:

* возврат с оплаты ведёт в профиль с открытым доступом, а не в
  «экран заказа» и не в экран блокировки;
* отменённый платёж не заставляет ждать минуту — сообщение приходит сразу;
* плашка тарифа видна в шапке на любой вкладке.

Платёжная система подменяется на локальную (start_fake_yoo из
check_payments.py): настоящая ЮKassa списала бы деньги.

Запуск:
    .venv\Scripts\python.exe tools\check_pay_ui.py
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
import _harness  # общий каркас: свободный порт, сохранение улик при провале
from check_payments import start_fake_yoo  # та же поддельная ЮKassa

FAILED: list[str] = []


def check(cond: bool, msg: str, detail: str = ""):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}" + (f"  [{detail}]" if detail else ""))


def call(path: str, body=None, cookie: str = "", base: str = "") -> tuple[int, dict, str]:
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(base + path, data=data, headers=headers,
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            jar = "; ".join(l.split(";")[0] for l in
                            (resp.headers.get_all("Set-Cookie") or []))
            return resp.status, json.loads(resp.read().decode("utf-8")), jar
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw), ""
        except ValueError:
            return exc.code, {"raw": raw}, ""


def start(mode: dict, data_dir: str, port: int, app_base: str = ""):
    """Сервер с поддельной ЮKassa: режим оплаты задаёт словарь mode.

    app_base — адрес приложения: тогда «страница оплаты» поддельной ЮKassa
    сразу ведёт на возврат с оплаты, и браузер проходит путь целиком.
    """
    fake, fake_port = start_fake_yoo(mode, app_base=app_base)
    env = dict(os.environ, KL_PORT=str(port), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1",
               KL_YOOKASSA_SHOP_ID="000000-0000", KL_YOOKASSA_SECRET="test",
               KL_YOOKASSA_API=f"http://127.0.0.1:{fake_port}/v3",
               KL_RESET_LOG_FULL="1")
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(Path(data_dir) / "server.log", "w", encoding="utf-8")
    proc = subprocess.Popen([str(py), str(ROOT / "app.py"), "--no-browser"],
                            cwd=str(ROOT), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    return proc, fake, log


def wait_up(base: str):
    for _ in range(80):
        try:
            urllib.request.urlopen(base + "/api/auth/me", timeout=2)
            return
        except urllib.error.HTTPError:
            return
        except Exception:
            time.sleep(0.3)


def confirm_email(data_dir: str, email: str):
    """Почта считается подтверждённой: проверяем оплату, а не код."""
    conn = sqlite3.connect(os.path.join(data_dir, "careerlab.db"))
    conn.execute("UPDATE users SET email_confirmed_at=? WHERE email=?",
                 (time.strftime("%Y-%m-%dT%H:%M:%S"), email))
    conn.commit()
    conn.close()


def db_update(data_dir: str, email: str, **cols):
    """Дописать аккаунту поля: тариф и срок задаёт сама проверка."""
    conn = sqlite3.connect(os.path.join(data_dir, "careerlab.db"))
    sets = ", ".join(f"{k}=?" for k in cols)
    conn.execute(f"UPDATE users SET {sets} WHERE email=?", (*cols.values(), email))
    conn.commit()
    conn.close()


def code_from_log(data_dir: str, email: str) -> str:
    """Код подтверждения почты из журнала писем (SMTP не настроен)."""
    text = (Path(data_dir) / "reset.log").read_text(encoding="utf-8")
    for line in reversed(text.splitlines()):
        if email in line:
            m = re.search(r"email_code=(\d{4})", line)
            if m:
                return m.group(1)
    return ""


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    # ---------------------------------------------------- полный путь оплаты
    # Гость заполняет анкету, регистрируется, подтверждает почту кодом,
    # выбирает тариф и оплачивает. Возврат с оплаты должен вернуть человека
    # в профиль с его анкетой и открытым доступом — без экрана заказа,
    # без экрана блокировки и без потерянной анкеты.
    mode = {"status": "succeeded", "paid": True}
    port = _harness.free_port()
    base = f"http://127.0.0.1:{port}"
    data_dir = tempfile.mkdtemp(prefix="careerlab_payui_")
    proc, fake, log = start(mode, data_dir, port, app_base=base)
    try:
        wait_up(base)
        # Первый аккаунт в свежей базе становится владельцем, а владельцу
        # блокировка не показывается. Регистрируем служебного владельца,
        # чтобы проверяемый аккаунт был обычным пользователем.
        call("/api/auth/register", {
            "email": "owner@exam.test", "password": "kl-Test-2026",
            "name": "Владелец", "birth_date": "1990-01-01",
            "consent_data": 1}, base=base)

        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--disable-gpu", "--no-sandbox"])
            page = browser.new_page(bypass_csp=True,
                                    viewport={"width": 1400, "height": 1000})
            errs: list[str] = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            # 403 в этом пути — норма: сервер закрывает доступ до оплаты, и
            # браузер пишет об этом в консоль. Ловим только настоящие ошибки.
            page.on("console", lambda m: errs.append(m.text)
                    if m.type == "error" and "Failed to load resource" not in m.text
                    else None)

            page.goto(base, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(1200)

            # 1. Гость заполняет данные рождения на гостевом экране и
            #    смотрит результат.
            page.fill("#guestName", "Оплата Тест")
            page.fill("#guestDate", "1990-05-01")
            page.fill("#guestTime", "10:30")
            page.fill("#guestCity", "Москва")
            page.click("#guestShowProfileBtn")
            page.wait_for_selector("#guestResultBlock:not([hidden])", timeout=60000)
            check(page.is_visible("#guestRegBtn"),
                  "гость получил результат и форму регистрации")

            # 2. Регистрация с гостевого экрана: имя и дата рождения уходят
            #    из данных рождения — видны строкой подтверждения.
            ctx = page.inner_text("#guestCtxText")
            check("Оплата Тест" in ctx,
                  "имя из данных рождения перенесено в форму регистрации")
            check("1990-05-01" in ctx,
                  "дата рождения перенесена из данных рождения")
            page.fill("#guestRegEmail", "oplata-ui@exam.test")
            page.fill("#guestRegPass", "kl-Test-2026")
            page.check("#guestRegConsent")
            page.click("#guestRegBtn")
            # Обработчик отправляет /api/auth/register и делает reload.
            page.wait_for_timeout(2500)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1000)

            # 3. Почта не подтверждена: доступ закрыт, код — в левой колонке.
            check(page.is_visible("#blockedScreen"),
                  "до кода показана карточка «доступ закрыт»")
            code = code_from_log(data_dir, "oplata-ui@exam.test")
            check(bool(code), "код подтверждения найден в журнале")
            cells = page.locator("#childCode .codeDigit")
            for i, ch in enumerate(code):
                cells.nth(i).fill(ch)
            page.click("#parentCodeSubmit")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(2000)

            # 4. Почта подтверждена, тариф не выбран: причина и тарифы рядом.
            check(page.is_visible("#blockedScreen"),
                  "после кода доступ ещё закрыт: тариф не выбран")
            check("тариф" in page.inner_text("#blockedTitle").lower(),
                  "причина названа", page.inner_text("#blockedTitle"))
            check(page.is_visible("#plansModal"),
                  "тарифы открылись там же, где причина")

            # 5. Выбор тарифа нажатием на карточку, оплата — одной кнопкой.
            page.click('#planPick .planPickItem[data-plan="adult"]')
            pay_text = page.inner_text("#plansPay")
            check("₽" in pay_text, f"кнопка оплаты подписана ценой ({pay_text!r})")
            page.click("#plansPay")

            # 6. Возврат с оплаты: страница сверяет заказ и открывает профиль.
            # Якорь — имя в герое профиля: оно появляется только когда
            # анкета загружена и отрисована. Плашка тарифа в шапке (#planBadge)
            # показывается раньше — в renderAccount, — и по ней человек мог бы
            # проверить страницу до того, как в ней есть его данные.
            page.wait_for_selector(".hero-name", timeout=60000)
            check(not page.is_visible("#blockedScreen"),
                  "после оплаты экран блокировки не показан")
            check(page.locator("#paidScreen").count() == 0,
                  "экрана «проверяем оплату» после подтверждения не осталось")
            check(page.is_visible("#view-profile"),
                  "человек остался в профиле")
            check(page.locator("#planActive").count() == 0,
                  "полосы «Тариф активен» над профилем нет: статус уже в шапке")
            check("Оплата Тест" in page.content(),
                  "анкета гостя не потерялась при регистрации с оплаты")
            check(page.is_visible("#planBadge"),
                  "статус тарифа виден в шапке")
            check("adult" not in page.inner_text("#planBadge").lower(),
                  "в шапке не техническое имя тарифа",
                  page.inner_text("#planBadge"))
            check(not errs, f"ошибок в консоли нет ({errs[:3]})")
            page.screenshot(path=str(ROOT / "tools" / "shots" / "pay_done.png"))
            page.close()
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        fake.shutdown()
        log.close()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))

    # ------------------------------------------------ отменённый платёж
    print()
    print("-- отменённый платёж: ждать нечего --")
    mode2 = {"status": "canceled", "paid": False}
    port2 = _harness.free_port()
    base2 = f"http://127.0.0.1:{port2}"
    data_dir2 = tempfile.mkdtemp(prefix="careerlab_payui2_")
    proc2, fake2, log2 = start(mode2, data_dir2, port2)
    try:
        wait_up(base2)
        call("/api/auth/register", {
            "email": "owner2@exam.test", "password": "kl-Test-2026",
            "name": "Владелец", "birth_date": "1990-01-01",
            "consent_data": 1}, base=base2)
        code, _, jar2 = call("/api/auth/register", {
            "email": "otmena@exam.test", "password": "kl-Test-2026",
            "name": "Отмена", "birth_date": "1990-05-01",
            "consent_data": 1}, base=base2)
        check(code == 200 and jar2, f"аккаунт создан (код {code})")
        confirm_email(data_dir2, "otmena@exam.test")
        # Тариф оплачен и действует: доступ открыт, и отмена платежа не должна
        # превращаться в экран блокировки — человек просто вернётся к оплате.
        db_update(data_dir2, "otmena@exam.test", plan="adult",
                  plan_until=(date.today() + timedelta(days=30)).isoformat())
        code, order2, _ = call("/api/orders", {"plan": "adult"},
                               cookie=jar2, base=base2)
        check(code == 200 and bool(order2.get("payment_url")),
              "заказ создан и ссылка на оплату выдана")

        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--disable-gpu", "--no-sandbox"])
            page = browser.new_page(bypass_csp=True,
                                    viewport={"width": 1400, "height": 1000})
            page.goto(base2, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(1200)
            page.click("#guestLoginLink")
            page.wait_for_timeout(300)
            page.fill("#guestLoginEmail", "otmena@exam.test")
            page.fill("#guestLoginPass", "kl-Test-2026")
            page.click("#guestLoginBtn")
            page.wait_for_timeout(1500)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1200)

            started = time.time()
            page.goto(base2 + "/?paid=" + order2["order"],
                      wait_until="domcontentloaded", timeout=60000)
            # Сообщение приходит с первой проверки, а не после минуты опроса.
            page.wait_for_selector("#toast:not([hidden])", timeout=20000)
            waited = time.time() - started
            msg = page.inner_text("#toast")
            check("не прошёл" in msg, f"причина названа сразу: {msg!r}")
            check(waited < 15, f"человек не ждёт минуту ({waited:.1f} с)")
            check(not page.is_visible("#blockedScreen"),
                  "отмена платежа не превращается в экран блокировки")
            browser.close()
    finally:
        proc2.terminate()
        try:
            proc2.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc2.kill()
        fake2.shutdown()
        log2.close()
        _harness.cleanup(FAILED, data_dir2,
                         os.path.join(data_dir2, "server.log"))

    # ------------------------------------------------ тариф истёк
    print()
    print("-- тариф истёк: причина и тарифы в одном месте --")
    port3 = _harness.free_port()
    base3 = f"http://127.0.0.1:{port3}"
    data_dir3 = tempfile.mkdtemp(prefix="careerlab_payui3_")
    proc3, fake3, log3 = start({"status": "succeeded", "paid": True},
                               data_dir3, port3)
    try:
        wait_up(base3)
        call("/api/auth/register", {
            "email": "owner3@exam.test", "password": "kl-Test-2026",
            "name": "Владелец", "birth_date": "1990-01-01",
            "consent_data": 1}, base=base3)
        code, _, jar3 = call("/api/auth/register", {
            "email": "istek@exam.test", "password": "kl-Test-2026",
            "name": "Срок", "birth_date": "1990-05-01",
            "consent_data": 1}, base=base3)
        check(code == 200 and jar3, f"аккаунт создан (код {code})")
        confirm_email(data_dir3, "istek@exam.test")
        # Взрослый тариф, оплаченный год закончился вчера.
        db_update(data_dir3, "istek@exam.test", plan="adult",
                  plan_until=(date.today() - timedelta(days=1)).isoformat())

        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--disable-gpu", "--no-sandbox"])
            page = browser.new_page(bypass_csp=True,
                                    viewport={"width": 1400, "height": 1000})
            page.goto(base3, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(1200)
            page.click("#guestLoginLink")
            page.wait_for_timeout(300)
            page.fill("#guestLoginEmail", "istek@exam.test")
            page.fill("#guestLoginPass", "kl-Test-2026")
            page.click("#guestLoginBtn")
            page.wait_for_timeout(1500)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1500)

            check(page.is_visible("#blockedScreen"),
                  "карточка «доступ закрыт» показана")
            check("год закончился" in page.inner_text("#blockedTitle"),
                  "причина названа", page.inner_text("#blockedTitle"))
            # Тарифы открываются рядом, в левой колонке: человеку не надо
            # искать, где платить, и не нужен лишний экран.
            check(page.is_visible("#plansModal"),
                  "тарифы открыты там же, где причина")
            check(page.locator("#planPick .planPickItem").count() >= 2,
                  "карточки тарифов доступны для продления")
            check(page.is_visible("#plansPay"),
                  "кнопка оплаты одна и видна")
            check(page.is_hidden("#blockedSchool"),
                  "бесплатного школьного тарифа взрослому не обещают")
            check(page.locator(".tabs").is_hidden(),
                  "вкладки спрятаны: каждая вернула бы 403")
            browser.close()
    finally:
        proc3.terminate()
        try:
            proc3.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc3.kill()
        fake3.shutdown()
        log3.close()
        _harness.cleanup(FAILED, data_dir3,
                         os.path.join(data_dir3, "server.log"))

    print()
    if FAILED:
        print(f"ПРОВАЛОВ: {len(FAILED)}")
        for f in FAILED:
            print(f"  - {f}")
        return 1
    print("все проверки пройдены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())