"""Резервные копии базы и журналов.

Зачем: база — единственное место, где лежат анкеты и аккаунты. Диск
умирает, сервер переустанавливают, файл случайно удаляют. Без копий
всё это не восстановить.

Как устроено:
  * снимок базы берётся через штатный механизм SQLite (Connection.backup),
    а не копированием файла: база работает в режиме WAL, и простое
    копирование .db без .db-wal дало бы устаревшие или битые данные;
  * снимок проверяется запросом PRAGMA integrity_check — битая копия
    не должна считаться копией;
  * всё складывается в один zip: база, журналы статистики и заказов,
    файлы доступа к консоли. Один файл легко скачать с сервера;
  * старые копии удаляются, чтобы диск не заполнился: храним 30 штук;
  * приложение само делает копию раз в сутки (поток в app.py), а на
    сервере дополнительно можно поставить cron.

Файлы: data/backups/careerlab-ГГГГ-ММ-ДД_ЧЧММСС.zip

Запуск вручную (Windows — backup.bat, Linux — та же команда):
    python -m core.backup              сделать копию
    python -m core.backup --list       показать копии
    python -m core.backup --restore    восстановить (спросит подтверждение)
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import zipfile
from datetime import datetime

from core import db

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(os.path.dirname(HERE), "data")
BACKUP_DIR = os.path.join(DATA, "backups")

KEEP = 30              # сколько копий хранить
EVERY_HOURS = 24       # как часто делать автоматическую копию
START_DELAY = 30       # секунд после запуска: не мешать старту сервера

_INSIDE = os.path.join("careerlab.db")
_MANIFEST = "manifest.json"


# ------------------------------------------------------------------ список

def _human_size(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} МБ"
    if n >= 1024:
        return f"{n / 1024:.0f} КБ"
    return f"{n} Б"


def _stamp(name: str) -> str:
    """Штамп времени из имени файла: careerlab-2026-12-07_143000-2.zip."""
    raw = os.path.basename(name)
    if raw.startswith("careerlab-"):
        raw = raw[len("careerlab-"):]
    # Штамп «2026-12-07_143000» — это 17 знаков; всё дальше (суффикс -2,
    # -3 или .zip) относится уже не к времени.
    return raw[:17]


def _item(path: str) -> dict:
    """Описание одной копии для списка и консоли."""
    stat = os.stat(path)
    when = datetime.fromtimestamp(stat.st_mtime)
    return {"file": os.path.basename(path), "path": path,
            "size": stat.st_size, "size_human": _human_size(stat.st_size),
            "when": when.strftime("%d.%m.%Y %H:%M"),
            "iso": when.strftime("%Y-%m-%dT%H:%M:%S")}


def list_backups() -> list[dict]:
    """Все копии, новые сверху."""
    if not os.path.isdir(BACKUP_DIR):
        return []
    found = [p for p in glob.glob(os.path.join(BACKUP_DIR, "careerlab-*.zip"))
             if os.path.isfile(p)]
    # Сортируем по времени файла, а не по имени: у копий, сделанных в одну
    # секунду, имя получает суффикс -2, -3, и «-10» оказалось бы раньше
    # «-9» при строковом сравнении.
    found.sort(key=lambda p: (os.stat(p).st_mtime, os.path.basename(p)),
               reverse=True)
    return [_item(p) for p in found]


def last_backup() -> dict | None:
    items = list_backups()
    return items[0] if items else None


def should_run(hours: int = EVERY_HOURS) -> bool:
    last = last_backup()
    if not last:
        return True
    try:
        when = datetime.strptime(_stamp(last["file"]), "%Y-%m-%d_%H%M%S")
    except ValueError:
        return True
    return (datetime.now() - when).total_seconds() >= hours * 3600


# ------------------------------------------------------------------ снимок

def _snapshot_db() -> tuple[str, dict]:
    """Согласованный снимок базы во временном файле + его паспорт.

    Возвращает (путь к файлу, сведения). Вызывающий обязан удалить файл.
    """
    db.init()
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".db", prefix="careerlab_snap_")
    os.close(tmp_fd)
    try:
        src = db._connect()
        dst = sqlite3.connect(tmp_path)
        try:
            src.backup(dst)
        finally:
            dst.close()

        # Проверка: битый снимок не должен уехать в архив.
        check = sqlite3.connect(tmp_path)
        try:
            verdict = check.execute("PRAGMA integrity_check").fetchone()[0]
            if verdict != "ok":
                raise RuntimeError(f"снимок базы повреждён: {verdict}")
            info = {
                "profiles": check.execute(
                    "SELECT COUNT(*) FROM profiles").fetchone()[0],
                "users": check.execute(
                    "SELECT COUNT(*) FROM users").fetchone()[0],
                "sessions": check.execute(
                    "SELECT COUNT(*) FROM sessions").fetchone()[0],
            }
        finally:
            check.close()
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    return tmp_path, info


def make(note: str = "") -> dict:
    """Сделать копию и вернуть её описание."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    # Две копии в одну секунду (кнопка «сделать сейчас» дважды) не должны
    # затирать друг друга.
    name = f"careerlab-{stamp}.zip"
    n = 2
    while os.path.exists(os.path.join(BACKUP_DIR, name)):
        name = f"careerlab-{stamp}-{n}.zip"
        n += 1
    path = os.path.join(BACKUP_DIR, name)

    snap, info = _snapshot_db()
    try:
        manifest = {
            "when": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "note": note,
            "database": {_INSIDE: info},
        }
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, _INSIDE)
            # Журналы статистики и заказов: append-only, дописываются
            # построчно, поэтому копируются как есть.
            for folder in ("analytics", "orders"):
                base = os.path.join(DATA, folder)
                for f in sorted(glob.glob(os.path.join(base, "*.jsonl"))):
                    z.write(f, os.path.join(folder, os.path.basename(f)))
            # Файлы доступа к консоли (admin.json, admin_secret) в копию
            # НЕ кладутся: копии лежат на том же диске без шифрования, а
            # внутри архива был бы ключ консоли владельца — утечка копии
            # означала бы угон админки. После переезда консоль настраивается
            # заново: sudo rm /var/lib/careerlab/admin.json и перезапуск
            # службы — новый пароль появится в журнале (см. deploy/README.md).
            z.writestr(_MANIFEST, json.dumps(manifest, ensure_ascii=False,
                                             indent=2))
    finally:
        try:
            os.unlink(snap)
        except OSError:
            pass

    rotate()
    return _item(path)


# ------------------------------------------------------------------ ротация

def rotate(keep: int = KEEP) -> int:
    """Удалить старые копии, оставив `keep` последних. Возвращает число удалённых."""
    items = list_backups()
    removed = 0
    for old in items[keep:]:
        try:
            os.unlink(old["path"])
            removed += 1
        except OSError:
            pass
    return removed


# ---------------------------------------------------------------- проверка

def verify(path: str) -> dict:
    """Проверить копию, не трогая рабочие данные. Бросает ValueError."""
    if not os.path.isfile(path):
        raise ValueError(f"файл не найден: {path}")
    tmp_dir = tempfile.mkdtemp(prefix="careerlab_check_")
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if _INSIDE not in names:
                raise ValueError("в архиве нет базы careerlab.db — это не копия")
            z.extract(_INSIDE, tmp_dir)
        db_path = os.path.join(tmp_dir, _INSIDE)
        conn = sqlite3.connect(db_path)
        try:
            verdict = conn.execute("PRAGMA integrity_check").fetchone()[0]
            if verdict != "ok":
                raise ValueError(f"база в копии повреждена: {verdict}")
            info = {
                "profiles": conn.execute(
                    "SELECT COUNT(*) FROM profiles").fetchone()[0],
                "users": conn.execute(
                    "SELECT COUNT(*) FROM users").fetchone()[0],
            }
        finally:
            conn.close()
        return info
    except zipfile.BadZipFile:
        raise ValueError("файл не открывается как архив — возможно, он испорчен")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ------------------------------------------------------------- восстановление

def restore(path: str, only_db: bool = True) -> dict:
    """Заменить рабочую базу содержимым копии.

    Перед заменой текущая база сохраняется в обычную копию с пометкой
    «перед восстановлением»: восстановление — тоже действие, которое может
    понадобиться отменить.

    only_db=True — журналы и доступ к консоли не трогаем: статистика
    продолжает копиться, а не откатывается назад.

    Восстанавливать нужно при остановленном сервере: открытые соединения
    Windows держат файл, и замена молча не пройдёт.
    """
    info = verify(path)  # битую копию не восстанавливаем
    os.makedirs(BACKUP_DIR, exist_ok=True)

    # Спасаем текущее состояние перед заменой.
    current = make(note="перед восстановлением")

    tmp_dir = tempfile.mkdtemp(prefix="careerlab_restore_")
    try:
        with zipfile.ZipFile(path) as z:
            z.extract(_INSIDE, tmp_dir)
            if not only_db:
                z.extractall(tmp_dir)
        new_db = os.path.join(tmp_dir, _INSIDE)

        # Заливаем содержимое копии в рабочую базу через штатный механизм
        # SQLite, а не заменой файла. На Windows подмена файла оставляет
        # старый -wal, и тот при следующем открытии возвращает уже
        # удалённые записи. backup() переписывает страницы целиком и
        # корректно работает с WAL.
        dst = db._connect()
        src = sqlite3.connect(new_db)
        try:
            src.backup(dst)
        finally:
            src.close()
        db.init()  # схема на случай, если копия старше текущей версии

        if not only_db:
            for folder in ("analytics", "orders"):
                src_dir = os.path.join(tmp_dir, folder)
                if os.path.isdir(src_dir):
                    dst_dir = os.path.join(DATA, folder)
                    os.makedirs(dst_dir, exist_ok=True)
                    for f in glob.glob(os.path.join(src_dir, "*.jsonl")):
                        shutil.copyfile(f, os.path.join(dst_dir, os.path.basename(f)))
            for f in ("admin.json", "admin_secret"):
                src = os.path.join(tmp_dir, f)
                if os.path.isfile(src):
                    shutil.copyfile(src, os.path.join(DATA, f))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return {"restored": os.path.basename(path), "info": info,
            "safety_copy": current["file"]}


# -------------------------------------------------------------- планировщик

def start_scheduler() -> threading.Thread | None:
    """Фоновый поток: раз в сутки делает копию, если её ещё нет.

    Поток «демон»: не мешает остановке сервера. Ошибки печатаются и
    не роняют приложение — копия не должна быть причиной простоя.
    """
    def loop():
        time.sleep(START_DELAY)
        while True:
            try:
                if should_run():
                    item = make(note="автоматическая")
                    print(f"  резервная копия: {item['file']} "
                          f"({item['size_human']})")
            except Exception as exc:
                print(f"  резервная копия не сделана: {exc}")
            time.sleep(3600)

    t = threading.Thread(target=loop, name="backup", daemon=True)
    t.start()
    return t


# ---------------------------------------------------------------------- CLI

def _cmd_list():
    items = list_backups()
    if not items:
        print("Копий пока нет.")
        return
    print(f"Копии в {BACKUP_DIR}:")
    for i, it in enumerate(items, 1):
        print(f"  {i:2}. {it['when']}  {it['size_human']:>8}  {it['file']}")


def _cmd_make():
    item = make(note="вручную")
    print(f"Копия готова: {item['file']} ({item['size_human']})")
    print(f"Папка: {BACKUP_DIR}")


def _server_running() -> bool:
    """Занят ли порт приложения. Нужно перед восстановлением."""
    import socket
    port = int(os.environ.get("KL_PORT") or 8010)
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _cmd_restore(argv: list[str]):
    if _server_running():
        print("Приложение сейчас запущено.")
        print("Закройте его (чёрное окно запуска) и запустите restore.bat снова:")
        print("пока сервер работает, файл базы занят и заменить его нельзя.")
        return 1
    items = list_backups()
    if not items:
        print("Копий нет — восстанавливать нечего.")
        return 1
    print("Доступные копии:")
    for i, it in enumerate(items, 1):
        print(f"  {i:2}. {it['when']}  {it['size_human']:>8}  {it['file']}")
    if len(argv) >= 2 and argv[1].isdigit():
        num = int(argv[1])
    else:
        raw = input("\nНомер копии для восстановления (или Enter — отмена): ").strip()
        if not raw:
            print("Отменено.")
            return 0
        if not raw.isdigit():
            print("Нужен номер из списка.")
            return 1
        num = int(raw)
    if not 1 <= num <= len(items):
        print("Нет копии с таким номером.")
        return 1
    chosen = items[num - 1]

    print(f"\nБудет восстановлена копия от {chosen['when']}.")
    print("Текущие анкеты будут заменены её содержимым.")
    print("Перед заменой текущее состояние сохранится в отдельную копию.")
    if "--yes" not in argv:
        answer = input("Напишите слово ДА для продолжения: ").strip().lower()
        if answer != "да":
            print("Отменено.")
            return 0

    try:
        out = restore(chosen["path"])
    except ValueError as exc:
        print(f"Не получилось: {exc}")
        return 1
    print(f"Восстановлено: {out['restored']}")
    print(f"  анкет: {out['info']['profiles']}, "
          f"аккаунтов: {out['info']['users']}")
    print(f"  прежнее состояние сохранено: {out['safety_copy']}")
    return 0


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if "--list" in argv:
        _cmd_list()
        return 0
    if "--restore" in argv:
        return _cmd_restore(argv)
    _cmd_make()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
