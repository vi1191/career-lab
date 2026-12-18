"""Проверка блока «Кабинет Beget» в консоли владельца.

Зачем. Данные про провайдера сервера (тариф, цена, баланс, диск) раньше
смотрелись только по ссылке в личном кабинете Beget. Теперь они в консоли,
но снимаются фоновым потоком (`core/ext.py`), а не обработчиком запроса:
страница не должна ждать чужой API. Поэтому проверка поднимает поддельный
Beget.API и смотрит, что (а) без ключей блок честно говорит «не подключён»,
(б) с ключами фоновый поток снимает данные и консоль их показывает,
(в) цена из кабинета сверяется с записанной в `data/hosting.json`, и
(г) сеть не ходится из обработчика запроса — есть только флаг обновления.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_beget.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import _harness  # noqa: E402  общий каркас: порт, клиент, улики

PASSWORD = "kl-Test-2026"

# Что «отвечает» провайдер. Поля — как в Beget.API getAccountInfo: данные
# лежат в `answer` → `result`, и разбор обязан это выдерживать (боевой
# ответ устроен именно так).
ACCOUNT = {
    "status": "success",
    "answer": {
        "status": "success",
        "result": {
            "plan_name": "Cloud",
            "user_rate_current": 73,
            "user_rate_month": 2190,
            "user_rate_year": 26645,
            "user_is_year_plan": "0",
            "user_balance": 1376.2,
            "user_days_to_block": 19,
            "user_quota": 1,
            "plan_quota": 0,
            "user_sites": 0,
            "plan_site": 0,
            "user_mail": 1,
            "plan_mail": 0,
            "server_name": "souz7.beget.com",
            "server_loadaverage": 4.05,
            "server_uptime": 17,
            "server_memory": 64369,
            "server_memorycurrent": 8767,
        },
    },
}


def start_fake_beget(account: dict | None = None, fail: bool = False):
    """Замена Beget.API: один метод getAccountInfo.

    Нужна, чтобы прогнать блок локально: настоящий провайдер потянул бы
    пароль владельца, а проверка должна работать в любом окружении.

    Состояние возвращается вместе с сервером: проверка переводит его в режим
    ошибки, чтобы увидеть, что снимок не стирается при недоступности.
    """
    state = {"account": account or ACCOUNT, "fail": fail, "hits": 0}

    class Beget(BaseHTTPRequestHandler):
        def log_message(self, *args):  # тишина в консоли проверки
            pass

        def _send(self, code: int, obj):
            raw = obj if isinstance(obj, bytes) else json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            state["hits"] += 1
            if state["fail"]:
                # Провайдер недоступен: консоль обязана показать прошлые
                # данные с пометкой, а не пустой экран.
                self._send(500, {"status": "error", "error": "шлюз не отвечает"})
                return
            self._send(200, state["account"])

        do_POST = do_GET

    srv = HTTPServer(("127.0.0.1", 0), Beget)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1], state


def _wait_snapshot(cookie: str, timeout: float = 25.0) -> dict:
    """Ждать снимок от фонового потока: он делает первый проход при старте."""
    deadline = time.time() + timeout
    doc: dict = {}
    while time.time() < deadline:
        code, doc, _ = _harness.call("/api/admin/beget", cookie=cookie)
        if code == 200 and (doc.get("data") or {}):
            return doc
        time.sleep(0.4)
    return doc


def test_without_keys():
    """Без ключей блок не врёт: говорит, что кабинет не подключён."""
    with _harness.Server("beget_none", multiuser=True) as srv:
        _harness.set_base(srv.base)
        subprocess.run([sys.executable, "-c",
                        "from core import adminauth; "
                        f"adminauth.set_password({PASSWORD!r})"],
                       cwd=str(ROOT), env=srv.env, check=True)
        code, _, raw = _harness.call("/api/admin/login", {"password": PASSWORD})
        cookie = raw.split(";")[0] if raw else ""
        _harness.check(code == 200 and cookie, "вход в консоль выполнен")

        code, d, _ = _harness.call("/api/admin/beget")
        _harness.check(code == 403, f"без входа блок закрыт (код {code})")

        code, d, _ = _harness.call("/api/admin/beget", cookie=cookie)
        _harness.check(code == 200, f"блок отдаётся (код {code})")
        _harness.check(d.get("configured") is False,
                       "без ключей кабинет помечен ненастроенным")
        _harness.check("KL_BEGET_LOGIN" in (d.get("note") or ""),
                       f"сказано, каких ключей не хватает ({d.get('note')})")

        code, r, _ = _harness.call("/api/admin/beget/refresh", {}, cookie=cookie)
        _harness.check(code == 400 and not r.get("ok"),
                       f"обновлять нечем — отказ (код {code})")

        # Сведение с тарифом без снимка тоже не падает: блок просто молчит.
        code, h, _ = _harness.call("/api/admin/hosting", cookie=cookie)
        prov = (h.get("provider") or {}) if isinstance(h, dict) else {}
        _harness.check(code == 200 and prov.get("ok") is False,
                       "блок оплаты работает и без кабинета")


def test_with_keys():
    """С ключами: фоновый поток снимает кабинет, консоль показывает данные."""
    fake, fake_port, state = start_fake_beget()
    try:
        srv = _harness.Server("beget", env={
            "KL_BEGET_LOGIN": "owner",
            "KL_BEGET_PASS": "secret",
            "KL_BEGET_API": f"http://127.0.0.1:{fake_port}/api/user",
        })
        subprocess.run([sys.executable, "-c",
                        "from core import adminauth; "
                        f"adminauth.set_password({PASSWORD!r})"],
                       cwd=str(ROOT), env=srv.env, check=True)
        with srv:
            _harness.set_base(srv.base)
            code, _, raw = _harness.call("/api/admin/login",
                                         {"password": PASSWORD})
            cookie = raw.split(";")[0] if raw else ""
            _harness.check(code == 200 and cookie, "вход в консоль выполнен")

            doc = _wait_snapshot(cookie)
            _harness.check(bool(doc.get("data")),
                           f"фоновый поток снял кабинет ({doc})")
            if not doc.get("data"):
                return
            data = doc["data"]
            _harness.check(doc.get("ok") is not False,
                           f"снимок снят без ошибки ({doc.get('error')})")
            # Данные лежат в `answer` → `result`: разбор обязан дойти до них.
            _harness.check(data.get("plan_name") == "Cloud",
                           f"имя тарифа из вложенного ответа ({data.get('plan_name')})")
            _harness.check(data.get("price_month") == 2190,
                           f"цена в месяц разобрана ({data.get('price_month')})")
            _harness.check(data.get("balance") == 1376.2,
                           f"баланс разобран ({data.get('balance')})")
            _harness.check(data.get("days_to_block") == 19,
                           f"срок до блокировки разобран ({data.get('days_to_block')})")
            # 0 в тарифе означает «параметр не поддерживается» — не показываем.
            _harness.check(data.get("disk_total_mb") is None,
                           f"нулевой объём диска скрыт ({data.get('disk_total_mb')})")
            _harness.check(data.get("disk_percent") is None,
                           f"процент без объёма не считается ({data.get('disk_percent')})")
            _harness.check(data.get("server") == "souz7.beget.com",
                           f"имя сервера разобрано ({data.get('server')})")
            # «Лимита нет» (2147483647) в консоль не показываем.
            _harness.check(data.get("sites_limit") is None,
                           f"безлимитный лимит сайтов скрыт ({data.get('sites_limit')})")
            # Пароль и логин наружу не уходят: в снимке только данные аккаунта.
            blob = json.dumps(doc, ensure_ascii=False)
            _harness.check("secret" not in blob and "owner" not in blob,
                           "ключи не попали в снимок")

            # Кнопка «обновить» ставит флаг, а не ходит в сеть из обработчика.
            hits = state["hits"]
            code, r, _ = _harness.call("/api/admin/beget/refresh", {},
                                       cookie=cookie)
            _harness.check(code == 200 and r.get("ok"),
                           f"обновление запущено ({r})")
            _harness.check(state["hits"] == hits,
                           "обработчик запроса не ходил в чужой API")

            # Сведение с записанным тарифом: цена совпадает, срок отключения
            # виден и поднимает тревогу, если он раньше записанной даты.
            code, h, _ = _harness.call("/api/admin/hosting", cookie=cookie)
            prov = h.get("provider") or {}
            _harness.check(prov.get("ok") is True,
                           f"сведение с тарифом выполнено ({prov})")
            _harness.check(prov.get("matched") is True,
                           "цена в кабинете совпала с записанной")
            _harness.check(prov.get("balance") == 1376.2,
                           f"баланс виден в блоке оплаты ({prov.get('balance')})")
            _harness.check(prov.get("days_to_block") == 19,
                           f"срок отключения виден в блоке оплаты "
                           f"({prov.get('days_to_block')})")
            _harness.check("19 дн." in (h.get("hint") or ""),
                           f"подсказка учитывает срок провайдера ({h.get('hint')})")
    finally:
        fake.shutdown()


def test_price_differs():
    """Тариф сменился в кабинете — консоль говорит, где расхождение."""
    account = json.loads(json.dumps(ACCOUNT))
    account["answer"]["result"]["user_rate_month"] = 2490
    fake, fake_port, _ = start_fake_beget(account)
    try:
        srv = _harness.Server("beget_diff", env={
            "KL_BEGET_LOGIN": "owner",
            "KL_BEGET_PASS": "secret",
            "KL_BEGET_API": f"http://127.0.0.1:{fake_port}/api/user",
        })
        subprocess.run([sys.executable, "-c",
                        "from core import adminauth; "
                        f"adminauth.set_password({PASSWORD!r})"],
                       cwd=str(ROOT), env=srv.env, check=True)
        with srv:
            _harness.set_base(srv.base)
            code, _, raw = _harness.call("/api/admin/login",
                                         {"password": PASSWORD})
            cookie = raw.split(";")[0] if raw else ""
            _wait_snapshot(cookie)
            code, h, _ = _harness.call("/api/admin/hosting", cookie=cookie)
            prov = h.get("provider") or {}
            _harness.check(prov.get("price_diff") == 300,
                           f"разница цены посчитана ({prov.get('price_diff')})")
            _harness.check(prov.get("matched") is False,
                           "расхождение помечено")
            _harness.check("дороже" in (prov.get("note") or ""),
                           f"сказано, что делать ({prov.get('note')})")
    finally:
        fake.shutdown()


def test_provider_down():
    """Провайдер не ответил: старые данные остаются, консоль не пустеет."""
    fake, fake_port, state = start_fake_beget()
    try:
        srv = _harness.Server("beget_down", env={
            "KL_BEGET_LOGIN": "owner",
            "KL_BEGET_PASS": "secret",
            "KL_BEGET_API": f"http://127.0.0.1:{fake_port}/api/user",
        })
        subprocess.run([sys.executable, "-c",
                        "from core import adminauth; "
                        f"adminauth.set_password({PASSWORD!r})"],
                       cwd=str(ROOT), env=srv.env, check=True)
        with srv:
            _harness.set_base(srv.base)
            code, _, raw = _harness.call("/api/admin/login",
                                         {"password": PASSWORD})
            cookie = raw.split(";")[0] if raw else ""
            doc = _wait_snapshot(cookie)
            _harness.check(bool(doc.get("data")), "первый снимок получен")

            # Теперь провайдер падает: следующий проход помечает ошибку,
            # но данные не стирает.
            state["fail"] = True
            code, r, _ = _harness.call("/api/admin/beget/refresh", {},
                                       cookie=cookie)
            _harness.check(code == 200 and r.get("ok"), "обновление запущено")
            doc2: dict = {}
            for _ in range(40):
                code, doc2, _ = _harness.call("/api/admin/beget", cookie=cookie)
                if doc2.get("ok") is False:
                    break
                time.sleep(0.4)
            _harness.check(doc2.get("ok") is False,
                           f"ошибка помечена ({doc2.get('error')})")
            _harness.check(bool(doc2.get("data")),
                           "прошлые данные остались на экране")
    finally:
        fake.shutdown()


def test_ui():
    """Блок виден на вкладке «Сейчас» — данные из кабинета отрисованы."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  skip  playwright не установлен — браузерная часть пропущена")
        return
    fake, fake_port, _ = start_fake_beget()
    try:
        srv = _harness.Server("beget_ui", env={
            "KL_BEGET_LOGIN": "owner",
            "KL_BEGET_PASS": "secret",
            "KL_BEGET_API": f"http://127.0.0.1:{fake_port}/api/user",
        })
        subprocess.run([sys.executable, "-c",
                        "from core import adminauth; "
                        f"adminauth.set_password({PASSWORD!r})"],
                       cwd=str(ROOT), env=srv.env, check=True)
        with srv:
            _harness.set_base(srv.base)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True,
                                             args=["--disable-gpu",
                                                   "--no-sandbox"])
                page = browser.new_page(viewport={"width": 1280, "height": 950})
                page.goto(srv.base + "/admin", wait_until="networkidle")
                page.fill("#pw", PASSWORD)
                page.click("#loginForm button[type=submit]")
                page.wait_for_selector("#app:not(.hide)", timeout=15000)
                page.click('.tabs button[data-tab="now"]')
                page.wait_for_selector("#bgCards .card", timeout=15000)
                text = page.inner_text("#bgCards")
                # Число форматируется через toLocaleString("ru-RU"): разделитель
                # разрядов — неразрывный пробел, поэтому сверяем по «склеенному»
                # тексту, иначе проверка падает на невидимом символе.
                flat = "".join(text.split())
                _harness.check("Cloud" in flat,
                               f"тариф из кабинета в блоке ({text[:80]})")
                _harness.check("2\u00a0190₽/мес" in flat or "2190₽/мес" in flat,
                               f"цена показана в рублях ({text[:80]})")
                _harness.check(page.inner_text("#bgTitle").strip() != "",
                               "заголовок блока заполнен")
                browser.close()
    finally:
        fake.shutdown()


def main() -> int:
    print("=" * 62)
    print("  кабинет Beget в консоли")
    print("=" * 62)
    test_without_keys()
    print()
    test_with_keys()
    print()
    test_price_differs()
    print()
    test_provider_down()
    print()
    test_ui()
    return _harness.summary("кабинет Beget: данные и оплата видны в консоли")


if __name__ == "__main__":
    sys.exit(main())