"""Проверка лимитов тарифа: сколько анкет и сколько взрослых.

Зачем: «Семейный» — это два взрослых и до восьми детей, а не «десять кого
угодно». Если лимита нет на сервере, одна семья может завести десять
взрослых анкет за цену одного тарифа. Проверяем, что сервер считает сам,
а не только интерфейс.

Запуск:
    python tools\\check_limits.py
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

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"
PASSWORD = "test-password-123"

FAILED: list[str] = []


def check(cond: bool, msg: str):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def call(path: str, body=None, cookie: str = "", method: str = "") -> tuple[int, dict, str]:
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers,
                                 method=method or ("POST" if body is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            jar = "; ".join(l.split(";")[0] for l in
                            (resp.headers.get_all("Set-Cookie") or []))
            return resp.status, json.loads(resp.read().decode("utf-8")), jar
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw), ""
        except ValueError:
            return exc.code, {"raw": raw}, ""


def birth(name: str, date: str) -> dict:
    return {"name": name, "date": date, "time": "10:00", "place": "Москва",
            "lat": 55.75, "lon": 37.62, "utc": 3}


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_limits_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    # Пароль консоли задаём заранее, чтобы не вытаскивать его из вывода.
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


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    proc, data_dir = start()
    try:
        print("=" * 60)
        print("  лимит тарифа")
        print("=" * 60)

        code, _, jar = call("/api/auth/register", {
            "email": "sem@exam.test", "password": "kl-Test-2026",
            "name": "Семья", "birth_date": "1985-03-01",
            "consent_data": 1})
        check(code == 200 and jar, f"аккаунт создан (код {code})")

        # Школьный тариф: одна анкета, один взрослый.
        code, me, _ = call("/api/auth/me", None, cookie=jar)
        limits = me.get("limits") or {}
        check(limits.get("profiles") == 1,
              f"у базового тарифа одна анкета ({limits.get('profiles')})")

        code, _, _ = call("/api/profiles", birth("Мама", "1985-03-01"), cookie=jar)
        check(code == 200, f"первая анкета создаётся (код {code})")
        code, j, _ = call("/api/profiles", birth("Папа", "1983-06-01"), cookie=jar)
        check(code == 403 and j.get("limit"),
              f"вторая анкета на базовом тарифе закрыта (код {code})")

        # Консоль выдаёт семейный тариф: два взрослых и до восьми детей.
        code, _, admin = call("/api/admin/login", {"password": PASSWORD})
        check(code == 200, f"вход в консоль (код {code})")
        code, j, _ = call("/api/admin/grant",
                          {"email": "sem@exam.test", "plan": "family", "days": 365},
                          cookie=admin)
        check(code == 200, f"тариф выдан (код {code})")

        code, me, _ = call("/api/auth/me", None, cookie=jar)
        check(((me.get("user") or {}).get("plan")) == "family",
              "тариф сменился на семейный")
        check((me.get("limits") or {}).get("adults") == 2,
              "в семейном тарифе два взрослых")

        # Второй взрослый в семейный тариф помещается.
        code, j, _ = call("/api/profiles", birth("Папа", "1983-06-01"), cookie=jar)
        check(code == 200, f"второй взрослый добавляется (код {code})")

        # Третьего — нет: остальные места детские.
        code, j, _ = call("/api/profiles", birth("Бабушка", "1959-06-01"), cookie=jar)
        check(code == 403 and j.get("limit"),
              f"третьего взрослого не добавляют (код {code})")

        # А детей — до восьми: считаем вместе с первым ребёнком.
        kids = [(f"Ребёнок {i}", f"201{i}-0{i + 1}-1{i}") for i in range(1, 9)]
        made = 0
        for name, date in kids:
            code, _, _ = call("/api/profiles", birth(name, date), cookie=jar)
            if code == 200:
                made += 1
            else:
                break
        # Первая анкета в семье уже есть (Мама, взрослая): значит детей
        # помещается восемь, но одна анкета уже занята взрослым.
        check(made >= 7, f"детей добавили до лимита ({made} из 8)")

        code, j, _ = call("/api/profiles", birth("Одиннадцатый", "2019-01-01"),
                          cookie=jar)
        check(code == 403 and j.get("limit"),
              f"лимит анкет не пробить (код {code})")

        code, me, _ = call("/api/auth/me", None, cookie=jar)
        usage = me.get("usage") or {}
        check(usage.get("adults") == 2,
              f"сервер считает взрослых: {usage.get('adults')}")
        check(usage.get("total") == 2 + made,
              f"сервер считает анкеты: {usage.get('total')}")

        # Удаление анкеты место не возвращает: иначе «создал, удалил,
        # создал следующего» давало бы доступ любому числу людей за одну
        # оплату. Создано за период 9 (папа и дети; мама была до оплаты и
        # её слот сбросил грант), удалим две анкеты и проверим.
        code, items, _ = call("/api/profiles", None, cookie=jar)
        ids = [p["id"] for p in (items or [])]
        check(code == 200 and len(ids) == 10,
              f"в списке десять анкет ({len(ids)})")
        code, _, _ = call(f"/api/profiles/{ids[0]}", None, cookie=jar,
                          method="DELETE")
        check(code == 200, f"анкета удалена (код {code})")
        code, _, _ = call("/api/profiles", birth("Новый", "2018-01-01"),
                          cookie=jar)
        check(code == 200,
              f"десятая анкета за период ещё создаётся (код {code})")
        code, items, _ = call("/api/profiles", None, cookie=jar)
        ids = [p["id"] for p in (items or [])]
        code, _, _ = call(f"/api/profiles/{ids[0]}", None, cookie=jar,
                          method="DELETE")
        check(code == 200, f"вторая анкета удалена (код {code})")
        code, j, _ = call("/api/profiles", birth("Ещё один", "2017-02-02"),
                          cookie=jar)
        check(code == 403 and j.get("limit") and "не больше" in
              (j.get("error") or ""),
              f"после удаления лишнюю анкету не создать (код {code}, {j})")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))

    print()
    if FAILED:
        print(f"  провалено: {len(FAILED)}")
        for m in FAILED:
            print(f"    - {m}")
        return 1
    print("  все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
