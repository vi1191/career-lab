r"""Проверка доплаты adult → family и напоминания о продлении.

Зачем: взрослый тариф и семейный отличаются на 1000 ₽. Человек, который
уже оплатил год «Взрослого», не должен платить за «Семейный» целиком —
он доплачивает разницу, а тариф меняется до конца оплаченного срока.
Отдельно проверяется, что доплата невозможна без действующего взрослого
тарифа, что срок не продлевается, и что напоминание о продлении уходит
один раз на оплаченный срок.

Запуск:
    .venv\Scripts\python.exe tools\check_upgrade.py
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"
TODAY = date.today()

FAILED: list[str] = []


def check(cond: bool, msg: str, detail: str = ""):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}" + (f"  [{detail}]" if detail else ""))


def start(data_dir: str):
    # Порт занят — скорее всего, висит сервер от предыдущего запуска.
    # Подниматься поверх него нельзя: запросы уйдут в чужую базу, и
    # проверка поймает не свою ошибку.
    import socket
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            raise RuntimeError(
                f"порт {PORT} занят — закройте висевший сервер и повторите")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1")
    # Тестовая цена тут мешает: она ставит 1 ₽ обоим тарифам, и разница
    # была бы нулевой. Проверяем боевую арифметику — 2490 − 1490 = 1000.
    env.pop("KL_TEST_PRICE", None)
    # Полную ссылку в журнал писем — иначе дата срока обрезается и проверка
    # «срок указан» ловила бы собственную обрезку, а не письмо.
    env["KL_RESET_LOG_FULL"] = "1"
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
            return proc
        except urllib.error.HTTPError:
            return proc
        except OSError:
            time.sleep(0.25)
    proc.terminate()
    raise RuntimeError("сервер не поднялся")


def call(path: str, body=None, cookie: str = ""):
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
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw), ""
        except ValueError:
            return exc.code, {"raw": raw}, ""


def born_aged(years: int) -> str:
    try:
        d = date(TODAY.year - years, TODAY.month, TODAY.day)
    except ValueError:  # 29 февраля
        d = date(TODAY.year - years, TODAY.month, 28)
    return d.isoformat()


def db_update(db_path: str, email: str, **fields):
    """Поправить поля аккаунта напрямую: почта, тариф, срок."""
    conn = sqlite3.connect(db_path)
    sets = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE users SET {sets} WHERE email=?",
                 (*fields.values(), email))
    conn.commit()
    conn.close()


def user_id(db_path: str, email: str) -> int:
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
    conn.close()
    return row[0]


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    sys.path.insert(0, ROOT)
    # Папку данных задаём до импорта: модули читают KL_DATA_DIR при
    # загрузке, иначе проверка смотрела бы в рабочую базу, а не в свою.
    data_dir = tempfile.mkdtemp(prefix="careerlab_upgrade_")
    os.environ["KL_DATA_DIR"] = data_dir
    from core import accounts, billing

    print("=" * 60)
    print("  доплата adult → family и напоминание о продлении")
    print("=" * 60)

    # ------------------------------------------------- чистая арифметика
    print("\n-- цена доплаты --")
    os.environ.pop("KL_TEST_PRICE", None)
    check(billing.upgrade_price("family", "adult") == 1000,
          f"взрослый → семейный = 1000 ₽ ({billing.upgrade_price('family', 'adult')})")
    check(billing.upgrade_price("family", "family") == 0,
          "с семейного на семейный — доплаты нет")
    # В тестовом режиме цены равны 1 ₽, и разница нулевая; нулевой платёж
    # ЮKassa не примет, поэтому доплата тоже 1 ₽ — путь оплаты тестируется.
    os.environ["KL_TEST_PRICE"] = "1"
    check(billing.upgrade_price("family", "adult") == 1,
          f"в тестовом режиме доплата 1 ₽ ({billing.upgrade_price('family', 'adult')})")
    os.environ.pop("KL_TEST_PRICE", None)

    # ------------------------------------------------ напоминание (чистое)
    print("\n-- напоминание о продлении --")
    base = {"role": "user", "plan": "adult",
            "plan_until": (TODAY + timedelta(days=5)).isoformat(),
            "renewal_reminded": ""}
    check(accounts.renewal_due(base), "за 5 дней до конца — пора напоминать")
    check(not accounts.renewal_due({**base, "plan_until": (TODAY + timedelta(days=30)).isoformat()}),
          "за 30 дней — рано")
    check(not accounts.renewal_due({**base, "plan_until": (TODAY - timedelta(days=1)).isoformat()}),
          "после конца срока письмо не шлём — доступ уже закрыт")
    check(not accounts.renewal_due({**base, "plan": "school"}),
          "школьному тарифу напоминание не нужно")
    check(not accounts.renewal_due({**base, "role": "owner"}),
          "владельцу напоминание не шлём")
    check(not accounts.renewal_due({**base, "renewal_reminded": base["plan_until"]}),
          "для этого срока уже напоминали — второй раз не шлём")

    # --------------------------------------------------- живой сервер
    proc = start(data_dir)
    db_path = os.path.join(data_dir, "careerlab.db")
    log_path = os.path.join(data_dir, "reset.log")
    try:
        print("\n-- заказы --")
        # Первый зарегистрированный — владелец; владельца блокировки и
        # напоминания не касаются, поэтому нужен служебный аккаунт.
        call("/api/auth/register", {"email": "vladelec@example.test",
                                    "password": "kl-Test-2026", "name": "Владелец",
                                    "birth_date": born_aged(40),
                                    "consent_data": True, "consent_news": False})

        email = "vzrosly@example.test"
        st, reg, jar = call("/api/auth/register", {
            "email": email, "password": "kl-Test-2026", "name": "Взрослый",
            "birth_date": born_aged(30),
            "consent_data": True, "consent_news": False})
        check(st == 200, f"взрослый зарегистрирован (код {st})")
        db_update(db_path, email,
                  email_confirmed_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                  plan="adult",
                  plan_until=(TODAY + timedelta(days=100)).isoformat())

        st, me, _ = call("/api/auth/me", cookie=jar)
        check(me.get("upgrade") == {"amount": 1000},
              f"в аккаунте видна доплата 1000 ₽ ({me.get('upgrade')})")

        st, order, _ = call("/api/orders", {"plan": "family", "upgrade": True},
                            cookie=jar)
        check(st == 200, f"заказ на доплату создан (код {st})")
        check(order.get("amount") == 1000,
              f"к оплате 1000 ₽, а не полная цена ({order.get('amount')})")
        check(order.get("upgrade") is True, "заказ помечен как доплата")
        saved = billing.find_order(str(order.get("order") or ""))
        check(bool(saved and saved.get("upgrade")), "пометка доплаты сохранена в журнале")

        # Оплата пришла: вебхук делает ровно это — отмечает заказ и меняет
        # тариф, не трогая срок (иначе доплата 1000 ₽ давала бы второй год).
        until_before = (TODAY + timedelta(days=100)).isoformat()
        billing.mark_paid(str(order.get("order") or ""))
        accounts.upgrade_plan(user_id(db_path, email), "family")
        st, me, _ = call("/api/auth/me", cookie=jar)
        check((me.get("user") or {}).get("plan") == "family",
              f"после доплаты тариф семейный ({(me.get('user') or {}).get('plan')})")
        check((me.get("user") or {}).get("plan_until") == until_before,
              f"срок не продлился ({(me.get('user') or {}).get('plan_until')})")
        check(me.get("upgrade") is None,
              "кнопка доплаты у семейного тарифа не показывается")
        check((me.get("limits") or {}).get("profiles") == 10,
              f"лимит анкет стал семейным ({(me.get('limits') or {}).get('profiles')})")

        print("\n-- доплата недоступна, когда её быть не должно --")
        st, r, _ = call("/api/orders", {"plan": "family", "upgrade": True},
                        cookie=jar)
        check(st == 400, f"с семейного тарифа доплаты нет (код {st})")

        st, r, _ = call("/api/orders", {"plan": "adult", "upgrade": True},
                        cookie=jar)
        check(st == 400, f"доплата только на семейный (код {st})")

        # Истёкший взрослый тариф: это не доплата, а обычная покупка.
        email_exp = "istek@example.test"
        st, _, jar_exp = call("/api/auth/register", {
            "email": email_exp, "password": "kl-Test-2026", "name": "Истёк",
            "birth_date": born_aged(30),
            "consent_data": True, "consent_news": False})
        db_update(db_path, email_exp,
                  email_confirmed_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                  plan="adult",
                  plan_until=(TODAY - timedelta(days=1)).isoformat())
        st, r, _ = call("/api/orders", {"plan": "family", "upgrade": True},
                        cookie=jar_exp)
        check(st == 400, f"с истёкшего тарифа доплаты нет (код {st})")

        # Школьный тариф: доплата не предлагается вовсе.
        email_kid = "shkola@example.test"
        st, _, jar_kid = call("/api/auth/register", {
            "email": email_kid, "password": "kl-Test-2026", "name": "Школьник",
            "birth_date": born_aged(15),
            "consent_data": True, "consent_news": False})
        db_update(db_path, email_kid,
                  email_confirmed_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                  plan="school")
        st, r, _ = call("/api/orders", {"plan": "family", "upgrade": True},
                        cookie=jar_kid)
        check(st == 400, f"со школьного тарифа доплаты нет (код {st})")

        print("\n-- напоминание на живом сервере --")
        email_soon = "skoro@example.test"
        st, _, jar_soon = call("/api/auth/register", {
            "email": email_soon, "password": "kl-Test-2026", "name": "Скоро",
            "birth_date": born_aged(30),
            "consent_data": True, "consent_news": False})
        until_soon = (TODAY + timedelta(days=5)).isoformat()
        db_update(db_path, email_soon,
                  email_confirmed_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                  plan="adult", plan_until=until_soon)
        call("/api/auth/me", cookie=jar_soon)
        call("/api/auth/me", cookie=jar_soon)
        call("/api/auth/me", cookie=jar_soon)
        try:
            with open(log_path, encoding="utf-8") as f:
                log_text = f.read()
        except OSError:
            log_text = ""
        sent = log_text.count("renewal=")
        check(sent == 1,
              f"напоминание ушло ровно один раз за три запроса ({sent})")
        check(until_soon in log_text, "в письме указан настоящий срок")

        print("\n-- доплата adult → family в интерфейсе --")
        # Свежий взрослый с оплаченным тарифом: на вкладке «Тарифы» у
        # семейного тарифа видна сумма доплаты и кнопка «Доплатить N ₽».
        # Кнопку в шапке убрали — она терялась. Платёжная система в
        # проверке выключена, поэтому доплата остаётся на экране, а не
        # уводит на оплату.
        email_btn = "knopka@example.test"
        call("/api/auth/register", {
            "email": email_btn, "password": "kl-Test-2026", "name": "Кнопка",
            "birth_date": born_aged(30),
            "consent_data": True, "consent_news": False})
        db_update(db_path, email_btn,
                  email_confirmed_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                  plan="adult",
                  plan_until=(TODAY + timedelta(days=100)).isoformat())
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            print("  (playwright не установлен — проверка интерфейса пропущена)")
        else:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={"width": 1400, "height": 1000})
                page.goto(BASE + "/", wait_until="networkidle", timeout=60000)
                page.wait_for_timeout(600)
                page.click("#guestLoginLink")
                page.wait_for_timeout(400)
                page.fill("#guestLoginEmail", email_btn)
                page.fill("#guestLoginPass", "kl-Test-2026")
                page.click("#guestLoginBtn")
                page.wait_for_timeout(1500)
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(1200)
                page.click('.tab[data-view="plans"]')
                page.wait_for_timeout(800)
                check(page.is_visible("#plansViewPay"),
                      "на вкладке «Тарифы» есть кнопка оплаты")
                fam_card = page.locator(
                    '#plansViewPick .planPickItem[data-plan="family"]')
                check(fam_card.is_visible(),
                      "семейный тариф виден на вкладке")
                card_text = fam_card.inner_text()
                check("1000" in card_text,
                      f"на карточке названа сумма доплаты ({card_text!r})")
                fam_card.click()
                page.wait_for_timeout(300)
                pay_text = page.locator("#plansViewPay").inner_text()
                check("Доплатить" in pay_text and "1000" in pay_text,
                      f"кнопка подписана доплатой ({pay_text!r})")
                page.click("#plansViewPay")
                page.wait_for_timeout(1500)
                # «Экран заказа» упразднён: доплата оформляется сразу, и
                # человек либо уходит на оплату, либо видит причину. Здесь
                # платёжная система не подключена — остаётся сообщение.
                toast = page.locator("#toast")
                check(toast.is_visible(),
                      "доплата оформляется без экрана заказа")
                check("подключена" in (toast.inner_text() or ""),
                      "причина названа", toast.inner_text())
                browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))

    print()
    if FAILED:
        print("ПРОВАЛЕНО:", ", ".join(FAILED))
        return 1
    print("Все проверки пройдены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
