"""Проверка: школьник видит школьные тесты, в том числе после входа.

Регрессия: возраст читался из несуществующего поля birth.year, поэтому
isKid() всегда возвращал false и школьнику рисовался заголовок
«Взрослый (18+ лет)». Плюс банк тестов грузился один раз при открытии
страницы — если человек входил в модалке (без перезагрузки), у него
оставался гостевой набор со взрослыми тестами. Сейчас вход с гостевого
экрана перезагружает страницу и банк грузится заново, но проверка
остаётся: после входа школьнику по-прежнему должен показываться
школьный набор.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}/"
EMAIL = "kid-test@example.com"
EMAIL_JUNIOR = "kid7-test@example.com"
PASSWORD = "kidpass123"


def start_server():
    data_dir = tempfile.mkdtemp(prefix="careerlab_kid_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_OWNER_EMAIL="owner@example.com",
               PYTHONIOENCODING="utf-8", KL_RESET_LOG_FULL="1")
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(Path(data_dir) / "server.log", "w", encoding="utf-8")
    proc = subprocess.Popen([str(py), str(ROOT / "app.py"), "--no-browser"],
                            cwd=str(ROOT), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    for _ in range(80):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/auth/me",
                                   timeout=2).read()
            return proc, data_dir
        except Exception:
            time.sleep(0.25)
    proc.terminate()
    raise RuntimeError("сервер не поднялся")


def api(path, payload=None, token=None):
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json",
                 "Cookie": f"kl_session={token}"} if token else
        {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def api_code(path, payload=None, token=None):
    """(код, тело) — не бросать на 4xx/5xx, а возвращать ответ."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json",
                 "Cookie": f"kl_session={token}"} if token else
        {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}


def main() -> int:
    fails: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("  ok   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not ok:
            fails.append(name)

    proc, data_dir = start_server()
    try:
        # Ребёнок 11 лет: регистрация через API, подтверждение кодов напрямую в БД.
        api("/api/auth/register", {"email": EMAIL, "password": PASSWORD,
                                   "name": "Миша", "birth_date": "2015-11-11",
                                   "consent_data": True, "consent_news": False,
                                   "parent_email": "parent@example.com"})
        sys.path.insert(0, str(ROOT))
        os.environ["KL_DATA_DIR"] = data_dir
        from core import accounts, db
        conn = db._connect()
        row = conn.execute("SELECT id FROM users WHERE email=?", (EMAIL,)).fetchone()
        uid = row["id"]
        codes = conn.execute(
            "SELECT child_code_hash, parent_code_hash FROM parent_codes WHERE user_id=?",
            (uid,)).fetchall()
        print("  коды созданы:", len(codes))
        conn.execute("UPDATE users SET email_confirmed_at=datetime('now'), "
                     "parent_confirmed_at=datetime('now') WHERE id=?", (uid,))
        token = accounts.new_session(uid)

        bank_guest = api("/api/tests")
        bank_kid = api("/api/tests", token=token)
        print("  банк гостя:", sorted(bank_guest.keys()))
        print("  банк ребёнка:", sorted(bank_kid.keys()))
        check("сервер отдаёт школьнику только детские наборы",
              sorted(bank_kid.keys()) == ["riasec_k1", "riasec_k2"],
              str(sorted(bank_kid.keys())))

        # POST .../tests: банк в браузере — не защита. Прямой POST взрослого
        # теста школьнику должен отклоняться сервером (403), а школьный —
        # сохраняться.
        st, prof = api_code("/api/profiles", {"name": "Миша",
                                              "date": "2015-11-11",
                                              "time": "12:00",
                                              "place": "Москва"}, token=token)
        pid = (prof or {}).get("id")
        check("анкета школьника создана", st == 200 and bool(pid), f"код {st}")
        if pid:
            st, r = api_code(f"/api/profiles/{pid}/tests",
                             {"bigfive": [3] * 50}, token=token)
            check("POST .../tests: взрослый тест школьнику закрыт (403)",
                  st == 403, f"код {st}")
            st, r = api_code(f"/api/profiles/{pid}/tests",
                             {"riasec_k1": [3] * 30}, token=token)
            check("POST .../tests: школьный набор сохраняется",
                  st == 200 and "riasec_k1" in (r or {}).get("saved_tests", []),
                  f"код {st}")

        # Второй ребёнок: 7 лет (1–4 класс). По возрасту положен только
        # младший набор — формулировки про профессии и ЕГЭ ему не по адресу.
        api("/api/auth/register", {"email": EMAIL_JUNIOR, "password": PASSWORD,
                                   "name": "Нина", "birth_date": "2019-06-01",
                                   "consent_data": True, "consent_news": False,
                                   "parent_email": "parent2@example.com"})
        row2 = conn.execute("SELECT id FROM users WHERE email=?",
                            (EMAIL_JUNIOR,)).fetchone()
        uid2 = row2["id"]
        conn.execute("UPDATE users SET email_confirmed_at=datetime('now'), "
                     "parent_confirmed_at=datetime('now') WHERE id=?", (uid2,))
        token2 = accounts.new_session(uid2)
        bank_junior = api("/api/tests", token=token2)
        print("  банк младшего:", sorted(bank_junior.keys()))
        check("сервер отдаёт 7-летнему только младший набор",
              sorted(bank_junior.keys()) == ["riasec_k0"],
              str(sorted(bank_junior.keys())))

        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(bypass_csp=True, viewport={"width": 1400, "height": 900})
            # 1. Открываем как гость: вкладка «Тесты» удалена, прохождение
            #    живёт в «Портрете» — проверяем, что гостю портрет закрыт.
            page.goto(BASE, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(1200)
            guest_portrait_hidden = page.evaluate(
                "() => { const t = document.querySelector('[data-view=portrait]');"
                " return !t || t.hidden; }")
            check("гостю вкладка «Портрет» скрыта", guest_portrait_hidden, "")
            # 2. Входим в аккаунт ребёнка через форму гостевого экрана —
            #    как это делает человек. Вход перезагружает страницу.
            #    У ребёнка анкеты нет: «Портрет» строится по анкете, поэтому
            #    сначала создаём её через API (дата已知) и выбираем в списке.
            page.click("#guestLoginLink")
            page.wait_for_timeout(400)
            page.fill("#guestLoginEmail", EMAIL)
            page.fill("#guestLoginPass", PASSWORD)
            page.click("#guestLoginBtn")
            page.wait_for_timeout(1500)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(800)
            # Анкета уже создана выше (через API) — выбираем её в списке.
            page.evaluate(
                """() => { const sel = document.querySelector('#who');
                     if (sel && sel.options.length) {
                       sel.value = sel.options[0].value;
                       sel.dispatchEvent(new Event('change'));
                     } }"""
            )
            page.wait_for_timeout(1500)
            page.reload(wait_until="networkidle")
            page.wait_for_timeout(1200)
            # Открываем «Портрет»: блок тестов показывает только школьные
            # наборы (банк приходит с сервера по возрасту).
            page.evaluate("() => { const b = document.querySelector('[data-view=portrait]');"
                          " if (b) b.click(); }")
            page.wait_for_timeout(2500)
            page.wait_for_selector("#portraitBody .ptTestRow", timeout=20000)
            names = page.evaluate(
                "() => [...document.querySelectorAll('#portraitBody .ptTestName')]"
                ".map((e) => e.textContent)")
            body = page.evaluate("() => document.querySelector('#portraitBody').innerText")
            print("  наборы школьника:", names)
            check("в блоке тестов только школьные наборы",
                  len(names) == 2 and all("Хочу пробовать" in n or "Кем быть" in n
                                          for n in names), str(names))
            check("взрослых наборов в блоке нет",
                  "Большая пятёрка" not in body and "RIASEC" not in body, "")

            # Второй ребёнок: 7 лет (1–4 класс). По возрасту положен только
            # младший набор — формулировки про профессии и ЕГЭ ему не по адресу.
            page.click("#logoutBtn")
            page.wait_for_timeout(1500)
            page.click("#guestLoginLink")
            page.wait_for_timeout(400)
            page.fill("#guestLoginEmail", EMAIL_JUNIOR)
            page.fill("#guestLoginPass", PASSWORD)
            page.click("#guestLoginBtn")
            page.wait_for_timeout(1500)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(800)
            page.evaluate(
                """() => window.__saveBirth = async () => {
                     const r = await fetch('/api/profiles', {
                       method: 'POST', headers: {'Content-Type': 'application/json'},
                       body: JSON.stringify({name: 'Нина', date: '2019-06-01',
                                             time: '12:00', place: 'Москва'}) });
                     const p = await r.json();
                     localStorage.setItem('careerlab.profile', p.id);
                     return p.id;
                   }"""
            )
            pid_jr = page.evaluate("() => window.__saveBirth()")
            check("анкета младшего сохранена после входа", bool(pid_jr),
                  str(pid_jr))
            page.reload(wait_until="networkidle")
            page.wait_for_timeout(1200)
            page.evaluate("() => { const b = document.querySelector('[data-view=portrait]');"
                          " if (b) b.click(); }")
            page.wait_for_timeout(2500)
            page.wait_for_selector("#portraitBody .ptTestRow", timeout=20000)
            names2 = page.evaluate(
                "() => [...document.querySelectorAll('#portraitBody .ptTestName')]"
                ".map((e) => e.textContent)")
            check("младшему набору — один школьный набор",
                  names2 == ["Что мне нравится · 1–4 класс"], str(names2))
            page.screenshot(path=str(ROOT / "tools" / "shots" / "kid_tests.png"),
                            full_page=False)
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        _harness.cleanup(fails, data_dir,
                         os.path.join(data_dir, "server.log"))

    print()
    if fails:
        print("ПРОВАЛЕНО:", ", ".join(fails))
        return 1
    print("Все проверки пройдены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())