"""Проверка регистрации после анкеты.

Зачем: раньше человек открывал приложение и сразу видел окно входа — не
понимая, что за продукт и что он получит. Теперь порядок такой: заполнил
данные, увидел результат, подтвердил «данные верны» — и только тогда
зарегистрировался. Эта проверка следит, чтобы порядок не сломался и чтобы
после регистрации анкета действительно сохранилась в аккаунте.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_guest.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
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


def wait_up(timeout: float = 25) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(BASE + "/api/auth/me", timeout=2):
                return True
        except Exception:
            time.sleep(0.3)
    return False


def code_from_log(data_dir: str, email: str) -> str:
    """Код подтверждения почты из журнала писем (SMTP не настроен)."""
    import re
    text = (Path(data_dir) / "reset.log").read_text(encoding="utf-8")
    for line in reversed(text.splitlines()):
        if email in line:
            m = re.search(r"email_code=(\d{4})", line)
            if m:
                return m.group(1)
    return ""


def register_owner() -> None:
    """Служебный владелец: первый аккаунт в свежей базе им становится, а
    владельца блокировка доступа не касается — иначе шаг с кодом не проверить."""
    import json
    body = json.dumps({
        "email": "owner@example.test", "password": "kl-Test-2026",
        "name": "Владелец", "birth_date": "1990-01-01", "consent_data": 1,
    }).encode("utf-8")
    req = urllib.request.Request(
        BASE + "/api/auth/register", data=body, method="POST",
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20):
        pass


def main() -> int:
    data_dir = tempfile.mkdtemp(prefix="careerlab_guest_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1",
               # Письма никуда не уходят: код подтверждения почты пишется
               # в журнал, полный текст — чтобы тест мог его прочитать.
               KL_RESET_LOG_FULL="1")
    env.pop("KL_SMTP_HOST", None)
    env.pop("KL_SMTP_USER", None)
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(HERE / "server.log", "a", encoding="utf-8")
    proc = subprocess.Popen([str(py), str(ROOT / "app.py"), "--no-browser"],
                            cwd=str(ROOT), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    try:
        if not wait_up():
            print("  FAIL  сервер не поднялся")
            return 1
        register_owner()

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            # Локаль задаём явно: headless-браузер по умолчанию en-US, и
            # подписи кнопок приходили бы по-английски.
            ctx = browser.new_context(viewport={"width": 1280, "height": 900},
                                      locale="ru-RU")
            page = ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            # 403 до ввода кода — это правило, а не сбой: сервер закрывает
            # анкеты и тесты, пока почта не подтверждена. В консоли браузер
            # всё равно пишет «Failed to load resource», такие строки не
            # считаем ошибками приложения.
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" and "403" not in m.text else None)

            page.goto(BASE, wait_until="networkidle")

            # 1. Гостевой экран: форма данных рождения прямо на экране
            #    (как в прототипе), сайдбар со старой формой скрыт.
            check(page.locator(".guestScreen").is_visible(),
                  "гостевой экран показан")
            check(page.locator("#guestBirthForm").is_visible(),
                  "форма данных рождения видна прямо на экране")
            check(page.locator("#guestShowProfileBtn").is_visible(),
                  "кнопка «Показать профиль бесплатно» на месте")
            check(page.locator(".layout").evaluate(
                  "el => el.classList.contains('guestMode')"),
                  "у гостя включён гостевой режим (сайдбар скрыт)")
            check(page.locator("#shareBtn").is_visible(),
                  "в шапке есть кнопка «Поделиться»")

            # Вкладка «Тарифы»: выбор карточкой и одна кнопка оплаты.
            page.click('.tab[data-view="plans"]')
            page.wait_for_timeout(800)
            cards = page.locator("#plansViewPick .planPickItem")
            check(cards.count() >= 2,
                  f"на вкладке «Тарифы» есть карточки ({cards.count()})")
            school_card = page.locator(
                '#plansViewPick .planPickItem[data-plan="school"]')
            check(school_card.count() == 1 and school_card.is_disabled(),
                  "школьный тариф виден, но взрослому не выбирается")
            check(page.locator("#plansViewPick .planPickItem.on").count() == 1,
                  "по умолчанию выбран ровно один тариф")
            page.evaluate("() => window.switchView('profile')")
            page.wait_for_timeout(300)

            # 2. Заполняем форму данных рождения и смотрим профиль.
            #    Возраст — школьный (2011, ~15 лет): после кода школьный
            #    тариф открывается сам, и анкета сохраняется.
            page.fill("#guestName", "Гость Проверка")
            page.fill("#guestDate", "2011-07-09")
            page.fill("#guestTime", "09:15")
            page.fill("#guestCity", "Москва")
            page.click("#guestShowProfileBtn")
            page.wait_for_selector("#guestResultBlock:not([hidden])",
                                   timeout=60000)
            check(page.locator("#guestResultBlock").is_visible(),
                  "после расчёта появился профиль")
            check(page.locator("#guestRegEmail").is_visible(),
                  "форма регистрации видна после профиля")
            check(page.locator("#guestRegBtn").is_visible(),
                  "кнопка регистрации на месте")
            # Удалять несохранённую анкету нечем — блока удаления быть не должно.
            check(page.locator("#delProfileBtn").count() == 0,
                  "у гостя нет кнопки удаления анкеты")

            # 3. Регистрация из гостевого экрана: почта, пароль, согласие.
            page.fill("#guestRegEmail", "gost@example.test")
            page.fill("#guestRegPass", "kl-Test-2026")
            page.check("#guestRegConsent")
            page.click("#guestRegBtn")
            # Обработчик отправляет /api/auth/register и делает reload;
            # ждём перезагрузки и появления экрана с кодом подтверждения.
            page.wait_for_timeout(2500)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1500)

            # 4. После регистрации (~15 лет) нужен код подтверждения почты.
            #    Показывается блок кода в левой колонке.
            check(page.locator("#parentNote").is_visible(),
                  "после регистрации показан блок ввода кода")
            cells = page.locator("#childCode .codeDigit")
            check(cells.count() == 4,
                  f"код вводится в 4 клетки ({cells.count()})")

            code = code_from_log(data_dir, "gost@example.test")
            check(bool(code), "код подтверждения найден в журнале")
            for i, ch in enumerate(code):
                cells.nth(i).fill(ch)
            page.click("#parentCodeSubmit")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1500)

            # 5. Код введён: анкета гостя на месте, дата зафиксирована.
            saved = page.locator("#saved").inner_text()
            check("профиль" in saved.lower() or "сохранено" in saved.lower(),
                  f"анкета открылась после кода ({saved!r})")
            check("Гость Проверка" in page.content(),
                  "анкета гостя сохранилась под тем же именем")
            date_ro = page.eval_on_selector("#birthDate", "el => el.readOnly")
            check(bool(date_ro), "дата рождения в аккаунте только для чтения")

            check(not errors, f"ошибок в консоли нет ({errors[:3]})")
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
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
