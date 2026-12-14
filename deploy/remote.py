"""Выполнить python-скрипт на боевом сервере, не собирая команду руками.

Зачем. Админские операции на сервере (удалить аккаунт, проверить заказ,
посмотреть журнал) приходилось гонять однострочником по ssh: PowerShell
съедает кавычки, bash съедает скобки, и каждая попытка заканчивалась
синтаксической ошибкой. Здесь скрипт кладётся на сервер как есть — код
пишется локально, с редактором и переносами строк, и исполняется там же.

    python deploy\\remote.py tools\\_probe.py     # запустить скрипт на сервере
    python deploy\\remote.py --cmd "systemctl status careerlab"
    python deploy\\remote.py --dry путь\\к\\скрипту.py

Скрипт исполняется с рабочим каталогом /opt/careerlab и PYTHONPATH туда же,
поэтому `from core import ...` работает. Переменные берёт из
/etc/careerlab.env, как служба: те же настройки, что у боевого сервера.

Опасные операции (удаление, запись) здесь не блокируются — это ваш сервер
и ваша команда. Скрипт просто исполняется, а код возврата пробрасывается.
"""
from __future__ import annotations

import argparse
import base64
import os
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

SERVER = os.environ.get("KL_SSH_SERVER", "root@155.212.191.97")
KEY = os.environ.get("KL_SSH_KEY", str(Path.home() / ".ssh" / "careerlab_vps"))
APP = os.environ.get("KL_SSH_APP", "/opt/careerlab")
ENV_FILE = "/etc/careerlab.env"
UNIT = "careerlab"

# Окружение службы: KL_DATA_DIR, KL_MULTIUSER и ключи платёжной системы живут
# в юните и в /etc/careerlab.env. Без них скрипт открыл бы пустую базу рядом
# с кодом и «не нашёл» ничего — поэтому берём то же, что видит служба.
_ENV_PREFIX = (
    "set -a; . " + ENV_FILE + " 2>/dev/null || true; set +a; "
    "eval \"$(systemctl show " + UNIT + " -p Environment --value "
    "| sed -e 's/[{}]//g' -e 's/;/\\n/g' "
    "| grep -v '^[[:space:]]*#' "
    "| grep -E '^[[:space:]]*[A-Za-z_][A-Za-z0-9_]*=' "
    "| sed 's/^[[:space:]]*/export /')\"; set +a; "
)


def find_ssh() -> str:
    """Путь к ssh.exe. В PATH Windows его обычно нет — лежит в Git for Windows."""
    candidates = [
        r"C:\Program Files\Git\usr\bin\ssh.exe",
        r"C:\Program Files\Git\bin\ssh.exe",
        r"C:\Program Files (x86)\Git\usr\bin\ssh.exe",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    found = subprocess.run(["where", "ssh"], capture_output=True, text=True)
    if found.returncode == 0 and found.stdout.strip():
        return found.stdout.splitlines()[0].strip()
    raise SystemExit("ssh.exe не найден: установите Git for Windows")


def _ssh_args(key: str) -> list[str]:
    # UserKnownHostsFile: в имени пользователя Windows кириллица, и MSYS-ssh
    # не может создать каталог ~/.ssh — каждый вызов сыпал бы предупреждением
    # и не запоминал ключ сервера.
    return [
        "-i", key,
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "LogLevel=ERROR",
        "-o", "BatchMode=yes",
        SERVER,
    ]


def run_remote(command: str, key: str) -> int:
    """Одна команда на сервере; код возврата — как у неё."""
    ssh = find_ssh()
    print(f"$ {command[:120]}{'…' if len(command) > 120 else ''}", file=sys.stderr)
    proc = subprocess.run([ssh] + _ssh_args(key) + [command])
    return proc.returncode


def script_command(path: Path, service_env: bool = True) -> str:
    """Скрипт едет в base64: любые кавычки и скобки доходят до сервера дословно."""
    blob = base64.b64encode(path.read_bytes()).decode("ascii")
    prefix = _ENV_PREFIX if service_env else ""
    return (
        f"{prefix}cd {APP} && echo {blob} | base64 -d "
        f"| PYTHONPATH={APP} python3 -"
    )


def main(argv: list[str] | None = None) -> int:
    global SERVER, APP
    ap = argparse.ArgumentParser(description="Python-скрипт на боевом сервере.")
    ap.add_argument("script", nargs="?", help="локальный .py файл")
    ap.add_argument("--cmd", help="готовая команда на сервере (вместо скрипта)")
    ap.add_argument("--server", default=SERVER)
    ap.add_argument("--key", default=KEY)
    ap.add_argument("--app", default=APP)
    ap.add_argument("--dry", action="store_true", help="только показать команду")
    ap.add_argument("--no-env", action="store_true",
                    help="не брать окружение службы (для скриптов со своим KL_DATA_DIR)")
    args = ap.parse_args(argv)

    SERVER, APP = args.server, args.app

    if args.cmd:
        command = args.cmd
    elif args.script:
        path = Path(args.script)
        if not path.exists():
            raise SystemExit(f"нет файла {path}")
        command = script_command(path, service_env=not args.no_env)
    else:
        ap.print_help()
        return 2

    if args.dry:
        print(command)
        return 0
    if not os.path.exists(args.key):
        print(f"нет ключа {args.key}", file=sys.stderr)
        return 2
    return run_remote(command, args.key)


if __name__ == "__main__":
    sys.exit(main())
