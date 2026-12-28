"""Проверка «Обзора»: тревоги, истекающие тарифы, незавершённые заказы.

Зачем: первый экран консоли — это ответ на вопрос «всё ли в порядке».
Если тревоги перестали появляться (сломался порог, переименовали поле),
владелец узнаёт об этом не от системы, а от клиента: сервер не оплачен,
копия не делалась. Поэтому проверяется не разметка, а сами правила и
то, что закрытый экран не отдаёт ничего без входа.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_alerts.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import _harness  # общий каркас: свободный порт, свои данные, улики при провале

PASSWORD = "test-password-123"
EMAIL = "skoro@test.ru"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
if not os.path.exists(PY):
    PY = sys.executable


def check(cond: bool, msg: str, detail: str = "") -> bool:
    """Провал печатает улику: без значения в скобках причину искать долго."""
    if not cond and detail:
        msg = f"{msg}  [{detail}]"
    return _harness.check(cond, msg)


def set_admin_password(srv: "_harness.Server") -> None:
    subprocess.run([PY, "-c", "from core import adminauth; "
                              f"adminauth.set_password({PASSWORD!r})"],
                   cwd=ROOT, env=srv.env, check=True)


def add_order(srv: "_harness.Server", age_hours: int, order_id: str) -> None:
    """Заказ в журнале с нужным возрастом.

    Живой заказ всегда «сегодня», а «брошенным» он считается только
    старше суток — поэтому строка пишется напрямую в журнал, как будто
    человек нажал «купить» вчера.
    """
    when = datetime.now() - timedelta(hours=age_hours)
    path = os.path.join(srv.dir, "orders", f"orders-{when:%Y-%m}.jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    row = {"t": when.strftime("%Y-%m-%dT%H:%M:%S"), "order": order_id,
           "plan": "adult", "price": 1490, "status": "created",
           "email": "poka@test.ru"}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def add_no_ua_visits(srv: "_harness.Server") -> str:
    """Гость без User-Agent, два захода без кликов.

    Мониторинг и часть сканеров не представляются вовсе. Раньше такой
    гость с 2+ заходами проваливался мимо правила «без клика и один
    заход — сканер» и становился «человеком» в таблице посетителей.
    """
    cid = "fffffffffffffff1"
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    month = datetime.now().strftime("%Y-%m")
    d = os.path.join(srv.dir, "analytics")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"events-{month}.jsonl"), "a",
              encoding="utf-8") as f:
        for _ in range(2):
            f.write(json.dumps({"t": now, "cid": cid, "ev": "visit",
                                "src": "direct", "dev": "desktop",
                                "ip": "198.18.0.5", "ua": ""}) + "\n")
    return cid


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    srv = _harness.Server("alerts")
    set_admin_password(srv)
    call = _harness.call

    with srv:
        _harness.set_base(srv.base)

        # ------------------------------------------------------- доступ
        code, _b, _ = call("/api/admin/overview")
        check(code == 403, "без входа обзор закрыт", f"код {code}")
        code, _b, _ = call("/api/admin/hosting")
        check(code == 403, "без входа тариф сервера закрыт")

        code, _b, raw = call("/api/admin/login", {"password": PASSWORD})
        cookie = raw.split(";")[0] if raw else ""
        check(code == 200 and cookie, "вход в консоль выполнен")

        # ------------------------------------------------------ обзор
        code, ov, _ = call("/api/admin/overview", cookie=cookie)
        check(code == 200, "обзор отдаётся", f"код {code}")
        # Обзор — один ответ на весь первый экран: раньше консоль добирала
        # посещаемость, кабинеты и аудиторию отдельными запросами, а
        # /api/admin/alerts и /api/admin/audience дублировали его поля —
        # теперь они живут только здесь.
        for key in ("alerts", "feed", "expiring", "abandoned", "traffic",
                    "audience", "money", "people", "hosting", "backup",
                    "load", "beget", "payments"):
            check(key in ov, f"в обзоре есть блок {key}")
        check(isinstance(ov.get("alerts"), list), "тревоги — список")
        check(isinstance(ov.get("traffic"), dict)
              and "visits_today" in ov["traffic"],
              "посещаемость приходит в обзоре", str(ov.get("traffic")))
        check(ov["hosting"]["days_left"] > 0,
              "свежая установка: сервер оплачен", str(ov["hosting"]))
        check(ov["beget"].get("configured") is False
              and ov["payments"].get("configured") is False,
              "снимки кабинетов в обзоре честно говорят «не настроен»")
        code, _old, _ = call("/api/admin/alerts", cookie=cookie)
        check(code == 404, "удалённый дубль /api/admin/alerts отвечает 404",
              f"код {code}")
        code, _old, _ = call("/api/admin/audience", cookie=cookie)
        check(code == 404, "удалённый дубль /api/admin/audience отвечает 404",
              f"код {code}")

        # Почта и касса в проверках не настроены: это и есть тревога,
        # и молчать о ней нельзя.
        keys = {a["key"] for a in ov["alerts"]}
        check("mail" in keys, "нет SMTP — тревога про письма", str(keys))
        check("payments" in keys, "нет ЮKassa — тревога про оплату", str(keys))

        # --------------------------------------------------- истекает
        # Первым регистрируется владелец: первый аккаунт в базе им и
        # становится, а владельца не показывают ни в посетителях, ни в
        # списке истекающих тарифов — это не клиент.
        call("/api/auth/register", {
            "email": "vladelec@test.ru", "password": PASSWORD, "name": "Владелец",
            "birth_date": _harness.born_aged(40), "consent_data": 1})
        call("/api/auth/register", {
            "email": EMAIL, "password": PASSWORD, "name": "Скоро",
            "birth_date": _harness.born_aged(30), "consent_data": 1})
        # Срок через 3 дня: попадает в окно «скоро закончится» (7 дней).
        _harness.activate(srv.db, EMAIL, plan="adult",
                          until=(date.today() + timedelta(days=3)).isoformat())
        code, ov, _ = call("/api/admin/overview", cookie=cookie)
        exp = {u["email"]: u for u in ov["expiring"]}
        check(EMAIL in exp, "тариф на исходе попал в список", str(list(exp)))
        check(exp.get(EMAIL, {}).get("days_left") == 3,
              "остаток дней посчитан верно", str(exp.get(EMAIL)))
        check("expiring" in {a["key"] for a in ov["alerts"]},
              "истекающие тарифы подняли тревогу")

        # -------------------------------------------------- заказы
        add_order(srv, age_hours=30, order_id="o_abandoned0001")
        add_order(srv, age_hours=1, order_id="o_freshorder001")
        code, ov, _ = call("/api/admin/overview", cookie=cookie)
        lost = {o["order"] for o in ov["abandoned"]}
        check("o_abandoned0001" in lost,
              "заказ старше суток попал в незавершённые", str(lost))
        check("o_freshorder001" not in lost,
              "свежий заказ не считается брошенным", str(lost))
        check("abandoned" in {a["key"] for a in ov["alerts"]},
              "незавершённые заказы подняли тревогу")

        code, r, _ = call("/api/admin/order_check", {"order": "o_fake00000000"},
                          cookie=cookie)
        check(code == 404, "чужого заказа нет", str(code))
        code, r, _ = call("/api/admin/order_check",
                          {"order": "o_abandoned0001"}, cookie=cookie)
        check(code == 200 and r.get("status") == "created",
              "перепроверка без ЮKassa не выдаёт доступ", str(r))
        check(bool(r.get("note")), "причина показана человеку", str(r.get("note")))

        # ---------------------------------------------------- копии
        code, _b, _ = call("/api/admin/backup", {}, cookie=cookie)
        check(code == 200, "копия сделана", str(code))
        code, bk, _ = call("/api/admin/backups", cookie=cookie)
        items = bk.get("items") or []
        check(bool(items), "копия в списке", str(len(items)))
        name = items[0]["file"] if items else ""
        check(bool(name), "у копии есть имя файла", str(name))
        code, ov, _ = call("/api/admin/overview", cookie=cookie)
        check("backup" not in {a["key"] for a in ov["alerts"]},
              "свежая копия не тревожит", str([a["key"] for a in ov["alerts"]]))
        check((ov.get("backup") or {}).get("count", 0) >= 1,
              "обзор отдаёт число копий", str(ov.get("backup")))

        # Скачивание копии: имя сверяется со списком, а не берётся как путь.
        code, _b, _jar, hdrs = call(f"/api/admin/backup_download?file={name}",
                                    cookie=cookie, raw=True)
        check(code == 200, "копия скачивается", f"код {code}")
        check((hdrs.get("Content-Disposition") or "").find(name) >= 0,
              "файл отдаётся как вложение",
              hdrs.get("Content-Disposition") or "")
        code, _b, _ = call("/api/admin/backup_download?file=../careerlab.db",
                           cookie=cookie)
        check(code == 404, "чужой путь не читается", f"код {code}")

        # --------------------------------------------------- аудитория
        # Взрослые и дети разделяются: детские аккаунты бесплатны, и в одной
        # цифре «зарегистрировались» не видно, платят ли взрослые.
        call("/api/auth/register", {
            "email": "shkolnik@test.ru", "password": PASSWORD, "name": "Школьник",
            "birth_date": _harness.born_aged(12), "consent_data": 1,
            # Младше 14 аккаунт без почты родителя не создаётся —
            # согласие даёт законный представитель.
            "parent_email": "roditel@test.ru"})
        call("/api/auth/register", {
            "email": "bezoplaty@test.ru", "password": PASSWORD, "name": "Без оплаты",
            "birth_date": _harness.born_aged(35), "consent_data": 1})
        code, ov, _ = call("/api/admin/overview", cookie=cookie)
        aud = ov.get("audience") or {}
        check(code == 200 and aud, "разбивка взрослых и детей отдаётся",
              f"код {code}")
        check(aud["adults"]["total"] >= 1 and aud["kids"]["total"] >= 1,
              "взрослые и дети посчитаны раздельно",
              f"взрослых {aud['adults']['total']}, детей {aud['kids']['total']}")
        check(any(u["email"] == "bezoplaty@test.ru"
                  for u in aud["unpaid"]),
              "взрослый без оплаты попал в список",
              str([u["email"] for u in aud["unpaid"]]))
        check(all(u["email"] != "shkolnik@test.ru" for u in aud["unpaid"]),
              "ребёнок не считается «взрослым без оплаты»")
        check(len(aud["series"]) == 30, "ряд по дням за 30 дней",
              f"{len(aud['series'])}")
        code, ov, _ = call("/api/admin/overview", cookie=cookie)
        check("audience" in ov and ov["audience"]["kids"]["total"] >= 1,
              "обзор отдаёт разбивку на взрослых и детей")
        # Фильтр «Посетители»: только дети.
        code, vis, _ = call("/api/admin/visitors?who=child", cookie=cookie)
        check(code == 200 and all(u.get("child") for u in vis["items"]),
              "фильтр who=child отдаёт только детей",
              str([(u["email"], u.get("child")) for u in vis["items"]]))
        code, vis, _ = call("/api/admin/visitors?who=adult", cookie=cookie)
        check(all(not u.get("child") for u in vis["items"]),
              "фильтр who=adult отдаёт только взрослых")

        # Гость без User-Agent с двумя заходами — не человек.
        cid = add_no_ua_visits(srv)
        code, vis, _ = call("/api/admin/visitors?who=other", cookie=cookie)
        other = next((u for u in vis["items"] if u.get("cid") == cid), {})
        check(other.get("kind") == "other",
              "гость без User-Agent — «прочий», а не человек",
              str(other.get("kind")))
        code, vis, _ = call("/api/admin/visitors", cookie=cookie)
        check(not any(u.get("cid") == cid for u in vis["items"]),
              "гость без User-Agent не попадает в список людей")

        # ------------------------------------------------------ комиссия
        code, fee, _ = call("/api/admin/fee", cookie=cookie)
        check(code == 200 and 0 < fee.get("rate", 0) <= 100,
              "ставка комиссии читается", str(fee))
        code, fee, _ = call("/api/admin/fee", {"rate": "мусор"}, cookie=cookie)
        check(code == 400, "нечисловая ставка отклонена", f"код {code}")
        code, fee, _ = call("/api/admin/fee", {"rate": 4.5}, cookie=cookie)
        check(code == 200 and fee.get("rate") == 4.5,
              "ставка меняется из консоли", str(fee))
        code, money, _ = call("/api/admin/orders", cookie=cookie)
        check(code == 200 and money.get("fee_rate") == 4.5,
              "касса считает комиссию по новой ставке", str(money.get("fee_rate")))
        check("fee" in money and "net" in money and "test_count" in money,
              "в кассе есть комиссия, «на руки» и тестовые платежи",
              str(sorted(k for k in money if k in ("fee", "net", "test_count"))))
        code, _b, _ = call("/api/admin/fee", {"rate": 3.5}, cookie=cookie)
        check(code == 200, "ставка возвращается к боевой", f"код {code}")

        # -------------------------------------------------- журнал
        code, au, _ = call("/api/admin/audit", cookie=cookie)
        acts = {r["act"] for r in (au.get("items") or [])}
        check("pay_check" in acts, "перепроверка заказа записана в журнал",
              str(sorted(acts)))
        check("fee_rate" in acts, "смена ставки комиссии записана в журнал",
              str(sorted(acts)))

    return _harness.summary("обзор: тревоги, истекающие тарифы, заказы")


if __name__ == "__main__":
    sys.exit(main())
