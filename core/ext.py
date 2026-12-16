"""Внешние источники для консоли: ЮKassa, провайдер сервера, почта.

Принцип один: **внешний API не вызывается в обработчике запроса**. Кабинет
ЮKassa отвечает секундами, хостинг — тоже, а страница консоли не должна
ждать чужой сервер. Поэтому каждый источник обновляется в своём фоновом
потоке, а консоль читает готовый снимок из файла: быстро, без сети и без
зависаний, когда интернет упал.

    data/ext/yookassa.json   {"fetched_at": "...", "ok": true, "data": [...]}

Поля в снимке:
    fetched_at  когда снимали (по нему видно «данные часовой давности»)
    ok          последний проход удался (false — показываем старые данные
                с пометкой, а не пустой экран)
    error       текст ошибки, если проход не удался: человеку — короткий
    data        сами данные, формат у каждого источника свой

Ключи и пароли сюда не попадают: снимок — это то, что показывают, а не
то, чем авторизуются.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime

from core import db

DIR = os.path.join(db.DATA, "ext")

# Как часто обновлять источник, если никто не просил. Кабинет ЮKassa —
# раз в пять минут: чаще незачем (те же платежи), рже — владелец
# увидит «пять минут назад» и не поймёт, живой ли это данные.
DEFAULT_EVERY = 300

_lock = threading.Lock()
_sources: dict[str, dict] = {}
_wake: set[str] = set()


# ------------------------------------------------------------------ чтение
def _path(name: str) -> str:
    return os.path.join(DIR, name + ".json")


def read(name: str) -> dict:
    """Снимок источника. Пустой источник — не ошибка: значит ещё не снимали."""
    try:
        with open(_path(name), encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return {"fetched_at": "", "ok": True, "error": "", "data": None,
                "every": (_sources.get(name) or {}).get("every", DEFAULT_EVERY)}
    if not isinstance(doc, dict):
        return {"fetched_at": "", "ok": True, "error": "", "data": None,
                "every": DEFAULT_EVERY}
    src = _sources.get(name) or {}
    doc["every"] = src.get("every", DEFAULT_EVERY)
    doc["stale"] = _stale(doc.get("fetched_at") or "", doc["every"])
    return doc


def _age_sec(stamp: str) -> float | None:
    try:
        then = datetime.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S")
    except (ValueError, TypeError):
        return None
    return max(0.0, (datetime.now() - then).total_seconds())


def _stale(stamp: str, every: int) -> bool:
    """Данные старше двух периодов — повод сказать «обновлено N назад»."""
    age = _age_sec(stamp)
    return age is None or age > every * 2


def write(name: str, data, ok: bool = True, error: str = "") -> dict:
    """Записать снимок. Ошибка не стирает прежние данные.

    Иначе упавший API превращал бы консоль в пустой экран — а владельцу
    в этот момент нужнее всего видеть последнее известное состояние.
    """
    old = read(name)
    doc = {
        "fetched_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "ok": bool(ok),
        "error": str(error or "")[:200],
        "data": data if ok else (old.get("data") if old else None),
    }
    os.makedirs(DIR, exist_ok=True)
    path = _path(name)
    tmp = path + ".tmp"
    with _lock:
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False)
            os.replace(tmp, path)
        except OSError:
            pass
    return doc


# --------------------------------------------------------------- источники
def register(name: str, fn, every: int = DEFAULT_EVERY) -> None:
    """Зарегистрировать источник: name, сборщик данных, период в секундах.

    Сборщик возвращает данные (список, словарь — что угодно) либо бросает
    исключение: тогда снимок помечается ошибкой, а старые данные остаются.
    """
    _sources[name] = {"fn": fn, "every": max(30, int(every))}


def refresh(name: str) -> dict:
    """Снять источник прямо сейчас (используется только фоновым потоком)."""
    src = _sources.get(name)
    if not src:
        return read(name)
    try:
        data = src["fn"]()
    except Exception as exc:                      # сеть, ключи, чужой ответ
        return write(name, None, ok=False,
                     error=f"{type(exc).__name__}: {exc}")
    return write(name, data, ok=True)


def wake(name: str) -> None:
    """Попросить обновить источник при следующем проходе.

    Из обработчика запроса нельзя ходить в чужой API — страница ждала бы
    секунды. Кнопка «обновить» ставит флаг, поток забирает его за 10 секунд.
    """
    with _lock:
        _wake.add(name)


def due(name: str) -> bool:
    with _lock:
        if name in _wake:
            _wake.discard(name)
            return True
    src = _sources.get(name)
    if not src:
        return False
    doc = read(name)
    age = _age_sec(doc.get("fetched_at") or "")
    return age is None or age > src["every"]


def start_scheduler(step: float = 10.0) -> threading.Thread | None:
    """Фоновый поток: обновляет источники, когда им пора.

    Демон: не мешает остановке сервера. Ошибки печатаются и не роняют
    приложение — чужой кабинет не должен быть причиной простоя.
    """
    if not _sources:
        return None

    def loop():
        # Первый проход — сразу: консоль открывают после запуска, и ждать
        # пять минут ради первого снимка незачем.
        while True:
            for name in list(_sources):
                try:
                    if due(name):
                        refresh(name)
                except Exception as exc:
                    print(f"  источник {name} не обновлён: {exc}")
            time.sleep(step)

    t = threading.Thread(target=loop, name="ext-cache", daemon=True)
    t.start()
    return t
