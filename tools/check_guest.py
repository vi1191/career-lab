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

            # Гость видит, что получит после регистрации: иначе вкладки
            # «Портрет» и «Профессии» выглядят пустыми и сломанными.
            for view, teaser, shot in (
                    ("portrait", "#portraitTeaser", "demo-portrait.jpg"),
                    ("professions", "#profTeaser", "demo-professions.jpg")):
                page.evaluate(f"() => window.switchView('{view}')")
                page.wait_for_timeout(500)
                check(page.locator(teaser).is_visible(),
                      f"гостю на «{view}» показан пример")
                src = page.get_attribute(f"{teaser} img", "src") or ""
                check(shot in src, f"картинка примера — {shot}")
                loaded = page.eval_on_selector(
                    f"{teaser} img", "el => el.complete && el.naturalWidth > 0")
                check(loaded, f"картинка примера «{view}» загрузилась")
            page.evaluate("() => window.switchView('profile')")
            page.wait_for_timeout(300)

            # Космос открыт сразу и без анкеты: гость видит небо на сейчас.
            # Без его даты рождения «момент рождения» — пустое обещание.
            page.evaluate("() => window.switchView('cosmos')")
            page.wait_for_timeout(6000)
            check(page.locator("#cosmosLoading").evaluate("el => el.style.display") == "none",
                  "гостю открылся космос, а не ошибка «нет профиля»")
            check(page.locator("#czDateBirth").is_hidden(),
                  "у гостя нет кнопки «К рождению»")
            check("заполните анкету" in page.inner_text("#cosmosPerson"),
                  "в подписи объяснено, что появится после анкеты")
            page.evaluate("() => window.switchView('profile')")
            page.wait_for_timeout(400)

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

            # Пример нужен и после «Показать результат»: гость ещё решает,
            # регистрироваться ли, и сравнение своего расчёта с примером
            # ему на пользу. Пропадает он только после регистрации.
            page.evaluate("() => window.switchView('portrait')")
            page.wait_for_timeout(300)
            check(page.locator("#portraitTeaser").is_visible(),
                  "после расчёта пример на «Портрете» остаётся у гостя")
            page.evaluate("() => window.switchView('profile')")
            page.wait_for_timeout(300)

            # 3. Регистрация из плашки: форма открывается, имя подставлено.
            page.click("#guestRegister")
            page.wait_for_selector("#authGate:not(.hidden)", timeout=8000)
            check(page.locator("#authGate").is_visible(), "открылось окно регистрации")
            check(page.input_value("#authName") == "Гость Проверка",
                  "имя из анкеты подставлено в форму регистрации")

            # Окно можно закрыть крестиком — вернуться к анкете, ничего
            # не заполняя. Раньше выхода из него не было вовсе.
            check(page.locator("#authClose").is_visible(),
                  "в окне регистрации есть крестик")
            page.click("#authClose")
            page.wait_for_timeout(300)
            check(page.locator("#authGate").is_hidden(),
                  "крестик закрывает окно регистрации")
            check(page.locator(".guestSave").is_visible(),
                  "после закрытия гость снова на своём результате")

            page.click("#guestRegister")
            page.wait_for_selector("#authGate:not(.hidden)", timeout=8000)
            page.fill("#authEmail", "gost@example.test")
            page.fill("#authPassword", "kl-Test-2026")
            page.fill("#authConfirm", "kl-Test-2026")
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

            # Примеры — только для гостя: у зарегистрированного свои данные.
            page.evaluate("() => window.switchView('portrait')")
            page.wait_for_timeout(300)
            check(page.locator("#portraitTeaser").is_hidden(),
                  "после регистрации пример на «Портрете» скрыт")
            page.evaluate("() => window.switchView('professions')")
            page.wait_for_timeout(300)
            check(page.locator("#profTeaser").is_hidden(),
                  "после регистрации пример на «Профессиях» скрыт")
            page.evaluate("() => window.switchView('profile')")
            page.wait_for_timeout(300)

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
