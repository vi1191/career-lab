"""Приём оплаты через ЮKassa.

Зависимостей нет: запросы идут через urllib из стандартной библиотеки.

Ключи берутся из окружения, а не из кода и не из git:

    KL_YOOKASSA_SHOP_ID   идентификатор магазина
    KL_YOOKASSA_SECRET    секретный ключ
    KL_SITE               адрес сайта для возврата после оплаты

Пока ключей нет, configured() возвращает False, и приложение работает как
раньше: заказ создаётся со статусом created, доступ не выдаётся, а человеку
честно пишут, что оплата подключается.

Главное правило: статус «оплачено» ставит только сервер, и только после
того, как он сам переспросил платёжную систему. Вебхук — это лишь сигнал
«проверь заказ», а не доказательство оплаты: его тело может прислать кто
угодно.
"""
from __future__ import annotations

import base64
import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

API = "https://api.yookassa.ru/v3"


def _api_base() -> str:
    """Адрес API ЮKassa.

    KL_YOOKASSA_API подменяет его только в проверках: без этого путь оплаты
    (создать заказ → подтвердить платёж → выдать доступ) нельзя прогнать
    локально, не отправляя настоящих платежей. На боевом сервере переменная
    не задана, и адрес остаётся боевым.
    """
    return (os.environ.get("KL_YOOKASSA_API") or API).rstrip("/")


def configured() -> bool:
    return bool(os.environ.get("KL_YOOKASSA_SHOP_ID")
                and os.environ.get("KL_YOOKASSA_SECRET"))


def _site() -> str:
    return (os.environ.get("KL_SITE") or "https://kariernayalab.ru").rstrip("/")


def _request(method: str, path: str, body: dict | None = None,
             idempotence: str = "") -> dict:
    shop = os.environ.get("KL_YOOKASSA_SHOP_ID") or ""
    secret = os.environ.get("KL_YOOKASSA_SECRET") or ""
    token = base64.b64encode(f"{shop}:{secret}".encode("utf-8")).decode("ascii")
    headers = {
        "Authorization": "Basic " + token,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if idempotence:
        headers["Idempotence-Key"] = idempotence[:64]
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body else None
    req = urllib.request.Request(_api_base() + path, data=data, headers=headers,
                                 method=method)
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        return json.loads(r.read().decode("utf-8"))


def create_payment(order_id: str, amount: int, description: str,
                   email: str = "") -> dict:
    """Создать платёж. Возвращает ответ ЮKassa (в нём confirmation_url).

    order_id уходит в metadata и в Idempotence-Key: повторное нажатие
    «Оплатить» не создаст второй платёж по тому же заказу.
    """
    body = {
        "amount": {"value": f"{int(amount)}.00", "currency": "RUB"},
        "capture": True,
        "confirmation": {
            "type": "redirect",
            "return_url": _site() + "/?paid=" + order_id,
        },
        "description": description[:128],
        "metadata": {"order_id": order_id},
    }
    # Чек по 54-ФЗ: без него ЮKassa отклонит платёж, если у магазина
    # включена онлайн-касса. Позиция одна — доступ к сервису на год.
    if email:
        body["receipt"] = {
            "customer": {"email": email},
            "items": [{
                "description": description[:128],
                "quantity": "1.00",
                "amount": {"value": f"{int(amount)}.00", "currency": "RUB"},
                "vat_code": 1,          # без НДС (УСН)
                "payment_mode": "full_payment",
                "payment_subject": "service",
            }],
        }
    return _request("POST", "/payments", body, idempotence=order_id)


def fetch_payment(payment_id: str) -> dict | None:
    """Переспросить платёж у ЮKassa. None — если такого нет.

    Это единственный источник правды о статусе: вебхуку верить нельзя.
    """
    if not payment_id or not payment_id.strip():
        return None
    try:
        return _request("GET", "/payments/" + urllib.parse.quote(payment_id))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def webhook_event(raw: bytes) -> tuple[str, str]:
    """Разобрать тело вебхука: (событие, id платежа).

    Ничего не доверяем содержимому, кроме самого id: по нему дальше идёт
    запрос в ЮKassa. Если тело не похоже на уведомление — пустые строки.
    """
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return "", ""
    if not isinstance(doc, dict):
        return "", ""
    event = str(doc.get("event") or "")
    obj = doc.get("object") or {}
    pid = str(obj.get("id") or "") if isinstance(obj, dict) else ""
    return event, pid


def order_from_payment(payment: dict) -> str:
    """Номер заказа из проверенного ответа ЮKassa."""
    meta = payment.get("metadata") or {}
    return str(meta.get("order_id") or "")


def paid_amount(payment: dict) -> int:
    """Сумма в рублях из проверенного ответа ЮKassa."""
    try:
        return int(float((payment.get("amount") or {}).get("value") or 0))
    except (TypeError, ValueError):
        return 0


def is_paid(payment: dict) -> bool:
    return bool(payment) and payment.get("status") == "succeeded" \
        and payment.get("paid") is True


def stamp() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
