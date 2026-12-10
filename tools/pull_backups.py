"""Скачать резервные копии с сервера на этот компьютер.

Зачем: копия на том же диске, что и база, не спасает — умрёт диск, умрут
и копии. Этот скрипт забирает свежие архивы по SSH в отдельную папку на
вашем компьютере, поэтому одна копия всегда лежит в двух местах.

Что делает:
  1. просит сервер сделать свежую копию (если приложение на нём обновлено);
  2. смотрит, какие архивы уже есть локально;
  3. докачивает только новые и проверяет, что архив открывается и внутри
     есть база careerlab.db.

Запуск (Windows — pull_backups.bat, двойной клик):
    .venv\\Scripts\\python.exe tools\\pull_backups.py
    .venv\\Scripts\\python.exe tools\\pull_backups.py --no-fresh

Настройки берутся из окружения, если заданы, иначе — значения по умолчанию:
    KL_VPS_HOST      адрес сервера        (155.212.191.97)
    KL_VPS_USER      пользователь SSH     (root)
    KL_VPS_KEY       путь к ключу         (~/.ssh/careerlab_vps)
    KL_LOCAL_BACKUPS куда складывать      (~/careerlab-backups)
    KL_REMOTE_BACKUPS папка на сервере    (/var/lib/careerlab/backups)
"""
from __future__ import annotations

import argparse
import os
import sys
import zipfile
from datetime import datetime

try:
    import paramiko
except ImportError:
    print("Не найден paramiko — он ставится вместе с окружением проекта:")
    print(r"  .venv\Scripts\python.exe -m pip install paramiko")
    sys.exit(1)

HOST = os.environ.get("KL_VPS_HOST", "155.212.191.97")
USER = os.environ.get("KL_VPS_USER", "root")
KEY = os.path.expanduser(os.environ.get("KL_VPS_KEY", "~/.ssh/careerlab_vps"))
LOCAL = os.path.expanduser(os.environ.get("KL_LOCAL_BACKUPS", "~/careerlab-backups"))
REMOTE = os.environ.get("KL_REMOTE_BACKUPS", "/var/lib/careerlab/backups")

# Свежая копия на сервере: та же команда, что в deploy/README.md.
FRESH_CMD = ("cd /opt/careerlab && sudo -u careerlab env "
             "KL_DATA_DIR=/var/lib/careerlab /usr/bin/python3 -m core.backup")


def _connect():
    """Подключение: сначала ключ, потом (если спросят) пароль."""
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    if os.path.isfile(KEY):
        try:
            client.connect(HOST, username=USER, key_filename=KEY, timeout=20)
            return client
        except paramiko.AuthenticationException:
            print("Ключ не подошёл, попробую по паролю.")
    import getpass
    password = getpass.getpass(f"Пароль {USER}@{HOST}: ")
    client.connect(HOST, username=USER, password=password, timeout=20)
    return client


def _make_fresh(client) -> None:
    print("Прошу сервер сделать свежую копию…")
    _, stdout, stderr = client.exec_command(FRESH_CMD, timeout=120)
    code = stdout.channel.recv_exit_status()
    out = (stdout.read() + stderr.read()).decode("utf-8", "replace").strip()
    if code != 0:
        print("  не получилось (это не мешает скачать уже готовые копии):")
        print("  " + (out or f"код {code}"))
        return
    for line in out.splitlines():
        if line.strip():
            print("  " + line.strip())


def _remote_files(sftp) -> list:
    items = []
    for attr in sftp.listdir_attr(REMOTE):
        name = attr.filename
        if not name.startswith("careerlab-") or not name.endswith(".zip"):
            continue
        items.append({"name": name, "size": attr.st_size})
    items.sort(key=lambda it: it["name"])
    return items


def _local_ok(path: str, size: int) -> bool:
    """Файл уже скачан целиком и открывается как архив с базой."""
    if not os.path.isfile(path) or os.path.getsize(path) != size:
        return False
    try:
        with zipfile.ZipFile(path) as z:
            return "careerlab.db" in z.namelist() and z.testzip() is None
    except (OSError, zipfile.BadZipFile):
        return False


def _verify(path: str) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            return "careerlab.db" in z.namelist() and z.testzip() is None
    except (OSError, zipfile.BadZipFile):
        return False


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="Скачать копии базы с сервера")
    parser.add_argument("--no-fresh", action="store_true",
                        help="не просить сервер делать новую копию")
    args = parser.parse_args(argv[1:])

    os.makedirs(LOCAL, exist_ok=True)
    print(f"Сервер: {USER}@{HOST}")
    print(f"Куда:   {LOCAL}\n")

    client = _connect()
    try:
        if not args.no_fresh:
            _make_fresh(client)
            print()

        sftp = client.open_sftp()
        try:
            files = _remote_files(sftp)
            if not files:
                print(f"На сервере нет копий в {REMOTE}.")
                return 1

            fresh = 0
            for it in files:
                path = os.path.join(LOCAL, it["name"])
                if _local_ok(path, it["size"]):
                    continue
                print(f"  качаю {it['name']} ({it['size'] / 1024:.0f} КБ)…")
                sftp.get(f"{REMOTE}/{it['name']}", path)
                if not _verify(path):
                    print(f"  ВНИМАНИЕ: {it['name']} скачался, но не открывается")
                    os.unlink(path)
                    return 2
                fresh += 1
        finally:
            sftp.close()
    finally:
        client.close()

    total = len([f for f in os.listdir(LOCAL)
                 if f.startswith("careerlab-") and f.endswith(".zip")])
    print()
    if fresh:
        print(f"Готово: скачано новых копий — {fresh}.")
    else:
        print("Готово: новых копий не было, всё уже на месте.")
    print(f"Всего на компьютере: {total}. Папка: {LOCAL}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
