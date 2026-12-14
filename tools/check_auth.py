"""Проверка мультипользовательского режима: вход, права, изоляция анкет.

Зачем: на сервере анкеты разных людей лежат в одной базе. Если где-то
забыть проверку владельца, чужая анкета станет видна целиком — и это
нельзя увидеть глазами, нужен тест.

Тест поднимает отдельный сервер на своём порту и в отдельной папке
данных, поэтому рабочие анкеты не трогает.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_auth.py
"""
from __future__ import annotations

import json
import os
import shutil
import socket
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

PASSWORD = "koroleva-2026"

FAILED: list[str] = []


def ok(msg: str):
    print(f"  ok    {msg}")


def check(cond: bool, msg: str):
    """Не прерывает тест: нужно увидеть все провалы сразу, а не первый."""
    if cond:
        ok(msg)
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


# ------------------------------------------------------------------ клиент

def call(path: str, data=None, cookie: str = "", method: str = "",
         forwarded: str = "", headers_extra: dict | None = None,
         raw: bool = False):
    """Запрос к серверу. Возвращает (код, json, cookie-строка, заголовки)."""
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    if forwarded:
        # Так nginx передаёт адрес настоящего посетителя.
        headers["X-Forwarded-For"] = forwarded
    headers.update(headers_extra or {})
    body = json.dumps(data).encode("utf-8") if data is not None else None
    verb = method or ("POST" if body is not None else "GET")
    req = urllib.request.Request(BASE + path, data=body, headers=headers,
                                 method=verb)
    try:
        resp = urllib.request.urlopen(req, timeout=15)
        code, raw_body, hdrs = resp.status, resp.read(), resp.headers
    except urllib.error.HTTPError as exc:
        code, raw_body, hdrs = exc.code, exc.read(), exc.headers
    try:
        payload = json.loads(raw_body)
    except ValueError:
        payload = {}
    # Собираем куки в одну строку для следующих запросов.
    jar = {}
    for line in (hdrs.get_all("Set-Cookie") or []):
        name, _, value = line.split(";")[0].partition("=")
        if value:
            jar[name.strip()] = value.strip()
        else:
            jar.pop(name.strip(), None)
    if raw:
        return code, payload, "; ".join(f"{k}={v}" for k, v in jar.items()), hdrs
    return code, payload, "; ".join(f"{k}={v}" for k, v in jar.items())


def login(email: str, password: str) -> str:
    _, j, cookie = call("/api/auth/login", {"email": email, "password": password})
    return cookie if j.get("ok") else ""


# ------------------------------------------------------------------ сервер

def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_auth_")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    # Вывод сервера пишем в файл: если он упадёт на старте, без этого
    # тест сообщит только «порт не поднялся» и ничего не покажет.
    log_path = os.path.join(data_dir, "server.log")
    log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen([py, os.path.join(ROOT, "app.py"), "--no-browser"],
                            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    # Ждём не открытого порта, а ответа по HTTP: connect_ex с таймаутом на
    # Windows упорно возвращает «не готово», даже когда сервер уже отвечает.
    for _ in range(80):
        try:
            urllib.request.urlopen(BASE + "/api/auth/me", timeout=2).read()
            return proc, data_dir
        except urllib.error.HTTPError:
            return proc, data_dir
        except OSError:
            time.sleep(0.25)
    proc.terminate()
    try:
        log.close()
        print(open(log_path, encoding="utf-8").read()[-3000:])
    except OSError:
        pass
    raise RuntimeError(f"сервер не поднял порт {PORT}")


# ------------------------------------------------------------------ тесты

def test_guest():
    code, j, _ = call("/api/auth/me")
    check(code == 200 and j.get("multiuser") is True and j.get("user") is None,
          "гость: multiuser=true, пользователя нет")

    code, j, _ = call("/api/profiles")
    check(code == 401 and j.get("auth") is True,
          "гость: /api/profiles — 401 с пометкой auth, фронт покажет вход")


def test_register_validation():
    code, _, _ = call("/api/auth/register",
                      {"email": "нет-собаки", "password": PASSWORD,
                       "consent_data": 1})
    check(code == 400, "регистрация без @ — 400")

    code, j, _ = call("/api/auth/register",
                      {"email": "a@b.ru", "password": "123",
                       "consent_data": 1})
    check(code == 400 and "8" in (j.get("error") or ""),
          "короткий пароль — 400 с объяснением")

    code, _, _ = call("/api/auth/register",
                      {"email": "a@b.ru", "password": "12345678",
                       "consent_data": 1})
    check(code == 400, "пароль из одних цифр — 400")

    # Без согласия на обработку ПДн аккаунт не создаётся: галочку
    # проверяет сервер, а не только браузер.
    code, j, _ = call("/api/auth/register",
                      {"email": "sobitie@test.ru", "password": PASSWORD})
    check(code == 400 and "согласие" in (j.get("error") or "").lower(),
          f"регистрация без согласия — 400 (код {code})")


def activate_account(db_path: str, email: str):
    """Сделать аккаунт рабочим напрямую в базе: почта подтверждена, тариф
    оплачен.

    Взрослый регистрируется с тарифом «Взрослый» и пустым сроком: до
    подтверждения почты и до оплаты анкеты не сохраняются. Проверке изоляции
    нужен рабочий аккаунт, а не касса — подтверждение и оплату проверяют
    отдельные наборы (check_email_confirm, check_payments).
    """
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE users SET plan='adult', plan_until=?, "
                 "email_confirmed_at=? WHERE email=?",
                 ((date.today() + timedelta(days=30)).isoformat(),
                  datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), email))
    conn.commit()
    conn.close()


def test_two_users(data_dir: str):
    # Даты рождения совпадают с датами анкет в test_isolation: дата
    # аккаунта задаётся один раз и не меняется, поэтому анкета обязана
    # приходить с той же датой.
    code, j, c1 = call("/api/auth/register",
                       {"email": "pervaya@test.ru", "password": PASSWORD,
                        "name": "Первая", "birth_date": "1995-05-05",
                        "consent_data": 1})
    check(code == 200 and j.get("ok"), "регистрация первой")
    if not c1:
        FAILED.append("регистрация не выдала куку сессии")
        return "", ""

    code, j, _ = call("/api/auth/register",
                      {"email": "Pervaya@test.ru", "password": PASSWORD,
                       "birth_date": "1995-05-05", "consent_data": 1})
    check(code == 400 and "уже зарегистрирована" in (j.get("error") or ""),
          "та же почта вторично — 400 (регистр не важен)")

    _, j, c2 = call("/api/auth/register",
                    {"email": "vtoraya@test.ru", "password": PASSWORD,
                     "birth_date": "1996-06-06", "consent_data": 1})
    check(bool(c2), "регистрация второй")

    # Взрослый после регистрации получает тариф «Взрослый» без срока, а до
    # подтверждения почты доступ вообще закрыт: анкеты не сохраняются (это
    # правило, а не изоляция). Здесь проверяется изоляция анкет — почту и
    # оплату проверяют check_email_confirm и check_payments.
    activate_account(os.path.join(data_dir, "careerlab.db"), "vtoraya@test.ru")

    code, j, _ = call("/api/auth/me", cookie=c1)
    check(code == 200 and j["user"]["email"] == "pervaya@test.ru",
          "вход по куке определяется")

    code, j, _ = call("/api/auth/login", {"email": "pervaya@test.ru",
                                          "password": "ne-parol"})
    check(code == 403 and "не подходят" in (j.get("error") or ""),
          "неверный пароль — 403 без подсказки, что именно не так")
    return c1, c2


def test_isolation(c1: str, c2: str):
    birth = {"name": "ПерваяPerson", "date": "1995-05-05", "time": "14:00",
             "place": "Москва", "lat": 55.75, "lon": 37.62}
    code, prof, _ = call("/api/profiles", birth, cookie=c1)
    if code != 200:
        FAILED.append(f"первая не смогла создать анкету: {code} {prof}")
        return
    pid = prof["id"]
    ok(f"первая создала анкету {pid}")

    code, saved, _ = call("/api/profiles",
                          dict(birth, name="ВтораяPerson", date="1996-06-06"),
                          cookie=c2)
    if code != 200:
        # Молча пропущенный отказ раньше превращался в непонятное «вторая
        # видит только свою анкету» — показываем настоящую причину.
        FAILED.append(f"вторая не смогла создать анкету: {code} {saved}")

    _, mine, _ = call("/api/profiles", cookie=c1)
    _, theirs, _ = call("/api/profiles", cookie=c2)
    check(len(mine) == 1 and mine[0]["id"] == pid,
          "первая видит только свою анкету")
    check(len(theirs) == 1 and pid not in [e["id"] for e in theirs],
          "вторая видит только свою анкету")

    code, _, _ = call(f"/api/profiles/{pid}", cookie=c2)
    check(code == 404, "вторая читает чужую анкету — 404, а не 403")

    for tail in ("portrait", "typology"):
        code, _, _ = call(f"/api/profiles/{pid}/{tail}", cookie=c2)
        check(code == 404, f"вторая открывает чужой {tail} — 404")
    code, _, _ = call(f"/api/cosmos?profile={pid}", cookie=c2)
    check(code == 404, "вторая открывает чужой космос — 404")

    code, _, _ = call(f"/api/profiles/{pid}", cookie=c2, method="DELETE")
    check(code == 403, "вторая удаляет чужую анкету — 403")

    # Перезапись по тому же id не должна отнимать анкету у владельца.
    code, _, _ = call("/api/profiles", dict(birth), cookie=c2)
    check(code == 403, "вторая сохраняет анкету с чужим id — 403")
    code, _, _ = call(f"/api/profiles/{pid}", cookie=c1)
    check(code == 200, "после попытки чужого анкета на месте")

    code, _, _ = call("/api/profiles", dict(birth), cookie="")
    check(code == 401, "гость сохраняет анкету — 401")

    code, _, _ = call(f"/api/profiles/{pid}", cookie=c1, method="DELETE")
    check(code == 200, "первая удаляет свою анкету")


def test_logout(c1: str):
    code, j, _ = call("/api/auth/logout", {}, cookie=c1)
    check(code == 200 and j.get("ok"), "выход прошёл")
    code, _, _ = call("/api/profiles", cookie=c1)
    check(code == 401, "после выхода прежняя кука не работает")
    check(bool(login("pervaya@test.ru", PASSWORD)), "после выхода можно войти снова")


def test_password_change():
    c = login("vtoraya@test.ru", PASSWORD)
    if not c:
        FAILED.append("вторая не смогла войти для смены пароля")
        return
    code, _, _ = call("/api/auth/password", {"password": "short"}, cookie=c)
    check(code == 400, "смена пароля на короткий — 400")

    code, _, _ = call("/api/auth/password", {"password": "novyj-parol-99"}, cookie=c)
    check(code == 200, "смена пароля прошла")

    code, _, _ = call("/api/profiles", cookie=c)
    check(code == 401, "смена пароля разлогинивает все устройства")

    check(bool(login("vtoraya@test.ru", "novyj-parol-99")), "новый пароль пускает")
    check(not login("vtoraya@test.ru", PASSWORD), "старый пароль не пускает")


def test_bruteforce():
    """Подбор пароля должен упираться в блокировку, а не продолжаться вечно."""
    # Порог берётся из accounts.MAX_TRIES, а не зашит в тест: иначе смена
    # порога ломает проверку, хотя защита от подбора работает.
    sys.path.insert(0, ROOT)
    from core import accounts
    last = 0
    for i in range(accounts.MAX_TRIES + 5):
        code, _, _ = call("/api/auth/login", {"email": "pervaya@test.ru",
                                              "password": f"podbor-{i}"})
        last = code
        if code == 429:
            break
    check(last == 429, f"после серии неверных попыток вход блокируется (код {last})")
    check(accounts.MAX_TRIES >= 10,
          f"порог попыток не зажат до неудобного ({accounts.MAX_TRIES})")


def test_forwarded_for():
    """За nginx адрес посетителя приходит в X-Forwarded-For.

    Без этого все посетители выглядели бы одним адресом 127.0.0.1,
    и один злоумышленник заблокировал бы вход всему сайту.
    """
    from core import accounts as _acc
    last = 0
    for i in range(_acc.MAX_TRIES + 5):
        code, _, _ = call("/api/auth/login",
                          {"email": "pervaya@test.ru", "password": f"xff-{i}"},
                          forwarded="9.9.9.9")
        last = code
        if code == 429:
            break
    check(last == 429, "подбор с одного адреса блокируется (X-Forwarded-For)")

    code, _, _ = call("/api/auth/login",
                      {"email": "pervaya@test.ru", "password": "ne-parol"},
                      forwarded="8.8.8.8")
    check(code == 403, "другой посетитель не заблокирован чужими попытками")

    code, _, ck = call("/api/auth/login",
                       {"email": "pervaya@test.ru", "password": PASSWORD},
                       forwarded="8.8.8.8")
    check(code == 200 and bool(ck), "другой посетитель может войти")


def test_headers():
    """Заголовки безопасности и HEAD.

    Без них браузер может угадать тип файла и выполнить картинку как
    скрипт, встроить сайт в чужую рамку и отправить адрес страницы
    наружу. Это не абстракция: проверяется то, что реально уходит в сеть.
    """
    code, _, _, h = call("/", raw=True)
    check(code == 200, "главная отдаётся")
    check((h.get("X-Content-Type-Options") or "").lower() == "nosniff",
          "X-Content-Type-Options: nosniff")
    check((h.get("X-Frame-Options") or "").upper() == "DENY",
          "X-Frame-Options: DENY — сайт нельзя встроить в чужую рамку")
    check("Content-Security-Policy" in h, "Content-Security-Policy на месте")
    csp = h.get("Content-Security-Policy") or ""
    check("script-src 'self'" in csp and "unsafe-eval" not in csp,
          "CSP: скрипты только свои, без unsafe-eval")
    check((h.get("Referrer-Policy") or "").startswith("strict-origin"),
          "Referrer-Policy не пускает адрес страницы наружу")

    code, _, _, h = call("/", method="HEAD", raw=True)
    check(code == 200, "HEAD отвечает 200, а не 501")


def test_csrf():
    """Запрос с чужого сайта не должен менять данные."""
    code, _, _ = call("/api/auth/login",
                      {"email": "pervaya@test.ru", "password": PASSWORD},
                      headers_extra={"Origin": "https://evil.example"})
    check(code == 403, "вход с чужого Origin отклонён")

    code, _, _ = call("/api/auth/login",
                      {"email": "pervaya@test.ru", "password": PASSWORD},
                      headers_extra={"Origin": BASE})
    check(code in (200, 429), "вход со своего Origin проходит")


def test_owner_role():
    """Первый аккаунт — владелец; консоль ему открыта без второго пароля."""
    _, j, c = call("/api/auth/login",
                   {"email": "pervaya@test.ru", "password": PASSWORD})
    check((j.get("user") or {}).get("role") == "owner",
          "первый аккаунт получил роль owner")
    code, j, _ = call("/api/admin/live", cookie=c)
    check(code == 200 and "today" in j,
          "владелец видит живые цифры без пароля консоли")

    _, j2, c2 = call("/api/auth/login",
                     {"email": "vtoraya@test.ru", "password": PASSWORD})
    check((j2.get("user") or {}).get("role") == "user",
          "второй аккаунт — обычный пользователь")
    code, _, _ = call("/api/admin/live", cookie=c2)
    check(code == 403, "обычному пользователю консоль закрыта")
    code, _, _ = call("/api/admin/stats", cookie=c2)
    check(code == 403, "обычному пользователю статистика закрыта")


def test_session_token_not_plain(data_dir: str):
    """В базе лежит отпечаток токена, а не сам токен.

    Иначе любой, кто получит файл базы (бэкап, чужая служба), получит и
    все активные сессии — готовые ключи к аккаунтам.
    """
    import sqlite3
    db_path = os.path.join(data_dir, "careerlab.db")
    if not os.path.isfile(db_path):
        check(False, "база не найдена для проверки токенов")
        return
    con = sqlite3.connect(db_path)
    try:
        rows = con.execute("SELECT token FROM sessions").fetchall()
    finally:
        con.close()
    check(bool(rows), "сессии в базе есть")
    check(all(len(r[0]) == 64 for r in rows),
          "токены в базе — 64-символьные отпечатки SHA-256, не сами токены")


def test_live_counts_stable(data_dir: str):
    """Повторный замер нагрузки не обнуляет анкеты и сессии.

    Соединение SQLite живёт в потоке и переиспользуется. Если закрыть его
    после одного чтения (так и было в core/load.py), следующий замер получает
    закрытое соединение, падает в except и отдаёт нули — панель «Пульс»
    показывает «анкет: 0» до самой перезагрузки службы.
    """
    import sqlite3
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    env = dict(os.environ, KL_DATA_DIR=data_dir, KL_MULTIUSER="1")
    code = ("from core import load\n"
            "a = load.snapshot(); load.invalidate()\n"
            "b = load.snapshot(); load.invalidate()\n"
            "c = load.snapshot()\n"
            "print(a['profiles'], a['sessions'], b['profiles'], b['sessions'], "
            "c['profiles'], c['sessions'])\n")
    try:
        r = subprocess.run([py, "-c", code], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=90)
        got = [int(x) for x in r.stdout.split()]
    except Exception as e:
        check(False, f"замер нагрузки не получился: {e}")
        return
    con = sqlite3.connect(os.path.join(data_dir, "careerlab.db"))
    try:
        real = (con.execute("SELECT COUNT(*) FROM profiles").fetchone()[0],
                con.execute("SELECT COUNT(*) FROM sessions WHERE expires_at > ?",
                            (time.strftime("%Y-%m-%dT%H:%M:%S"),)).fetchone()[0])
    finally:
        con.close()
    check(len(got) == 6, f"замер вернул шесть чисел ({got})")
    check(got[0] == got[2] == got[4] == real[0],
          f"анкеты видны во всех трёх замерах ({real[0]}, {got[::2]})")
    check(got[1] == got[3] == got[5] == real[1],
          f"сессии видны во всех трёх замерах ({real[1]}, {got[1::2]})")


# ------------------------------------------------------------------ запуск

def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    with socket.socket() as s:
        s.settimeout(0.4)
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            print(f"порт {PORT} уже занят — закройте прошлый тест")
            return 1

    proc, data_dir = start()
    try:
        print("=" * 60)
        print("  аккаунты и изоляция анкет")
        print("=" * 60)
        test_guest()
        test_register_validation()
        c1, c2 = test_two_users(data_dir)
        if c1 and c2:
            test_isolation(c1, c2)
            test_logout(c1)
        test_headers()
        test_csrf()
        test_owner_role()
        test_session_token_not_plain(data_dir)
        test_live_counts_stable(data_dir)
        test_password_change()
        test_bruteforce()
        test_forwarded_for()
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
