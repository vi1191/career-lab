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
PORT = 8019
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


def main() -> int:
    data_dir = tempfile.mkdtemp(prefix="careerlab_guest_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1")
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

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            page = ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" else None)

            page.goto(BASE, wait_until="networkidle")

            # 1. Окна входа при первом заходе нет, вместо него — приглашение
            #    заполнить анкету.
            gate = page.locator("#authGate")
            check(gate.is_hidden(), "при первом заходе окно входа не открывается")
            check(page.locator(".guestCard").is_visible(),
                  "вместо входа — карточка «Сначала ваши данные»")
            submit_text = page.locator("#form button.primary").inner_text()
            check("Показать результат" in submit_text,
                  f"кнопка формы говорит «{submit_text}»")

            # 2. Заполняем анкету и смотрим предпросмотр.
            page.fill('#form input[name="name"]', "Гость Проверка")
            page.fill('#form input[name="date"]', "1992-07-09")
            page.fill('#form input[name="time"]', "09:15")
            page.fill("#city", "Москва")
            page.click("#form button.primary")
            page.wait_for_selector(".guestSave", timeout=60000)

            check(page.locator(".guestSave").is_visible(),
                  "после расчёта появилось «данные верны — зарегистрируйтесь»")
            check("Проверьте данные" in page.locator(".guestSave").inner_text(),
                  "в плашке просят проверить данные")
            # Удалять несохранённую анкету нечем — блока удаления быть не должно.
            check(page.locator("#delProfileBtn").count() == 0,
                  "у гостя нет кнопки удаления анкеты")

            # 3. Регистрация из плашки: форма открывается, имя подставлено.
            page.click("#guestRegister")
            page.wait_for_selector("#authGate:not(.hidden)", timeout=8000)
            check(page.locator("#authGate").is_visible(), "открылось окно регистрации")
            check(page.input_value("#authName") == "Гость Проверка",
                  "имя из анкеты подставлено в форму регистрации")

            page.fill("#authEmail", "gost@example.test")
            page.fill("#authPassword", "kl-Test-2026")
            page.check("#consentData")
            page.click("#authSubmit")
            # Окно закрывается классом .hidden: ждём именно скрытого
            # состояния, а не «появления» (по умолчанию Playwright ждёт
            # видимости и на скрытом элементе висит до таймаута).
            page.wait_for_selector("#authGate", state="hidden", timeout=30000)
            page.wait_for_timeout(2500)

            # 4. После регистрации анкета на месте, дата зафиксирована.
            check(page.locator(".guestCard").count() == 0,
                  "карточка гостя больше не показывается")
            check(page.locator("#authGate").is_hidden(),
                  "окно регистрации закрылось")
            # После перезагрузки boot() открывает сохранённую анкету и пишет
            # в #saved её время, поэтому проверяем по имени: та же анкета,
            # что человек заполнял гостем, теперь в аккаунте.
            saved = page.locator("#saved").inner_text()
            check("профиль" in saved or "сохранено" in saved,
                  f"анкета открылась после регистрации ({saved!r})")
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
        shutil.rmtree(data_dir, ignore_errors=True)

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
