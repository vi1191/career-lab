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

PORT = 8022
BASE = f"http://127.0.0.1:{PORT}"

FAILED: list[str] = []


def check(cond: bool, msg: str):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def call(path: str, body=None, cookie: str = "") -> tuple[int, dict, str]:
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
        shutil.rmtree(data_dir, ignore_errors=True)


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
    print("  поддельный вебхук")
    print("=" * 60)
    test_server()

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
