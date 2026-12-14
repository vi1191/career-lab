"""Проверка консоли владельца в браузере: вход, цифры, резервные копии.

Зачем: консоль — единственное место, где видно, жив ли бизнес. Если там
ошибка в JavaScript, человек увидит пустую страницу и не поймёт, упало
приложение или только консоль.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_admin.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"
PASSWORD = "test-password-123"

FAILED: list[str] = []


def check(cond: bool, msg: str):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_admin_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_HOST="127.0.0.1")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    # Пароль задаём заранее, чтобы не вытаскивать его из вывода запуска.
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


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    proc, data_dir = start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True,
                                         args=["--disable-gpu", "--no-sandbox"])
            page = browser.new_page(bypass_csp=True, viewport={"width": 1280, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            # 403 от /api/admin/login — ожидаемый ответ на неверный пароль
            # ниже; это не ошибка страницы, а проверяемое поведение.
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" and "403" not in m.text else None)

            print("=" * 60)
            print("  консоль владельца")
            print("=" * 60)

            page.goto(BASE + "/admin", wait_until="domcontentloaded")
            page.wait_for_timeout(800)
            check(page.is_visible("#gate"), "без входа показана форма входа")

            page.fill("#pw", "не-тот-пароль")
            page.press("#pw", "Enter")
            page.wait_for_timeout(900)
            check(page.inner_text("#gateErr").strip() != "",
                  "неверный пароль объяснён текстом")

            page.fill("#pw", PASSWORD)
            page.press("#pw", "Enter")
            page.wait_for_timeout(1800)
            check(page.is_visible("#app"), "после входа открылась консоль")
            check("обновлено" in page.inner_text("#stamp"),
                  "шапка показывает время обновления")

            # Переключение вкладок: у скрытого блока ширина графика 0,
            # поэтому перерисовка должна происходить при показе.
            page.click('button[data-tab="money"]')
            page.wait_for_timeout(400)
            check(page.is_visible("#tab-money"), "вкладка «Деньги» открывается")

            page.click('button[data-tab="people"]')
            page.wait_for_timeout(400)
            check(page.is_visible("#tab-people"), "вкладка «Люди» открывается")
            check(page.inner_text("#backups").strip() != "",
                  "блок резервных копий не пустой")

            # Посетители: вкладка должна рисовать таблицу без второго клика
            # и не молчать, если запрос упал.
            page.click('button[data-tab="visitors"]')
            page.wait_for_timeout(900)
            check(page.is_visible("#tab-visitors"),
                  "вкладка «Посетители» открывается")
            vis = page.inner_text("#visTable")
            check("Не удалось загрузить" not in vis,
                  f"таблица посетителей загрузилась ({vis[:60]})")
            check("аккаунтов нет" in vis or "Всего" in vis,
                  "вкладка не осталась пустой после клика")
            check(page.is_visible("#backBtn"),
                  "из консоли видно, как вернуться в профиль")
            check(page.get_attribute("#backBtn", "href") == "/",
                  "кнопка возврата ведёт на сайт")
            # Возвращаемся на «Люди»: кнопка копии живёт там, а скрытую
            # кнопку нажать нельзя.
            page.click('button[data-tab="people"]')
            page.wait_for_timeout(400)

            # Кнопка копии: после нажатия должна появиться строка
            # «Последняя копия».
            page.click("#backupNow")
            page.wait_for_function(
                "document.querySelector('#backups').textContent.includes('Последняя копия')",
                timeout=20000)
            check("Последняя копия" in page.inner_text("#backups"),
                  "кнопка сделала копию, список обновился")

            # Журнал действий: вход в консоль уже совершён, значит запись есть.
            audit_text = page.inner_text("#auditLog")
            check("вход в консоль" in audit_text,
                  f"в журнале виден вход в консоль ({audit_text[:60]})")
            check("резервной копии" in audit_text,
                  f"в журнале видно создание копии ({audit_text[:60]})")
            check(PASSWORD not in page.content(),
                  "пароль не попал в разметку журнала")

            check(not errors, f"ошибок в консоли браузера нет ({errors[:3]})")
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))

    print("=" * 60)
    if FAILED:
        print(f"  ПРОВАЛОВ: {len(FAILED)}")
        for f in FAILED:
            print(f"    - {f}")
        return 1
    print("  все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
