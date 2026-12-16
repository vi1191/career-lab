"""Проверка рулетки профессий в браузере: форма, кольца, результат.

Зачем: рулетка — первый экран для чужого человека. Если форма не
отправляется, кольца не крутятся или результат не появляется, человек
уходит, так и не узнав о полном портрете. Поэтому проверяется не API
(это делает check_roulette.py), а то, что видит человек в браузере.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_roulette_ui.py
"""
from __future__ import annotations

import os
import sys

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import _harness

FAILED: list[str] = []


def check(cond: bool, msg: str, detail: str = ""):
    if not cond and detail:
        msg = f"{msg}  [{detail}]"
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    srv = _harness.Server("roulette_ui")

    with srv:
        _harness.set_base(srv.base)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            errors: list[str] = []
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" else None)

            page.goto(srv.base + "/roulette")
            page.wait_for_timeout(800)

            check(page.is_visible("#rouletteForm"), "форма рулетки видна")
            check(page.is_visible("#rName"), "поле имени видно")
            check(page.is_visible("#rDate"), "поле даты видно")
            check(page.is_visible("#rPlace"), "поле города видно")

            # Заполняем и крутим.
            page.fill("#rName", "Алексей")
            page.fill("#rDate", "1989-11-18")
            page.fill("#rPlace", "Москва")
            page.click("#rSpin")
            page.wait_for_timeout(3500)

            check(page.is_visible("#rouletteResult"), "результат появился")
            verdict = page.inner_text("#verdict").strip()
            check(bool(verdict), f"профессия показана ({verdict})")
            neighbours = page.inner_text("#neighbours").strip()
            check("Также подходит" in neighbours,
                  f"соседние профессии показаны ({neighbours[:60]})")
            traits = page.inner_text("#traits").strip()
            check("Черты" in traits, f"черты показаны ({traits[:60]})")

            check(page.is_visible("#wheel"), "кольца на месте")
            # Кольца должны быть заполнены сегментами, а не пустыми кругами:
            # именно на них держится «сначала сфера, потом профессия».
            outer = page.locator("#outerRing .wheelSegment").count()
            inner = page.locator("#innerRing .wheelSegment").count()
            check(outer >= 20, f"внешнее кольцо: все направления ({outer})")
            check(inner >= 1, f"внутреннее кольцо: профессия ({inner})")
            check(page.is_visible("#wheelCenter"), "центр кольца виден")
            check(not errors, f"ошибок в консоли нет ({errors})")

            browser.close()

    return _harness.summary("рулетка в браузере: проверки пройдены")


if __name__ == "__main__":
    sys.exit(main())