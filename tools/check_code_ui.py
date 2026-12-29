r"""Проверка блока кодов: 14+ — один код, младше 14 — два.

Зачем: подтверждение почты с 14 лет идёт кодом на почту владельца, а не
ссылкой; родительского кода у такого аккаунта нет вовсе, и поле родителя
не должно появляться. Младше 14 схема прежняя: два кода — свой и
родительский.

Проверяется в браузере, а не только через API: раньше блок кодов жил в
localStorage-логике и ломался молча.

Запуск:
    .venv\Scripts\python.exe tools\check_code_ui.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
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


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_codeui_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1",
               # Письма никуда не уходят: коды пишутся в журнал, полный
               # текст — чтобы тест мог их прочитать.
               KL_RESET_LOG_FULL="1")
    env.pop("KL_SMTP_HOST", None)
    env.pop("KL_SMTP_USER", None)
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(Path(data_dir) / "server.log", "w", encoding="utf-8")
    proc = subprocess.Popen([str(py), str(ROOT / "app.py"), "--no-browser"],
                            cwd=str(ROOT), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    for _ in range(80):
        try:
            urllib.request.urlopen(BASE + "/api/auth/me", timeout=2).read()
            return proc, data_dir, log
        except urllib.error.HTTPError:
            return proc, data_dir, log
        except OSError:
            time.sleep(0.25)
    proc.terminate()
    raise RuntimeError("сервер не поднялся")


def api(path: str, body=None, cookie: str = "", method: str = "GET"):
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers,
                                 method=method)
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


def login(page, email: str, password: str):
    """Вход через форму — как это делает человек, без подмены куки.

    У гостя форма входа спрятана за ссылкой «Уже есть аккаунт? Войти»;
    после успешного входа страница перезагружается.
    """
    page.goto(BASE, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(800)
    page.click("#guestLoginLink")
    page.wait_for_timeout(400)
    page.fill("#guestLoginEmail", email)
    page.fill("#guestLoginPass", password)
    page.click("#guestLoginBtn")
    page.wait_for_timeout(1500)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)


def codes_from_log(data_dir: str, email: str) -> dict:
    """Прочитать коды из журнала: email_code/child_code/code по почте."""
    text = (Path(data_dir) / "reset.log").read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for line in text.splitlines():
        if email not in line:
            continue
        m = re.search(r"(email_code|child_code|code)=(\d{4})", line)
        if m:
            kind = m.group(1)
            out[kind] = m.group(2)
    return out


def fill_code(page, sel: str, code: str):
    """Код вводится в четыре клетки — по цифре, как это делает человек."""
    cells = page.locator(f"{sel} .codeDigit")
    for i, ch in enumerate(code):
        cells.nth(i).fill(ch)


def main() -> int:
    proc, data_dir, log = start()
    try:
        # Первый аккаунт в свежей базе становится владельцем, а владельцу
        # блокировка доступа не показывается. Регистрируем служебного
        # владельца, чтобы проверяемые аккаунты были обычными пользователями.
        api("/api/auth/register", {
            "email": "owner@example.test", "password": "kl-Test-2026",
            "name": "Владелец", "birth_date": "1990-01-01",
            "consent_data": 1,
        }, method="POST")
        # Подросток 15 лет: школьный тариф, код только на свою почту.
        api("/api/auth/register", {
            "email": "teen@example.test", "password": "kl-Test-2026",
            "name": "Подросток", "birth_date": "2011-05-05",
            "consent_data": 1,
        }, method="POST")
        # Ребёнок 11 лет: два кода — свой и родительский.
        api("/api/auth/register", {
            "email": "kid@example.test", "password": "kl-Test-2026",
            "name": "Ребёнок", "birth_date": "2015-05-05",
            "consent_data": 1, "parent_email": "parent@example.test",
        }, method="POST")

        with sync_playwright() as p:
            browser = p.chromium.launch()

            print("-- 14+: доступ закрыт до кода, родительского поля нет --")
            page = browser.new_page(bypass_csp=True,
                                    viewport={"width": 1400, "height": 1000})
            login(page, "teen@example.test", "kl-Test-2026")
            # До ввода кода приложение закрыто экраном блокировки: почта
            # не подтверждена, аккаунт не активирован.
            check(page.is_visible("#blockedScreen"),
                  "карточка «доступ закрыт» показана до кода")
            check(page.is_visible("#parentNote"),
                  "блок ввода кода виден в левой колонке")
            check(page.locator("#childCode .codeDigit").count() == 4,
                  "код вводится в 4 клетки")
            check(not page.is_visible("#parentCode"),
                  "поля кода родителя у 14+ нет")
            title = page.text_content("#blockedTitle") or ""
            check("почт" in title.lower(), f"заголовок про почту: {title!r}")
            page.screenshot(path=str(ROOT / "tools" / "shots" / "code_one.png"))

            # Неверный код — ошибка, блок остаётся.
            fill_code(page, "#childCode", "0000")
            page.click("#parentCodeSubmit")
            page.wait_for_timeout(700)
            check(page.is_visible("#parentNote"),
                  "после неверного кода блок не исчез")
            msg = page.text_content("#parentCodeMsg") or ""
            check("не верен" in msg or "истёк" in msg,
                  f"сервер объяснил ошибку: {msg!r}")

            teen = codes_from_log(data_dir, "teen@example.test")
            check(bool(teen.get("email_code")), "код прочитан из журнала")
            fill_code(page, "#childCode", teen["email_code"])
            page.click("#parentCodeSubmit")
            # После верного кода страница перезагружается и приложение
            # открывается: экран блокировки скрыт.
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1200)
            check(not page.is_visible("#blockedScreen"),
                  "после верного кода доступ открыт")
            page.screenshot(path=str(ROOT / "tools" / "shots" / "code_one_done.png"))
            page.close()

            print("\n-- младше 14: два кода --")
            page = browser.new_page(bypass_csp=True,
                                    viewport={"width": 1400, "height": 1000})
            login(page, "kid@example.test", "kl-Test-2026")
            check(page.is_visible("#parentNote"), "блок кодов показан")
            check(page.is_visible("#childCode"), "поле своего кода видно")
            check(page.is_visible("#parentCode"),
                  "поле родительского кода видно")
            txt = page.text_content("#parentNoteText") or ""
            check("два кода" in txt, "текст про два кода")
            # Опечатку в адресе родителя можно исправить до подтверждения:
            # блок есть в профиле, пока согласие не засчитано.
            check(page.is_visible("#parentEmailBox"),
                  "видна смена почты родителя")
            check(page.is_visible("#parentEmailInput"),
                  "поле новой почты родителя видно")
            kid = codes_from_log(data_dir, "kid@example.test")
            parent_codes = codes_from_log(data_dir, "parent@example.test")
            check(bool(kid.get("child_code")), "код ребёнка в журнале")
            check(bool(parent_codes.get("code")), "код родителя в журнале")
            fill_code(page, "#childCode", kid["child_code"])
            fill_code(page, "#parentCode", parent_codes["code"])
            page.click("#parentCodeSubmit")
            page.wait_for_timeout(900)
            check(not page.is_visible("#parentNote"),
                  "после обоих кодов блок скрыт")
            page.screenshot(path=str(ROOT / "tools" / "shots" / "code_two_done.png"))
            page.close()
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))

    print()
    if FAILED:
        print("ПРОВАЛОВ:", len(FAILED))
        for f in FAILED:
            print("  -", f)
        return 1
    print("все проверки пройдены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())