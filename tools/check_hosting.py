"""Проверка тарифа сервера и порогов нагрузки под него.

Что здесь важно: пороги нагрузки считаются из тарифа, а не из констант.
Если связь порвётся, консоль начнёт показывать зелёные полосы на сервере,
который уже не справляется. Тариф и дата оплаты — в API консоли
(`POST /api/admin/hosting`), состояние провайдера — в кабинете Beget,
а показания сервера — в блоке «Нагрузка сервера» на вкладке «Обзор».
Блока «Тариф сервера» с кнопками в консоли больше нет (решение владельца):
смена тарифа и отметка оплаты остаются в API.

Запуск:  .venv\\Scripts\\python.exe tools\\check_hosting.py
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
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"
PASSWORD = "test-password-123"

FAILED: list[str] = []


def check(cond: bool, msg: str, detail: str = ""):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}" + (f"  [{detail}]" if detail else ""))


def norm(s: str) -> str:
    """toLocaleString('ru-RU') разделяет тысячи неразрывным пробелом —
    сравнение с обычным пробелом падало бы на верном тексте."""
    return (s or "").replace("\u00a0", " ").replace("\u202f", " ")


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_hosting_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_HOST="127.0.0.1")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    subprocess.run([py, "-c",
                    "from core import adminauth; "
                    f"adminauth.set_password({PASSWORD!r})"],
                   cwd=ROOT, env=env, check=True)
    proc = subprocess.Popen([py, "app.py", "--no-browser"], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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


def api(path: str, payload=None, cookie: str | None = None):
    url = BASE + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data,
                                 method="POST" if data else "GET")
    req.add_header("Content-Type", "application/json")
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode()), r.headers
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode())
        except Exception:
            body = {}
        return e.code, body, e.headers


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    proc, data_dir = start()
    try:
        print("=" * 62)
        print("  тариф сервера и пороги нагрузки")
        print("=" * 62)

        # --- без входа наружу не отдаётся ничего -------------------------
        code, _body, _h = api("/api/admin/hosting")
        check(code == 403, "без входа API тарифа закрыт", f"код {code}")

        code, body, headers = api("/api/admin/login", {"password": PASSWORD})
        cookie = (headers.get("Set-Cookie") or "").split(";")[0]
        check(code == 200 and cookie, "вход в консоль выполнен")

        # --- по умолчанию: текущий тариф, оплата сегодня -----------------
        code, h, _ = api("/api/admin/hosting", cookie=cookie)
        check(code == 200, "данные тарифа отдаются")
        check(h["plan"]["id"] == "std4", "тариф по умолчанию — Стандарт", h["plan"]["id"])
        check(h["price_rub"] == 2190, "цена по умолчанию 2 190 ₽", str(h["price_rub"]))
        check(len(h["plans"]) >= 4, "есть из чего выбрать тариф", str(len(h["plans"])))
        check(h["level"] in ("ok", "warn", "bad"), "уровень тревоги определён", h["level"])

        # --- отметка об оплате 8 декабря ---------------------------------
        code, h2, _ = api("/api/admin/hosting",
                          {"action": "paid", "paid_at": "2026-12-08",
                           "price_rub": 2190}, cookie=cookie)
        check(code == 200 and h2["paid_at"] == "2026-12-08",
              "дата оплаты записана", str(h2.get("paid_at")))
        check(h2["next_due"] == "2027-01-08",
              "следующая оплата через месяц — 08.01.2027", h2["next_due"])
        left = (date(2027, 1, 8) - date.today()).days
        check(h2["days_left"] == left, "дней до оплаты посчитано верно",
              f"{h2['days_left']} vs {left}")

        # --- смена тарифа меняет пороги нагрузки -------------------------
        code, _h, _ = api("/api/admin/hosting",
                          {"action": "plan", "plan_id": "pro8"}, cookie=cookie)
        check(code == 200, "тариф сменён на Про")
        code, ld, _ = api("/api/admin/load", cookie=cookie)
        lim = ld["load"]["limits"]
        check(lim["rps_bad"] == 3200 * 8, "порог запросов вырос под 8 ядер",
              str(lim["rps_bad"]))
        check(lim["sessions_bad"] == 180 * 12, "порог сессий вырос под 12 ГБ",
              str(lim["sessions_bad"]))
        check(ld["verdict"]["plan"]["id"] == "pro8",
              "вердикт считает новый тариф", ld["verdict"]["plan"]["id"])

        # --- и обратно ---------------------------------------------------
        api("/api/admin/hosting", {"action": "plan", "plan_id": "std4"},
            cookie=cookie)
        code, ld2, _ = api("/api/admin/load", cookie=cookie)
        check(ld2["load"]["limits"]["rps_bad"] == 3200 * 4,
              "порог вернулся под 4 ядра",
              str(ld2["load"]["limits"]["rps_bad"]))
        check(ld2["load"]["limits"]["sessions_bad"] == 180 * 6,
              "порог сессий вернулся под 6 ГБ",
              str(ld2["load"]["limits"]["sessions_bad"]))

        # --- интерфейс ---------------------------------------------------
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True,
                                         args=["--disable-gpu", "--no-sandbox"])
            page = browser.new_page(bypass_csp=True, viewport={"width": 1280, "height": 950})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" else None)

            page.goto(BASE + "/admin", wait_until="domcontentloaded")
            page.wait_for_timeout(600)
            page.fill("#pw", PASSWORD)
            page.press("#pw", "Enter")
            page.wait_for_function(
                "() => !document.querySelector('#app').classList.contains('hide')",
                timeout=15000)
            # Вкладки «Сейчас» больше нет: показания сервера — на «Обзоре».
            # Блока «Тариф сервера» с кнопками больше нет по решению
            # владельца: тариф виден строкой в сводке «Сервер» на обзоре,
            # смена тарифа — POST /api/admin/hosting.
            page.wait_for_function(
                "() => document.querySelectorAll('#ovServer .ovRow')"
                ".length > 0", timeout=15000)

            # Окна «Сервер и оплата» больше нет: состояние провайдера —
            # в кабинете Beget, показания сервера — в блоке нагрузки на обзоре.
            check(page.evaluate("() => !document.querySelector('#payPanel')"),
                  "окно «Сервер и оплата» удалено")
            check(page.evaluate(
                    "() => !!document.querySelector('#tab-overview #loadPanel')"),
                  "нагрузка сервера — на вкладке «Обзор»")
            check(page.evaluate("() => !document.querySelector('#hostingPanel')"),
                  "блок «Тариф сервера» удалён с обзора")
            page.wait_for_function(
                "() => document.querySelectorAll('#loadCards .card').length > 0",
                timeout=15000)

            # Тариф меняется запросом к API — шкалы нагрузки в блоке едут.
            code, _h, _ = api("/api/admin/hosting",
                              {"action": "plan", "plan_id": "mini2"}, cookie=cookie)
            check(code == 200, "тариф сменён на Мини")
            # Блок на обзоре обновляется сам раз в 15 с (refreshLoad).
            page.wait_for_function(
                "() => (document.querySelector('#loadCards').innerText"
                " || '').replace(/\\u00a0/g, ' ').includes('6 400')",
                timeout=20000)
            lim_txt = norm(page.inner_text("#loadCards"))
            check("предел 6 400" in lim_txt,
                  "шкалы нагрузки пересчитаны под новый тариф", lim_txt[:120])

            api("/api/admin/hosting", {"action": "plan", "plan_id": "std4"},
                cookie=cookie)

            page.screenshot(path="C:/Temp/cz_admin_hosting.png")
            check(not errors, f"ошибок в консоли браузера нет ({errors[:2]})")
            browser.close()

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))

    print("=" * 62)
    if FAILED:
        print(f"  ПРОВАЛОВ: {len(FAILED)}")
        for f in FAILED:
            print(f"    - {f}")
        return 1
    print("  все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
