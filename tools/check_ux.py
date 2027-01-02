"""Понятность интерфейса: подсказки, описания, навигация портрета.

Зачем. Три места, где человек спотыкается молча:
  * цифра в кружке на вкладке «Профиль» — что она значит, было видно
    только из глоссария, а подсказка на кольце не работала вовсе:
    `state.glossary` лежал пустым объектом, и `if (!state.glossary)`
    никогда не срабатывал;
  * вкладка «Тесты» рассказывала, сколько в наборах утверждений, но не
    зачем их проходить и что это даст;
  * на телефоне не было видно, что групп портрета больше, чем влезает
    в навигацию.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_ux.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _harness import Server, call, check, set_base, summary  # noqa: E402
from core.professions import count_phrase  # noqa: E402


def main() -> int:
    # Локальный режим: аккаунты не нужны, проверяем только вёрстку.
    with Server("ux", multiuser=False) as srv:
        set_base(srv.base)
        code, prof, _ = call("/api/profiles", {
            "name": "Подсказки", "date": "1991-04-11", "time": "12:00",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3})
        pid = (prof or {}).get("id")
        check(code == 200 and pid, f"анкета создана (код {code})")
        if not pid:
            return summary("понятность интерфейса")

        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 900},
                                      locale="ru-RU")
            ctx.add_init_script(
                "localStorage.setItem('careerlab.profile', %s);"
                % json.dumps(pid))
            page = ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            # --------------------------------------- цифра в кружке
            page.goto(srv.base + "/?show=profile", wait_until="networkidle")
            page.wait_for_selector(".gauge-ring", timeout=20000)
            ring = page.eval_on_selector(
                ".gauge-ring", "el => ({tip: el.dataset.tip || '',"
                " h: el.dataset.tipH || ''})")
            check(len(ring["tip"]) > 40,
                  f"у цифры есть описание ({ring['tip'][:40]}…)")
            check(ring["h"] == "Согласованность слоёв",
                  f"заголовок подсказки называет цифру ({ring['h']})")
            page.hover(".gauge-ring")
            page.wait_for_selector("#tip.on", timeout=5000)
            shown = page.inner_text("#tip")
            check("одна и то же" in shown or "расходятся" in shown,
                  "при наведении описание действительно показывается")
            page.mouse.move(5, 5)
            page.wait_for_timeout(200)

            # Кнопка «Добавить человека» — компактная: во всю ширину блока
            # она читалась как главное действие вкладки «Семья» и спорила
            # с приглашением ребёнка. Вкладка в локальном режиме скрыта,
            # поэтому показываем её только чтобы измерить вёрстку.
            nb = page.evaluate("""() => {
                const v = document.getElementById('view-people');
                const was = v.className;
                v.className = 'view';
                const el = document.getElementById('newProfileBtn');
                const r = el.getBoundingClientRect();
                const out = {w: r.width, full: el.parentElement.clientWidth};
                v.className = was;
                return out;
            }""")
            check(nb["w"] < nb["full"] * 0.6,
                  f"«Добавить человека» не на всю ширину "
                  f"({nb['w']:.0f} из {nb['full']})")

            # --------------------------------------- вкладка «Тесты» удалена
            # Прохождение переехало во вкладку «Портрет»: вкладки «Тесты»
            # больше нет, старая ссылка ?show=tests не должна ничего ломать.
            page.goto(srv.base + "/?show=tests", wait_until="networkidle")
            page.wait_for_timeout(800)
            check(page.locator(".tab[data-view=tests]").count() == 0,
                  "вкладки «Тесты» нет")
            check(page.locator("#view-tests").count() == 0,
                  "экрана «Тесты» нет")
            check(page.locator("#view-profile:not(.hidden)").count() == 1,
                  "старая ссылка ?show=tests не оставляет пустой экран")

            # --------------------------------------- портрет: разметка
            # На широком экране (1280px) портрет — один поток: первый экран
            # (имя, три качества, кольцо), блок тестов, 12 качеств, разделы
            # с «осью», «Темп и сила» и выгрузка.
            page.goto(srv.base + "/?show=portrait", wait_until="networkidle")
            page.wait_for_selector("#portraitBody .ptDeck", timeout=20000)
            page.wait_for_selector("#portraitBody .ptSec", timeout=20000)
            # Сервер сам вкладывает в абзацы <b> и <span class='ptScore'>.
            # Если клиент начнёт экранировать абзацы целиком, теги проступят
            # в текст — это видно по буквальному «<b>» в панели.
            body = page.inner_text("#portraitBody")
            check("<b>" not in body and "<span" not in body,
                  "разметка портрета не проступает текстом")
            check(page.locator("#portraitBody b").count() > 0,
                  "жирные акценты в абзацах отрисованы как разметка")
            # Окно «Что из этого про тебя?» убрано по решению владельца.
            check(page.locator("#portraitBody .ptCheck").count() == 0,
                  "окна «Что из этого про тебя» в портрете нет")
            # Первый экран и блоки прототипа на месте.
            check(page.locator("#portraitBody .ptDeckAxis").count() == 3,
                  "три главных качества — каждая в своей рамке")
            check(page.locator("#portraitBody .ptTestRow").count() >= 1,
                  "блок тестов с рабочими строками на месте")
            check(page.locator("#portraitBody .ptQAxis").count() == 12,
                  "12 качеств в рамке")
            check(page.locator("#portraitBody .ptSec").count() >= 4,
                  "разделы идут «осью» без рамок")

            # --------------------------------------- телефон: та же раскладка
            # Портрет идёт одним потоком на всех экранах: кнопок оглавления
            # нет вовсе (решение владельца), на телефоне все группы видны
            # сразу и ничего не прячется.
            page.set_viewport_size({"width": 380, "height": 780})
            page.goto(srv.base + "/?show=portrait", wait_until="networkidle")
            page.wait_for_selector("#portraitBody .ptSec", timeout=20000)
            page.wait_for_timeout(300)
            check(page.locator("#ptPanel").count() == 0,
                  "на телефоне нет переключения контента: портрет один поток")
            check(page.locator(".ptNav").count() == 0
                  and page.locator(".ptTab").count() == 0,
                  "кнопок оглавления в портрете нет: только поток")
            check(page.locator("#portraitBody .ptSec").count() >= 2,
                  "на телефоне все разделы видны сразу")
            check(page.locator("#portraitBody .ptBlockHead").count() >= 2,
                  "блоки подписаны заголовками внутри потока")
            # Поток листается: прокрутка страницы к концу портрета работает
            # без кнопок — это и есть замена оглавлению.
            y0 = page.evaluate("window.scrollY")
            page.evaluate("window.scrollBy(0, 1200)")
            page.wait_for_timeout(300)
            check(page.evaluate("window.scrollY") != y0,
                  "портрет листается прокруткой")
            # «Откуда это» и дисклеймер — в самом конце, а не отдельной группой.
            page.locator("details.portraitDetails > summary").click()
            tail = page.inner_text("#portraitBody")
            check("Где данные расходятся" in tail and "Как это посчитано" in tail,
                  "разбор расхождений перенесён под стрелку «Откуда это»")
            check("Это не медицинский диагноз" in tail,
                  "дисклеймер на месте")
            # На телефоне ничего не растягивает страницу вбок.
            wide = page.evaluate(
                "() => document.documentElement.scrollWidth"
                " - document.documentElement.clientWidth")
            check(wide <= 1,
                  f"на телефоне портрет не растягивает страницу ({wide} px)")

            # --------------------------------------- тесты внутри портрета
            # Без тестов блок честно говорит об этом; с тестами — кнопки
            # «Результат» и «Заново», список качеств показывает сдвиги.
            # Сервер скорит сам: в POST уходят сырые ответы, не оценки.
            check(page.locator("#portraitToggle").count() == 0,
                  "переключателя режима портрета нет")
            from core import tests as testbank
            bank = testbank.bank()
            stored = {
                "bigfive": [3] * len(bank["bigfive"]["items"]),
                "riasec": [4] * len(bank["riasec"]["items"]),
                "learning": {"answers": [i % 4 for i in range(len(bank["learning"]["items"]))],
                             "seconds": 120.0},
            }
            code, saved, _ = call(f"/api/profiles/{pid}/tests", stored)
            check(code == 200, f"тесты сохранены (код {code})")
            page.set_viewport_size({"width": 1280, "height": 900})
            page.goto(srv.base + "/?show=portrait", wait_until="networkidle")
            page.wait_for_selector("#portraitBody .ptTestRow.done", timeout=20000)
            page.wait_for_timeout(300)
            check(page.locator("#portraitBody .ptTestRow.done").count() == 3,
                  "пройденные тесты помечены в блоке")
            check(page.locator("#portraitBody [data-retest]").count() >= 1,
                  "у пройденного теста есть кнопка «Заново»")
            # Кнопка «Результат» открывает расшифровку сервера в рамке.
            page.locator("#portraitBody .ptTestRow.done [data-open]").first.click()
            page.wait_for_selector("#ptRunner .ptDecVerdict", timeout=10000)
            check(page.locator("#ptRunner .ptDecRow").count() >= 1,
                  "расшифровка теста показывается в рамке")
            # Кнопки выгрузки — три цветные, внизу портрета.
            check(page.locator("#ptExpBrief").count() == 1
                  and page.locator("#ptExpFull").count() == 1
                  and page.locator("#ptExpTests").count() == 1,
                  "три кнопки выгрузки на месте")

            # --------------------------------------- страница «как выбрать профессию»
            # Отдельная страница, а не вкладка: человек приходит из поиска с
            # вопросом «как выбрать профессию» и не должен разбираться в
            # приложении. Заголовки — поисковые, поэтому они и проверяются.
            page.goto(srv.base + "/kuda", wait_until="networkidle")
            check(page.locator("h1").inner_text()
                  == "Как выбрать профессию: какая профессия подходит именно вам",
                  "страница /kuda открывается с поисковым заголовком")
            for word in ("Какая профессия мне подходит",
                         "Как определиться с профессией",
                         "Частые вопросы", "Честно про числа"):
                check(page.locator(f"h2:has-text('{word}')").count() == 1,
                      f"на странице есть раздел «{word}»")
            # Кнопки шагов ведут в приложение: страница обещает действие, а не текст.
            steps = page.locator(".priceGrid .priceBtn")
            check(steps.count() == 3, f"три шага на месте (получено {steps.count()})")
            for i in range(steps.count()):
                href = steps.nth(i).get_attribute("href")
                check(href == "/", f"шаг {i + 1} ведёт в приложение ({href})")
            # Вопросы: 16 аккордеонов в 4 группах и разметка FAQPage для выдачи.
            check(page.locator(".faq details").count() == 16,
                  "16 вопросов на месте")
            check(page.locator(".faqGrp").count() == 4,
                  "вопросы разбиты на 4 группы")
            ld = page.locator('script[type="application/ld+json"]').first
            body = ld.inner_text() if ld.count() else ""
            check('"@type": "FAQPage"' in body, "есть разметка FAQPage")
            check(body.count('"@type": "Question"') == 16,
                  "в разметке FAQPage столько же вопросов, сколько на странице")
            check(page.locator('link[rel="canonical"]').count() == 1,
                  "у страницы есть canonical")
            check(page.locator('meta[property="og:title"]').count() == 1,
                  "у страницы есть превью для мессенджеров")
            check(page.locator("script[src*='faq.js']").count() == 1,
                  "аккордеон подключён файлом, а не inline-скриптом (CSP)")
            check(page.locator(".siteFoot").inner_text().strip() != "",
                  "на странице есть подвал с реквизитами")
            # Ссылка на таблицу арканов живёт и на самой странице /kuda.
            check(page.locator('a[href="/matrica-professii"]').count() >= 1,
                  "со страницы /kuda есть ссылка на таблицу арканов")

            # --------------------------------------- страница «матрица судьбы и профессия»
            # Вторая поисковая страница: запрос «матрица судьбы профессия» (~1000/мес),
            # конкуренты — эзотерические сайты. Заголовок и таблица проверяются
            # текстом, чтобы правка не потеряла смысл.
            page.goto(srv.base + "/matrica-professii", wait_until="networkidle")
            check(page.locator("h1").inner_text()
                  == "Матрица судьбы и профессия: какая подходит по аркану",
                  "страница /matrica-professii открывается с поисковым заголовком")
            rows = page.locator(".arcTable tbody tr")
            check(rows.count() == 22,
                  f"в таблице 22 аркана (получено {rows.count()})")
            check(page.locator(".arcTable tbody tr[data-n='1']").count() == 1
                  and page.locator(".arcTable tbody tr[data-n='22']").count() == 1,
                  "нумерация арканов с 1 по 22 на месте")
            check(page.locator(".legal a.priceBtn[href^='/']").count() >= 1,
                  "со страницы есть ссылка в приложение")
            check(page.locator('link[rel="canonical"]').count() == 1,
                  "у страницы про арканы есть canonical")
            check(page.locator('meta[property="og:title"]').count() == 1,
                  "у страницы про арканы есть превью для мессенджеров")
            ld2 = page.locator('script[type="application/ld+json"]').first
            body2 = ld2.inner_text() if ld2.count() else ""
            check('"@type": "FAQPage"' in body2, "есть разметка FAQPage")
            # Вопросы в разметке обязаны совпадать с видимыми <summary>:
            # расхождение — обман сниппета.
            names = [s.strip() for s in
                     page.locator(".faq details summary").all_inner_texts()]
            try:
                qs = [q["name"] for q in json.loads(body2)["mainEntity"]]
            except (ValueError, KeyError):
                qs = []
            check(qs == names and len(names) == 5,
                  "вопросы FAQPage совпадают с видимыми вопросами")
            check(page.locator(".siteFoot").inner_text().strip() != "",
                  "на странице про арканы есть подвал с реквизитами")
            # Правый край страницы на телефоне: четыре колонки таблицы не
            # должны растягивать её вбок.
            page.set_viewport_size({"width": 390, "height": 844})
            wide = page.evaluate(
                "() => document.documentElement.scrollWidth"
                " - document.documentElement.clientWidth")
            check(wide <= 1, f"на телефоне таблица арканов не растягивает страницу ({wide} px)")
            page.set_viewport_size({"width": 1280, "height": 900})

            # --------------------------------------- новые поисковые страницы
            # Каждая — под свой запрос: «кем стать после 9 класса», «после
            # 11 класса», «профессии для интровертов», «сменить профессию».
            # Проверяем, что страница открывается, заголовок про свой запрос,
            # canonical свой, FAQPage совпадает с видимыми вопросами, есть
            # подвал, ссылка в приложение и нет неподставленных меток.
            for addr, h1_prefix in [
                ("/kuda-9-klass", "Кем стать после 9 класса"),
                ("/kuda-11-klass", "Кем стать после 11 класса"),
                ("/professii-dlya-introvertov", "Профессии для интровертов"),
                ("/smena-professii", "Сменить профессию"),
            ]:
                page.goto(srv.base + addr, wait_until="networkidle")
                h1 = page.locator("h1").inner_text().strip()
                check(h1.startswith(h1_prefix),
                      f"{addr}: заголовок про свой запрос ({h1[:40]})")
                can = page.locator('link[rel="canonical"]')
                check(can.count() == 1 and (can.get_attribute("href") or "")
                      .endswith(addr),
                      f"{addr}: canonical ведёт на свой адрес")
                check(page.locator('meta[property="og:title"]').count() == 1,
                      f"{addr}: есть превью для мессенджеров")
                ld4 = page.locator('script[type="application/ld+json"]').first
                body4 = ld4.inner_text() if ld4.count() else ""
                names4 = [s.strip() for s in
                          page.locator(".faq details summary")
                          .all_inner_texts()]
                try:
                    qs4 = [q["name"] for q in json.loads(body4)["mainEntity"]]
                except (ValueError, KeyError):
                    qs4 = []
                check('"@type": "FAQPage"' in body4 and qs4 == names4
                      and len(names4) >= 5,
                      f"{addr}: вопросы FAQPage совпадают с видимыми")
                check(page.locator("script[src*='faq.js']").count() == 1,
                      f"{addr}: аккордеон подключён файлом (CSP)")
                check(page.locator('.legal a.priceBtn[href="/"]').count() >= 1,
                      f"{addr}: есть кнопка в приложение")
                check(page.locator(".siteFoot").inner_text().strip() != "",
                      f"{addr}: есть подвал с реквизитами")
                check("__PRICE_" not in page.content()
                      and "__ASSET_V__" not in page.content()
                      and "__ORIGIN__" not in page.content(),
                      f"{addr}: метки подставлены сервером")
                # Страница не должна растягиваться вбок на телефоне.
                page.set_viewport_size({"width": 390, "height": 844})
                wide4 = page.evaluate(
                    "() => document.documentElement.scrollWidth"
                    " - document.documentElement.clientWidth")
                check(wide4 <= 1,
                      f"{addr}: на телефоне без горизонтальной прокрутки "
                      f"({wide4} px)")
                page.set_viewport_size({"width": 1280, "height": 900})

            # --------------------------------------- лендинг под рекламу
            # Это единственная страница, которую видно в рекламе: она должна
            # отдавать заголовок, шаги, цены и совпадающие вопросы FAQ.
            page.goto(srv.base + "/landing", wait_until="networkidle")
            # Число профессий подставляет сервер из каталога (метка
            # __PROF_COUNT__ в landing.html): ждём заголовок с актуальным.
            check(page.locator("h1").inner_text()
                  == "Выбери профессию: тесты, дата рождения и "
                     + count_phrase(),
                  "страница /landing открывается с поисковым заголовком")
            steps = page.locator(".lpSteps li")
            check(steps.count() == 3,
                  f"на лендинге три шага (получено {steps.count()})")
            check(page.locator('.priceBtn.lpCta[href="/"]').count() == 2,
                  "на лендинге две кнопки «Пройти тесты бесплатно»")
            check(page.locator('link[rel="canonical"]').count() == 1,
                  "у лендинга есть canonical")
            check(page.locator('meta[property="og:title"]').count() == 1,
                  "у лендинга есть превью для мессенджеров")
            ld3 = page.locator('script[type="application/ld+json"]').first
            body3 = ld3.inner_text() if ld3.count() else ""
            check('"@type": "FAQPage"' in body3, "на лендинге есть разметка FAQPage")
            names3 = [s.strip() for s in
                      page.locator(".faq details summary").all_inner_texts()]
            try:
                qs3 = [q["name"] for q in json.loads(body3)["mainEntity"]]
            except (ValueError, KeyError):
                qs3 = []
            check(qs3 == names3 and len(names3) == 5,
                  "вопросы FAQPage лендинга совпадают с видимыми вопросами")
            # Цены подставляются сервером из billing: в разметке их быть не должно.
            check("__PRICE_" not in page.content(),
                  "цены лендинга подставлены сервером, а не остались метками")
            # Примеры результата: две картинки, обе загрузились, а метка
            # версии файла заменена сервером (иначе браузер кэширует старое).
            shots = page.eval_on_selector_all(
                ".lpShots img",
                "els => els.map(e => ({src: e.getAttribute('src'),"
                " w: e.naturalWidth}))")
            check(len(shots) == 2 and all(s["w"] > 0 for s in shots),
                  f"на лендинге два примера результата ({shots})")
            check("__ASSET_V__" not in page.content(),
                  "метка версии картинок заменена сервером")
            check(page.locator(".siteFoot").inner_text().strip() != "",
                  "на лендинге есть подвал с реквизитами")

            # Ссылка из подвала главной: страница должна находиться оттуда.
            page.goto(srv.base + "/", wait_until="networkidle")
            check(page.locator('.siteFoot a[href="/kuda"]').count() == 1,
                  "из подвала главной есть ссылка на страницу")
            check(page.locator('.siteFoot a[href="/matrica-professii"]').count() == 1,
                  "из подвала главной есть ссылка на таблицу арканов")

            # --------------------------------------------- общий хром сайта
            # Шапка и подвал у всего сайта одинаковые: раньше у /about и
            # /prices была своя шапка (точка вместо эмблемы, три-пять ссылок
            # вместо вкладок приложения), и переход «О проекте» выглядел
            # уходом на другой сайт. Разметка теперь одна — в app.py, а
            # страницы подставляют её метками. Проверяем, что вкладки ведут в
            # приложение, а не на текстовые страницы: с «О проекте» человек
            # ждёт кнопку оплаты.
            page.goto(srv.base + "/about", wait_until="networkidle")
            check(page.locator("header.topbar img.brandMark").count() == 1,
                  "у «О проекте» та же эмблема, что в приложении")
            check(page.locator('header.topbar .tab.on').inner_text().strip()
                  == "О проекте",
                  "текущая вкладка подсвечена")
            check(page.locator('header.topbar a[href="/?show=plans"]').count() == 1,
                  "вкладка «Тарифы» ведёт в приложение, а не на /prices")
            check(page.locator('header.topbar a[href="/?show=professions"]').count() == 1,
                  "вкладки ведут на вкладки приложения (?show=…)")

            check(not errors, f"ошибок страницы нет: {errors[:2]}")
            browser.close()

    return summary("понятность интерфейса")


if __name__ == "__main__":
    sys.exit(main())