"""Тарифы и учёт продаж.

Заказы пишутся в тот же журнал, что и статистика: одна строка — одно
событие, append-only. Так две параллельные оплаты не затирают друг друга.

    data/orders/orders-2026-12.jsonl

    {"t": "...", "order": "o_...", "plan": "adult", "amount": 1490,
     "status": "paid", "cid": "...", "email": "...", "provider": "yookassa"}

Доступ выдаётся только по статусу paid, и менять его может только сервер
после вебхука от платёжной системы. Страница возврата платёжки ничего не
решает: её клиент может открыть сам.
"""
from __future__ import annotations

import json
import math
import os
import re
import secrets
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(os.path.dirname(HERE), "data")
ORDERS = os.path.join(DATA, "orders")

_LOCK = threading.Lock()

# Тарифы. Цена в рублях, одна цифра — и в кассе, и на экране, и в отчёте.
# «Класс» (до 30 учеников за 9 900 ₽) убран: сводки по классу в приложении
# нет, а школьный доступ и так бесплатный — продавать было нечего.
#
# Оплата годовая: один платёж — 365 дней доступа. Автопродления нет, поэтому
# «забыл отписаться» не бывает: следующий год просто не оплачивается.
PERIOD_DAYS = 365

PLANS = {
    "school": {"name": "Школьный", "price": 0, "period_days": PERIOD_DAYS,
               "note": "тесты и портрет без ограничений для одного школьника",
               "profiles": 1, "adults": 1},
    "adult": {"name": "Взрослый", "price": 1490, "period_days": PERIOD_DAYS,
              "note": "полный разбор, профессии, прогноз, экспорт",
              "profiles": 1, "adults": 1},
    "family": {"name": "Семейный", "price": 2490, "period_days": PERIOD_DAYS,
               "note": "два взрослых и до восьми детей в одном аккаунте",
               "profiles": 10, "adults": 2},
}

# Бесплатный план для нового аккаунта. Отдельно от PLANS: «school» — это
# витрина, а новый человек ещё не выбрал, кто он.
FREE_PLAN = "school"

STATUSES = {"created", "paid", "failed", "refunded"}

# Ставка комиссии платёжной системы. ЮKassa берёт процент с каждого платежа,
# и владельцу нужно видеть не «сколько пришло», а «сколько осталось».
# Ставка хранится в data/fees.json: у разных способов оплаты (карта, СБП,
# рассрочка) она разная, провайдер её меняет, а правка кода ради числа
# означала бы перезапуск сервера.
FEE_FILE = os.path.join(DATA, "fees.json")
FEE_DEFAULT = 3.5

RE_ORDER = re.compile(r"^o_[a-z0-9]{10,20}$")


# Тестовые цены при KL_TEST_PRICE=1: взрослый 1 ₽, семейный 2 ₽. Разница
# остаётся осмысленной, и доплата взрослый → семейный — 1 ₽.
TEST_PRICES = {"adult": 1, "family": 2}


def _test_price(plan: str | None = None) -> int | None:
    """Тестовая цена для платного тарифа при KL_TEST_PRICE=1.

    Нужна, чтобы прогнать несколько реальных оплат через ЮKassa, не списывая
    полную сумму. Значения в PLANS не трогаем: достаточно выключить переменную
    окружения и перезапустить службу — цены вернутся к боевым. Школьный тариф
    (price=0) остаётся бесплатным. Без плана возвращает 1 — признак, что
    тестовый режим включён.
    """
    raw = (os.environ.get("KL_TEST_PRICE") or "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return TEST_PRICES.get(plan or "", 1)
    return None


def price(plan: str) -> int:
    base = int(PLANS.get(plan, {}).get("price", 0))
    if base <= 0:
        return base
    override = _test_price(plan)
    return base if override is None else override


def per_month(plan: str) -> int:
    """Ориентировочная цена в месяц для витрины: годовая / 12."""
    return round(price(plan) / 12)


def upgrade_price(plan: str, from_plan: str) -> int:
    """Доплата при переходе с одного платного тарифа на другой.

    Считается как разница годовых цен: взрослый → семейный = 2490 − 1490 =
    1000 ₽. В тестовом режиме (KL_TEST_PRICE=1) взрослый стоит 1 ₽,
    семейный — 2 ₽, доплата — 1 ₽: путь оплаты можно прогнать целиком.
    """
    diff = price(plan) - price(from_plan)
    if _test_price() is not None:
        return max(1, diff)
    return max(0, diff)


def new_order_id() -> str:
    return "o_" + secrets.token_hex(6)


# ------------------------------------------------------------------ комиссия

def fee_rate() -> float:
    """Ставка комиссии в процентах. Настройка владельца, по умолчанию 3,5 %."""
    try:
        with open(FEE_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        value = float(raw.get("rate"))
    except (OSError, ValueError, TypeError, AttributeError):
        return FEE_DEFAULT
    return max(0.0, min(100.0, value))


def set_fee_rate(rate: float) -> float:
    """Записать ставку комиссии. Значение вне 0–100 отсекается."""
    value = round(max(0.0, min(100.0, float(rate))), 2)
    os.makedirs(DATA, exist_ok=True)
    tmp = FEE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"rate": value}, f, ensure_ascii=False, indent=2)
    os.replace(tmp, FEE_FILE)
    return value


def fee_of(amount: int, rate: float | None = None) -> int:
    """Комиссия с суммы. Округление вверх до рубля: списание берёт провайдер,
    и занижать его комиссию значит показывать владельцу больше денег, чем
    придёт на счёт."""
    if amount <= 0:
        return 0
    pct = fee_rate() if rate is None else rate
    return int(math.ceil(amount * pct / 100.0))


def net_of(amount: int, rate: float | None = None) -> int:
    """Сколько останется после комиссии."""
    return max(0, int(amount) - fee_of(amount, rate))


def _month_path(when: datetime | None = None) -> str:
    when = when or datetime.now()
    return os.path.join(ORDERS, f"orders-{when:%Y-%m}.jsonl")


def _append(row: dict, when: datetime | None = None):
    os.makedirs(ORDERS, exist_ok=True)
    path = _month_path(when)
    data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
    with _LOCK:
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        flags |= getattr(os, "O_BINARY", 0)
        fd = os.open(path, flags, 0o644)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)


def create(plan: str, cid: str = "", email: str = "",
           user_id: int | None = None, amount: int | None = None,
           upgrade: bool = False) -> dict:
    """Завести заказ. Статус created — доступ ещё не выдан.

    amount — цена заказа (по умолчанию price(plan)). upgrade=True помечает
    заказ доплатой за переход на новый тариф: срок уже оплачен старым
    тарифом, поэтому вебхук по такому заказу меняет тариф, но не продлевает
    год (см. accounts.upgrade_plan).
    """
    if plan not in PLANS:
        raise ValueError(f"нет такого тарифа: {plan}")
    total = int(amount) if amount is not None else price(plan)
    row = {"t": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
           "order": new_order_id(), "plan": plan,
           "price": total,
           "status": "created"}
    # Тестовый платёж (KL_TEST_PRICE=1): помечен, чтобы консоль не считала
    # его в среднем чеке и не показывала «комиссию» с одного рубля.
    if _test_price(plan) is not None and total > 0:
        row["test"] = True
    if upgrade:
        row["upgrade"] = True
    if cid:
        row["cid"] = cid
    if email:
        row["email"] = str(email)[:80]
    if user_id:
        row["user_id"] = int(user_id)
    _append(row)
    return row


def find_order(order_id: str, days: int = 90) -> dict | None:
    """Найти заказ по номеру в журнале. None — если такого нет.

    Нужно вебхуку: платёжная система присылает номер заказа, а нам надо
    понять, кому и какой тариф выдать. Данные берём из журнала, а не из
    запроса: запрос с той стороны может подделать кто угодно.
    """
    if not RE_ORDER.match(order_id or ""):
        return None
    state = latest_state(read_range(days))
    return state.get(order_id)


def attach_payment(order_id: str, payment_id: str) -> bool:
    """Записать номер платежа к заказу.

    Нужен, чтобы статус можно было переспросить у платёжной системы, когда
    уведомление не дошло: человек вернулся с оплаты, а заказ всё ещё
    «created». Без номера платежа статус пришлось бы искать по всему списку
    платежей — дороже и медленнее.
    """
    if not RE_ORDER.match(order_id or "") or not payment_id:
        return False
    _append({"t": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
             "order": order_id, "status": "created",
             "payment": str(payment_id)[:60]})
    return True


def mark_paid(order_id: str, provider: str = "", receipt: str = "") -> bool:
    """Пометить заказ оплаченным. Вызывать только после проверки платежа."""
    if not RE_ORDER.match(order_id or ""):
        return False
    row = {"t": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
           "order": order_id, "status": "paid"}
    if provider:
        row["provider"] = str(provider)[:20]
    if receipt:
        row["receipt"] = str(receipt)[:60]
    _append(row)
    return True


def mark_refunded(order_id: str, provider: str = "", receipt: str = "") -> bool:
    """Пометить заказ возвращённым. Вызывать только из обработчика вебхука.

    Журнал append-only, поэтому «возврат» — просто новая строка поверх
    «оплачен»: latest_state берёт последнюю, и заказ перестаёт считаться
    оплаченным в кассовой сводке.
    """
    if not RE_ORDER.match(order_id or ""):
        return False
    row = {"t": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
           "order": order_id, "status": "refunded"}
    if provider:
        row["provider"] = str(provider)[:20]
    if receipt:
        row["receipt"] = str(receipt)[:60]
    _append(row)
    return True


# ------------------------------------------------------------------ чтение

def _looks_test(row: dict) -> bool:
    """Заказ похож на тестовый прогон оплаты: платный тариф за 1–2 ₽.

    Флаг `test` появился позже самих заказов, а старые строки журнала
    дописать нельзя (журнал только дописывается). Поэтому распознаём по
    сумме: боевая цена взрослого тарифа — 1490 ₽, и за 1 ₽ его не продают.
    """
    try:
        price = int(row.get("price") or 0)
    except (TypeError, ValueError):
        return False
    return 0 < price <= 2 and str(row.get("plan") or "") in PLANS


def _read_month(year: int, month: int) -> list[dict]:
    path = os.path.join(ORDERS, f"orders-{year:04d}-{month:02d}.jsonl")
    if not os.path.isfile(path):
        return []
    rows = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("order"):
                    # Старые тестовые заказы (до появления флага): платный
                    # тариф за 1–2 ₽ — это прогон оплаты, а не продажа.
                    if "test" not in row and _looks_test(row):
                        row["test"] = True
                    rows.append(row)
    except OSError:
        return []
    return rows


def read_range(days: int = 90) -> list[dict]:
    today = date.today()
    first = today - timedelta(days=days - 1)
    rows = []
    year, month = first.year, first.month
    while (year, month) <= (today.year, today.month):
        rows.extend(_read_month(year, month))
        month += 1
        if month > 12:
            month, year = 1, year + 1
    return rows


def read_all() -> list[dict]:
    """Все заказы из всех месячных журналов, от старых к новым.

    Нужно таблице посетителей: оплата за всё время, а не только за
    последние месяцы. Файлы читаются по порядку имён — хронологически.
    """
    if not os.path.isdir(ORDERS):
        return []
    rows: list[dict] = []
    for name in sorted(os.listdir(ORDERS)):
        m = re.match(r"^orders-(\d{4})-(\d{2})\.jsonl$", name)
        if not m:
            continue
        rows.extend(_read_month(int(m.group(1)), int(m.group(2))))
    return rows


def latest_state(rows: list[dict]) -> dict[str, dict]:
    """Последнее состояние каждого заказа: журнал говорит только «что было»."""
    state: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: r.get("t", "")):
        oid = r["order"]
        cur = state.setdefault(oid, dict(r))
        cur.update({k: v for k, v in r.items() if k != "t"})
    return state


def revenue(days: int = 30) -> dict:
    """Кассовая сводка для консоли."""
    state = latest_state(read_range(days))
    all_paid = [o for o in state.values() if o.get("status") == "paid"]
    # Тестовые оплаты (KL_TEST_PRICE=1) — по 1–2 ₽. В выручке они остаются
    # (деньги настоящие), но в средний чек и в комиссию не идут: 1 ₽ вместо
    # 1490 исказил бы обе цифры, а «на руки» получилось бы отрицательным.
    paid = [o for o in all_paid if not o.get("test")]
    created = [o for o in state.values() if o.get("status") == "created"]
    refunded = [o for o in state.values() if o.get("status") == "refunded"]

    money = sum(int(o.get("price") or 0) for o in paid)
    test_sum = sum(int(o.get("price") or 0) for o in all_paid if o.get("test"))
    rate = fee_rate()
    fee = fee_of(money, rate)
    by_plan = defaultdict(lambda: {"count": 0, "sum": 0})
    for o in paid:
        plan = o.get("plan") or "?"
        by_plan[plan]["count"] += 1
        by_plan[plan]["sum"] += int(o.get("price") or 0)

    by_day = defaultdict(int)
    for o in paid:
        by_day[o.get("t", "")[:10]] += int(o.get("price") or 0)

    today = date.today()
    series = [{"date": (today - timedelta(days=i)).isoformat(),
               "sum": by_day.get((today - timedelta(days=i)).isoformat(), 0)}
              for i in range(days - 1, -1, -1)]

    orders_list = sorted(all_paid, key=lambda o: o.get("t", ""), reverse=True)[:100]

    return {
        "days": days,
        "paid_count": len(paid),
        "sum": money,
        "avg": int(round(money / len(paid))) if paid else 0,
        "fee_rate": rate,
        "fee": fee,
        "net": money - fee,
        "test_count": len(all_paid) - len(paid),
        "test_sum": test_sum,
        "refund_count": len(refunded),
        "refund_sum": sum(int(o.get("price") or 0) for o in refunded),
        "unpaid_count": len(created),
        "by_plan": [{"plan": k, "name": PLANS.get(k, {}).get("name", k),
                     "count": v["count"], "sum": v["sum"]}
                    for k, v in sorted(by_plan.items(),
                                       key=lambda kv: -kv[1]["sum"])],
        "series": series,
        "orders": orders_list,
        "plans": [{"id": k, **v} for k, v in PLANS.items()],
    }
