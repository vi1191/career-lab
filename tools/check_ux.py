"""Понятность интерфейса: подсказки, описания, отметки портрета.

Зачем. Три места, где человек спотыкается молча:
  * цифра в кружке на вкладке «Профиль» — что она значит, было видно
    только из глоссария, а подсказка на кольце не работала вовсе:
    `state.glossary` лежал пустым объектом, и `if (!state.glossary)`
    никогда не срабатывал;
  * вкладка «Тесты» рассказывала, сколько в наборах утверждений, но не
    зачем их проходить и что это даст;
  * отметки самопроверки в портрете нельзя было стереть, а на телефоне
    не было видно, что групп больше, чем влезает в навигацию.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_ux.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _harness import Server, call, check, set_base, summary  # noqa: E402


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

            # --------------------------------------- вкладка «Тесты»
            page.goto(srv.base + "/?show=tests", wait_until="networkidle")
            page.wait_for_selector(".testsWhy", timeout=20000)
            items = page.locator(".testsWhy .whyItem")
            check(items.count() == 3,
                  f"блок «зачем» из трёх пунктов (получено {items.count()})")
            text = page.inner_text(".testsWhy")
            for word in ("Зачем", "Что даст", "Как проходить"):
                check(word in text, f"в блоке есть «{word}»")
            check(len(text) < 900, f"блок короткий, не простыня ({len(text)} зн.)")

            # --------------------------------------- портрет: отметки
            # На широком экране (1280px) портрет — один поток групп, поэтому
            # самопроверка ищется во всём #portraitBody, а не в #ptPanel
            # (панель осталась только у телефонных вкладок).
            page.goto(srv.base + "/?show=portrait", wait_until="networkidle")
            page.wait_for_selector("#portraitBody .ptCheckChip", timeout=20000)
            # Сервер сам вкладывает в абзацы <b> и <span class='ptScore'>.
            # Если клиент начнёт экранировать абзацы целиком, теги проступят
            # в текст — это видно по буквальному «<b>» в панели.
            body = page.inner_text("#portraitBody")
            check("<b>" not in body and "<span" not in body,
                  "разметка портрета не проступает текстом")
            check(page.locator("#portraitBody b").count() > 0,
                  "жирные акценты в абзацах отрисованы как разметка")
            chip = page.locator("#portraitBody .ptCheckChip").first
            chip.click()
            page.wait_for_timeout(200)
            check(chip.get_attribute("aria-pressed") == "true",
                  "отметка самопроверки ставится")
            reset = page.locator("#portraitBody .ptCheckReset")
            check(reset.count() == 1 and reset.is_visible(),
                  "появился способ сбросить отметки")
            reset.click()
            page.wait_for_timeout(200)
            check(page.locator("#portraitBody .ptCheckChip.on").count() == 0,
                  "сброс снимает отметки")
            check(page.eval_on_selector(
                "#portraitBody .ptCheckReset", "el => el.hidden"),
                "после сброса кнопка убирается")
            saved = page.evaluate(
                "id => localStorage.getItem('careerlab.ptCheck.' + id)", pid)
            check(saved in ("", "[]", None),
                  f"в браузере не осталось отметок ({saved})")

            # --------------------------------------- телефон: стрелка «ещё»
            page.set_viewport_size({"width": 380, "height": 780})
            page.goto(srv.base + "/?show=portrait", wait_until="networkidle")
            page.wait_for_selector(".ptNav", timeout=20000)
            page.wait_for_timeout(300)
            more = page.locator(".ptNavMore")
            check(more.count() == 1 and more.is_visible(),
                  "на телефоне видно, что группы продолжаются вбок")
            # На широком экране оглавление — якоря, а не вкладки: стрелки
            # «ещё» там нет вовсе.
            page.set_viewport_size({"width": 1280, "height": 900})
            page.goto(srv.base + "/?show=portrait", wait_until="networkidle")
            page.wait_for_selector(".ptNav", timeout=20000)
            page.wait_for_timeout(300)
            check(page.locator(".ptNavMore").count() == 0,
                  "на широком экране стрелка «ещё» не показывается")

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
            check(page.locator(".legalFoot").inner_text().strip() != "",
                  "на странице есть подвал с реквизитами")
            # Ссылка из подвала главной: страница должна находиться оттуда.
            page.goto(srv.base + "/", wait_until="networkidle")
            check(page.locator('.siteFoot a[href="/kuda"]').count() == 1,
                  "из подвала главной есть ссылка на страницу")

            check(not errors, f"ошибок страницы нет: {errors[:2]}")
            browser.close()

    return summary("понятность интерфейса")


if __name__ == "__main__":
    sys.exit(main())