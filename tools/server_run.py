"""Запуск команд на сервере по SSH.

Зачем. На этой машине нет OpenSSH, зато есть paramiko: тот же путь, по
которому pull_backups.py забирает архивы. Скрипт нужен, чтобы деплой и
проверки делались из терминала, а не руками по шагам в консоли хостера.

Использование:
    python tools/server_run.py "команда"
    python tools/server_run.py --check        связаться и показать состояние

Параметры сервера и путь к ключу можно переопределить переменными
окружения KL_HOST, KL_SSH_USER, KL_SSH_KEY.
"""
from __future__ import annotations

import os
import sys
import threading

import paramiko

HOST = os.environ.get("KL_HOST", "155.212.191.97")
USER = os.environ.get("KL_SSH_USER", "root")
KEY = os.environ.get(
    "KL_SSH_KEY", os.path.expanduser("~/.ssh/careerlab_vps"))
TIMEOUT = int(os.environ.get("KL_SSH_TIMEOUT", "1800"))


def connect() -> paramiko.SSHClient:
    key = paramiko.Ed25519Key.from_private_key_file(KEY)
    cli = paramiko.SSHClient()
    # Отпечаток сервера принимается автоматически: при первом подключении
    # его всё равно негде сверять, а в ~/.ssh/known_hosts записи нет.
    cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cli.connect(HOST, username=USER, pkey=key, timeout=20,
                banner_timeout=20, auth_timeout=20)
    return cli


def run(cli: paramiko.SSHClient, cmd: str) -> int:
    """Выполнить команду, печатая вывод построчно; вернуть код возврата."""
    chan = cli.get_transport().open_session()
    chan.settimeout(TIMEOUT)
    chan.exec_command(cmd)

    def pump(stream, fh):
        for line in iter(stream.readline, b""):
            fh.write(line.decode("utf-8", "replace"))
            fh.flush()
        stream.close()

    out, err = sys.__stdout__, sys.__stderr__
    # Вывод читаем двумя потоками: если сервер много пишет в stderr и stdout
    # и один канал переполнится, команда зависнет намертво.
    t1 = threading.Thread(target=pump, args=(chan.makefile("rb"), out))
    t2 = threading.Thread(target=pump, args=(chan.makefile_stderr("rb"), err))
    t1.start()
    t2.start()
    code = chan.recv_exit_status()
    t1.join()
    t2.join()
    return code


def main() -> int:
    args = sys.argv[1:]
    # --file script.sh: выполнить готовый файл целиком. Так команды с
    # кавычками и $() не ломаются оболочкой Windows — они уходят как есть.
    if "--file" in args:
        path = args[args.index("--file") + 1]
        with open(path, "r", encoding="utf-8") as fh:
            cmd = fh.read()
        cli = connect()
        try:
            return run(cli, cmd)
        finally:
            cli.close()
    cmd = " ".join(a for a in args if not a.startswith("--"))
    if not cmd or "--check" in args:
        cmd = ("hostname; uptime; systemctl is-active careerlab; "
               "cd /opt/careerlab && git log --oneline -1")
    cli = connect()
    try:
        return run(cli, cmd)
    finally:
        cli.close()


if __name__ == "__main__":
    sys.exit(main())