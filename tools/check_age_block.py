r"""Проверка закрытия аккаунта: вырос из школьного тарифа и закончился год.

Зачем: школьный тариф бесплатный, и он выдан по дате рождения — когда на
момент регистрации человеку меньше 18. Раньше правило нигде не применялось:
зарегистрировался в 17 и пользовался бесплатно сколько угодно, а «оплата за
год» фактически была бессрочной, потому что plan_until записывался, но не
проверялся. Перед подключением платёжной системы это дыры в деньгах.

Запуск:
    .venv\Scripts\python.exe tools\check_age_block.py
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"
TODAY = date.today()

FAILED: list[str] = []


def check(cond: bool, msg: str):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_age_")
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


def call(path: str, body=None, cookie: str = "", method: str = "GET"):
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers,
                                 method=method)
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


def iso(d: date) -> str:
    return d.isoformat()


def born_aged(years: int, extra_days: int = 0) -> str:
    """Дата рождения, чтобы сегодня человеку было ровно `years` лет.

    Считать «365 * years дней назад» нельзя: високосные годы съезжают, и
    вместо 18 получается 17. Проверка должна быть точной, иначе она ловит
    собственную ошибку, а не ошибку приложения.
    """
    try:
        d = date(TODAY.year - years, TODAY.month, TODAY.day)
    except ValueError:  # 29 февраля
        d = date(TODAY.year - years, TODAY.month, 28)
    return iso(d - timedelta(days=extra_days))


def confirm_email(db_path: str, email: str) -> None:
    """Подтвердить почту в базе.

    SMTP в тестах выключен, код подтверждения лежит в журнале писем. Чтобы
    проверять возраст и срок тарифа, а не правило «14+ без кода», отметку
    ставим напрямую: подтверждение адреса проверяется отдельными тестами.
    """
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE users SET email_confirmed_at=? WHERE email=?",
                 (datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), email))
    conn.commit()
    conn.close()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    sys.path.insert(0, ROOT)
    from core import accounts

    print("=" * 60)
    print("  закрытие аккаунта: 18 лет и конец оплаченного года")
    print("=" * 60)

    # ------------------------------------------------- чистые функции
    print("\n-- проверка даты рождения --")
    today = TODAY
    check(accounts.check_birth_date("") is not None, "пустая дата не проходит")
    check(accounts.check_birth_date("2026-13-01") is not None,
          "кривой месяц не проходит")
    check(accounts.check_birth_date(iso(today + timedelta(days=1))) is not None,
          "дата в будущем не проходит")
    check(accounts.check_birth_date(born_aged(3)) is not None,
          "трёхлетний ребёнок не проходит (сервис для школьников)")
    check(accounts.check_birth_date(born_aged(200)) is not None,
          "200 лет не проходят")
    check(accounts.check_birth_date(born_aged(12)) is None,
          "двенадцатилетний проходит")
    check(accounts.check_birth_date(born_aged(30)) is None,
          "тридцатилетний проходит")

    print("\n-- access_state --")
    # Почта подтверждена: иначе сработает более раннее правило «14+ без
    # подтверждённой почты», и проверка возраста ловила бы не то. Здесь
    # проверяется именно 18 лет и конец оплаченного года.
    base = {"role": "user", "plan": "school", "birth_date": "", "plan_until": "",
            "email_confirmed_at": "2026-01-01T00:00:00"}
    check(accounts.access_state(None)["ok"], "без аккаунта доступ есть")
    check(accounts.access_state({**base, "role": "owner",
                                 "birth_date": born_aged(30)})["ok"],
          "владельцу доступ не закрывают")
    st = accounts.access_state({**base, "plan": "school",
                                "birth_date": born_aged(17, 5)})
    check(st["ok"], "17 лет на школьном тарифе — доступ есть")
    st = accounts.access_state({**base, "plan": "school",
                                "birth_date": born_aged(18, 1)})
    check(not st["ok"] and st["reason"] == "adult",
          f"18 лет на школьном тарифе — доступ закрыт ({st.get('reason')})")
    st = accounts.access_state({**base, "plan": "adult",
                                "birth_date": born_aged(30),
                                "plan_until": iso(today - timedelta(days=1))})
    check(not st["ok"] and st["reason"] == "expired",
          f"прошёл год взрослого тарифа — доступ закрыт ({st.get('reason')})")
    st = accounts.access_state({**base, "plan": "adult",
                                "birth_date": born_aged(30),
                                "plan_until": iso(today + timedelta(days=10))})
    check(st["ok"], "оплаченный год ещё идёт — доступ есть")
    st = accounts.access_state({**base, "plan": "school",
                                "birth_date": born_aged(15),
                                "plan_until": iso(today - timedelta(days=400))})
    check(st["ok"], "школьный тариф срока не имеет — «бесплатный всегда»")
    st = accounts.access_state({**base, "birth_date": ""})
    check(st["ok"], "без даты рождения возраст не блокирует")
    # Устаревший план «free» — не «бесплатный навсегда», а «тариф не выбран»:
    # иначе взрослый с таким планом пользовался бы сервисом даром.
    st = accounts.access_state({**base, "plan": "free", "birth_date": ""})
    check(not st["ok"] and st["reason"] == "noplan",
          f"устаревший план «free» — «тариф не выбран» ({st.get('reason')})")
    # Взрослому школьный тариф не предлагают: school_ok — только до 18.
    st = accounts.access_state({**base, "plan": "adult", "birth_date": born_aged(30)})
    check(not st["ok"] and not st.get("school_ok"),
          "взрослому школьный тариф не предлагается")

    # --------------------------------------------------- живой сервер
    proc, data_dir = start()
    db_path = os.path.join(data_dir, "careerlab.db")
    try:
        print("\n-- регистрация школьника --")
        # Первый зарегистрированный становится владельцем, а владельца
        # блокировка не касается — значит нужен отдельный «служебный»
        # аккаунт, иначе проверка поймает собственный обход.
        call("/api/auth/register", {
            "email": "vladelec@example.test", "password": "kl-Test-2026",
            "name": "Владелец", "birth_date": born_aged(35),
            "consent_data": 1,
        }, method="POST")

        born_kid = born_aged(17, 5)
        code, r, cookie = call("/api/auth/register", {
            "email": "podrostok@example.test", "password": "kl-Test-2026",
            "name": "Подросток", "birth_date": born_kid,
            "parent_email": "roditel@example.test",
            "consent_data": 1, "consent_parent": 1,
        }, method="POST")
        check(code == 200, f"подросток зарегистрировался (код {code})")
        check((r.get("user") or {}).get("plan") == "school",
              "тариф школьный сразу")
        # Почта подтверждена: иначе доступ закрыт правилом «14+ без кода»,
        # и проверка возраста ловила бы не то.
        confirm_email(db_path, "podrostok@example.test")

        # 14 и старше согласие человек даёт сам (ч. 6 ст. 9 152-ФЗ): почта
        # родителя не нужна. Младше 14 без неё аккаунт не создаётся.
        code, r, _ = call("/api/auth/register", {
            "email": "samostoyatelny@example.test", "password": "kl-Test-2026",
            "name": "Самостоятельный", "birth_date": born_aged(15),
            "consent_data": 1,
        }, method="POST")
        check(code == 200,
              f"15 лет без почты родителя создаётся (код {code})")
        code, r, _ = call("/api/auth/register", {
            "email": "desyatiletniy@example.test", "password": "kl-Test-2026",
            "name": "Малыш2", "birth_date": born_aged(10),
            "consent_data": 1,
        }, method="POST")
        check(code == 400,
              f"10 лет без почты родителя не создаётся (код {code})")
        check("родителя" in (r.get("error") or ""),
              f"сервер объяснил причину: {r.get('error')}")

        # Дата в будущем и «младше школьного» — на регистрации.
        code, r, _ = call("/api/auth/register", {
            "email": "budushchee@example.test", "password": "kl-Test-2026",
            "name": "Будущий", "birth_date": iso(today + timedelta(days=3)),
            "consent_data": 1,
        }, method="POST")
        check(code == 400, f"дата в будущем отклонена на регистрации (код {code})")
        check("будущем" in (r.get("error") or ""),
              f"сервер объяснил причину: {r.get('error')}")

        code, r, _ = call("/api/auth/register", {
            "email": "malish@example.test", "password": "kl-Test-2026",
            "name": "Малыш", "birth_date": born_aged(2),
            "consent_data": 1,
        }, method="POST")
        check(code == 400, f"«Маша 2026 года рождения» не создаётся (код {code})")
        check("от 6 лет" in (r.get("error") or ""),
              f"сервер объяснил причину: {r.get('error')}")

        print("\n-- до совершеннолетия всё открыто --")
        code, me, _ = call("/api/auth/me", cookie=cookie)
        check(code == 200 and me["access"]["ok"],
              "пока 17 лет — доступ открыт")
        code, items, _ = call("/api/profiles", cookie=cookie)
        check(code == 200, f"анкеты отдаются (код {code})")

        # Школьник, застрявший без тарифа, возвращается сам: школьный
        # тариф бесплатный, и держать его за экраном «выберите тариф»
        # незачем. Проверяем на устаревшем плане «free» — именно так
        # выглядят аккаунты, заведённые до витрины тарифов.
        conn = sqlite3.connect(db_path)
        conn.execute("UPDATE users SET plan='free', plan_until='' WHERE email=?",
                     ("podrostok@example.test",))
        conn.commit()
        conn.close()
        print("\n-- школьник выбирает бесплатный тариф сам --")
        code, r, _ = call("/api/plan", {"plan": "school"}, cookie, "POST")
        check(code == 200 and r.get("ok"),
              f"школьный тариф выдан без оплаты (код {code})")
        code, me, _ = call("/api/auth/me", cookie=cookie)
        check(me["access"]["ok"], "доступ вернулся, профиль открыт")
        # Платный тариф через этот маршрут не выдать: иначе «бесплатный
        # школьный» превратился бы в «любой тариф бесплатно».
        code, r, _ = call("/api/plan", {"plan": "adult"}, cookie, "POST")
        check(code == 400, f"платный тариф так не выбрать (код {code})")

        # Год прошёл: меняем дату в базе — это единственный способ
        # смоделировать время, дата рождения иначе не меняется.
        conn = sqlite3.connect(db_path)
        conn.execute("UPDATE users SET birth_date=? WHERE email=?",
                     (born_aged(18, 1), "podrostok@example.test"))
        conn.commit()
        conn.close()

        print("\n-- исполнилось 18 --")
        code, me, _ = call("/api/auth/me", cookie=cookie)
        check(code == 200, "войти можно и после закрытия")
        acc = (me or {}).get("access") or {}
        check(not acc.get("ok"), "доступ закрыт")
        check(acc.get("reason") == "adult", f"причина «adult» ({acc.get('reason')})")
        check("18" in (acc.get("message") or ""),
              "человеку объясняют, почему закрыли")

        code, items, _ = call("/api/profiles", cookie=cookie)
        check(code == 403 and items.get("blocked"),
              f"анкеты закрыты (код {code})")
        code, items, _ = call("/api/tests", cookie=cookie)
        check(code == 403, f"тесты закрыты (код {code})")
        code, prof, _ = call("/api/cosmos?profile=net-takogo", cookie=cookie)
        check(code == 404, f"чужую анкету через космос не достать (код {code})")

        # Выросшему школьный тариф уже не вернут: он платный, и кнопка на
        # экране блокировки ему не полагается.
        code, r, _ = call("/api/plan", {"plan": "school"}, cookie, "POST")
        check(code == 403, f"в 18 школьный тариф не выдают (код {code})")
        check("18" in (r.get("error") or ""),
              f"сервер объяснил, что делать: {r.get('error')}")

        # Оплатить и удалить аккаунт закрытый человек должен уметь:
        # иначе из блокировки не было бы выхода. Оплата требует
        # подтверждённой почты — ставим отметку напрямую, здесь проверяется
        # именно выход из блокировки, а не подтверждение адреса.
        conn = sqlite3.connect(db_path)
        conn.execute(
            "UPDATE users SET email_confirmed_at=? WHERE email=?",
            (datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
             "podrostok@example.test"))
        conn.commit()
        conn.close()
        code, order, _ = call("/api/orders", {"plan": "adult"}, cookie=cookie,
                              method="POST")
        check(code == 200, f"заказ на тариф оформляется (код {code})")
        code, r, _ = call("/api/auth/account", cookie=cookie, method="DELETE")
        check(code == 200, f"аккаунт можно удалить (код {code})")

        print("\n-- продление возвращает доступ --")
        code, r, cookie2 = call("/api/auth/register", {
            "email": "vprosel@example.test", "password": "kl-Test-2026",
            "name": "Взрослый", "birth_date": born_aged(30),
            "consent_data": 1,
        }, method="POST")
        confirm_email(db_path, "vprosel@example.test")
        conn = sqlite3.connect(db_path)
        conn.execute("UPDATE users SET plan='adult', plan_until=? WHERE email=?",
                     (iso(today + timedelta(days=100)), "vprosel@example.test"))
        conn.commit()
        conn.close()
        code, me, _ = call("/api/auth/me", cookie=cookie2)
        check(me["access"]["ok"], "оплаченный год — доступ открыт")

        conn = sqlite3.connect(db_path)
        conn.execute("UPDATE users SET plan_until=? WHERE email=?",
                     (iso(today - timedelta(days=1)), "vprosel@example.test"))
        conn.commit()
        conn.close()
        code, me, _ = call("/api/auth/me", cookie=cookie2)
        acc = (me or {}).get("access") or {}
        check(not acc.get("ok") and acc.get("reason") == "expired",
              f"год закончился — доступ закрыт ({acc.get('reason')})")
        code, items, _ = call("/api/profiles", cookie=cookie2)
        check(code == 403, f"анкеты закрыты после конца года (код {code})")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        _harness.cleanup(FAILED, data_dir,
                         os.path.join(data_dir, "server.log"))

    print()
    if FAILED:
        print("ПРОВАЛОВ:", len(FAILED))
        for f in FAILED:
            print("  -", f)
        return 1
    print("все проверки пройдены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
