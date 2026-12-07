"""Проверка резервных копий: снимок, ротация, восстановление.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_backup.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import zipfile

# KL_DATA_DIR должен быть выставлен до импорта core.db
TMP = tempfile.mkdtemp(prefix="careerlab_bak_")
os.environ["KL_DATA_DIR"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import db, storage, backup  # noqa: E402

FAILED: list[str] = []


def ok(msg: str):
    print(f"  ok    {msg}")


def check(cond: bool, msg: str):
    if cond:
        ok(msg)
    else:
        FAILED.append(msg)
        print(f"  FAIL  {msg}")


def _profile(name: str, date: str) -> dict:
    from core.profile import build
    return build({"name": name, "date": date, "time": "12:00",
                  "place": "Москва", "lat": 55.75, "lon": 37.62})


# ------------------------------------------------------------------ тесты

def test_make_creates_zip():
    prof = _profile("Иванов Тест", "2000-01-01")
    storage.save_profile(prof)

    item = backup.make(note="тест")
    check(os.path.isfile(item["path"]), f"копия создана: {item['file']}")
    check(item["size"] > 0, f"размер > 0: {item['size_human']}")

    with zipfile.ZipFile(item["path"]) as z:
        names = set(z.namelist())
    check("careerlab.db" in names, "в архиве есть careerlab.db")
    check("manifest.json" in names, "в архиве есть manifest.json")

    with zipfile.ZipFile(item["path"]) as z:
        m = json.loads(z.read("manifest.json"))
    info = m["database"]["careerlab.db"]
    check(info["profiles"] == 1, f"в манифесте 1 анкета: {info}")
    check(m["note"] == "тест", "примечка сохранилась")


def test_verify():
    items = backup.list_backups()
    check(len(items) >= 1, "list_backups возвращает копии")
    info = backup.verify(items[0]["path"])
    check(info["profiles"] == 1, f"verify: 1 анкета: {info['profiles']}")

    # Битый файл
    bad = os.path.join(backup.BACKUP_DIR, "careerlab-0000-00-00_000000.zip")
    with open(bad, "wb") as f:
        f.write(b"not a zip")
    try:
        backup.verify(bad)
        check(False, "verify на битом файле должен бросить ValueError")
    except ValueError:
        ok("verify на битом файле — ValueError")
    finally:
        os.unlink(bad)


def test_rotate():
    # Создаём 35 копий (KEEP=30)
    for i in range(35):
        backup.make(note=f"rot-{i}")
    items = backup.list_backups()
    check(len(items) == backup.KEEP, f"после rotate осталось {len(items)} копий (KEEP={backup.KEEP})")
    # Все копии должны быть свежими (имя содержит дату)
    check(all(it["iso"] for it in items), "у всех копий корректная дата")


def test_restore():
    # Запоминаем текущее состояние
    before = storage.list_profiles()
    n_before = len(before)

    item = backup.make(note="перед изменением")

    # Добавляем ещё одну анкету
    prof2 = _profile("Петров Новый", "1995-05-05")
    storage.save_profile(prof2)
    check(len(storage.list_profiles()) == n_before + 1,
          "новая анкета добавлена")

    # Восстанавливаем
    out = backup.restore(item["path"])
    check(out["info"]["profiles"] == n_before,
          f"после restore анкет снова {out['info']['profiles']} (было {n_before})")
    check("before-restore" not in out["safety_copy"],
          f"safety-копия создана: {out['safety_copy']}")
    check(os.path.isfile(os.path.join(backup.BACKUP_DIR, out["safety_copy"])),
          "safety-копия лежит на диске")

    # Проверяем, что восстановленная база рабочая
    db.close_thread()
    items = storage.list_profiles()
    check(len(items) == n_before, f"после restore список профилей: {len(items)}")


def test_should_run():
    # Сразу после копии should_run() == False
    check(not backup.should_run(), "should_run()==False сразу после копии")

    # Оставляем ровно одну копию и делаем её старой: должна потребоваться новая
    keep = backup.list_backups()[0]
    for it in backup.list_backups()[1:]:
        os.unlink(it["path"])
    old_path = os.path.join(backup.BACKUP_DIR, "careerlab-2000-01-01_000000.zip")
    shutil.move(keep["path"], old_path)
    check(backup.should_run(), "should_run()==True, когда последней копии сутки")
    os.unlink(old_path)


def test_analytics_in_backup():
    # Записываем событие аналитики
    os.makedirs(os.path.join(TMP, "analytics"), exist_ok=True)
    ev_path = os.path.join(TMP, "analytics", "events-2026-01.jsonl")
    with open(ev_path, "w", encoding="utf-8") as f:
        f.write('{"ev":"visit","cid":"test"}\n')

    item = backup.make(note="с аналитикой")
    with zipfile.ZipFile(item["path"]) as z:
        names = set(z.namelist())
    check("analytics/events-2026-01.jsonl" in names,
          "журнал аналитики попал в архив")


# ------------------------------------------------------------------ запуск

def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    print("=" * 60)
    print("  резервные копии")
    print("=" * 60)

    # db.init() должен быть вызван до всех тестов
    db.init()

    test_make_creates_zip()
    test_verify()
    test_rotate()
    test_restore()
    test_should_run()
    test_analytics_in_backup()

    # Убираем за собой
    shutil.rmtree(TMP, ignore_errors=True)

    print("=" * 60)
    if FAILED:
        print(f"  ПРОВАЛОВ: {len(FAILED)}")
        for f in FAILED:
            print(f"    - {f}")
        return 1
    print("  все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
