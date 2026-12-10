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
PORT = 8018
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
        check("десяти" in prices_html, "в описании семейного — до десяти человек")
        check("десяти" in billing.PLANS["family"]["note"].lower()
              or "10" in billing.PLANS["family"]["note"],
              "в billing семейный тариф тоже на десять человек")

        # Подвал главной: реквизиты видны до оплаты, на любой вкладке.
        _, _, home = get("/")
        check("siteFoot" in home, "на главной есть подвал с реквизитами")
        for req in REQUISITES:
            check(req.lower() in home.lower(), f"подвал главной: есть {req}")
        for link in ("/prices", "/offer", "/privacy", "/contacts"):
            check(f'href="{link}"' in home, f"подвал главной ссылается на {link}")

        # Галочки согласия: одна обязательная, две добровольных.
        for cid in ("consentData", "consentNews", "consentParent"):
            check(f'id="{cid}"' in home, f"в окне входа есть галочка {cid}")

        # Согласие сохраняется: без даты согласия нельзя доказать,
        # что его давали.
        code, user = post("/api/auth/register", {
            "email": "soglasie@example.test", "password": "kl-Test-2026",
            "name": "Тест", "consent_news": 1, "consent_parent": 0})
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
        code, order = post("/api/orders", {"plan": "adult"})
        check(code == 200, f"заказ создан (код {code})")
        check(order.get("status") == "created",
              f"заказ не оплачен сам собой ({order.get('status')})")
        check(order.get("amount") == 1490,
              f"цена заказа совпадает с тарифом ({order.get('amount')})")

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
        shutil.rmtree(data_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
