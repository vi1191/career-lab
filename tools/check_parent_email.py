r"""Проверка исправления почты родителя и лимита на подбор кодов.

Зачем: опечатка в адресе родителя делала аккаунт младше 14 мёртвым — код
согласия уходил не туда, а поменять адрес было негде. Теперь адрес можно
исправлять, пока согласие не подтверждено, и код уходит заново. Второе: код
подтверждения — 4 цифры, и без лимита его перебирают за минуты, поэтому после
5 неверных попыток ввод закрывается на час, а перевыпуск письма ограничен
отдельно (иначе кулдаун обходился бы новой кнопкой «отправить»). Третье:
подтверждение пишется в реестр парой (аккаунт, адрес, назначение) — один
ящик родителя на нескольких детях это норма, а не дубль.

Запуск:
    .venv\Scripts\python.exe tools\check_parent_email.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date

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


def born_aged(years: int) -> str:
    try:
        d = date(TODAY.year - years, TODAY.month, TODAY.day)
    except ValueError:  # 29 февраля
        d = date(TODAY.year - years, TODAY.month, 28)
    return d.isoformat()


def call(path: str, body=None, cookie: str = ""):
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers,
                                 method="POST" if body is not None else "GET")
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


def parent_email_in_db(db_path: str, email: str) -> str:
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT parent_email FROM users WHERE email=?",
                       (email,)).fetchone()
    conn.close()
    return (row[0] if row else "") or ""


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    print("=" * 60)
    print("  почта родителя и лимит подбора кодов")
    print("=" * 60)

    data_dir = tempfile.mkdtemp(prefix="careerlab_pemail_")
    db_path = os.path.join(data_dir, "careerlab.db")
    log_path = os.path.join(data_dir, "reset.log")

    # Порт занят — висит сервер от прошлого запуска: проверка уйдёт в чужую
    # базу и поймает не свою ошибку.
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            print(f"порт {PORT} занят — закройте висевший сервер")
            return 1

    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1",
               # Полные коды в журнале писем — иначе их нечем ввести.
               KL_RESET_LOG_FULL="1")
    env.pop("KL_SMTP_HOST", None)
    env.pop("KL_SMTP_USER", None)
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    log = open(os.path.join(data_dir, "server.log"), "w", encoding="utf-8")
    proc = subprocess.Popen([py, os.path.join(ROOT, "app.py"), "--no-browser"],
                            cwd=ROOT, env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen(BASE + "/api/auth/me", timeout=2).read()
                break
            except urllib.error.HTTPError:
                break
            except OSError:
                time.sleep(0.25)

        def log_text() -> str:
            try:
                with open(log_path, encoding="utf-8") as f:
                    return f.read()
            except OSError:
                return ""

        # Первый зарегистрированный — владелец; нужен служебный аккаунт,
        # чтобы правила доступа считались для обычного человека.
        call("/api/auth/register", {
            "email": "vladelec@example.test", "password": "kl-Test-2026",
            "name": "Владелец", "birth_date": born_aged(40), "consent_data": 1})

        print("-- регистрация младше 14 с опечаткой в адресе --")
        child = "rebenok@example.test"
        typo = "roditel.opchatka@example.test"
        code, reg, jar = call("/api/auth/register", {
            "email": child, "password": "kl-Test-2026", "name": "Ребёнок",
            "birth_date": born_aged(10), "consent_data": 1,
            "parent_email": typo})
        check(code == 200 and jar, f"аккаунт создан (код {code})")
        code, me, _ = call("/api/auth/me", cookie=jar)
        parent = me.get("parent") or {}
        check(parent.get("needed") is True, "сервер ждёт согласия родителя")
        check(parent.get("confirmed") is False, "согласие ещё не подтверждено")
        check(parent.get("email") == typo,
              f"в аккаунте виден адрес с опечаткой ({parent.get('email')})")

        text = log_text()
        old_codes = re.findall(r"code=(\d{4})", text)
        check(bool(old_codes), "код родителя ушёл на ошибочный адрес")
        old_parent_code = old_codes[-1] if old_codes else "0000"
        child_codes = re.findall(r"child_code=(\d{4})", text)
        old_child_code = child_codes[-1] if child_codes else "0000"

        print("\n-- исправление адреса --")
        code, r, _ = call("/api/auth/parent/email",
                          {"parent_email": "просто-строка"}, jar)
        check(code == 400, f"адрес без «@» не принимается (код {code})")
        check(parent_email_in_db(db_path, child) == typo,
              "ошибочный адрес в базе не затёрт мусором")

        good = "roditel@example.test"
        code, r, _ = call("/api/auth/parent/email", {"parent_email": good}, jar)
        check(code == 200, f"новый адрес принят (код {code})")
        check(r.get("email") == good, f"сервер подтвердил адрес ({r.get('email')})")
        check(parent_email_in_db(db_path, child) == good,
              "адрес сохранён в аккаунте")
        text = log_text()
        check(good in text, "код ушёл на новый адрес")
        check(typo in text, "прежнее письмо осталось в журнале — не переписано")

        print("\n-- старый код больше не действует --")
        code, r, _ = call("/api/auth/parent/code",
                          {"code_parent": old_parent_code}, jar)
        check(code == 400, f"код с прежнего адреса отклонён (код {code})")
        check("код родителя не верен" in (r.get("error") or ""),
              f"сервер объяснил причину ({r.get('error')})")

        print("\n-- подтверждение новыми кодами --")
        text = log_text()
        new_parent = re.findall(r"code=(\d{4})", text)[-1]
        new_child = re.findall(r"child_code=(\d{4})", text)[-1]
        check(new_parent != old_parent_code, "новый код отличается от прежнего")
        code, r, _ = call("/api/auth/parent/code",
                          {"code_child": new_child, "code_parent": new_parent},
                          jar)
        check(code == 200, f"оба кода приняты (код {code})")
        check((r.get("parent") or {}).get("confirmed") is True,
              "согласие родителя засчитано")
        check((r.get("email_confirm") or {}).get("confirmed") is True,
              "почта ребёнка подтверждена")

        print("\n-- после подтверждения адрес не меняется --")
        code, r, _ = call("/api/auth/parent/email",
                          {"parent_email": "drugoy@example.test"}, jar)
        check(code == 400, f"смена после согласия закрыта (код {code})")
        check("подтверждено" in (r.get("error") or ""),
              f"сервер объяснил причину ({r.get('error')})")
        check(parent_email_in_db(db_path, child) == good, "адрес не изменился")

        print("\n-- 14 и старше: почты родителя нет --")
        code, _, jar_teen = call("/api/auth/register", {
            "email": "podrostok@example.test", "password": "kl-Test-2026",
            "name": "Подросток", "birth_date": born_aged(15), "consent_data": 1})
        code, r, _ = call("/api/auth/parent/email",
                          {"parent_email": good}, jar_teen)
        check(code == 400, f"подростку смена адреса не нужна (код {code})")
        check("младше" in (r.get("error") or ""),
              f"сервер объяснил причину ({r.get('error')})")

        print("\n-- лимит на подбор кодов --")
        code, _, jar_brute = call("/api/auth/register", {
            "email": "podbor@example.test", "password": "kl-Test-2026",
            "name": "Подбор", "birth_date": born_aged(10), "consent_data": 1,
            "parent_email": "roditel2@example.test"})
        text = log_text()
        right = re.findall(r"child_code=(\d{4})", text)[-1]
        wrong = f"{(int(right) + 1) % 10000:04d}"
        # Порог — 5 неудач (accounts.CODE_MAX_TRIES), кулдаун час. Честный
        # человек опечатывается раз-другой, подбор упирается сразу.
        last = 0
        for _ in range(5):
            last, _, _ = call("/api/auth/parent/code",
                              {"code_child": wrong}, jar_brute)
        check(last == 400, f"пятая неверная попытка ещё отвечает (код {last})")
        code, r, _ = call("/api/auth/parent/code",
                          {"code_child": wrong}, jar_brute)
        check(code == 429, f"шестая — ввод закрыт (код {code})")
        check("подождите" in (r.get("error") or ""),
              f"человеку сказано, сколько ждать ({r.get('error')})")
        # Верный код тоже не проходит, пока лимит не истёк: иначе подбор
        # просто продолжился бы с правильной догадкой.
        code, _, _ = call("/api/auth/parent/code",
                          {"code_child": right}, jar_brute)
        check(code == 429, f"верный код во время блокировки не принимается (код {code})")
        # Счётчик привязан к отпечатку кода, а не к аккаунту: после
        # перевыпуска письма (другой отпечаток) ввод снова открыт. Иначе пять
        # опечаток закрывали бы ввод тому, кто просто попросил письмо заново,
        # — а обход «5 попыток + 15 минут» держится именно на лимите писем.
        code, _, _ = call("/api/auth/parent/resend", {}, jar_brute)
        check(code == 200, f"перевыпуск письма после блокировки проходит (код {code})")
        text = log_text()
        right_new = re.findall(r"child_code=(\d{4})", text)[-1]
        check(right_new != right, "новый код отличается от прежнего")
        code, _, _ = call("/api/auth/parent/code",
                          {"code_child": right_new}, jar_brute)
        check(code == 200, f"верный новый код принимается (код {code})")

        print("\n-- лимит на переотправку письма --")
        # Свежий ребёнок: лимит кодов у него не тронут, а адрес — меняется.
        code, _, jar_mail = call("/api/auth/register", {
            "email": "pochtar@example.test", "password": "kl-Test-2026",
            "name": "Почтарь", "birth_date": born_aged(10), "consent_data": 1,
            "parent_email": "roditel3@example.test"})
        # Порог «одно письмо на адрес в минуту» (accounts.SEND_MIN_GAP).
        # Считается по адресу-цели, а не по аккаунту: у семьи ящик родителя
        # один, и заливать его нельзя, даже если аккаунтов несколько.
        code, _, _ = call("/api/auth/parent/email",
                          {"parent_email": "roditel4@example.test"}, jar_mail)
        check(code == 200, f"первая смена адреса проходит (код {code})")
        code, r, _ = call("/api/auth/parent/email",
                          {"parent_email": "roditel4@example.test"}, jar_mail)
        check(code == 429, f"то же письмо повторно — слишком часто (код {code})")
        check("в минуту" in (r.get("error") or ""),
              f"сервер назвал срок ожидания ({r.get('error')})")
        # Другой адрес в тот же момент проходит: порог по адресу-цели, а не
        # по аккаунту, иначе семья с двумя детьми получила бы 429.
        code, _, _ = call("/api/auth/parent/email",
                          {"parent_email": "roditel5@example.test"}, jar_mail)
        check(code == 200, f"другой адрес в тот же момент проходит (код {code})")

        print("\n-- реестр подтверждений (память по паре аккаунт+адрес) --")
        # Один адрес родителя на нескольких детях — норма семьи: в реестре
        # видно оба аккаунта, и это не помечается как нарушение.
        conn = sqlite3.connect(db_path)
        rows = conn.execute(
            "SELECT email, purpose, COUNT(*) FROM email_confirmations "
            "GROUP BY email, purpose ORDER BY email").fetchall()
        conn.close()
        purposes = {p for _, p, _ in rows}
        check(purposes == {"child", "parent"},
              f"назначения разделены: своя почта и согласие родителя "
              f"({sorted(purposes)})")
        by_addr = {}
        for addr, _, n in rows:
            by_addr[addr] = by_addr.get(addr, 0) + n
        check(sum(by_addr.values()) >= 4,
              f"каждая отправка на своём месте (строк {sum(by_addr.values())})")
        ips = sqlite3.connect(db_path).execute(
            "SELECT COUNT(*) FROM email_confirmations WHERE ip IS NOT NULL "
            "AND ip != ''").fetchone()[0]
        check(ips > 0, f"IP заявки записан (строк с IP: {ips})")

        print("\n-- одноразовые домены --")
        # Код подтверждения на одноразовом ящике ничего не доказывает: адрес
        # создан минуту назад и через час недоступен.
        code, r, _ = call("/api/auth/register", {
            "email": "skazka@mailinator.com", "password": "kl-Test-2026",
            "name": "Сказка", "birth_date": born_aged(15), "consent_data": 1})
        check(code == 400, f"одноразовый домен отклонён (код {code})")
        check("постоянную почту" in (r.get("error") or ""),
              f"сервер объяснил причину ({r.get('error')})")
        code, r, _ = call("/api/auth/register", {
            "email": "real-teen@example.test", "password": "kl-Test-2026",
            "name": "Реал", "birth_date": born_aged(15), "consent_data": 1})
        check(code == 200, f"обычная почта проходит (код {code})")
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
        print("ПРОВАЛЕНО:", ", ".join(FAILED))
        return 1
    print("Все проверки пройдены")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
