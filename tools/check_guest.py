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

            # 1. Окна входа при первом заходе нет, вместо него — приглашение
            #    заполнить анкету.
            gate = page.locator("#authGate")
            check(gate.is_hidden(), "при первом заходе окно входа не открывается")
            check(page.locator(".guestCard").is_visible(),
                  "вместо входа — карточка «Сначала ваши данные»")
            submit_text = page.locator("#form button.primary").inner_text()
            check("Показать результат" in submit_text,
                  f"кнопка формы говорит «{submit_text}»")
            # «У меня есть аккаунт» — в форме под «Показать результат»,
            # а не отдельной карточкой справа.
            check(page.locator("#form #guestLogin").is_visible(),
                  "«У меня есть аккаунт» видна в форме")
            top_submit = page.eval_on_selector(
                "#profileSubmit", "el => el.getBoundingClientRect().top")
            top_login = page.eval_on_selector(
                "#guestLogin", "el => el.getBoundingClientRect().top")
            check(top_login > top_submit,
                  "«У меня есть аккаунт» стоит под «Показать результат»")
            check(page.locator("#shareBtn").is_visible(),
                  "в шапке есть кнопка «Поделиться»")

            # Вкладка «Тарифы»: выбор карточкой и одна кнопка оплаты.
            # Кнопку «Тарифы» в шапке убрали — тарифы живут на вкладке,
            # а блок в левой колонке открывается только на экране блокировки.
            page.click('.tab[data-view="plans"]')
            page.wait_for_timeout(800)
            cards = page.locator("#plansViewPick .planPickItem")
            check(cards.count() >= 2,
                  f"на вкладке «Тарифы» есть карточки ({cards.count()})")
            # Школьный тариф виден всем, но без школьного возраста его
            # выбрать нельзя: карточка с пометкой «только до 18 лет».
            school_card = page.locator(
                '#plansViewPick .planPickItem[data-plan="school"]')
            check(school_card.count() == 1 and school_card.is_disabled(),
                  "школьный тариф виден, но взрослому не выбирается")
            check("до 18" in school_card.inner_text().lower(),
                  "у школьного тарифа пометка «только до 18 лет»")
            check(page.locator("#plansViewPick .planPickItem.on").count() == 1,
                  "по умолчанию выбран ровно один тариф")
            first_pay = page.locator("#plansViewPay").inner_text()
            check("₽" in first_pay or "бесплатно" in first_pay.lower(),
                  f"кнопка оплаты подписана ценой ({first_pay!r})")
            page.locator("#plansViewPick .planPickItem",
                         has_text="Семейный").click()
            page.wait_for_timeout(250)
            # Сравниваем по data-plan: подпись карточки выводится капсом
            # через CSS, и text-transform меняет видимый текст.
            picked = page.eval_on_selector(
                "#plansViewPick .planPickItem.on", "el => el.dataset.plan")
            check(picked == "family",
                  f"нажатие на карточку выбирает тариф ({picked})")
            pay_text = page.locator("#plansViewPay").inner_text()
            check("₽" in pay_text,
                  f"подпись кнопки следует за выбором ({pay_text!r})")
            (ROOT / "tools" / "shots").mkdir(exist_ok=True)
            page.screenshot(path=str(ROOT / "tools" / "shots" / "plans.png"))
            page.evaluate("() => window.switchView('profile')")
            page.wait_for_timeout(300)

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

            # 2. Заполняем анкету и смотрим предпросмотр. Возраст — школьный:
            # после кода школьный тариф открывается сам, и анкета сохраняется.
            # Взрослому доступ откроется только после оплаты, и проверка
            # «анкета на месте» ждала бы денег, а не кода.
            page.fill('#form input[name="name"]', "Гость Проверка")
            page.fill('#form input[name="date"]', "2011-07-09")
            page.fill('#form input[name="time"]', "09:15")
            page.fill("#city", "Москва")
            page.click("#profileSubmit")
            page.wait_for_selector("#guestRegisterInline", timeout=60000)

            check(page.locator("#guestRegisterInline").is_visible(),
                  "после расчёта появилось «данные верны — зарегистрироваться»")
            check("зарегистрироваться" in page.locator("#guestRegisterInline").inner_text(),
                  "кнопка зовёт зарегистрироваться")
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
            page.click("#guestRegisterInline")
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
            check(page.locator("#guestRegisterInline").is_visible(),
                  "после закрытия гость снова на своём результате")

            page.click("#guestRegisterInline")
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

            # 4. После регистрации анкета ещё не видна: 14+ подтверждает
            #    почту кодом, и до кода доступ закрыт. Это и есть проверка
            #    «сначала код — потом доступ», а не пустая форма.
            check(page.locator("#authGate").is_hidden(),
                  "карточка регистрации закрылась")
            check(page.locator("#blockedScreen").is_visible(),
                  "до кода показана карточка «доступ закрыт»")
            check("почт" in page.inner_text("#blockedTitle").lower(),
                  "причина названа: подтвердите почту")
            check(page.locator("#parentNote").is_visible(),
                  "поле кода показано в левой колонке")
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
            check(page.locator("#blockedScreen").is_hidden(),
                  "после кода карточка «доступ закрыт» скрыта")
            check(page.locator(".guestCard").count() == 0,
                  "карточка гостя больше не показывается")
            saved = page.locator("#saved").inner_text()
            check("профиль" in saved or "сохранено" in saved,
                  f"анкета открылась после кода ({saved!r})")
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
