"""Показания о нагрузке сервера для консоли владельца.

Зачем: на слабом VPS приложение однажды начинает «тормозить», и владельцу
нужно понять, когда пора платить за тариф побольше, а не гадать. Здесь
собираются только те числа, которые действительно что-то говорят о
пределе, и рядом с каждым — порог, после которого пора действовать.

Пороги НЕ константы: они считаются из тарифа (core/hosting.py). На 2 ядрах и
6 ГБ «нормально» — это одно, на 8 ядрах и 24 ГБ — другое, и держать в голове
две таблицы значит однажды показать владельцу тревогу не про тот сервер.
Формулы выведены так:

  * запросы в минуту — от ядер. Приложение однопоточное по GIL, но ожидание
    SQLite и диска уходит в другие ядра, поэтому предел растёт линейно:
    ~1600 запросов в минуту на ядро — рабочая зона, ~3200 — упор;
  * одновременные входы — от памяти. Одна живая сессия с открытой вкладкой
    держит порядка 10–15 МБ (страница, ответы, кэш SQLite): 75 сессий на
    гигабайт — предупреждение, 180 — предел;
  * потоки — тоже от ядер: ThreadingHTTPServer держит поток на соединение,
    и после ~40 потоков на ядро переключения контекста съедают больше, чем
    отдают;
  * диск — проценты И абсолютный остаток. На 80 ГБ «занято 95 %» означает
    4 ГБ, а база с копиями и журналами легко съедает столько за месяц;
  * память — две разные вещи: сколько взял процесс (от объёма машины) и
    сколько осталось системе (MemAvailable). Второе важнее: ядро Linux при
    нехватке памяти убивает процесс, не спрашивая.

Всё собирается средствами стандартной библиотеки. Любой источник, которого
нет на этой системе (/proc, loadavg, ctypes), даёт None — консоль просто
не покажет строку, а не упадёт.
"""
from __future__ import annotations

import os
import shutil
import sys
import threading
import time

from core import db, hosting

# ---------------------------------------------------------------- пороги
#
# Коэффициенты, а не готовые числа: порог = коэффициент × характеристика
# тарифа. Меняется тариф — меняются пороги, и трогать код не нужно.
RPS_PER_CORE_WARN = 1600     # запросов в минуту на ядро
RPS_PER_CORE_BAD = 3200
SESS_PER_GB_WARN = 75        # живых сессий на гигабайт памяти
SESS_PER_GB_BAD = 180
THREADS_PER_CORE_WARN = 40
THREADS_PER_CORE_BAD = 90
MEM_SHARE_WARN = 0.35        # доля памяти машины, занятая процессом
MEM_SHARE_BAD = 0.55
SYS_MEM_WARN = 85.0          # % занятой памяти всей машины
SYS_MEM_BAD = 93.0
DISK_WARN = 85.0             # % занятого диска
DISK_BAD = 95.0
DISK_FREE_WARN_GB = 8.0      # абсолютный остаток важнее процентов
DISK_FREE_BAD_GB = 3.0


def limits_for(plan: dict | None = None) -> dict:
    """Пороги для конкретного тарифа. Одни и те же числа использует и
    вердикт на сервере, и шкалы в консоли — иначе полоса была бы зелёной
    там, где вердикт уже ругается."""
    p = plan or hosting.plan_by_id(hosting.state().get("plan_id"))
    cpu = max(1, int(p.get("cpu") or 1))
    ram = max(1, int(p.get("ram_gb") or 1))
    disk = max(1, int(p.get("disk_gb") or 1))
    return {
        "cpu": cpu, "ram_gb": ram, "disk_gb": disk,
        "rps_warn": RPS_PER_CORE_WARN * cpu,
        "rps_bad": RPS_PER_CORE_BAD * cpu,
        "sessions_warn": SESS_PER_GB_WARN * ram,
        "sessions_bad": SESS_PER_GB_BAD * ram,
        "threads_warn": THREADS_PER_CORE_WARN * cpu,
        "threads_bad": THREADS_PER_CORE_BAD * cpu,
        "mem_warn_mb": int(ram * 1024 * MEM_SHARE_WARN),
        "mem_bad_mb": int(ram * 1024 * MEM_SHARE_BAD),
        "sys_mem_warn": SYS_MEM_WARN,
        "sys_mem_bad": SYS_MEM_BAD,
        "disk_warn": DISK_WARN,
        "disk_bad": DISK_BAD,
        "disk_free_warn_gb": min(DISK_FREE_WARN_GB, max(2.0, disk * 0.10)),
        "disk_free_bad_gb": min(DISK_FREE_BAD_GB, max(1.0, disk * 0.04)),
    }

_STARTED = time.time()
_RPS_PEAK = 0
_LAST: dict | None = None
_LAST_AT = 0.0

# Кольцевой буфер: одна ячейка на секунду. Индекс = секунда % 60, поэтому
# старые значения затираются сами и память не растёт.
_SEC = 60
_counts = [0] * _SEC
_marks = [0] * _SEC
_lock = threading.Lock()


# ------------------------------------------------------------ счётчик

def note_request() -> None:
    """Отметить один обслуженный запрос. Вызывается из обработчика."""
    now = int(time.time())
    slot = now % _SEC
    with _lock:
        if _marks[slot] != now:
            _marks[slot] = now
            _counts[slot] = 0
        _counts[slot] += 1


def requests_per_min() -> int:
    now = int(time.time())
    with _lock:
        # Ячейки старше минуты не считаем: они остались от прошлых минут.
        return sum(_counts[i] for i in range(_SEC) if now - _marks[i] < _SEC)


# --------------------------------------------------------- показания

def _human_size(n: int | None) -> str | None:
    if n is None:
        return None
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} ГБ"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.1f} МБ"
    if n >= 1024:
        return f"{n / 1024:.0f} КБ"
    return f"{n} Б"


def _human_time(sec: float) -> str:
    sec = int(sec)
    days, rem = divmod(sec, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f"{days} дн {hours} ч"
    if hours:
        return f"{hours} ч {minutes} мин"
    if minutes:
        return f"{minutes} мин"
    return f"{sec} с"


def _dir_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def _db_stats() -> tuple[int, int, int]:
    """Размер базы, число анкет, число активных сессий."""
    size = 0
    for suffix in ("", "-wal", "-shm"):
        try:
            size += os.path.getsize(db.DATA + "/careerlab.db" + suffix)
        except OSError:
            pass
    profiles = 0
    sessions = 0
    try:
        # Соединение не закрываем: оно живёт в потоке и переиспользуется.
        # Закрыть его здесь — значит оставить в потоке ссылку на закрытую
        # базу, и следующий замер молча получил бы нули.
        conn = db._connect()
        profiles = conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
        sessions = conn.execute(
            "SELECT COUNT(*) FROM sessions WHERE expires_at > ?",
            (db.now(),)).fetchone()[0]
    except Exception:
        # Базы ещё нет или схема другая — это не повод ронять консоль.
        pass
    return size, profiles, sessions


def _mem_mb() -> int | None:
    """Память этого процесса. /proc есть только на Linux."""
    try:
        with open("/proc/self/status", encoding="ascii", errors="ignore") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            k32 = ctypes.windll.kernel32
            # Без явных типов ctypes передаёт псевдохендл процесса (-1) как
            # 32-битное число, и вызов молча возвращает 0 — память читалась
            # как ноль. restype/argtypes обязательны.
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            fn = k32.K32GetProcessMemoryInfo
            fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC),
                           wintypes.DWORD]
            fn.restype = wintypes.BOOL

            counters = PMC()
            counters.cb = ctypes.sizeof(PMC)
            if fn(k32.GetCurrentProcess(), ctypes.byref(counters),
                  counters.cb):
                return int(counters.WorkingSetSize) // (1024 * 1024)
        except Exception:
            return None
    return None


def _mem_total_mb() -> int | None:
    try:
        with open("/proc/meminfo", encoding="ascii", errors="ignore") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            import ctypes

            class MEMSTAT(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMSTAT()
            stat.dwLength = ctypes.sizeof(MEMSTAT)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return int(stat.ullTotalPhys) // (1024 * 1024)
        except Exception:
            return None
    return None


def _mem_avail_mb() -> int | None:
    """Сколько памяти осталось системе, а не процессу.

    MemAvailable, а не MemFree: ядро считает в нём и то, что можно отобрать
    из кэша страниц, поэтому MemFree на здоровом Linux почти всегда мал и
    как показатель бесполезен.
    """
    try:
        with open("/proc/meminfo", encoding="ascii", errors="ignore") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            import ctypes

            class MEMSTAT(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMSTAT()
            stat.dwLength = ctypes.sizeof(MEMSTAT)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return int(stat.ullAvailPhys) // (1024 * 1024)
        except Exception:
            return None
    return None


def _loadavg() -> tuple[float | None, float | None, float | None]:
    fn = getattr(os, "getloadavg", None)
    if not fn:
        return None, None, None
    try:
        a, b, c = fn()
        return round(a, 2), round(b, 2), round(c, 2)
    except OSError:
        return None, None, None


def invalidate() -> None:
    """Забыть собранные показания. Нужен после смены тарифа: пороги сидят
    внутри кэша, и без сброса консоль ещё 10 секунд меряла бы новую машину
    старыми линейками."""
    global _LAST, _LAST_AT
    _LAST = None
    _LAST_AT = 0.0


def snapshot() -> dict:
    """Все показания одним словарём. Если планировщик уже собрал их —
    отдаём готовое: обход папки данных на каждый запрос консоли не нужен."""
    global _LAST, _LAST_AT, _RPS_PEAK
    if _LAST is not None and time.time() - _LAST_AT < 10:
        return _LAST

    rps = requests_per_min()
    _RPS_PEAK = max(_RPS_PEAK, rps)

    db_size, profiles, sessions = _db_stats()
    try:
        disk = shutil.disk_usage(db.DATA)
        disk_total, disk_free = disk.total, disk.free
        disk_used = round((disk.total - disk.free) / disk.total * 100, 1)
    except OSError:
        disk_total = disk_free = None
        disk_used = None

    try:
        data_bytes = _dir_size(db.DATA)
    except OSError:
        data_bytes = None

    mem = _mem_mb()
    mem_total = _mem_total_mb()
    mem_avail = _mem_avail_mb()
    l1, l5, l15 = _loadavg()
    plan = hosting.plan_by_id(hosting.state().get("plan_id"))
    limits = limits_for(plan)
    mem_used_pct = None
    if mem_total and mem_avail is not None:
        mem_used_pct = round((mem_total - mem_avail) / mem_total * 100, 1)

    _LAST = {
        "rps": rps,
        "rps_peak": _RPS_PEAK,
        "threads": threading.active_count(),
        "uptime_sec": int(time.time() - _STARTED),
        "uptime_human": _human_time(time.time() - _STARTED),
        "sessions": sessions,
        "profiles": profiles,
        "db_bytes": db_size,
        "db_human": _human_size(db_size),
        "data_bytes": data_bytes,
        "data_human": _human_size(data_bytes),
        "disk_free": disk_free,
        "disk_free_human": _human_size(disk_free),
        "disk_total": disk_total,
        "disk_used_pct": disk_used,
        "load1": l1, "load5": l5, "load15": l15,
        "cpus": os.cpu_count(),
        "mem_mb": mem,
        "mem_total_mb": mem_total,
        "mem_avail_mb": mem_avail,
        "mem_used_pct": mem_used_pct,
        # Тариф и его пороги едут вместе с показаниями: консоль рисует шкалы
        # по тем же числам, по которым сервер выносит вердикт.
        "plan": plan,
        "limits": limits,
        "at": time.strftime("%H:%M:%S"),
    }
    _LAST_AT = time.time()
    return _LAST


# ------------------------------------------------------------- вердикт

def _next_plan(plan: dict) -> dict | None:
    """Следующий тариф по мощности — чтобы совет был конкретным, а не
    «перейдите на что-нибудь побольше»."""
    order = [p for p in hosting.PLANS]
    try:
        i = next(k for k, p in enumerate(order) if p["id"] == plan.get("id"))
    except StopIteration:
        return None
    return dict(order[i + 1]) if i + 1 < len(order) else None


def _plan_phrase(p: dict) -> str:
    return (f"«{p['title']}» — {p['cpu']} ядра, {p['ram_gb']} ГБ памяти, "
            f"{p['disk_gb']} ГБ диска, {p['price_rub']} ₽/мес")


def verdict(snap: dict | None = None) -> dict:
    """Оценка «справляется / на пределе / не справляется» с причинами.

    Все пороги берутся из показаний (их посчитал limits_for по тарифу), а не
    из констант модуля: иначе после смены тарифа вердикт продолжал бы мерить
    старую машину.
    """
    s = snap or snapshot()
    lim = s.get("limits") or limits_for()
    plan = s.get("plan") or hosting.plan_by_id(None)
    nxt = _next_plan(plan)
    reasons: list[str] = []
    attn: list[str] = []
    level = "ok"

    def bump(bad: bool, warn: bool) -> None:
        nonlocal level
        if bad:
            level = "bad"
        elif warn and level == "ok":
            level = "warn"

    rps = s.get("rps") or 0
    if rps > lim["rps_bad"]:
        reasons.append(f"запросов в минуту: {rps} при пределе {lim['rps_bad']}")
        attn.append("Сайт на пределе. " + (
            f"Ближайший шаг — тариф {_plan_phrase(nxt)}." if nxt
            else "Тариф уже максимальный: пора второй сервер."))
        bump(True, False)
    elif rps > lim["rps_warn"]:
        reasons.append(f"запросов в минуту: {rps} — больше обычного")
        attn.append("Следите за нагрузкой: возможно, скоро понадобится тариф побольше.")
        bump(False, True)

    sess = s.get("sessions") or 0
    if sess > lim["sessions_bad"]:
        reasons.append(f"одновременно вошли: {sess} человек при пределе {lim['sessions_bad']}")
        attn.append("Столько входов этот тариф не удержит — нужно больше памяти.")
        bump(True, False)
    elif sess > lim["sessions_warn"]:
        reasons.append(f"одновременно вошли: {sess} человек")
        bump(False, True)

    th = s.get("threads") or 0
    if th > lim["threads_bad"]:
        reasons.append(f"потоков: {th} — сервер захлёбывается")
        attn.append("Потоки упираются в предел: переходите на тариф мощнее.")
        bump(True, False)
    elif th > lim["threads_warn"]:
        reasons.append(f"потоков: {th}")
        bump(False, True)

    used = s.get("disk_used_pct")
    free = s.get("disk_free")
    free_gb = (free / 1024 ** 3) if free is not None else None
    if used is not None:
        if used > lim["disk_bad"] or (free_gb is not None and free_gb < lim["disk_free_bad_gb"]):
            reasons.append(f"диск занят на {used} % — почти некуда писать")
            attn.append("Освободите место или расширьте диск, иначе база перестанет сохранять.")
            bump(True, False)
        elif used > lim["disk_warn"] or (free_gb is not None and free_gb < lim["disk_free_warn_gb"]):
            reasons.append(f"диск занят на {used} %")
            attn.append("Скоро место кончится: почистите старые копии или расширьте диск.")
            bump(False, True)

    mem = s.get("mem_mb")
    if mem:
        if mem > lim["mem_bad_mb"]:
            reasons.append(f"память приложения: {mem} МБ из {lim['ram_gb']} ГБ тарифа")
            attn.append("Приложению не хватает памяти: нужен тариф с бо́льшим объёмом.")
            bump(True, False)
        elif mem > lim["mem_warn_mb"]:
            reasons.append(f"память приложения: {mem} МБ")
            bump(False, True)

    sys_used = s.get("mem_used_pct")
    if sys_used is not None:
        if sys_used > lim["sys_mem_bad"]:
            reasons.append(f"память машины занята на {sys_used} % — ядро начнёт "
                           f"убивать процессы")
            attn.append("Серверу не хватает памяти целиком, а не приложению: "
                        "тариф нужно расширять.")
            bump(True, False)
        elif sys_used > lim["sys_mem_warn"]:
            reasons.append(f"память машины занята на {sys_used} %")
            bump(False, True)

    load1, cpus = s.get("load1"), s.get("cpus")
    if load1 is not None and cpus:
        if load1 > 2 * cpus:
            reasons.append(f"средняя загрузка {load1} при {cpus} ядрах — очередь задач")
            attn.append("Процессор не успевает: нужно больше ядер.")
            bump(True, False)
        elif load1 > cpus:
            reasons.append(f"средняя загрузка {load1} при {cpus} ядрах")
            bump(False, True)

    titles = {"ok": "Сервер справляется",
              "warn": "Нагрузка растёт",
              "bad": "Сервер не справляется"}
    if level == "ok":
        attn = [f"Всё в норме. Тариф {_plan_phrase(plan)}; ориентир — "
                f"до {lim['sessions_warn']} одновременных входов."]

    return {"level": level, "title": titles[level],
            "reasons": reasons, "attn": attn,
            "limits": lim, "plan": plan,
            "next_plan": nxt}


# ---------------------------------------------------------- планировщик

def start_sampler(period: float = 5.0) -> threading.Thread:
    """Фоновый поток: собирает показания заранее.

    Без него тяжёлые вещи (обход папки данных, ctypes) выполнялись бы прямо
    в потоке HTTP-запроса консоли — а консоль открывают как раз тогда, когда
    сервер и без того загружен.
    """
    def loop():
        while True:
            try:
                snapshot()
            except Exception:
                pass
            time.sleep(period)

    t = threading.Thread(target=loop, name="load-sampler", daemon=True)
    t.start()
    return t
