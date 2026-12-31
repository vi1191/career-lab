"""Деплой Career Lab на сервер одной командой.

Что делает:
    1. проверяет, что локальные изменения закоммичены и запушены;
    2. на сервере: git pull, затем deploy/update.sh (права, настройки
       службы, nginx, HTTPS, перезапуск);
    3. показывает результат проверки.

Зачем. На этой машине нет OpenSSH, а руками по шагам в консоли хостера
легко пропустить шаг — например, вернувшийся конфиг nginx теряет ssl-блок
и сайт остаётся без 443. update.sh на сервере закрывает этот случай.

Использование:
    python tools/deploy.py            обновить сервер текущей версией
    python tools/deploy.py --commit   сначала закоммитить и запушить

Параметры: KL_HOST, KL_SSH_USER, KL_SSH_KEY, KL_DOMAIN, KL_OWNER_EMAIL.
"""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import server_run  # noqa: E402

DOMAIN = os.environ.get("KL_DOMAIN", "kariernayalab.ru")
# Б6: почта владельца не хардкодим — без переменной KL_OWNER_EMAIL деплой
# не запускается (иначе реальная почта владельца лежит в git).
OWNER = os.environ.get("KL_OWNER_EMAIL", "")


def git(*args: str) -> int:
    print(f"$ git {' '.join(args)}")
    return subprocess.call(["git", *args], cwd=ROOT)


def prepare() -> bool:
    """Убедиться, что на сервере есть что забирать."""
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    if dirty:
        print("Несохранённые изменения — сначала закоммитьте:")
        print(dirty)
        return False
    # Сертификат и откат живут на сервере, но пуш нужен: без него git pull
    # на сервере заберёт старую версию, и деплой молча ничего не изменит.
    if git("push", "origin", "main") != 0:
        print("Пуш не удался — сервер обновлять смысла нет.")
        return False
    return True


def main() -> int:
    if not OWNER:
        print("Задайте почту владельца: KL_OWNER_EMAIL=you@example.com")
        print("(в shell: $env:KL_OWNER_EMAIL=\"you@example.com\" в PowerShell)")
        return 1
    if "--commit" in sys.argv:
        if git("add", "-A") != 0:
            return 1
        msg = "Обновление"
        if git("commit", "-m", msg) != 0:
            print("Нечего коммитить.")
    if not prepare():
        return 1

    cli = server_run.connect()
    try:
        cmd = (
            "set -e; cd /opt/careerlab; "
            "git fetch -q origin main; "
            "git checkout -q -B main --track origin/main -f; "
            f"bash deploy/update.sh {DOMAIN} {OWNER}"
        )
        return server_run.run(cli, cmd)
    finally:
        cli.close()


if __name__ == "__main__":
    sys.exit(main())