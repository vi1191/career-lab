r"""Проверка живого сайта: что видит посетитель снаружи.

Локальные проверки проходят на копии кода, а до посетителя доходит то,
что реально лежит на сервере. Именно так однажды вышло: код обновлён и
протестирован, а сайт показывал старый — потому что install.sh копирует
файлы ИЗ СВОЕЙ папки, и запускать его надо из свежего клона, а не из
/opt/careerlab.

Запуск:  .venv\Scripts\python.exe tools/check_live.py [https://адрес]
"""
import sys
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://kariernayalab.ru"
SHOT = str(Path(__file__).resolve().parent / "shots")

fails = []


def check(ok, name, detail=""):
    print(("  ok   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not ok:
        fails.append(name)


with sync_playwright() as p:
    b = p.chromium.launch(args=["--disable-gpu"])
    ctx = b.new_context(viewport={"width": 1400, "height": 950},
                        bypass_csp=True)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    # 400 от предпросмотра с будущей датой — намеренная проверка валидации,
    # а не сбой: браузер всё равно пишет об этом в консоль.
    pg.on("console", lambda m: errs.append(m.text)
          if m.type == "error" and "400" not in m.text else None)

    pg.goto(BASE, wait_until="networkidle", timeout=60000)
    pg.wait_for_timeout(2000)

    # 1. Космос открыт без анкеты.
    pg.evaluate("() => window.switchView('cosmos')")
    pg.wait_for_timeout(7000)
    check(pg.locator("#cosmosLoading").evaluate("el => el.style.display") == "none",
          "космос открылся гостю")
    check(pg.locator("#czDateBirth").is_hidden(),
          "у гостя нет кнопки «К рождению»")
    pg.screenshot(path=f"{SHOT}/live-cosmos.png")

    # 2. Регистрация с гостевого экрана: данные рождения → профиль → форма
    #    регистрации. Отдельного окна регистрации у гостя больше нет — форма
    #    живёт прямо на экране, как в прототипе.
    pg.evaluate("() => window.switchView('profile')")
    pg.wait_for_timeout(400)
    check(pg.locator("#guestBirthForm").is_visible(),
          "гостю показана форма данных рождения")

    # Дата 2016 — школьный возраст. Саму регистрацию не завершаем: на
    # живом сайте аккаунт не нужен, а валидацию проверяем на неполной форме.
    pg.fill("#guestName", "Проверка Живого")
    pg.fill("#guestDate", "2016-04-18")
    pg.fill("#guestTime", "10:30")
    pg.fill("#guestCity", "Москва")
    pg.click("#guestShowProfileBtn")
    pg.wait_for_selector("#guestResultBlock:not([hidden])", timeout=60000)
    check(pg.locator("#guestRegEmail").is_visible(),
          "после профиля видна форма регистрации")
    screen = pg.inner_text(".guestScreen")
    check("Младше 14" in screen,
          "про почту родителя для младше 14 напомнено")
    check("мне нет 14" not in screen,
          "старой галочки «мне нет 14 лет» больше нет")

    # Пароль короче 8 символов: сообщение своё (тост, не браузерная
    # подсказка), и кнопка «Создать аккаунт» остаётся на виду и остаётся
    # нажимабельной — иначе после исправления пароля нажать было бы нечего.
    pg.fill("#guestRegEmail", "proverka-live@example.test")
    pg.fill("#guestRegPass", "123")
    pg.check("#guestRegConsent")
    pg.click("#guestRegBtn")
    pg.wait_for_timeout(600)
    check(pg.locator("#toast:not([hidden])").is_visible(),
          "короткий пароль объяснён")
    check("короче 8" in pg.inner_text("#toast"),
          "сообщение — про длину пароля", pg.inner_text("#toast"))
    check(pg.locator("#guestRegBtn").is_visible()
          and pg.eval_on_selector("#guestRegBtn", "el => !el.disabled"),
          "кнопка «Создать аккаунт» видна вместе с ошибкой")

    # Будущая дата не должна приниматься: раньше так создавался аккаунт
    # «Маша 2026 года рождения». Сервер отклоняет год больше текущего —
    # профиль не показывается, причина названа.
    year = date.today().year + 1
    pg.reload(wait_until="networkidle")
    pg.wait_for_timeout(800)
    pg.fill("#guestDate", f"{year}-01-01")
    pg.click("#guestShowProfileBtn")
    pg.wait_for_timeout(2000)
    check(pg.locator("#guestResultBlock").is_hidden(),
          "будущая дата профиль не открывает")
    toast_shown = pg.locator("#toast:not([hidden])").is_visible()
    toast_text = pg.inner_text("#toast") if toast_shown else ""
    check(toast_shown and "недостоверно" in toast_text,
          "сервер объяснил причину", toast_text)
    pg.screenshot(path=f"{SHOT}/live-future-date.png")

    check(not errs, "ошибок в консоли нет", str(errs[:3]))
    b.close()

print()
print("ПРОВАЛОВ:" if fails else "все проверки пройдены")
for f in fails:
    print("  -", f)
raise SystemExit(1 if fails else 0)
