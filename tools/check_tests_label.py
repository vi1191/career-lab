"""Проверка вкладки «Тесты»: подпись группы и отсутствие дублей в полном доступе.

Сервер поднимается сам: тесту нужна анкета, чтобы вкладка не осталась пустой.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}/?show=tests"


def start_server():
    """Сервер с копией анкет. Режим локальный: вкладки тестов видны сразу."""
    data_dir = tempfile.mkdtemp(prefix="careerlab_tests_")
    src = ROOT / "data"
    for name in ("profiles", "index.json"):
        s = src / name
        if not s.exists():
            continue
        d = Path(data_dir) / name
        if s.is_dir():
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               PYTHONIOENCODING="utf-8")
    env.pop("KL_MULTIUSER", None)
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


def main() -> int:
    fails: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("  ok   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not ok:
            fails.append(name)

    proc, data_dir = start_server()
    try:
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
