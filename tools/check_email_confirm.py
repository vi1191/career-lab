r"""Проверка подтверждения почты кодом.

Зачем: до этого проверка почты ограничивалась видом строки, и зарегистрироваться
можно было на любой выдуманный адрес. Последствия: сброс пароля уходит в
пустоту, чек по 54-ФЗ — тоже, и человек теряет доступ, за который уже
заплатил. Поэтому оплата закрыта до подтверждения почты кодом из письма.

Проверяется:
  - при регистрации почта не подтверждена, письма уходят (код и приветствие);
  - заказ на платный тариф без подтверждения отклонён и объяснён;
  - неверный код не принимается, верный подтверждает почту;
  - повторное подтверждение не ломает отметку и не создаёт дублей;
  - после подтверждения заказ создаётся;
  - подтверждённой почте код не пересылают;
  - сброс пароля закрывает вопрос подтверждения: владение ящиком доказано.

Запуск:
    .venv\Scripts\python.exe tools\check_email_confirm.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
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
            raw = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(raw), jar
            except ValueError:
                return resp.status, {"raw": raw}, jar
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw), ""
        except ValueError:
            return exc.code, {"raw": raw}, ""


def get(path: str, cookie: str = ""):
    return call(path, None, cookie)


def main() -> int:
    data_dir = tempfile.mkdtemp(prefix="careerlab_mail_")
    db_path = os.path.join(data_dir, "careerlab.db")
    log_path = os.path.join(data_dir, "reset.log")
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1",
               # Письма никуда не уходят: SMTP не настроен, ссылки пишутся
               # в файл. Полный текст — чтобы проверить путь подтверждения.
               KL_RESET_LOG_FULL="1")
    env.pop("KL_SMTP_HOST", None)
    env.pop("KL_SMTP_USER", None)
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(os.path.join(data_dir, "server.log"), "w", encoding="utf-8")
    proc = subprocess.Popen([str(py), str(ROOT / "app.py"), "--no-browser"],
                            cwd=str(ROOT), env=env, stdout=log,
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

        print("-- регистрация --")
        code, reg, jar = call("/api/auth/register", {
            "email": "pochta@example.test", "password": "kl-Test-2026",
            "name": "Почта", "birth_date": "1990-05-01",
            "consent_data": 1,
        }, method="POST")
        check(code == 200 and jar, f"аккаунт создан (код {code})")

        code, me, _ = get("/api/auth/me", jar)
        st = (me or {}).get("email_confirm") or {}
        check(st.get("needed") is True, "статус почты есть в ответе")
        check(st.get("confirmed") is False,
              "сразу после регистрации почта не подтверждена")
        check(st.get("email") == "pochta@example.test", "почта показана человеку")

        # Письма при регистрации: только код подтверждения. Благодарность
        # ещё не ушла — она придёт после ввода кода (активации аккаунта).
        text = Path(log_path).read_text(encoding="utf-8") if os.path.exists(log_path) else ""
        check("pochta@example.test" in text, "письмо записано в журнал")
        check("email_code=" in text, "есть код подтверждения (ссылки нет)")
        check("welcome" not in text,
              "благодарности при регистрации нет — только код")
        check("confirm?token=" not in text, "ссылка подтверждения не отправляется")

        print("\n-- оплата без подтверждения --")
        code, order, _ = call("/api/orders", {"plan": "adult"}, jar, "POST")
        check(code == 403, f"заказ на платный тариф закрыт (код {code})")
        check(order.get("need_email") is True, "сервер назвал причину")
        check("подтвердите почту" in (order.get("error") or ""),
              "человеку объяснено, что делать")

        code, me, _ = get("/api/auth/me", jar)
        check((me.get("usage") or {}).get("profiles", 0) == 0,
              "анкета при этом не потерялась")

        print("\n-- подтверждение --")
        found = re.search(r"email_code=(\d{4})", text)
        check(bool(found), "код подтверждения найден в журнале")
        if not found:
            return 1
        code4 = found.group(1)
        # Неверный код не должен приниматься: 4 цифры подбираются, но
        # проверка обязана отличить соседнюю комбинацию.
        wrong = f"{(int(code4) + 1) % 10000:04d}"
        code, r, _ = call("/api/auth/parent/code",
                          {"code_child": wrong}, jar, "POST")
        check(code == 400, f"неверный код отклонён (код {code})")
        code, r, _ = call("/api/auth/parent/code",
                          {"code_child": code4}, jar, "POST")
        check(code == 200, f"код принят (код {code})")
        check((r.get("email_confirm") or {}).get("confirmed") is True,
              "в ответе видно, что почта подтверждена")
        # Благодарность уходит именно после активации кодом.
        text = Path(log_path).read_text(encoding="utf-8")
        check("welcome" in text, "благодарность ушла после активации")

        code, me, _ = get("/api/auth/me", jar)
        check((me.get("email_confirm") or {}).get("confirmed") is True,
              "отметка стоит")

        # Повторный ввод кода не должен ломать отметку и не создаёт дублей.
        code, r, _ = call("/api/auth/parent/code",
                          {"code_child": code4}, jar, "POST")
        check(code == 400, "использованный код повторно не принимается")
        conn = sqlite3.connect(db_path)
        n = conn.execute("SELECT COUNT(*) FROM email_confirmations").fetchone()[0]
        conn.close()
        check(n == 1, f"дубликатов нет ({n})")

        print("\n-- оплата после подтверждения --")
        code, order, _ = call("/api/orders", {"plan": "adult"}, jar, "POST")
        check(code == 200, f"заказ создаётся (код {code})")
        check(order.get("status") == "created",
              f"доступ сам не включился ({order.get('status')})")

        print("\n-- пересылка письма --")
        # Кнопка «Отправить заново» в профиле ходит в parent/resend: для 14+
        # он пересылает код почты, для младше 14 — коды ребёнка и родителя.
        code, r, _ = call("/api/auth/parent/resend", {}, jar, "POST")
        check(code == 200 and r.get("sent") is False,
              "подтверждённой почте код не пересылают")
        code, r, _ = call("/api/auth/email/resend", {}, jar, "POST")
        check(code == 200 and r.get("sent") is False,
              "и по прямому адресу тоже")

        print("\n-- сброс пароля закрывает вопрос --")
        code, reg2, jar2 = call("/api/auth/register", {
            "email": "zabyl@example.test", "password": "kl-Test-2026",
            "name": "Забыл", "birth_date": "1988-03-03",
            "consent_data": 1,
        }, method="POST")
        check(code == 200, f"второй аккаунт создан (код {code})")
        # Второй аккаунт — не владелец, поэтому для него работает блокировка
        # по неподтверждённой почте. Первый в свежей базе становится owner,
        # и его access_state всегда ok, так что блокировку проверяем здесь.
        code, me2, _ = get("/api/auth/me", jar2)
        acc = me2.get("access") or {}
        check(acc.get("ok") is False and acc.get("reason") == "email",
              f"до кода доступ закрыт (reason={acc.get('reason')})")
        call("/api/auth/forgot", {"email": "zabyl@example.test"}, method="POST")
        text = Path(log_path).read_text(encoding="utf-8")
        # С находки Б4 вместо ссылки ?reset= приходит голый токен —
        # последнее поле строки; старый формат поддержан на случай отката.
        last = text.splitlines()[-1]
        reset = (re.search(r"\?reset=([A-Za-z0-9_\-]+)", last)
                 or re.search(r"([A-Za-z0-9_\-]{20,})\s*$", last))
        check(bool(reset), "код сброса найден")
        if reset:
            code, r, _ = call("/api/auth/reset",
                              {"token": reset.group(1),
                               "password": "drugiye-2026"}, method="POST")
            check(code == 200, f"пароль изменён (код {code})")
            # Смена пароля разлогинивает все устройства, поэтому проверяем
            # отметку под новым входом.
            code, me, jar3 = call("/api/auth/login", {
                "email": "zabyl@example.test",
                "password": "drugiye-2026"}, method="POST")
            check(code == 200 and jar3, f"вход с новым паролем прошёл (код {code})")
            code, me, _ = get("/api/auth/me", jar3)
            check((me.get("email_confirm") or {}).get("confirmed") is True,
                  "владение ящиком доказано — почта подтверждена")
            # Сброс пароля доказал владение ящиком — блокировка по почте снята.
            acc3 = me.get("access") or {}
            check(acc3.get("reason") != "email",
                  "после подтверждения почты блокировка снята")
            code, order, _ = call("/api/orders", {"plan": "adult"}, jar3, "POST")
            check(code == 200, f"оплата доступна (код {code})")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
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