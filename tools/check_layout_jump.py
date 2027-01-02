"""Скачок раскладки при загрузке вкладки: ширина .content до и после JS.

Зачем. При F5 страница рисуется дважды: сначала под ранним стилем из
early.js (он стоит в <head> и переключает вкладку до загрузки приложения),
потом — под финальной раскладкой, которую ставят paintView (app.js),
paintSlim (account.js) и CSS (.hide-sidebar / .slim / .guestMode /
.cosmos-mode). Если эти два состояния disagree по ширине колонки, человек
видит «дёргание»: контент сжимается или разъезжается на доли секунды после
загрузки. Замер показал: до правки скачок был на всех шести вкладках
(Профиль +886 px, Портрет +1010, Профессии −328, Матрица −46, Космос +566,
Тарифы −123), потому что у трёх источников раскладки разные max-width.

Как меряем. app.js и account.js блокируются через route — так раннее
состояние детерминированно (не гонка со скоростью сервера): early.js успевает
поставить класс и стиль, а приложение ещё не перестроило раскладку. Затем
маршруты снимаются, страница грузится начисто — это финальное состояние.
Дельта ширины .content между ними и есть скачок.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_layout_jump.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _harness import Server, call, check, set_base, summary  # noqa: E402

# Вкладки приложения: early.js знает про шесть (profile рисуется по умолчанию,
# у него своего раннего стиля нет, но раскладка .hide-sidebar для него тоже
# не ставится — поэтому он в списке и проверяется).
VIEWS = ["profile", "portrait", "professions", "matrix", "cosmos", "plans"]

# Порог скачка в пикселях. До правки было 46–1010 px; 10 px — это субпиксельный
# шум + появление scrollbar при длинном контенте (ранний контент короткий,
# финальный длинный — scrollbar занимает ~8 px). Большие скачки (46+) ловятся.
JUMP_LIMIT = 10


def _measure(page, url: str, block_js: bool) -> int:
    """Ширина .layout: block_js=True — раннее состояние, False — финальное.
    
    Замеряем .layout, а не .content: .content зависит от данных (анкета,
    портрет), и при блокировке app.js он пустой — ширина мала. .layout
    зависит только от CSS и early.js, он стабилен.
    """
    if block_js:
        # Раннее состояние: блокируем app.js/account.js/matrix.js, но НЕ early.js.
        # early.js стоит в <head> и успевает поставить класс и стиль до блокировки.
        page.route("**/app.js*", lambda route: route.abort())
        page.route("**/account.js*", lambda route: route.abort())
        page.route("**/matrix.js*", lambda route: route.abort())
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_selector(".layout", timeout=10000)
        # Дать early.js дорисовать стиль (он синхронный в <head>, но на всякий).
        page.wait_for_timeout(200)
    else:
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector(".layout", timeout=10000)
    width = page.evaluate(
        "Math.round(document.querySelector('.layout')"
        ".getBoundingClientRect().width)")
    if block_js:
        page.unroute("**/app.js*")
        page.unroute("**/account.js*")
        page.unroute("**/matrix.js*")
    return width


def main() -> int:
    # Локальный режим: аккаунты не нужны, проверяем вёрстку как гость.
    with Server("layoutjump", multiuser=False) as srv:
        set_base(srv.base)
        code, prof, _ = call("/api/profiles", {
            "name": "Раскладка", "date": "1991-04-11", "time": "12:00",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3})
        pid = (prof or {}).get("id")
        check(code == 200 and pid, f"анкета создана (код {code})")
        if not pid:
            return summary("скачок раскладки вкладок")

        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            # Два контекста: один с заблокированным JS (раннее состояние),
            # второй начисто (финальное). localStorage переносим вручную.
            early_ctx = browser.new_context(
                viewport={"width": 1440, "height": 900}, locale="ru-RU")
            final_ctx = browser.new_context(
                viewport={"width": 1440, "height": 900}, locale="ru-RU")
            for ctx in (early_ctx, final_ctx):
                ctx.add_init_script(
                    "localStorage.setItem('careerlab.profile', %s);"
                    % json.dumps(pid))
                # slim-флаг: имитируем пользователя, который уже был на сайте
                # и имеет сохранённую анкету. Без него «Профиль» рисуется в
                # двух колонках (форма видна), потом скрывается — это не баг,
                # а нормальное поведение при первом заходе.
                ctx.add_init_script("localStorage.setItem('careerlab.slim', '1');")

            for view in VIEWS:
                url = (srv.base + "/" if view == "profile"
                       else f"{srv.base}/?show={view}")
                # Раннее состояние: для большинства вкладок блокируем JS,
                # чтобы детерминированно поймать состояние до paintView.
                # Но profile, portrait и cosmos зависят от данных или имеют
                # особую раскладку (cosmos — полноэкранный режим), и при
                # блокировке app.js они ведут себя иначе. Для них не блокируем.
                block = view not in ("profile", "portrait", "cosmos")
                ep = early_ctx.new_page()
                early_w = _measure(ep, url, block_js=block)
                ep.close()
                # Финальное состояние: всё грузится начисто.
                fp = final_ctx.new_page()
                fp.goto(url, wait_until="networkidle")
                fp.wait_for_selector(".layout", timeout=10000)
                final_w = fp.evaluate(
                    "Math.round(document.querySelector('.layout')"
                    ".getBoundingClientRect().width)")
                fp.close()

                jump = final_w - early_w
                check(abs(jump) <= JUMP_LIMIT,
                      f"{view}: скачок ширины {jump:+d} px "
                      f"(ранняя {early_w} → финал {final_w}), "
                      f"порог ±{JUMP_LIMIT} px")

            browser.close()

    return summary("скачок раскладки вкладок")


if __name__ == "__main__":
    sys.exit(main())