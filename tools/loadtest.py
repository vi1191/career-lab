"""Нагрузочная проверка сервера: сколько клиентов он держит одновременно.

    python tools/loadtest.py                # 50 клиентов, 200 запросов
    python tools/loadtest.py --clients 200  # больше клиентов
    python tools/loadtest.py --path /api/glossary

Сервер должен уже работать на 127.0.0.1:8010 (запустите run.bat).

Скрипт открывает N соединений и гоняет по ним запросы, считая rps, время
ответа и ошибки. Раньше на 50 клиентах вываливался WinError 10054 — сервер
не вмещал очередь соединений.
"""
from __future__ import annotations

import argparse
import gzip
import http.client
import statistics
import sys
import threading
import time
from collections import Counter

BASE_HOST = "127.0.0.1"
BASE_PORT = 8010

# Набор запросов реального визита: статика + API. Так замер ближе к жизни,
# чем один и тот же метод в цикле.
PATHS = [
    "/",
    "/app.js",
    "/style.css",
    "/api/glossary",
    "/api/cities",
    "/api/default",
]

LOCK = threading.Lock()


def worker(idx: int, per: int, path: str, keepalive: bool,
           errors: Counter, times: list, bodies: list):
    """Один клиент: держит соединение и дёргает сервер своим куском работы."""
    conn = None
    try:
        for n in range(per):
            url = PATHS[idx % len(PATHS)] if path == "mixed" else path
            if conn is None:
                conn = http.client.HTTPConnection(BASE_HOST, BASE_PORT, timeout=15)
            t0 = time.perf_counter()
            try:
                conn.request("GET", url, headers={"Accept-Encoding": "gzip"})
                resp = conn.getresponse()
                body = resp.read()
                dt = time.perf_counter() - t0
                if resp.status >= 500:
                    errors[f"http {resp.status}"] += 1
                else:
                    times.append(dt)
                    bodies.append(len(body))
            except Exception as exc:
                errors[type(exc).__name__] += 1
                conn.close()
                conn = None
                continue
            if not keepalive:
                conn.close()
                conn = None
    finally:
        if conn is not None:
            conn.close()


def run(clients: int, requests: int, path: str, keepalive: bool) -> int:
    errors: Counter = Counter()
    times: list[float] = []
    bodies: list[int] = []
    threads = []
    per = max(1, requests // clients)
    t0 = time.perf_counter()
    for i in range(clients):
        th = threading.Thread(target=worker,
                              args=(i, per, path, keepalive,
                                    errors, times, bodies))
        threads.append(th)
        th.start()
    for th in threads:
        th.join()
    elapsed = time.perf_counter() - t0

    done = len(times)
    print("=" * 60)
    label = "keep-alive" if keepalive else "новое соединение на запрос"
    print(f"  клиентов {clients:>5}   запросов сделано {done:>6}   ({label})")
    print(f"  время {elapsed:6.2f} с   пропускная способность "
          f"{done / elapsed:6.0f} запросов/с")
    if times:
        srt = sorted(times)
        p = lambda q: srt[min(len(srt) - 1, int(len(srt) * q)) if srt else 0]
        print(f"  ответ: медиана {statistics.median(times) * 1000:6.1f} мс   "
              f"90% {p(0.9) * 1000:6.1f} мс   худший {max(times) * 1000:7.1f} мс")
    if bodies:
        print(f"  средний ответ {statistics.mean(bodies) / 1024:6.0f} КБ (после gzip)")
    if errors:
        print("  ОШИБКИ:")
        for kind, cnt in errors.most_common():
            print(f"    {kind}: {cnt}")
    else:
        print("  ошибок нет")
    print("=" * 60)
    return 1 if errors else 0


def main() -> int:
    global BASE_PORT
    ap = argparse.ArgumentParser()
    ap.add_argument("--clients", type=int, default=50)
    ap.add_argument("--requests", type=int, default=300,
                    help="всего запросов на всех клиентов")
    ap.add_argument("--path", default="mixed",
                    help="один путь или mixed (статика + API)")
    ap.add_argument("--port", type=int, default=BASE_PORT)
    ap.add_argument("--no-keepalive", action="store_true")
    args = ap.parse_args()
    BASE_PORT = args.port

    try:
        http.client.HTTPConnection(BASE_HOST, BASE_PORT, timeout=5).getresponse()
    except Exception:
        pass  # GET без запроса — просто проверка, что порт отвечает
    try:
        c = http.client.HTTPConnection(BASE_HOST, BASE_PORT, timeout=5)
        c.request("GET", "/api/default")
        c.getresponse().read()
        c.close()
    except Exception as exc:
        print(f"сервер на {BASE_HOST}:{BASE_PORT} не отвечает: {exc}")
        print("запустите run.bat и повторите")
        return 2

    return run(args.clients, args.requests, args.path, not args.no_keepalive)


if __name__ == "__main__":
    sys.exit(main())
