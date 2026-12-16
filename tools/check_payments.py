"""Проверка оплаты: разбор вебхука и защита от подделки.

Зачем: доступ за деньги выдаёт сервер, и решение принимает он один. Вебхук —
это только сигнал «проверь заказ»: его тело может прислать кто угодно. Здесь
проверяется, что (а) разбор уведомления не падает на мусоре, (б) статус
«оплачено» берётся из ответа платёжной системы, а не из запроса, и (в) без
ключей оплата честно сообщает, что не подключена.

Запуск:
    python tools\\check_payments.py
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
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"

FAILED: list[str] = []


def check(cond: bool, msg: str):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def call(path: str, body=None, cookie: str = "",
         base: str | None = None) -> tuple[int, dict, str]:
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request((base or BASE) + path, data=data,
                                 headers=headers,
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


def test_parser():
    """Разбор уведомления: мусор не должен ронять обработчик."""
    from core import payments

    event, pid = payments.webhook_event(
        json.dumps({"event": "payment.succeeded",
                    "object": {"id": "2b8f"}}).encode("utf-8"))
    check(event == "payment.succeeded" and pid == "2b8f",
          "уведомление разбирается на событие и номер платежа")

    check(payments.webhook_event("мусор".encode("utf-8")) == ("", ""),
          "мусор вместо уведомления не роняет разбор")
    check(payments.webhook_event(b"[1,2,3]") == ("", ""),
          "не объект — тоже пустой ответ")
    check(payments.webhook_event(b'{"event":"x"}') == ("x", ""),
          "без номера платежа событие остаётся пустым")

    check(payments.order_from_payment({"metadata": {"order_id": "KL-1"}}) == "KL-1",
          "номер заказа берётся из metadata платежа")
    check(payments.order_from_payment({}) == "",
          "без metadata номера заказа нет")

    check(payments.paid_amount({"amount": {"value": "1490.00"}}) == 1490,
          "сумма платежа читается")
    check(payments.paid_amount({"amount": {"value": "мусор"}}) == 0,
          "нечитаемая сумма — ноль")

    check(payments.is_paid({"status": "succeeded", "paid": True}),
          "оплаченным считается только succeeded и paid=true")
    check(not payments.is_paid({"status": "pending", "paid": False}),
          "ожидающий платёж не оплачен")
    # Подделка: статус «успех» есть, а подтверждения оплаты нет.
    check(not payments.is_paid({"status": "succeeded", "paid": False}),
          "статус без подтверждения оплаты не принимается")
    check(not payments.is_paid(None), "пустой ответ не оплачен")


def test_keys():
    """Ключи из окружения: без них приложение работает без оплаты."""
    from core import payments

    old = {k: os.environ.get(k) for k in
           ("KL_YOOKASSA_SHOP_ID", "KL_YOOKASSA_SECRET", "KL_SITE")}
    try:
        for k in old:
            os.environ.pop(k, None)
        check(not payments.configured(), "без ключей оплата считается не подключённой")

        os.environ["KL_YOOKASSA_SHOP_ID"] = "shop"
        os.environ["KL_YOOKASSA_SECRET"] = "secret"
        check(payments.configured(), "с ключами оплата подключена")
        os.environ["KL_SITE"] = "https://example.test/"
        check(payments._site() == "https://example.test",
              "адрес сайта берётся из KL_SITE, без слэша на конце")
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_orders():
    """Заказ ищется по номеру, а не берётся из запроса."""
    from core import billing

    row = billing.create("adult", email="kaz@exam.test", user_id=7)
    found = billing.find_order(row["order"])
    check(found is not None, "заказ находится по номеру")
    check((found or {}).get("plan") == "adult", "в заказе виден тариф")
    check(billing.find_order("нет-такого-номера") is None,
          "чужого номера заказа нет")

    # Номер платежа привязывается к заказу: без него статус не переспросить,
    # если уведомление от платёжной системы не дошло.
    check(billing.attach_payment(row["order"], "pay-1"),
          "номер платежа привязан к заказу")
    check((billing.find_order(row["order"]) or {}).get("payment") == "pay-1",
          "привязанный платёж виден в заказе")
    check(not billing.attach_payment("мусор", "pay-1"),
          "битый номер заказа не принимает платёж")
    check(not billing.attach_payment(row["order"], ""),
          "пустой номер платежа не пишется")


def test_fee_and_test_orders():
    """Комиссия и тестовые платежи: «на руки» и средний чек считаются честно."""
    from core import billing

    # Комиссия: ставка по умолчанию есть, «на руки» — выручка минус комиссия.
    rate = billing.fee_rate()
    check(0 < rate <= 100, f"ставка комиссии задана ({rate} %)")
    money = 1490
    fee = billing.fee_of(money)
    check(fee > 0, f"комиссия с 1490 ₽ считается ({fee} ₽)")
    check(billing.net_of(money) == money - fee,
          "«на руки» = выручка минус комиссия")
    check(billing.fee_of(0) == 0 and billing.fee_of(-100) == 0,
          "нулевая и отрицательная сумма комиссии не дают")
    check(billing.fee_of(money, 0) == 0 and billing.net_of(money, 0) == money,
          "при нулевой ставке вся сумма остаётся")
    check(billing.fee_of(1000, 100) == 1000,
          "ставка 100 % забирает всё")

    # Ставка меняется и переживает перезапуск: хранится в файле, не в коде.
    old_rate = rate
    try:
        check(billing.set_fee_rate(3.5) == 3.5, "ставка сохраняется")
        check(billing.fee_rate() == 3.5, "прочитанная ставка совпадает")
        check(billing.set_fee_rate(-5) == 0 and billing.set_fee_rate(500) == 100,
              "ставка вне 0–100 отсекается")
    finally:
        billing.set_fee_rate(old_rate)
    check(billing.fee_rate() == old_rate, "ставка возвращается прежней")

    # Тестовые цены (KL_TEST_PRICE=1) помечают заказ: средний чек и комиссия
    # по 1 ₽ не должны искажать кассу.
    old_test = os.environ.get("KL_TEST_PRICE")
    os.environ["KL_TEST_PRICE"] = "1"
    try:
        trow = billing.create("adult", email="test@exam.test")
        check(bool(trow.get("test")),
              "заказ по тестовой цене помечен как тестовый")
        # Старый заказ без флага тоже распознаётся: журнал дописывается,
        # а переписать прошлые строки нельзя.
        check(billing._looks_test({"plan": "adult", "price": 1}),
              "платный тариф за 1 ₽ распознан как тест")
        check(not billing._looks_test({"plan": "adult", "price": 1490}),
              "боевая цена не считается тестом")
        check(not billing._looks_test({"plan": "school", "price": 0}),
              "бесплатный тариф не считается тестом")
    finally:
        if old_test is None:
            os.environ.pop("KL_TEST_PRICE", None)
        else:
            os.environ["KL_TEST_PRICE"] = old_test


def test_server():
    """Поддельный вебхук не выдаёт доступ."""
    data_dir = tempfile.mkdtemp(prefix="careerlab_pay_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1",
               # Ключи заведомо неверные: сервер пойдёт переспрашивать
               # платёжную систему и не получит подтверждения.
               KL_YOOKASSA_SHOP_ID="000000-0000", KL_YOOKASSA_SECRET="net")
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(HERE / "server.log", "a", encoding="utf-8")
    proc = subprocess.Popen([str(py), str(ROOT / "app.py"), "--no-browser"],
                            cwd=str(ROOT), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen(BASE + "/api/auth/me", timeout=2)
                break
            except Exception:
                time.sleep(0.3)

        code, _, jar = call("/api/auth/register", {
            "email": "plat@exam.test", "password": "kl-Test-2026",
            "name": "Оплата", "birth_date": "1990-05-01",
            "consent_data": 1})
        check(code == 200 and jar, f"аккаунт создан (код {code})")

        # Почта считается подтверждённой: здесь проверяется оплата, а не
        # подтверждение адреса (для него отдельный набор). Без отметки
        # сервер заказ не создаст — и это правильно.
        conn = sqlite3.connect(os.path.join(data_dir, "careerlab.db"))
        conn.execute("UPDATE users SET email_confirmed_at=? WHERE email=?",
                     (time.strftime("%Y-%m-%dT%H:%M:%S"), "plat@exam.test"))
        conn.commit()
        conn.close()

        code, me, _ = call("/api/auth/me", None, cookie=jar)
        before = ((me.get("user") or {}).get("plan")) or ""
        check(before in ("", "free", "school"),
              f"до оплаты тариф базовый ({before or '—'})")

        # Заказ есть, но ссылки на оплату нет: ключи неверные.
        code, order, _ = call("/api/orders", {"plan": "adult"}, cookie=jar)
        check(code == 200, f"заказ создан (код {code})")
        check(not order.get("payment_url"),
              "с призрачными ключами ссылка на оплату не выдаётся")
        check(order.get("note"), "человеку объяснено, что с оплатой не так")

        # Статус заказа: без входа закрыт, владельцу доступен. Это путь,
        # которым человек проверяет оплату после возврата со страницы оплаты.
        code, _, _ = call("/api/orders/" + order["order"], None, "")
        check(code == 401, f"чужой человек статус заказа не видит (код {code})")
        code, st, _ = call("/api/orders/" + order["order"], None, cookie=jar)
        check(code == 200 and st.get("status") == "created",
              f"владелец видит статус заказа ({code}, {st.get('status')})")
        check(not st.get("paid"), "неоплаченный заказ не считается оплаченным")
        code, _, _ = call("/api/orders/o_0000000000", None, cookie=jar)
        check(code == 404, f"чужого заказа нет (код {code})")

        # Поддельное уведомление: «оплати, вот номер платежа».
        forged = {"event": "payment.succeeded",
                  "object": {"id": "poddelka-1", "status": "succeeded",
                             "paid": True, "amount": {"value": "0.00"}}}
        code, _, _ = call("/api/payments/webhook", forged)
        check(code in (500, 502, 400),
              f"поддельный вебхук не принимается молча (код {code})")

        code, me, _ = call("/api/auth/me", None, cookie=jar)
        after = ((me.get("user") or {}).get("plan")) or ""
        check(after == before, f"тариф не изменился ({before or '—'} → {after or '—'})")

        # Мусор в теле — сервер отвечает понятно, а не падает.
        req = urllib.request.Request(
            BASE + "/api/payments/webhook", data=b"{",
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                code = resp.status
        except urllib.error.HTTPError as exc:
            code = exc.code
        check(code in (400, 500), f"битое тело не роняет сервер (код {code})")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))


def start_fake_yoo(state: dict | None = None, app_base: str = ""):
    """Крошечная замена API ЮKassa: создаёт платёж и сразу отдаёт оплаченным.

    Нужна, чтобы прогнать весь путь оплаты локально: настоящая ЮKassa
    списала бы деньги, а поддельный вебхук проверяет только отказ. Здесь
    проверяется обратное — что доступ открывается, когда уведомление не
    дошло, а платёж при этом действительно прошёл.

    state — необязательный словарь {"status": ..., "paid": ...}: через него
    проверка может попросить «отменённый» платёж, не поднимая второй сервер.
    app_base — адрес приложения: тогда страница оплаты сразу ведёт на возврат
    с оплаты, и браузерный набор проходит путь целиком, до профиля.
    """
    import http.server
    import secrets
    import threading

    class Yoo(http.server.BaseHTTPRequestHandler):
        payments: dict = {}
        refunds: dict = {}

        def log_message(self, *args):  # тишина в консоли проверки
            pass

        def _send(self, code: int, obj: dict):
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                body = {}
            pid = "pay-" + secrets.token_hex(4)
            order = str((body.get("metadata") or {}).get("order_id") or "")
            mode = state or {}
            Yoo.payments[pid] = {
                "id": pid,
                "status": mode.get("status", "succeeded"),
                "paid": mode.get("paid", True),
                "amount": body.get("amount")
                or {"value": "1.00", "currency": "RUB"},
                "metadata": {"order_id": order},
            }
            self._send(200, {
                "id": pid, "status": "pending",
                "confirmation": {"type": "redirect",
                                 "confirmation_url": (
                                     f"{app_base}/?paid={order}"
                                     if app_base and order
                                     else "https://pay.example.test/")},
            })

        def do_GET(self):
            # Список платежей (GET /v3/payments?limit=…): консоль берёт его
            # фоном, поэтому поддельный API обязан уметь отвечать и на него.
            if self.path.startswith("/v3/payments") and "?" in self.path:
                self._send(200, {"type": "list",
                                 "items": list(Yoo.payments.values()),
                                 "has_next": False})
                return
            if self.path.startswith("/v3/refunds") and "?" in self.path:
                self._send(200, {"type": "list",
                                 "items": list(Yoo.refunds),
                                 "has_next": False})
                return
            pid = self.path.rsplit("/", 1)[-1]
            pay = Yoo.payments.get(pid)
            if not pay:
                self._send(404, {"type": "error", "description": "not found"})
            else:
                self._send(200, pay)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Yoo)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def test_paid_without_webhook():
    """Оплата засчитывается, даже если уведомление от ЮKassa не дошло.

    Живой случай: в кассе платёж succeeded, а заказ в журнале остался
    created, и человек после оплаты видел «тариф не оплачен». Причина —
    уведомление не приходило. Теперь статус заказа переспрашивается у
    платёжной системы при возврате с оплаты, и доступ выдаётся без вебхука.
    """
    fake, fake_port = start_fake_yoo()
    port = _harness.free_port()
    base = f"http://127.0.0.1:{port}"
    data_dir = tempfile.mkdtemp(prefix="careerlab_paid_")
    env = dict(os.environ, KL_PORT=str(port), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1",
               KL_YOOKASSA_SHOP_ID="000000-0000", KL_YOOKASSA_SECRET="test",
               KL_YOOKASSA_API=f"http://127.0.0.1:{fake_port}/v3",
               KL_RESET_LOG_FULL="1")
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(HERE / "server.log", "a", encoding="utf-8")
    proc = subprocess.Popen([str(py), str(ROOT / "app.py"), "--no-browser"],
                            cwd=str(ROOT), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen(base + "/api/auth/me", timeout=2)
                break
            except Exception:
                time.sleep(0.3)

        # Браузер приходит с cookie посетителя: без неё сервер не знает, кому
        # приписать шаг воронки, и события не пишутся.
        cid_cookie = "kl_cid=" + "a1b2c3d4e5f60718"
        code, _, jar = call("/api/auth/register", {
            "email": "oplata@exam.test", "password": "kl-Test-2026",
            "name": "Оплата", "birth_date": "1990-05-01",
            "consent_data": 1}, cookie=cid_cookie, base=base)
        jar = "; ".join(x for x in (jar, cid_cookie) if x)
        check(code == 200 and jar, f"аккаунт создан (код {code})")
        conn = sqlite3.connect(os.path.join(data_dir, "careerlab.db"))
        conn.execute("UPDATE users SET email_confirmed_at=? WHERE email=?",
                     (time.strftime("%Y-%m-%dT%H:%M:%S"), "oplata@exam.test"))
        conn.commit()
        conn.close()

        code, order, _ = call("/api/orders", {"plan": "adult"}, cookie=jar,
                              base=base)
        check(code == 200, f"заказ создан (код {code})")
        check(bool(order.get("payment_url")),
              "ссылка на оплату выдана (платёжная система отвечает)")

        # Уведомления нет — только человек вернулся с оплаты. Статус
        # спрашиваем так же, как это делает страница возврата.
        code, st, _ = call("/api/orders/" + order["order"], cookie=jar,
                           base=base)
        check(code == 200 and st.get("paid"),
              f"статус заказа подтвердил оплату (код {code}, "
              f"{st.get('status')})")
        check(st.get("granted") is True, "доступ выдан по проверенному платежу")

        code, me, _ = call("/api/auth/me", cookie=jar, base=base)
        plan = ((me.get("user") or {}).get("plan")) or ""
        until = ((me.get("user") or {}).get("plan_until")) or ""
        check(plan == "adult", f"тариф стал взрослым ({plan})")
        check(bool(until), f"срок доступа проставлен ({until})")
        check(bool((me.get("access") or {}).get("ok")),
              "доступ открыт после оплаты")

        # Повторная проверка того же заказа не продлевает год второй раз.
        code, st2, _ = call("/api/orders/" + order["order"], cookie=jar,
                            base=base)
        code, me2, _ = call("/api/auth/me", cookie=jar, base=base)
        until2 = ((me2.get("user") or {}).get("plan_until")) or ""
        check(st2.get("paid") and until2 == until,
              f"повторная проверка не продлевает срок ({until} → {until2})")

        # Воронка: «нажал купить» и «оплатил» пишет сервер. Без этих событий
        # конверсия в консоли всегда 0 %, даже когда оплаты есть.
        events = []
        adir = os.path.join(data_dir, "analytics")
        for name in os.listdir(adir) if os.path.isdir(adir) else []:
            with open(os.path.join(adir, name), encoding="utf-8") as f:
                events += [json.loads(line) for line in f if line.strip()]
        kinds = {e.get("ev") for e in events}
        check("buy_click" in kinds,
              f"событие «нажал купить» записано ({sorted(kinds)})")
        check("pay" in kinds, f"событие «оплатил» записано ({sorted(kinds)})")
        check("signup" in kinds,
              f"событие «регистрация» записано ({sorted(kinds)})")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
        fake.shutdown()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))


def test_yookassa_list():
    """Список платежей из кабинета: консоль показывает то же, что владелец.

    Снимок делает фоновый поток (`core/ext.py`), а не обработчик запроса:
    страница консоли не должна ждать чужой API. Поэтому проверка ждёт
    снимка и смотрит, что в нём те же платежи, что создали через заказ.
    """
    password = "kl-Test-2026"
    fake, fake_port = start_fake_yoo()
    srv = _harness.Server("yookassa", env={
        "KL_YOOKASSA_SHOP_ID": "000000-0000",
        "KL_YOOKASSA_SECRET": "test",
        "KL_YOOKASSA_API": f"http://127.0.0.1:{fake_port}/v3",
    })
    subprocess.run([sys.executable, "-c",
                    "from core import adminauth; "
                    f"adminauth.set_password({password!r})"],
                   cwd=str(ROOT), env=srv.env, check=True)

    with srv:
        _harness.set_base(srv.base)

        code, _, _ = _harness.call("/api/admin/payments")
        check(code == 403, f"без входа список платежей закрыт (код {code})")

        code, _, raw = _harness.call("/api/admin/login", {"password": password})
        admin_cookie = raw.split(";")[0] if raw else ""
        check(code == 200 and admin_cookie, "вход в консоль выполнен")

        # Покупатель — отдельный клиент, не сессия консоли: иначе платёж
        # приписался бы владельцу, и проверка была бы не про кассу.
        code, _b, jar = _harness.call("/api/auth/register", {
            "email": "kassa@exam.test", "password": password,
            "name": "Касса", "birth_date": _harness.born_aged(30),
            "consent_data": 1})
        check(code == 200, f"покупатель зарегистрирован (код {code})")
        conn = sqlite3.connect(srv.db)
        conn.execute("UPDATE users SET email_confirmed_at=? WHERE email=?",
                     (time.strftime("%Y-%m-%dT%H:%M:%S"), "kassa@exam.test"))
        conn.commit()
        conn.close()

        code, order, _ = _harness.call("/api/orders", {"plan": "adult"},
                                       cookie=jar)
        check(code == 200 and order.get("order"),
              f"заказ создан (код {code}, {order})")
        code, st, _ = _harness.call("/api/orders/" + str(order.get("order")),
                                    cookie=jar)
        check(st.get("paid"), "оплата подтверждена в поддельном кабинете")

        # Снимок делает фоновый поток, а не обработчик запроса. Первый проход
        # он делает при запуске — до платежа, поэтому просим обновление явно
        # (кнопка «Обновить») и ждём, пока поток отдаст список.
        code, r, _ = _harness.call("/api/admin/payments/refresh", {},
                                   cookie=admin_cookie)
        check(code == 200 and r.get("ok"), f"обновление запущено ({r})")

        data = None
        for _ in range(40):
            code, d, _ = _harness.call("/api/admin/payments",
                                       cookie=admin_cookie)
            snap = (d.get("data") or {}) if isinstance(d, dict) else {}
            if code == 200 and snap.get("summary", {}).get("count"):
                data = d
                break
            time.sleep(0.5)
        check(bool(data), "фоновый поток снял список платежей")
        if data:
            check(data.get("configured") is True, "кабинет помечен настроенным")
            check(data.get("ok") is not False, "снимок снят без ошибки")
            summary = data["data"]["summary"]
            check(summary["count"] >= 1, f"платёж вошёл в список ({summary})")
            check(summary["succeeded"] >= 1,
                  f"оплаченный платёж посчитан прошедшим ({summary})")
            check(int(float(summary["sum"])) >= 1,
                  f"сумма по списку посчитана ({summary['sum']})")
            numbers = [p.get("order") for p in data["data"]["items"]]
            check(order.get("order") in numbers,
                  f"номер заказа из metadata попал в список ({numbers})")

        # Кнопка «обновить» не ходит в сеть из обработчика: она ставит флаг.
        code, r, _ = _harness.call("/api/admin/payments/refresh", {},
                                   cookie=admin_cookie)
        check(code == 200 and r.get("ok"), f"обновление запущено ({r})")

    fake.shutdown()


def main() -> int:
    print("=" * 60)
    print("  разбор уведомления")
    print("=" * 60)
    test_parser()
    print()
    print("=" * 60)
    print("  ключи")
    print("=" * 60)
    test_keys()
    print()
    print("=" * 60)
    print("  заказы")
    print("=" * 60)
    test_orders()
    print()
    print("=" * 60)
    print("  комиссия и тестовые платежи")
    print("=" * 60)
    test_fee_and_test_orders()
    print()
    print("=" * 60)
    print("  поддельный вебхук")
    print("=" * 60)
    test_server()
    print()
    print("=" * 60)
    print("  оплата без уведомления")
    print("=" * 60)
    test_paid_without_webhook()
    print()
    print("=" * 60)
    print("  список платежей из кабинета")
    print("=" * 60)
    test_yookassa_list()

    print()
    if FAILED:
        print(f"  провалено: {len(FAILED)}")
        for m in FAILED:
            print(f"    - {m}")
        return 1
    print("  все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
