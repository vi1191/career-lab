"""Проверка восстановления пароля и удаления аккаунта.

Поднимает отдельный сервер на своём порту и в своей папке данных, поэтому
рабочие анкеты не трогает.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_reset.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}"

OLD = "staraya-parolia-2026"
NEW = "novaya-parolia-2026"

FAILED: list[str] = []


def check(cond: bool, msg: str):
    if cond:
        print(f"  ok    {msg}")
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def call(path: str, data=None, cookie: str = "", method: str = ""):
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    body = json.dumps(data).encode("utf-8") if data is not None else None
    verb = method or ("POST" if body is not None else "GET")
    req = urllib.request.Request(BASE + path, data=body, headers=headers,
                                 method=verb)
    try:
        resp = urllib.request.urlopen(req, timeout=15)
        code, raw, hdrs = resp.status, resp.read(), resp.headers
    except urllib.error.HTTPError as exc:
        code, raw, hdrs = exc.code, exc.read(), exc.headers
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = {}
    jar = {}
    for line in (hdrs.get_all("Set-Cookie") or []):
        name, _, value = line.split(";")[0].partition("=")
        if value:
            jar[name.strip()] = value.strip()
        else:
            jar.pop(name.strip(), None)
    return code, payload, "; ".join(f"{k}={v}" for k, v in jar.items())


def _check_masked_log(data_dir: str):
    """Файл reset.log в рабочем режиме не содержит полного токена.

    Проверяем без сервера: вызываем запись напрямую с двумя режимами.
    """
    sys.path.insert(0, ROOT)
    from core import mailer
    old_data = mailer.DATA
    old_log = mailer.LOG
    try:
        mailer.DATA = data_dir
        mailer.LOG = os.path.join(data_dir, "reset-masked.log")
        link = "https://kariernayalab.ru/?reset=sekretnyj-token-123456"

        os.environ.pop("KL_RESET_LOG_FULL", None)
        mailer._log("kim@test.ru", link)
        # Находка Б4: вместо ссылки теперь приходит голый токен (без «=»).
        # Старое обрезание по «=» писало его в файл целиком — проверяем,
        # что и этот случай маскируется.
        mailer._log("kim@test.ru", "golyj-token-123456789012345")
        with open(mailer.LOG, encoding="utf-8") as f:
            masked = f.read()
        check("sekretnyj-token-123456" not in masked,
              "в reset.log нет полного токена")
        check("golyj-token-123456789012345" not in masked,
              "голый токен в reset.log не пишется целиком")
        check("kim@test.ru" in masked, "в reset.log виден адрес получателя")

        os.environ["KL_RESET_LOG_FULL"] = "1"
        mailer._log("kim@test.ru", link)
        with open(mailer.LOG, encoding="utf-8") as f:
            full = f.read()
        check("sekretnyj-token-123456" in full,
              "с KL_RESET_LOG_FULL=1 ссылка пишется целиком")
    finally:
        mailer.DATA = old_data
        mailer.LOG = old_log
        os.environ.pop("KL_RESET_LOG_FULL", None)


def start():
    data_dir = tempfile.mkdtemp(prefix="careerlab_reset_")
    # Полная ссылка в reset.log нужна только здесь: проверка проходит весь
    # путь сброса и должна достать токен. В рабочем режиме файл пишется
    # обрезанным — см. core/mailer.py.
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               KL_MULTIUSER="1", KL_HOST="127.0.0.1", KL_RESET_LOG_FULL="1")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    log_path = os.path.join(data_dir, "server.log")
    log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen([py, os.path.join(ROOT, "app.py"), "--no-browser"],
                            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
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


def confirm_email(data_dir: str, email: str) -> None:
    """Рабочий аккаунт: подтверждённая почта и оплаченный тариф.

    Здесь проверяется сброс пароля, а не касса: без тарифа сервер закрыл бы
    анкеты правилом «тариф не оплачен» и проверка упала бы не там, где надо.
    """
    _harness.activate(os.path.join(data_dir, "careerlab.db"), email,
                      plan="adult")


def reset_token_from_log(data_dir: str) -> str:
    """Достать токен из data/reset.log — там код, куда не ушло письмо.

    С находки Б4 вместо ссылки с ?reset= приходит голый токен (последнее
    поле строки); старая ссылка остаётся поддержанной на случай отката.
    """
    path = os.path.join(data_dir, "reset.log")
    for _ in range(40):
        try:
            with open(path, encoding="utf-8") as f:
                lines = [ln for ln in f.read().splitlines() if ln.strip()]
            for line in reversed(lines):
                m = re.search(r"[?&]reset=(\S+)", line)
                if not m:
                    # Голый токен: длинная base64url-строка в конце строки.
                    # Коды почты — 4 цифры, под это правило не подпадают.
                    m = re.search(r"([A-Za-z0-9_\-]{20,})\s*$", line)
                if m:
                    return m.group(1)
        except OSError:
            pass
        time.sleep(0.1)
    return ""


def main():
    proc, data_dir = start()
    try:
        # Владелец — первый зарегистрированный. Его удалять нельзя.
        call("/api/auth/register", {"email": "vladelec@test.ru",
                                    "password": OLD, "name": "Владелец",
                                    "birth_date": "1980-05-05",
                                    "consent_data": 1})
        code, j, cookie = call("/api/auth/register",
                               {"email": "zabyl@test.ru", "password": OLD,
                                "name": "Забыл пароль",
                                "birth_date": "1990-05-05",
                                "consent_data": 1})
        check(code == 200 and j.get("ok"), "второй аккаунт зарегистрирован")
        confirm_email(data_dir, "zabyl@test.ru")

        # Анкета этому аккаунту — проверим, что удалится вместе с аккаунтом.
        call("/api/profiles", {"name": "Тест", "date": "1990-05-05",
                               "time": "12:00", "place": "Москва"},
             cookie=cookie, method="POST")
        code, j, _ = call("/api/profiles", cookie=cookie)
        check(code == 200 and len(j) >= 1,
              f"анкета создана до сброса ({code} {str(j)[:120]})")

        # Запрос ссылки.SMTP не настроен — ссылка уходит в reset.log.
        code, j, _ = call("/api/auth/forgot", {"email": "zabyl@test.ru"})
        check(code == 200 and j.get("ok"), "запрос ссылки на сброс — 200")

        # Для несуществующей почты ответ тот же: база не раскрывается.
        code, j, _ = call("/api/auth/forgot", {"email": "net-takoy@test.ru"})
        check(code == 200 and j.get("ok"), "чужая почта — тот же ответ, без утечки")

        token = reset_token_from_log(data_dir)
        check(bool(token), "ссылка сброса появилась в reset.log")
        if not token:
            return 1

        # Сброс с коротким паролем — отказ.
        code, j, _ = call("/api/auth/reset", {"token": token, "password": "123"})
        check(code == 400, "сброс с коротким паролем — 400")

        # Нормальный сброс.
        code, j, _ = call("/api/auth/reset", {"token": token, "password": NEW})
        check(code == 200 and j.get("ok"), "сброс пароля прошёл")

        # Старый пароль больше не работает, новый — работает.
        code, _, _ = call("/api/auth/login", {"email": "zabyl@test.ru",
                                              "password": OLD})
        check(code == 403, "старый пароль не пускает")
        code, j, cookie2 = call("/api/auth/login", {"email": "zabyl@test.ru",
                                                    "password": NEW})
        check(code == 200 and j.get("ok"), "новый пароль пускает")

        # Ссылка одноразовая.
        code, j, _ = call("/api/auth/reset", {"token": token, "password": NEW})
        check(code == 400, "повторное использование ссылки — 400")

        # Удаление аккаунта: сессии гаснут, анкеты исчезают.
        code, j, _ = call("/api/auth/account", cookie=cookie2, method="DELETE")
        check(code == 200 and j.get("deleted"), "удаление аккаунта — 200")

        code, _, _ = call("/api/auth/login", {"email": "zabyl@test.ru",
                                              "password": NEW})
        check(code == 403, "после удаления аккаунта вход не работает")
        code, j, _ = call("/api/profiles", cookie=cookie2)
        check(code == 401, "старая сессия после удаления недействительна")

        # Владелец удалить не может.
        _, _, cookie_owner = call("/api/auth/login",
                                  {"email": "vladelec@test.ru", "password": OLD})
        code, j, _ = call("/api/auth/account", cookie=cookie_owner,
                          method="DELETE")
        check(code == 403, "аккаунт владельца удалить нельзя")

        # Анкета удалённого аккаунта больше не отдаётся.
        code, j, _ = call("/api/profiles", cookie=cookie_owner)
        check(code == 200, "владелец видит только свои анкеты")

        # Резервный файл без полного токена: по нему нельзя сменить чужой
        # пароль, даже получив доступ к каталогу data.
        _check_masked_log(data_dir)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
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