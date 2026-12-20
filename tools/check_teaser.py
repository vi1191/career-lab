"""Тизер «Темп и сила» под заголовком портрета.

Зачем. Числа интереснее слов, поэтому три полоски вынесены наверх, к самому
заголовку. Но наверх же легко затащить вердикт и оговорку «ни один признак
пока не измерен» — и первое, что видит человек, читается как приговор.
Проверка держит оба края: числа видны сразу, оговорок наверху нет, а
полный блок остаётся в «Учёбе и профессии».

Запуск:
    .venv\\Scripts\\python.exe tools/check_teaser.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _harness import Server, call, check, set_base, summary  # noqa: E402


def main() -> int:
    # Локальный режим: аккаунты не нужны, проверяем только вёрстку тизера.
    with Server("teaser", multiuser=False) as srv:
        set_base(srv.base)
        code, prof, _ = call("/api/profiles", {
            "name": "Тизер", "date": "1991-04-11", "time": "12:00",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3})
        pid = (prof or {}).get("id")
        check(code == 200 and pid, f"анкета создана (код {code})")
        if not pid:
            return summary("тизер «Темп и сила»")

        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 900},
                                      locale="ru-RU")
            # Анкета выбирается до загрузки скриптов: так же, как это
            # оставляет браузер после первого захода.
            ctx.add_init_script(
                "localStorage.setItem('careerlab.profile', %s);"
                % json.dumps(pid))
            page = ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            page.goto(srv.base + "/?show=portrait", wait_until="networkidle")
            page.wait_for_selector("#typologyTeaser:not([hidden])", timeout=20000)

            rows = page.locator("#typologyTeaser .ptTeaserRow")
            check(rows.count() == 3,
                  f"в тизере три полоски (получено {rows.count()})")

            scores = page.locator("#typologyTeaser .ptTeaserScore")
            first = (scores.first.inner_text() or "").strip()
            check(first.endswith("%"), f"процент показан числом ({first})")

            # Тизер стоит выше навигации по группам — то есть действительно
            # «наверху», а не в конце страницы.
            top_teaser = page.eval_on_selector(
                "#typologyTeaser", "el => el.getBoundingClientRect().top")
            top_nav = page.eval_on_selector(
                ".ptNav", "el => el.getBoundingClientRect().top")
            check(top_teaser < top_nav,
                  f"тизер выше навигации ({top_teaser:.0f} < {top_nav:.0f})")

            text = page.text_content("#typologyTeaser")
            check("Ни один признак" not in text,
                  "оговорка «ни один признак не измерен» наверх не вынесена")
            check(page.locator("#typologyTeaser .verdict").count() == 0,
                  "вердикта в тизере нет")

            # Кнопка ведёт в «Тесты и направления», где блок полный.
            page.click("#typologyTeaser .ptTeaserMore")
            page.wait_for_selector("#typologyBox .topTypes", timeout=20000)
            check(page.get_attribute("#ptTab-career", "aria-selected") == "true",
                  "кнопка переключает на «Тесты и направления»")
            check("Ни один признак" in page.text_content("#typologyBox"),
                  "оговорка осталась в полном блоке")

            # Возврат в «Кто ты»: полоски на месте, второй запрос не нужен.
            page.click("#ptTab-self")
            page.wait_for_selector("#typologyTeaser:not([hidden])", timeout=10000)
            check(page.locator("#typologyTeaser .ptTeaserRow").count() == 3,
                  "после возврата в «Кто ты» полоски на месте")

            check(not errors, f"ошибок страницы нет: {errors[:2]}")
            browser.close()

    return summary("тизер «Темп и сила»")


if __name__ == "__main__":
    sys.exit(main())