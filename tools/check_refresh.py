# -*- coding: utf-8 -*-
"""Обновление страницы (F5): состояния × вкладки, без вспышек и прыжков.

Для каждой пары (состояние, вкладка):
  1. грузим страницу, ставим careerlab.view = вкладка;
  2. делаем F5 (reload) и с первого тика пишем таймлайн: какие вкладки
     видимы (computed display), какой таб активен, есть ли early-стиль,
     позиция подвала, видимость сайдбара;
  3. проверяем: видимая вкладка не меняется (нет вспышки/прыжка), финал —
     целевая вкладка, early-стиль снят, подвал не всплывает, сайдбар не
     прыгает, ошибок консоли нет.

Состояния: гость, взрослый, семья, владелец, блокировка; вкладки — все
видимые этому состоянию; плюс мобильный viewport (вёрстка одна на компьютер
и телефон). Раньше при F5 на вкладке «Семья» мелькал «Профиль» и страница
прыгала обратно: early.js не показывал «Семью» заранее, а renderAccount
снимал скрытие только после ответа сервера. Этот набор ловит такой класс
багов.

Запуск:  .venv\\Scripts\\python.exe tools\\check_refresh.py
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _harness import (Server, call, set_base, activate,  # noqa: E402
                      check, fail, ok, summary)

# ------------------------------------------------------------------ сэмплер
# Пишется в document_start (add_init_script) — до загрузки скриптов страницы.
SAMPLER = """
window.__rt = [];
window.__err = [];
const VIEW_IDS = ["profile","portrait","professions","people","matrix","cosmos","plans"];
const t0 = performance.now();
const tick = () => {
  if (!document.body) return;
  const vis = [];
  for (const id of VIEW_IDS) {
    const el = document.getElementById("view-" + id);
    if (el && getComputedStyle(el).display !== "none") vis.push(id);
  }
  const on = document.querySelector(".tab.on");
  const foot = document.querySelector(".siteFoot");
  const layout = document.querySelector(".layout");
  const sb = document.querySelector(".layout .sidebar");
  window.__rt.push({
    t: Math.round(performance.now() - t0),
    vis: vis.join(","),
    tab: on ? on.dataset.view : "",
    early: !!document.getElementById("earlyViewStyle"),
    footTop: foot ? Math.round(foot.getBoundingClientRect().top) : -1,
    slim: layout ? layout.classList.contains("slim") : null,
    hideSb: layout ? layout.classList.contains("hide-sidebar") : null,
    guestMode: layout ? layout.classList.contains("guestMode") : null,
    sbVis: sb ? (getComputedStyle(sb).display !== "none") : null,
  });
};
tick();
const iv = setInterval(tick, 16);
setTimeout(() => clearInterval(iv), 8000);
window.addEventListener("error", (e) => window.__err.push(String(e.message)));
"""


def register(base: str, email: str, password: str, name: str, birth: str) -> None:
    body = json.dumps({"email": email, "password": password, "name": name,
                       "birth_date": birth, "consent_data": 1}).encode("utf-8")
    req = urllib.request.Request(base + "/api/auth/register", data=body,
                                 method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20):
        pass


def login_cookie(base: str, email: str, password: str) -> str:
    code, payload, cookie = call("/api/auth/login",
                                 {"email": email, "password": password})
    if code != 200:
        raise RuntimeError(f"логин {email}: {code} {payload}")
    return cookie


def make_profile(base: str, cookie: str, name: str, date: str) -> str:
    code, prof, _ = call(
        "/api/profiles",
        {"name": name, "date": date, "time": "10:30", "place": "Москва",
         "country": "RU", "lat": 55.75, "lon": 37.62, "utc": 3},
        cookie=cookie, method="POST")
    if code != 200:
        raise RuntimeError(f"анкета {name}: {code} {prof}")
    return prof["id"]


# ------------------------------------------------------------------ сценарии
# (метка состояния, cookie или None для гостя, список вкладок)
def run_scenario(browser, base: str, label: str, cookie, tab: str,
                 settle_ms: int = 2500, viewport=None) -> dict:
    vp = viewport or {"width": 1280, "height": 900}
    ctx = browser.new_context(viewport=vp, locale="ru-RU")
    if cookie:
        ctx.add_cookies([{
            "name": "kl_session", "value": cookie.split("=", 1)[1],
            "domain": "127.0.0.1", "path": "/",
        }])
    page = ctx.new_page()
    console_errors: list[str] = []
    page.on("pageerror", lambda e: console_errors.append(str(e)))
    page.on("console", lambda m: console_errors.append(m.text)
            if m.type == "error" and "403" not in m.text else None)
    page.add_init_script(SAMPLER)

    page.goto(base + "/", wait_until="domcontentloaded")
    page.wait_for_timeout(300)
    # Текущая вкладка человека — её и проверяем после F5.
    page.evaluate(f"localStorage.setItem('careerlab.view', {json.dumps(tab)})")
    page.wait_for_timeout(200)

    # domcontentloaded, а не networkidle: «Космос» держит соединения, и
    # networkidle может висеть. Тайминг даёт сэмплер + settle_ms.
    page.reload(wait_until="domcontentloaded")
    page.wait_for_timeout(settle_ms)

    rt = page.evaluate("() => window.__rt || []")
    js_err = page.evaluate("() => window.__err || []")
    ctx.close()
    return {"label": label, "tab": tab, "rt": rt,
            "errors": console_errors + js_err}


def analyze(res: dict) -> list[str]:
    """Возвращает список провалов сценария."""
    label, tab, rt = res["label"], res["tab"], res["rt"]
    problems: list[str] = []
    # Тики до появления body не пишются; первые тики (старт документа)
    # могут поймать переход — их не считаем.
    samples = [x for x in rt if x["t"] >= 32]
    if not samples:
        problems.append(f"{label}/{tab}: таймлайн пуст")
        return problems

    # 1. Вспышка/прыжок: видимая вкладка должна быть целевой весь таймлайн.
    wrong: dict[str, int] = {}
    for x in samples:
        if x["vis"] != tab:
            wrong[x["vis"]] = wrong.get(x["vis"], 0) + 1
    if wrong:
        detail = ", ".join(f"'{v or '(пусто)'}'×{n}" for v, n in wrong.items())
        problems.append(f"{label}/{tab}: вспышка чужой вкладки: {detail}")

    # 2. Финал: целевая вкладка видимой и активной.
    last = samples[-1]
    if last["vis"] != tab:
        problems.append(f"{label}/{tab}: финал — видима '{last['vis']}', ждали '{tab}'")
    if last["tab"] != tab:
        problems.append(f"{label}/{tab}: финал — активен таб '{last['tab']}', ждали '{tab}'")

    # 3. Early-стиль должен быть снят после отрисовки (кроме случая, когда
    #    вкладка стала недоступна — это отдельная проверка ниже).
    if last["early"]:
        problems.append(f"{label}/{tab}: early-стиль не снят в финале")

    # 4. Ошибки консоли.
    if res["errors"]:
        problems.append(f"{label}/{tab}: ошибки консоли: {res['errors'][:2]}")

    # 5. Подвал не уезжает к шапке (липкий подвал): в финале он ниже 300px
    #    либо страница короткая — проверим только явный провал.
    foot_tops = [x["footTop"] for x in samples if x["footTop"] >= 0]
    if foot_tops and min(foot_tops) < 120:
        problems.append(f"{label}/{tab}: подвал поднимался к шапке (min footTop={min(foot_tops)})")

    # 6. Раскладка не «прыгает»: видимость сайдбара за таймлайн меняется не
    #    чаще одного раза (раннее состояние → итоговое). Два и более
    #    переключений — контент схлопывался и разворачивался.
    sb_states = [x["sbVis"] for x in samples if x["sbVis"] is not None]
    flips = sum(1 for a, b in zip(sb_states, sb_states[1:]) if a != b)
    if flips >= 2:
        problems.append(f"{label}/{tab}: сайдбар переключался {flips} раз — прыжок раскладки")
    return problems


def report(label: str, tab: str, problems: list[str]) -> None:
    """Один сценарий = одна строка отчёта: ok либо все его провалы."""
    if problems:
        for p in problems:
            fail(p)
    else:
        ok(f"{label} / {tab}")


def main() -> int:
    srv = Server("refresh").start()
    set_base(srv.base)
    base = srv.base

    # Состояния: владелец (первый аккаунт), взрослый, семья. Блокировка —
    # аккаунт без активного тарифа. Гость — без куки.
    register(base, "owner@example.test", "kl-Test-2026", "Владелец", "1990-01-01")
    owner_cookie = login_cookie(base, "owner@example.test", "kl-Test-2026")
    make_profile(base, owner_cookie, "Владелец", "1990-01-01")

    register(base, "adult@example.test", "kl-Test-2026", "Взрослый", "1985-05-15")
    activate(srv.db, "adult@example.test", plan="adult")
    adult_cookie = login_cookie(base, "adult@example.test", "kl-Test-2026")
    make_profile(base, adult_cookie, "Взрослый", "1985-05-15")

    register(base, "family@example.test", "kl-Test-2026", "Семья", "1980-03-10")
    activate(srv.db, "family@example.test", plan="family")
    family_cookie = login_cookie(base, "family@example.test", "kl-Test-2026")
    make_profile(base, family_cookie, "Ребёнок", "2015-03-10")

    register(base, "blocked@example.test", "kl-Test-2026", "Заблокирован", "1995-07-20")
    # Тариф не активирован → доступ закрыт (экран блокировки).

    states = [
        ("гость", None, ["profile", "cosmos"]),
        ("взрослый", adult_cookie, ["profile", "portrait", "professions", "matrix", "plans"]),
        ("семья", family_cookie, ["profile", "portrait", "professions", "matrix", "plans", "people"]),
        ("владелец", owner_cookie, ["profile", "portrait", "professions", "matrix", "plans", "people"]),
    ]

    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for label, cookie, tabs in states:
            for tab in tabs:
                settle = 4000 if tab in ("cosmos", "matrix") else 2500
                res = run_scenario(browser, base, label, cookie, tab, settle)
                report(label, tab, analyze(res))

        # Мобильный viewport (телефон 390×844): вёрстка одна на компьютер и
        # телефон, поэтому F5 проверяем и здесь. Ключевые вкладки.
        mobile_vp = {"width": 390, "height": 844}
        mobile_states = [
            ("гость·моб", None, ["profile"]),
            ("семья·моб", family_cookie, ["profile", "portrait", "people"]),
        ]
        for label, cookie, tabs in mobile_states:
            for tab in tabs:
                res = run_scenario(browser, base, label, cookie, tab, 2500,
                                   viewport=mobile_vp)
                report(label, tab, analyze(res))

        # Блокировка: сохранённая вкладка «Портрет» при закрытом доступе.
        # Проверяем утечку early-стиля (вкладка видима под экраном блокировки).
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ru-RU")
        cookie = login_cookie(base, "blocked@example.test", "kl-Test-2026")
        ctx.add_cookies([{"name": "kl_session", "value": cookie.split("=", 1)[1],
                          "domain": "127.0.0.1", "path": "/"}])
        page = ctx.new_page()
        errs: list[str] = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.add_init_script(SAMPLER)
        page.goto(base + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(300)
        page.evaluate("localStorage.setItem('careerlab.view', 'portrait')")
        page.wait_for_timeout(200)
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        rt = page.evaluate("() => window.__rt || []")
        samples = [x for x in rt if x["t"] >= 32]
        # Короткий всплеск в начале неизбежен и безвреден: early.js показывает
        # вкладку до того, как boot() узнаёт о блокировке и renderBlocked её
        # гасит (~100–200 мс, данных там нет). Утечка же — это когда «Портрет»
        # виден и в устойчивом состоянии, поэтому смотрим хвост таймлайна:
        # renderBlocked к этому моменту давно отработал.
        tail = samples[-10:]
        blocked_visible = [x for x in tail if x["vis"] == "portrait"]
        blocked_shown = page.evaluate(
            "() => !document.getElementById('blockedScreen').hidden")
        if blocked_visible:
            fail(f"блокировка/portrait: вкладка «Портрет» видна при закрытом "
                 f"доступе и в устойчивом состоянии ({len(blocked_visible)} "
                 f"тиков хвоста) — утечка early-стиля")
        if not blocked_shown:
            fail("блокировка/portrait: экран блокировки не показан")
        if not blocked_visible and blocked_shown:
            ok("блокировка / portrait")
        ctx.close()
        browser.close()

    return summary("аудит обновления страницы: все состояния × вкладки чистые")


if __name__ == "__main__":
    sys.exit(main())