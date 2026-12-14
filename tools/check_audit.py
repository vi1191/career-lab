"""Журнал действий администратора: пишется, читается, пароли не содержит.

    .venv\\Scripts\\python.exe tools\\check_audit.py

Поднимает свой экземпляр приложения во временной папке данных и проверяет:
вход создаёт запись, неудачный вход создаёт запись, пароль не попадает в
файл, /api/admin/audit закрыт без входа и отдаёт записи с входом.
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"
PASSWORD = "audit-test-password"

FAILED: list[str] = []


def check(cond: bool, msg: str, extra: str = ""):
    if cond:
        print(f"  ok    {msg}")
    else:
        print(f"  FAIL  {msg}{(' — ' + extra) if extra else ''}")
        FAILED.append(msg)


def api(path: str, payload=None, cookie: str = ""):
    url = BASE + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Content-Type", "application/json")
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            head = r.headers.get("Set-Cookie") or ""
            return r.status, json.loads(r.read().decode()), head
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode())
        except Exception:
            body = {}
        return e.code, body, e.headers.get("Set-Cookie") or ""


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_audit_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_HOST="127.0.0.1")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    subprocess.run([py, "-c",
                    "from core import adminauth; "
                    f"adminauth.set_password({PASSWORD!r})"],
                   cwd=ROOT, env=env, check=True)
    proc = subprocess.Popen([py, "app.py", "--no-browser"], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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


def audit_rows(data_dir: str) -> list[dict]:
    """Все строки журнала за текущий месяц (файл пишет сам сервер)."""
    from datetime import datetime
    path = os.path.join(data_dir, "audit", f"audit-{datetime.now():%Y-%m}.jsonl")
    if not os.path.isfile(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    proc, data_dir = start()
    try:
        print("=" * 62)
        print("  журнал действий администратора")
        print("=" * 62)

        # --- без входа журнал недоступен ---------------------------------
        code, _b, _ = api("/api/admin/audit")
        check(code == 403, "без входа журнал закрыт", f"код {code}")

        # --- неудачная попытка попад в журнал ----------------------------
        code, _b, _ = api("/api/admin/login", {"password": "не-тот-пароль"})
        check(code == 403, "неверный пароль отклонён", f"код {code}")
        time.sleep(0.3)
        rows = audit_rows(data_dir)
        fails = [r for r in rows if r.get("act") == "admin_login_fail"]
        check(bool(fails), "неудачный вход записан", str(rows[:2]))

        # --- успешный вход ------------------------------------------------
        code, _b, raw = api("/api/admin/login", {"password": PASSWORD})
        cookie = (raw or "").split(";")[0]
        check(code == 200 and cookie, "вход выполнен")
        time.sleep(0.3)
        rows = audit_rows(data_dir)
        ok = [r for r in rows if r.get("act") == "admin_login"]
        check(bool(ok), "успешный вход записан")
        check(bool(ok) and bool(ok[-1].get("ip")), "в записи есть адрес", str(ok[-1:]))

        # --- пароль не попадает в файл -----------------------------------
        blob = "".join(json.dumps(r, ensure_ascii=False) for r in rows)
        check(PASSWORD not in blob, "пароль не записан в журнал")
        check(not any(k in r for r in rows
                      for k in ("password", "passwd", "token", "cookie")),
              "в записях нет полей с секретами")

        # --- чтение через API --------------------------------------------
        code, body, _ = api("/api/admin/audit", cookie=cookie)
        items = body.get("items") or []
        check(code == 200 and bool(items), "с входом журнал отдаётся", f"код {code}")
        check(items == sorted(items, key=lambda r: r.get("t", ""), reverse=True),
              "записи от новых к старым")
        check(any(r.get("act") == "admin_login" for r in items),
              "среди записей есть вход")

        # --- копация тоже пишется ---------------------------------------
        code, _b, _ = api("/api/admin/backup", {}, cookie=cookie)
        check(code == 200, "копия создана", f"код {code}")
        time.sleep(0.3)
        rows = audit_rows(data_dir)
        check(any(r.get("act") == "backup" for r in rows),
              "создание копии записано")

        # --- смена тарифа -------------------------------------------------
        code, _b, _ = api("/api/admin/hosting",
                          {"action": "plan", "plan_id": "base2"}, cookie=cookie)
        check(code == 200, "тариф изменён", f"код {code}")
        time.sleep(0.3)
        rows = audit_rows(data_dir)
        plan = [r for r in rows if r.get("act") == "hosting_plan"]
        check(bool(plan) and plan[-1].get("plan") == "base2",
              "смена тарифа записана с новым тарифом", str(plan[-1:]))

        # --- неизвестное действие не пишется -----------------------------
        # Модуль читает KL_DATA_DIR при импорте, поэтому адрес хранилища
        # задаём до импорта — иначе проверка писала бы в боевую папку.
        os.environ["KL_DATA_DIR"] = data_dir
        from core import audit
        check(audit.log("admin_login", who="t") is True, "известное действие пишется")
        check(audit.log("какое-то_левое") is False, "неизвестное действие отклоняется")
        check(audit.log("backup", who="t", password="секрет", size="1 КБ") is True,
              "секретное поле молча отбрасывается")
        # Время у записей — до секунды, поэтому ищем нужную по признаку, а
        # не «самую свежую»: три записи могли лечь в одну и ту же секунду.
        mine = [r for r in audit.recent(50) if r.get("size") == "1 КБ"]
        check(bool(mine), "обычные поля записаны")
        check(mine and "password" not in mine[0] and "секрет" not in json.dumps(mine[0], ensure_ascii=False),
              "в записи нет пароля", str(mine[:1]))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))

    print("=" * 62)
    if FAILED:
        print(f"  провалено: {len(FAILED)} — " + "; ".join(FAILED[:3]))
        return 1
    print("  все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
