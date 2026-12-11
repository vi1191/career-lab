"""Проверка вкладки «Тесты»: подпись группы и отсутствие дублей в полном доступе."""
from __future__ import annotations

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8010/?show=tests"


def main() -> int:
    fails: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("  ok   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not ok:
            fails.append(name)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(bypass_csp=True, viewport={"width": 1400, "height": 900})
        page.goto(BASE, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(2500)

        # обычный режим
        hdr = page.evaluate(
            "() => { const h = document.querySelector('#testCards .testGroupHdr');"
            " return h ? h.textContent : null; }")
        check("обычный режим: заголовок возрастной", hdr in ("Школьник (10–18 лет)", "Взрослый (18+ лет)"), str(hdr))
        body = page.evaluate("() => document.querySelector('#view-tests').innerText")
        check("слова «режим хозяина» нет", "хозяин" not in body.lower())

        # полный доступ
        page.evaluate("() => localStorage.setItem('kl-alltests', '1')")
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(2500)
        page.evaluate("() => window.Tests && window.Tests.render()")
        page.wait_for_timeout(600)
        hdr2 = page.evaluate(
            "() => { const h = document.querySelector('#testCards .testGroupHdr');"
            " return h ? h.textContent : null; }")
        check("полный доступ: заголовок понятный", hdr2 == "Все тесты · взрослые и школьные", str(hdr2))
        n_hdr = page.evaluate("() => document.querySelectorAll('#testCards .testGroupHdr').length")
        check("полный доступ: второй (серый) группы нет", n_hdr == 1, f"заголовков {n_hdr}")
        n_dis = page.evaluate("() => document.querySelectorAll('#testCards .testCard.disabled').length")
        check("полный доступ: нет недоступных карточек", n_dis == 0, f"disabled {n_dis}")
        body2 = page.evaluate("() => document.querySelector('#view-tests').innerText")
        check("слова «режим хозяина» нет и здесь", "хозяин" not in body2.lower())

        page.evaluate("() => localStorage.setItem('kl-master', '0')")
        page.screenshot(path="C:/Temp/cz_tests.png")
        browser.close()

    print()
    if fails:
        print("ПРОВАЛЕНО:", ", ".join(fails))
        return 1
    print("Все проверки пройдены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
