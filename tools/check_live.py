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
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    pg.goto(BASE, wait_until="networkidle", timeout=60000)
    pg.wait_for_timeout(2000)

    # 1. Гость видит пример вместо пустой вкладки.
    pg.evaluate("() => window.switchView('portrait')")
    pg.wait_for_timeout(1200)
    check(pg.locator("#portraitTeaser").is_visible(),
          "гостю на «Портрете» показан пример")
    check(pg.eval_on_selector("#portraitTeaser img",
                              "el => el.complete && el.naturalWidth > 0"),
          "картинка примера загрузилась")

    # 2. Космос открыт без анкеты.
    pg.evaluate("() => window.switchView('cosmos')")
    pg.wait_for_timeout(7000)
    check(pg.locator("#cosmosLoading").evaluate("el => el.style.display") == "none",
          "космос открылся гостю")
    check(pg.locator("#czDateBirth").is_hidden(),
          "у гостя нет кнопки «К рождению»")
    pg.screenshot(path=f"{SHOT}/live-cosmos.png")

    # 3. Регистрация: крестик и блок родителя по возрасту.
    pg.evaluate("() => window.switchView('profile')")
    pg.wait_for_timeout(400)
    # Гость ещё не заполнял анкету, поэтому кнопки «зарегистрироваться»
    # в плашке нет. Открываем окно через «У меня есть аккаунт» и
    # переключаем его в режим регистрации — форма та же самая.
    pg.evaluate("() => { const b=document.querySelector('#guestLogin');"
                " if (b) b.click(); }")
    pg.wait_for_timeout(800)
    if pg.locator("#authGate").is_visible():
        pg.click("#authSwitch")
        pg.wait_for_timeout(500)
        check(pg.locator("#authClose").is_visible(), "в блоке регистрации есть «к анкете»")
        # Поле даты переехало в карточку регистрации: на живом сайте, который
        # ещё не обновлён, оно осталось в анкете. Берём то, что есть.
        birth_sel = "#authBirth" if pg.locator("#authBirth").count() else "#birthDate"
        pg.fill(birth_sel, "2016-04-18")
        pg.wait_for_timeout(500)
        check(pg.locator("#parentBlock").is_visible(),
              "младше 14 показан блок согласия родителя")
        check("мне нет 14" not in pg.inner_text("#authGate"),
              "старой галочки «мне нет 14 лет» больше нет")

        # Пароль короче 8 символов: сообщение своё (не браузерная подсказка)
        # и кнопка «Создать аккаунт» остаётся на виду. Раньше красная строка
        # добавляла высоту, подвал уезжал за край карточки, и после
        # исправления пароля нажать было нечего.
        pg.fill("#authEmail", "proverka-live@example.test")
        pg.fill("#authPassword", "123")
        # Поле повтора пароля есть только в новых версиях: на живом сайте,
        # который ещё не обновлён, его нет. Заполняем, если оно есть.
        if pg.locator("#authConfirm").count():
            pg.fill("#authConfirm", "123")
        pg.evaluate("() => document.querySelector('#authSubmit').click()")
        pg.wait_for_timeout(600)
        check(pg.locator("#authError").is_visible(), "короткий пароль объяснён")
        box = pg.eval_on_selector("#authSubmit", """el => {
          const r = el.getBoundingClientRect();
          const card = el.closest('.authCard').getBoundingClientRect();
          return {top: r.top, bottom: r.bottom, cardBottom: card.bottom,
                  h: window.innerHeight};
        }""")
        check(box["bottom"] <= box["cardBottom"] + 1 and box["bottom"] <= box["h"],
              "кнопка «Создать аккаунт» видна вместе с ошибкой", str(box))

        # Будущая дата не должна приниматься: раньше так создавался аккаунт
        # «Маша 2026 года рождения».
        year = date.today().year + 1
        pg.fill(birth_sel, f"{year}-01-01")
        pg.wait_for_timeout(500)
        check(not pg.locator("#parentBlock").is_visible(),
              "будущая дата не считается школьным возрастом")
        pg.screenshot(path=f"{SHOT}/live-parent.png")
        pg.click("#authClose")
        pg.wait_for_timeout(500)
        check(pg.locator("#authGate").is_hidden(), "крестик закрывает окно")
    else:
        check(False, "окно регистрации открылось")

    check(not errs, "ошибок в консоли нет", str(errs[:3]))
    b.close()

print()
print("ПРОВАЛОВ:" if fails else "все проверки пройдены")
for f in fails:
    print("  -", f)
raise SystemExit(1 if fails else 0)
