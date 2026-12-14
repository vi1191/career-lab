r"""Общий каркас наборов проверок: сервер, HTTP-клиент, счётчик провалов.

Зачем: шестнадцать наборов держали свой сервер, свой клиент и свой список
провалов. Порты были заданы руками и уже пересекались — 8019 стояло у
трёх наборов, 8017, 8022, 8023, 8014, 8016 и 8031 у двух. Два набора,
запущенные рядом, падали с «порт занят» или, что хуже, ходили в чужой
сервер и выдавали ложный провал. Второе: `shutil.rmtree` в `finally`
уничтожал журнал сервера, и причину падения не оставалось.

Здесь:
  * порт берётся свободный (`free_port`), а не прописан в файле;
  * сервер снимается и при успехе, и при падении, и при `Ctrl+C`
    (`atexit`) — висящих процессов не остаётся;
  * при провале каталог данных сохраняется, печатаются путь и хвост
    `server.log` — улика остаётся;
  * `check`/`ok`/`call`/`born_aged` — те же имена и сигнатуры, что были в
    наборах, поэтому вызовы внутри проверок не меняются.

Запуск набора:
    .venv\\Scripts\\python.exe tools\\check_example.py
Все наборы разом:
    .venv\\Scripts\\python.exe tools\\check_all.py
"""
from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TODAY = date.today()

# Список провалов общий: набор печатает его сам в конце, а check_all
# собирает по нему вывод.
FAILED: list[str] = []

# Каталог данных упавшего набора: печатается один раз в самом конце.
KEPT: list[str] = []

_LIVE: list["Server"] = []


# ------------------------------------------------------------------ вывод

def ok(msg: str) -> None:
    print(f"  ok    {msg}")


def check(cond: bool, msg: str) -> bool:
    """Не прерывает набор: нужно увидеть все провалы сразу, а не первый."""
    if cond:
        ok(msg)
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")
    return bool(cond)


def fail(msg: str) -> None:
    FAILED.append(msg)
    print(f"  FAIL  {msg}")


def summary(title: str = "") -> int:
    """Итог набора: код возврата и путь к улике, если набор упал."""
    print()
    if FAILED:
        print(f"  ПРОВАЛОВ: {len(FAILED)}")
        for item in FAILED:
            print(f"    - {item}")
    elif title:
        print(f"  {title}")
    else:
        print("  все проверки пройдены")
    return 1 if FAILED else 0


# ------------------------------------------------------------------- порт

def free_port() -> int:
    """Свободный порт: 0 просит ядро выдать любой незанятый.

    Окно между закрытием сокета и стартом сервера есть, но набор поднимает
    свой сервер сразу — и даже при попадании занятого порта сервер не
    стартует молча: `Server.start` ждёт ответа по HTTP и падает по таймауту.
    """
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


# ----------------------------------------------------------------- сервер

class Server:
    """Сервер набора: свой порт, своя папка данных, снятие при выходе.

    use:
        with Server("upgrade") as srv:
            call(srv.url + "/api/auth/me")
    """

    def __init__(self, name: str = "careerlab", env: dict | None = None,
                 multiuser: bool = True, keep: bool | None = None):
        self.name = name
        self.dir = tempfile.mkdtemp(prefix=f"careerlab_{name}_")
        self.log_path = os.path.join(self.dir, "server.log")
        self._proc: subprocess.Popen | None = None
        self._log = None
        # keep=None — решать по результату: упал набор, каталог остаётся.
        self.keep = keep
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.env = dict(
            os.environ,
            KL_PORT=str(self.port),
            KL_DATA_DIR=self.dir,
            KL_HOST="127.0.0.1",
            # Полный текст письма: без него коды подтверждения не доходят до
            # проверок, они читаются из reset.log.
            KL_RESET_LOG_FULL="1",
        )
        if multiuser:
            self.env["KL_MULTIUSER"] = "1"
        else:
            self.env.pop("KL_MULTIUSER", None)
        # SMTP в проверках не нужен: письма пишутся в файл, а не уходят.
        for key in ("KL_SMTP_HOST", "KL_SMTP_USER", "KL_SMTP_PASS"):
            self.env.pop(key, None)
        self.env.update(env or {})

    # -- доступы
    @property
    def db(self) -> str:
        return os.path.join(self.dir, "careerlab.db")

    @property
    def mail_log(self) -> str:
        return os.path.join(self.dir, "reset.log")

    def mail_text(self) -> str:
        """Журнал писем: коды подтверждения и ссылки сброса."""
        try:
            with open(self.mail_log, encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def codes(self, email: str) -> dict:
        """Коды, отправленные на адрес: email_code/child_code/code."""
        out: dict[str, str] = {}
        for line in self.mail_text().splitlines():
            if email not in line:
                continue
            m = re.search(r"(email_code|child_code|code)=(\d{4})", line)
            if m:
                out[m.group(1)] = m.group(2)
        return out

    # -- запуск
    def start(self, ready_path: str = "/api/auth/me", timeout: float = 30.0):
        py = os.path.join(str(ROOT), ".venv", "Scripts", "python.exe")
        if not os.path.exists(py):
            py = sys.executable
        self._log = open(self.log_path, "w", encoding="utf-8")
        self._proc = subprocess.Popen(
            [py, os.path.join(str(ROOT), "app.py"), "--no-browser"],
            cwd=str(ROOT), env=self.env,
            stdout=self._log, stderr=subprocess.STDOUT)
        _LIVE.append(self)
        deadline = time.time() + timeout
        while time.time() < deadline:
            # Готовность — не открытый порт, а ответ по HTTP: connect_ex на
            # Windows упорно возвращает «не готово» даже когда сервер отвечает.
            try:
                urllib.request.urlopen(self.base + ready_path, timeout=2).read()
                return self
            except urllib.error.HTTPError:
                return self
            except OSError:
                time.sleep(0.2)
        tail = ""
        try:
            with open(self.log_path, encoding="utf-8") as f:
                tail = f.read()[-2000:]
        except OSError:
            pass
        self.stop(keep=True)
        raise RuntimeError(f"сервер не поднялся ({self.base}):\n{tail}")

    # -- остановка
    def stop(self, keep: bool | None = None) -> None:
        try:
            _LIVE.remove(self)
        except ValueError:
            pass
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
            except Exception:
                self._proc.kill()
            self._proc = None
        if self._log is not None:
            try:
                self._log.close()
            except OSError:
                pass
            self._log = None
        stay = self.keep if keep is None else keep
        if stay or FAILED:
            # Улика важнее чистоты: путь печатается один раз в конце.
            if self.dir not in KEPT:
                KEPT.append(self.dir)
            self.print_tail()
        else:
            shutil.rmtree(self.dir, ignore_errors=True)

    def print_tail(self) -> None:
        print(f"  данные набора сохранены: {self.dir}")
        try:
            with open(self.log_path, encoding="utf-8") as f:
                text = f.read().strip()
        except OSError:
            return
        if text:
            print("  хвост server.log:")
            for line in text.splitlines()[-15:]:
                print(f"    {line}")

    def __enter__(self) -> "Server":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()


def _shutdown() -> None:
    """Висящие серверы снять, даже если набор упал без finally."""
    for srv in list(_LIVE):
        try:
            srv.stop()
        except Exception:
            pass


atexit.register(_shutdown)


# ------------------------------------------------------------------ клиент

_BASE = [None]


def set_base(url: str) -> None:
    """Адрес сервера для `call`. Вызывает набор один раз после старта."""
    _BASE[0] = url.rstrip("/")


def call(path: str, body=None, cookie: str = "", method: str = "",
         forwarded: str = "", headers_extra: dict | None = None,
         raw: bool = False, timeout: float = 20.0):
    """Запрос к серверу набора. Возвращает (код, json, cookie-строка).

    cookie="" — без куки; иначе строка вида «kl_session=…», как её отдаёт
    сервер. `forwarded` — так nginx передаёт адрес посетителя (X-Forwarded-For).
    """
    base = _BASE[0]
    if not base:
        raise RuntimeError("call(): адрес сервера не задан (set_base)")
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    if forwarded:
        headers["X-Forwarded-For"] = forwarded
    headers.update(headers_extra or {})
    data = json.dumps(body).encode("utf-8") if body is not None else None
    verb = method or ("POST" if data is not None else "GET")
    req = urllib.request.Request(base + path, data=data, headers=headers,
                                 method=verb)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        code, body_bytes, hdrs = resp.status, resp.read(), resp.headers
    except urllib.error.HTTPError as exc:
        code, body_bytes, hdrs = exc.code, exc.read(), exc.headers
    try:
        payload = json.loads(body_bytes)
    except ValueError:
        payload = {"raw": body_bytes.decode("utf-8", "replace")}
    jar: dict[str, str] = {}
    for line in (hdrs.get_all("Set-Cookie") or []):
        name, _, value = line.split(";")[0].partition("=")
        if value:
            jar[name.strip()] = value.strip()
        else:
            jar.pop(name.strip(), None)
    if raw:
        return code, payload, "; ".join(f"{k}={v}" for k, v in jar.items()), hdrs
    return code, payload, "; ".join(f"{k}={v}" for k, v in jar.items())


# ------------------------------------------------------------- данные входа

def born_aged(years: int, extra_days: int = 0) -> str:
    """Дата рождения так, чтобы сегодня было ровно `years` лет.

    «365 * years дней назад» считать нельзя: високосные годы съезжают, и
    вместо 18 получается 17.
    """
    try:
        d = date(TODAY.year - years, TODAY.month, TODAY.day)
    except ValueError:  # 29 февраля
        d = date(TODAY.year - years, TODAY.month, 28)
    return (d - timedelta(days=extra_days)).isoformat()


def activate(db_path: str, email: str, plan: str = "adult", days: int = 30,
             confirmed: bool = True, until: str | None = None) -> None:
    """Сделать аккаунт рабочим напрямую в базе.

    Нужно наборам, в которых не касса, а рабочий аккаунт: подтверждение
    почты и оплату проверяют отдельные наборы.
    """
    import sqlite3
    conn = sqlite3.connect(db_path)
    sets = ["plan=?"]
    args: list = [plan]
    if until is not None:
        sets.append("plan_until=?")
        args.append(until)
    elif days:
        sets.append("plan_until=?")
        args.append((TODAY + timedelta(days=days)).isoformat())
    if confirmed:
        sets.append("email_confirmed_at=?")
        args.append(datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
    args.append(email)
    conn.execute(f"UPDATE users SET {', '.join(sets)} WHERE email=?", args)
    conn.commit()
    conn.close()


def user_id(db_path: str, email: str) -> int:
    import sqlite3
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
    conn.close()
    return row[0] if row else 0


def port_busy(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.4)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def report_kept() -> None:
    """Путь к сохранённым каталогам — один раз, в самом конце набора."""
    for path in KEPT:
        print(f"  данные сохранены: {path}")


def cleanup(failed: list, data_dir: str, log_path: str | None = None) -> None:
    """Убрать каталог набора — или сохранить, если были провалы.

    Вызывается из `finally`: раньше там стоял `shutil.rmtree`, и журнал
    сервера уносился вместе с каталогом. Причина падения оставалась только
    в консоли, а если набор падал раньше — и вовсе не оставалась.
    """
    if failed or KEPT:
        if data_dir and data_dir not in KEPT:
            KEPT.append(data_dir)
        print(f"  данные набора сохранены: {data_dir}")
        if log_path:
            try:
                with open(log_path, encoding="utf-8") as f:
                    text = f.read().strip()
            except OSError:
                return
            if text:
                print("  хвост server.log:")
                for line in text.splitlines()[-15:]:
                    print(f"    {line}")
        return
    shutil.rmtree(data_dir, ignore_errors=True)
