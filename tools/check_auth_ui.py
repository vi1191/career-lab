"""Сквозная проверка входа через браузер: экран входа, регистрация, выход.

Зачем отдельно от check_auth.py: тот проверяет сервер, а здесь важно, что
человек действительно видит форму, а не пустую страницу.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_auth_ui.py
"""
from __future__ import annotations

import os
import shutil
import socket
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

FAILED: list[str] = []


def check(cond: bool, msg: str):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_ui_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    log_path = os.path.join(data_dir, "server.log")
    log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen([py, os.path.join(ROOT, "app.py"), "--no-browser"],
                            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(80):
        try:
            urllib.request.urlopen(BASE + "/api/auth/me", timeout=2).read()
            return proc, data_dir
        except urllib.error.HTTPError:
            return proc, data_dir
        except OSError:
            time.sleep(0.25)
    proc.terminate()
    print(open(log_path, encoding="utf-8").read()[-2000:])
    raise RuntimeError("сервер не поднялся")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    proc, data_dir = start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=["--disable-gpu", "--no-sandbox"])
            page = browser.new_page(bypass_csp=True, viewport={"width": 1280, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" else None)

            print("=" * 60)
            print("  экран входа в браузере")
            print("=" * 60)

            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_timeout(1200)

            # Гость сначала видит приглашение заполнить анкету, а не экран
            # входа: иначе человек не понимает, что получит, и уходит.
            check(not page.is_visible("#authGate"),
                  "гостю не показывают экран входа сразу")
            check(page.is_visible(".guestCard"),
                  "гостю показано «Сначала ваши данные»")

            page.click("#guestLogin")
            page.wait_for_timeout(400)
            check(page.is_visible("#authGate"), "по кнопке открывается вход")
            check(page.inner_text("#authTitle").strip() == "Вход",
                  "заголовок «Вход»")
            check(not page.is_visible("#authNameRow"),
                  "поле имени скрыто во входе")

            page.click("#authSwitch")
            check(page.is_visible("#authNameRow"),
                  "в режиме регистрации появилось поле имени")
            check(page.inner_text("#authSubmit").strip() == "Создать аккаунт",
                  "кнопка сменилась на «Создать аккаунт»")
            check(not page.is_visible("#parentBlock"),
                  "без даты рождения блок родителя не показывается")

            # Дата рождения обязательна: по ней подбираются тесты, и с этого
            # момента она зафиксирована в аккаунте. Поле — в карточке
            # регистрации: анкета на это время скрыта (вход не окном поверх).
            page.fill("#authBirth", "1990-04-18")
            page.wait_for_timeout(200)
            check(not page.is_visible("#parentBlock"),
                  "взрослому блок родителя не показывается")
            page.fill("#authBirth", "2016-04-18")
            page.wait_for_timeout(200)
            check(page.is_visible("#parentBlock"),
                  "младше 14 блок родителя показывается сам")
            why = page.inner_text("#parentWhy")
            check("законный представитель" in why and "школьный тариф" in why,
                  "в блоке объяснено, почему он появился")
            # 14 и старше: согласие человек даёт сам (ч. 6 ст. 9 152-ФЗ),
            # блок родителя не показывается.
            page.fill("#authBirth", "2011-04-18")
            page.wait_for_timeout(200)
            check(not page.is_visible("#parentBlock"),
                  "15-летнему блок родителя не показывается: согласие он даёт сам")
            page.fill("#authBirth", "1990-04-18")
            page.wait_for_timeout(200)

            page.fill("#authEmail", "ui@test.ru")
            page.fill("#authName", "Проверка")
            page.fill("#authPassword", "koroleva-2026")
            check(page.is_visible("#authConfirm"),
                  "при регистрации видно поле «Повторите пароль»")
            # Опечатка в повторе ловится до отправки: иначе человек узнал бы
            # о ней только на первом входе, когда пароль уже не восстановить.
            page.fill("#authConfirm", "koroleva-2027")
            page.click("#authSubmit")
            page.wait_for_timeout(300)
            check("не совпадают" in page.inner_text("#authError"),
                  "несовпадение паролей объяснено")
            page.fill("#authConfirm", "koroleva-2026")
            # Без согласия на обработку данных сервер регистрацию не делает.
            page.check("#consentData")
            page.click("#authSubmit")
            page.wait_for_timeout(1800)

            check(not page.is_visible("#authGate"),
                  "после регистрации экран входа убран")
            check(page.is_visible("#account"), "в шапке появился аккаунт")
            check("ui@test.ru" in page.inner_text("#accountEmail"),
                  "в шапке видна почта")

            # Первый аккаунт — владелец: у него есть «Пульс» и «Консоль»,
            # а панель показывает реальные цифры, не заглушку.
            check(page.is_visible("#liveBtn"),
                  "владельцу видна кнопка «Пульс»")
            check(page.is_visible("#adminLink"),
                  "владельцу видна ссылка на консоль")
            page.click("#liveBtn")
            page.wait_for_timeout(1500)
            check(page.is_visible("#livePanel"),
                  "панель владельца открылась поверх страницы")
            today = page.inner_text("#liveToday")
            server = page.inner_text("#liveServer")
            check("человек" in today and "аккаунтов всего" in today,
                  "в панели есть счётчики дня")
            check("тариф" in server and "оплата до" in server,
                  "в панели есть тариф и дата оплаты")
            # «Загрузка 1 мин» на Windows бывает прочерком — там нет loadavg.
            # Проверяем то, что есть на любой системе.
            check("ГБ" in server or "МБ" in server or "КБ" in server,
                  "в панели есть размеры диска и базы, а не прочерки")
            check("%" in server, "проценты памяти и диска посчитаны")

            # На телефоне панель встаёт на всю ширину и не растягивает
            # страницу вбок: иначе её пришлось бы сдвигать пальцем.
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(600)
            width = page.evaluate("document.documentElement.scrollWidth")
            check(width <= 390, f"на телефоне страница не шире экрана ({width} px)")
            check(page.is_visible("#livePanel"), "на телефоне панель по-прежнему видна")
            page.set_viewport_size({"width": 1280, "height": 900})
            page.wait_for_timeout(400)

            page.click("#liveClose")
            page.wait_for_timeout(400)
            check(not page.is_visible("#livePanel"), "панель закрывается")

            # Создаём анкету через обычную форму. Дата уже стоит в аккаунте,
            # поэтому поле только для чтения — менять её нельзя.
            page.fill('#form input[name="name"]', "Тестовый Человек")
            check(page.eval_on_selector('#form input[name="date"]',
                                        "el => el.readOnly"),
                  "дата рождения в анкете только для чтения")
            page.fill('#form input[name="time"]', "10:30")
            page.fill("#city", "Москва")
            page.click('#form button[type="submit"]')
            page.wait_for_timeout(2500)

            names = page.eval_on_selector_all(
                "#who option", "els => els.map(e => e.textContent.trim())")
            check(any("Тестовый" in n for n in names),
                  f"новая анкета появилась в списке ({names})")
            # После сохранения анкета не редактируется: кнопка «Сохранить
            # профиль» спрятана, поля закрыты. Плашки и кнопки «Новая анкета»
            # рядом с формой нет — следующий человек добавляется из «Семьи».
            check(page.locator("#profileSubmit").is_hidden(),
                  "после сохранения кнопка «Сохранить профиль» скрыта")
            check(page.eval_on_selector('#form input[name="name"]',
                                        "el => el.disabled"),
                  "после сохранения поля анкеты заблокированы")
            check(page.locator("#formLockedNote").count() == 0,
                  "плашки «Анкета сохранена» в профиле нет")
            check(not page.is_visible("#newProfileBtn"),
                  "в профиле нет кнопки «Новая анкета»")
            # Попытка перезаписать ту же анкету сервером (тот же id) — отказ.
            # Через page.request, а не fetch из страницы: намеренный 403 не
            # должен выглядеть ошибкой в консоли браузера.
            body = page.evaluate("""() => {
                const f = document.querySelector('#form').elements;
                return {
                    name: f.name.value, date: f.date.value,
                    time: f.time.value || '', place: f.place.value || '',
                    lat: parseFloat(f.lat.value) || 0,
                    lon: parseFloat(f.lon.value) || 0,
                    utc: parseInt(f.utc.value, 10) || 0,
                    gender: f.gender.value || null,
                };
            }""")
            status = page.request.post(BASE + "/api/profiles", data=body).status
            check(status == 403,
                  f"перезапись сохранённой анкеты отклонена сервером ({status})")
            # «Добавить человека» живёт в разделе «Семья»: открывает пустую
            # форму для следующего человека и переключает на «Профиль».
            page.click('.tab[data-view="people"]')
            page.wait_for_timeout(300)
            check(page.is_visible("#newProfileBtn"),
                  "в разделе «Семья» видна кнопка «Добавить человека»")
            page.click("#newProfileBtn")
            page.wait_for_timeout(300)
            check(page.locator("#profileSubmit").is_visible(),
                  "«Добавить человека» возвращает кнопку сохранения")
            check(page.eval_on_selector('#form input[name="name"]',
                                        "el => !el.disabled"),
                  "«Добавить человека» разблокирует поля")
            check(page.input_value('#form input[name="name"]') == "",
                  "«Добавить человека» очищает форму")

            # Выход возвращает к приглашению заполнить анкету.
            page.click("#logoutBtn")
            page.wait_for_timeout(1800)
            check(page.is_visible(".guestCard"),
                  "после выхода снова «Сначала ваши данные»")
            check(not page.is_visible("#authGate"),
                  "после выхода экран входа сам не открывается")

            check(not errors, f"ошибок в консоли нет ({errors[:3]})")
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
