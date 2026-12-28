r"""Скриншоты витрины: «так выглядит портрет» и «так выглядит подбор».

Зачем: те же два кадра стоят в тизерах гостя (`#portraitTeaser` и
`#profTeaser` в `web/index.html`) и на лендинге под рекламу (`/landing`).
После правок вкладок кадр перестаёт показывать то, что человек увидит: в
старом снимке портрета были переключатель «без тестов / с тестами» и четыре
группы навигации, в снимке подбора — проценты и чипы осей там, где в списке
метки («близко», «нейтрально»). Руками такой кадр не переснять одинаково:
расчёт зависит от даты, раскладка — от ширины, поэтому съёмка автоматическая
и повторяемая.

Кто на кадре: вымышленная «Анна» (правило проекта — в `web/` никаких личных
данных). Тесты пройдены намеренно: без них правая колонка таблицы «без
тестов / с тестами» пустая, и витрина показывает половину продукта.
Ответы детерминированные (по кругу, как в `check_compare.py`) — расчёт не
случайный, кадр при повторном запуске тот же.

Сервер поднимается в своей папке данных и на свободном порту, рабочую базу
и запущенный рядом сервер не трогает.

Запуск:
    .venv\\Scripts\\python.exe tools\\make_demo_shots.py
    .venv\\Scripts\\python.exe tools\\make_demo_shots.py --out tools\\shots
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
import _harness  # noqa: E402  общий каркас: свободный порт, своя папка данных
from core import tests as testbank  # noqa: E402  банк для ответов на тесты

# Кто на кадре: тот же человек, что в демо-режиме (`DEMO_PROFILE` в app.py).
PERSON = {"name": "Анна", "date": "2007-03-14", "time": "07:40",
          "place": "Казань", "lat": 55.796, "lon": 49.106, "utc": 3}
TEST_KEYS = ("bigfive", "riasec", "learning")

# Высота кадра в пикселях. Витрина свёрстана под эти размеры
# (`.teaserShot` в `web/index.html`, блок `.lpShots` в `web/landing.html`):
# если контента меньше — снимок короче, а не с пустым низом.
PORTRAIT_H = 741
PROF_H = 1021
# Ширина окна: при 1280 контейнер вкладки ровно 1240 — та же ширина, что у
# снимков витрины с самого начала. Узкое окно включило бы мобильную
# раскладку — это другой кадр.
WIDTH = 1280
HEIGHT = 900


def answers(key: str) -> dict:
    """Ответы теста «как ответит человек»: по кругу, детерминированно.

    Тот же приём, что в `check_compare.py`: случайный человек, а не «все
    пятёрки» — иначе оси были бы ровными и таблица сравнения пустой.
    """
    bank = testbank.bank()
    if key == "learning":
        return testbank.score_bank(key, {
            "answers": [i % 4 for i in range(len(bank[key]["items"]))],
            "seconds": 60.0})
    return testbank.score_bank(key, [1 + (i % 5)
                                     for i in range(len(bank[key]["items"]))])


def api(base: str, path: str, body=None, method: str = "") -> tuple[int, object]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    try:
        return 200, json.loads(raw)
    except ValueError:
        return 200, raw


def seed(base: str) -> None:
    """Анкета «Анна» с пройденными тестами — единственный человек на кадре.

    При первом старте сервер кладёт заготовку `_default_profile` (тоже
    «Анна», но без тестов): убираем её, иначе на витрине попал бы профиль
    без тестов, а в списке — два «Анны».
    """
    code, items = api(base, "/api/profiles")
    if code != 200:
        raise SystemExit(f"  FAIL  список анкет не отдался ({code})")
    for item in items if isinstance(items, list) else []:
        api(base, f"/api/profiles/{item['id']}", method="DELETE")
    body = dict(PERSON, tests={k: answers(k) for k in TEST_KEYS})
    code, saved = api(base, "/api/profiles", body, method="POST")
    if code != 200:
        raise SystemExit(f"  FAIL  анкета не сохранилась ({code}): {saved}")


def shot(page, selector: str, path: Path, max_h: int) -> tuple[int, int]:
    """Снимок области `selector`: сверху вкладки, высотой не больше `max_h`.

    Обрезаем по высоте, а не масштабируем: весь портрет — это несколько
    тысяч пикселей, а тизер показывает верх. Растяжка или сжатие целиком
    сделали бы текст нечитаемым.
    """
    box = page.locator(selector).first.bounding_box()
    if not box:
        raise SystemExit(f"  FAIL  не нашёл {selector} — вкладка не отрисовалась")
    h = int(min(box["height"], max_h))
    page.screenshot(path=str(path), type="jpeg", quality=88,
                    clip={"x": box["x"], "y": box["y"],
                          "width": box["width"], "height": h})
    return int(box["width"]), h


def main() -> int:
    ap = argparse.ArgumentParser(description="Скриншоты витрины")
    ap.add_argument("--out", default=str(ROOT / "web" / "img"),
                    help="куда положить demo-portrait.jpg и demo-professions.jpg")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    # multiuser=False: аккаунтов нет, вкладка «Портрет» видна сразу — как у
    # зарегистрированного пользователя на сервере.
    with _harness.Server("shots", multiuser=False) as srv:
        seed(srv.base)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            # Локаль задаём явно: headless-браузер по умолчанию en-US, и
            # подписи кнопок приходили бы по-английски.
            ctx = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT},
                                      locale="ru-RU")
            page = ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            page.goto(srv.base + "/?show=portrait", wait_until="networkidle")
            page.wait_for_selector("#ptGrp-self .ptSection", timeout=20000)
            w, h = shot(page, "#view-portrait",
                        out / "demo-portrait.jpg", PORTRAIT_H)
            print(f"  ok    demo-portrait.jpg — {w}×{h}")

            page.goto(srv.base + "/?show=professions", wait_until="networkidle")
            page.wait_for_selector("#profTop .profMatch", timeout=20000)
            w, h = shot(page, "#view-professions",
                        out / "demo-professions.jpg", PROF_H)
            print(f"  ok    demo-professions.jpg — {w}×{h}")

            browser.close()

    if errors:
        print("  FAIL  ошибки на странице: " + "; ".join(errors[:3]))
        return 1
    print("  ok    снимки витрины пересняты («Анна» с тестами bigfive, "
          "riasec, learning)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())