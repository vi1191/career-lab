"""Проверка заголовков безопасности и того, что CSP ничего не ломает.

Два разных вопроса, которые часто путают:

1. «Заголовок на месте?» — отвечают проверки ниже.
2. «Не режет ли он своё же приложение?» — браузер с включённым CSP
   грузит главную и консоль и сравнивает нарушения. Остальные проверки
   работают с bypass_csp=True, потому что Playwright исполняет свои
   выражения через eval, а строгий CSP его запрещает. Поэтому именно
   здесь CSP включён по-настоящему.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_security.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"

FAILED: list[str] = []


def check(cond: bool, msg: str):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def head(path: str) -> dict:
    req = urllib.request.Request(BASE + path, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return dict(resp.headers)
    except urllib.error.HTTPError as exc:
        return dict(exc.headers)


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_sec_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    log = open(os.path.join(data_dir, "server.log"), "w", encoding="utf-8")
    proc = subprocess.Popen([py, os.path.join(ROOT, "app.py"), "--no-browser"],
                            cwd=ROOT, env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    for _ in range(80):
        try:
            urllib.request.urlopen(BASE + "/api/auth/me", timeout=2).read()
            return proc, data_dir
        except urllib.error.HTTPError:
            return proc, data_dir
        except OSError:
            time.sleep(0.25)
    proc.terminate()
    raise RuntimeError("сервер не поднялся")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    proc, data_dir = start()
    try:
        print("=" * 60)
        print("  заголовки безопасности")
        print("=" * 60)

        for path in ("/", "/admin", "/api/auth/me", "/style.css"):
            h = head(path)
            name = "nosniff на " + path
            check((h.get("X-Content-Type-Options") or "").lower() == "nosniff",
                  name)
        h = head("/")
        csp = h.get("Content-Security-Policy") or ""
        for part in ("default-src 'self'", "script-src 'self'",
                     "object-src 'none'", "frame-ancestors 'none'",
                     "base-uri 'self'", "form-action 'self'"):
            check(part in csp, f"CSP содержит {part}")
        check("unsafe-eval" not in csp, "CSP без unsafe-eval")
        check("frame-ancestors 'none'" in csp,
              "CSP запрещает встраивать сайт в рамку")
        check((head("/api/auth/me").get("Content-Security-Policy") or "") == csp,
              "одинаковый CSP на странице и на API")

        # ---- robots.txt: тип, содержимое, закрытые пути -------------------
        req = urllib.request.Request(BASE + "/robots.txt")
        with urllib.request.urlopen(req, timeout=10) as r:
            ctype = (r.headers.get("Content-Type") or "").lower()
            robots = r.read().decode("utf-8", "replace")
        check(ctype.startswith("text/plain"), f"robots.txt отдаётся как текст ({ctype})")
        for part in ("User-agent: GPTBot", "User-agent: CCBot",
                     "User-agent: ClaudeBot", "Disallow: /admin",
                     "Disallow: /api/"):
            check(part in robots, f"robots.txt содержит «{part}»")
        check("User-agent: *" in robots, "robots.txt задаёт правило для всех")

        # ---- браузер с настоящим CSP: не должно быть ни одного нарушения
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True,
                                         args=["--disable-gpu", "--no-sandbox"])
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            page = ctx.new_page()
            violations: list[str] = []
            errors: list[str] = []
            page.on("console", lambda m: violations.append(m.text)
                    if m.type == "error" and "Content Security Policy" in m.text
                    else None)
            page.on("pageerror", lambda e: errors.append(str(e)))

            page.goto(BASE + "/", wait_until="networkidle")
            page.wait_for_timeout(1500)
            check(not violations,
                  f"главная грузится без нарушений CSP ({violations[:2]})")
            check(not errors, f"главная без ошибок страницы ({errors[:2]})")

            page.goto(BASE + "/admin", wait_until="networkidle")
            page.wait_for_timeout(1200)
            check(page.is_visible("#gate"),
                  "консоль под CSP показывает форму входа, а не пустой экран")
            check(not violations,
                  f"консоль грузится без нарушений CSP ({violations[:2]})")

            # Скрипт консоли вынесен в файл: inline-скрипт CSP бы убил.
            html = urllib.request.urlopen(BASE + "/admin", timeout=10).read()
            check(b"<script>" not in html,
                  "в разметке консоли нет inline-скриптов (иначе CSP их режет)")
            browser.close()

        print("=" * 60)
        if FAILED:
            print(f"  ПРОВАЛОВ: {len(FAILED)}")
            for f in FAILED:
                print(f"    - {f}")
            return 1
        print("  все проверки пройдены")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))


if __name__ == "__main__":
    sys.exit(main())
