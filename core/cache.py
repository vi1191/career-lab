"""Кэш детерминированных расчётов: портрет, типология, матрица.

Зачем: портрет и типология пересчитываются из анкеты на каждый запрос.
Человек переключает вкладки — и каждый раз сервер заново собирает секции
портрета, хотя анкета не менялась. На слабой машине это заметно, а на
нескольких посетителях складывается.

Что делает безопасным:
  * ключ включает `updated_at` анкеты: сохранили её снова — ключ другой,
    старый ответ не отдаётся;
  * `CACHE_VERSION` — поднимать при изменении формул портрета/типологии:
    тогда старые ответы в памяти не переживут правку кода;
  * размер ограничен (LRU), поэтому память не растёт от числа анкет;
  * замок — сервер многопоточный (`ThreadingHTTPServer`).
"""
from __future__ import annotations

import threading
from collections import OrderedDict

# Версия расчёта. Поднимается, когда меняются формулы портрета, типологии
# или матрицы: старые записи в памяти после перезапуска и так исчезают, но
# при горячей перезагрузке модуля без перезапуска процесса — нет.
# 4 — из портрета убран раздел «Какие профессии тебе подходит» (дубль
# вкладки «Профессии»).
CACHE_VERSION = 4


class Cache:
    """Небольшой LRU-кэш, потокобезопасный."""

    def __init__(self, size: int = 256):
        self._size = max(1, int(size))
        self._lock = threading.Lock()
        self._data: OrderedDict = OrderedDict()

    def get(self, key):
        with self._lock:
            if key not in self._data:
                return None
            value = self._data.pop(key)
            # Переставили в конец: давно не спрошенное вытесняется первым.
            self._data[key] = value
            return value

    def put(self, key, value) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self._size:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


# Отдельные кэши: у портрета, типологии и космоса разные ключи и разный
# объём. Космос — самый тяжёлый (эфемериды на каждую дату), поэтому записей
# меньше: вкладку открывают по одной-две анкеты за сессию.
PORTRAIT = Cache(256)
TYPOLOGY = Cache(256)
COSMOS = Cache(64)
