"""Client for hh.ru vacancies.

The public API (api.hh.ru/vacancies) now requires an OAuth token, so this
module scrapes the public search pages with Playwright instead. No token,
no registration.

Results are cached in data/hh_cache.json (TTL 30 min) so that repeated
queries do not hammer hh.ru.

Requires playwright in some interpreter on the machine. The module looks for
it in sys.executable and in the usual venv locations, then runs
core/hh_worker.py in a subprocess. The server itself stays stdlib-only.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
CACHE_FILE = os.path.join(DATA, "hh_cache.json")
WORKER = os.path.join(HERE, "hh_worker.py")

TTL = 30 * 60          # cache lifetime, seconds
_playwright_py: str | None | bool = False   # False = not probed yet

# hh.ru area ids (from api.hh.ru/areas, which is public).
AREAS = [
    {"id": 1, "name": "Москва"},
    {"id": 2, "name": "Санкт-Петербург"},
    {"id": 3, "name": "Екатеринбург"},
    {"id": 4, "name": "Новосибирск"},
    {"id": 22, "name": "Владивосток"},
    {"id": 24, "name": "Волгоград"},
    {"id": 26, "name": "Воронеж"},
    {"id": 35, "name": "Иркутск"},
    {"id": 41, "name": "Калининград"},
    {"id": 47, "name": "Кемерово"},
    {"id": 53, "name": "Краснодар"},
    {"id": 54, "name": "Красноярск"},
    {"id": 66, "name": "Нижний Новгород"},
    {"id": 68, "name": "Омск"},
    {"id": 70, "name": "Оренбург"},
    {"id": 72, "name": "Пермь"},
    {"id": 76, "name": "Ростов-на-Дону"},
    {"id": 77, "name": "Рязань"},
    {"id": 78, "name": "Самара"},
    {"id": 79, "name": "Саратов"},
    {"id": 83, "name": "Смоленск"},
    {"id": 88, "name": "Казань"},
    {"id": 89, "name": "Тверь"},
    {"id": 90, "name": "Томск"},
    {"id": 92, "name": "Тула"},
    {"id": 95, "name": "Тюмень"},
    {"id": 96, "name": "Ижевск"},
    {"id": 99, "name": "Уфа"},
    {"id": 102, "name": "Хабаровск"},
    {"id": 104, "name": "Челябинск"},
    {"id": 112, "name": "Ярославль"},
    {"id": 237, "name": "Сочи"},
]


def area_list() -> list[dict]:
    """Areas with coordinates, for the map's initial view."""
    from core.profile import CITIES
    out = []
    for a in AREAS:
        c = CITIES.get(a["name"])
        out.append({**a, "lat": c[0] if c else None, "lon": c[1] if c else None})
    return out


def area_name(area_id: int) -> str:
    for a in AREAS:
        if a["id"] == area_id:
            return a["name"]
    return ""



# ------------------------------------------------------------------- cache

def _load_cache() -> dict:
    if not os.path.isfile(CACHE_FILE):
        return {}
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    now = time.time()
    return {k: v for k, v in data.items()
            if isinstance(v, dict) and now - v.get("ts", 0) < TTL}


def _save_cache(cache: dict) -> None:
    os.makedirs(DATA, exist_ok=True)
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
    except Exception:
        pass


def cache_stats() -> dict:
    cache = _load_cache()
    ages = [time.time() - v.get("ts", 0) for v in cache.values()]
    return {
        "queries": len(cache),
        "items": sum(len(v.get("items", [])) for v in cache.values()),
        "age_min": round(min(ages) / 60, 1) if ages else 0,
    }


def clear_cache() -> None:
    try:
        os.remove(CACHE_FILE)
    except FileNotFoundError:
        pass


# --------------------------------------------------------- playwright lookup

def _probe(python: str) -> bool:
    try:
        r = subprocess.run([python, "-c", "import playwright"],
                           capture_output=True, timeout=25)
        return r.returncode == 0
    except Exception:
        return False


def find_playwright_python() -> str | None:
    """Return an interpreter that can import playwright, or None."""
    global _playwright_py
    if _playwright_py is not False:
        return _playwright_py  # type: ignore[return-value]

    root = os.path.abspath(os.path.join(HERE, "..", ".."))
    candidates = [
        sys.executable,
        os.path.join(root, "routes_lab", ".venv", "Scripts", "python.exe"),
        os.path.join(root, "routes_lab", "venv", "Scripts", "python.exe"),
        os.path.join(root, ".venv", "Scripts", "python.exe"),
        os.path.join(HERE, "..", ".venv", "Scripts", "python.exe"),
        os.path.join(HERE, "..", "venv", "Scripts", "python.exe"),
    ]
    seen = set()
    for p in candidates:
        p = os.path.abspath(p)
        if p in seen or not os.path.isfile(p):
            continue
        seen.add(p)
        if _probe(p):
            _playwright_py = p
            return p

    _playwright_py = None
    return None


# ------------------------------------------------------------------- scrape

def _scrape_page(query: str, area: int, page: int, per_page: int) -> list[dict]:
    python = find_playwright_python()
    if not python:
        raise RuntimeError(
            "Не найден Python с Playwright. Установите его командой "
            "«pip install playwright» и затем «playwright install chromium», "
            "либо запустите приложение из папки, где Playwright уже есть."
        )

    cfg = json.dumps({"query": query, "area": area,
                      "page": page, "per_page": per_page}, ensure_ascii=False)
    proc = subprocess.run(
        [python, WORKER, "--json", cfg],
        capture_output=True, timeout=180,
        cwd=os.path.dirname(WORKER),
    )
    raw = proc.stdout.decode("utf-8", errors="replace").strip()
    if not raw:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"hh.ru: пустой ответ. {err[:300]}")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        raise RuntimeError(f"hh.ru: нечитаемый ответ: {raw[:200]}")
    if isinstance(payload, dict) and "error" in payload:
        raise RuntimeError(payload["error"])
    return payload


# -------------------------------------------------------------- salary parse

_RE_NUM = re.compile(r"\d[\d\s\u00a0]*")


def parse_salary(text: str) -> tuple[int | None, int | None]:
    """'100 000 – 150 000 руб.' -> (100000, 150000). Returns (None, None) if absent."""
    if not text:
        return None, None
    nums = []
    for m in _RE_NUM.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if digits:
            nums.append(int(digits))
    if not nums:
        return None, None
    low = text.lower()
    if "k" in low or "тыс" in low:
        nums = [n * 1000 if n < 1000 else n for n in nums]
    if len(nums) == 1:
        if "до" in low:
            return None, nums[0]
        return nums[0], None
    return min(nums[0], nums[1]), max(nums[0], nums[1])


# ------------------------------------------------------------------- public

def search(query: str = "Python", area: int = 1, pages: int = 3,
           min_salary: int = 0, refresh: bool = False) -> list[dict]:
    """Search hh.ru and return vacancies, deduplicated and salary-filtered."""
    key = f"v2|{query.strip().lower()}|{area}|{pages}"
    cache = _load_cache()

    if not refresh and key in cache:
        items = cache[key]["items"]
    else:
        items, seen = [], set()
        for page in range(max(1, pages)):
            for v in _scrape_page(query, area, page, 20):
                vid = v.get("id") or v.get("url")
                if vid in seen:
                    continue
                seen.add(vid)
                items.append(v)
            time.sleep(0.8)          # be polite to hh.ru
        cache[key] = {"ts": time.time(), "items": items}
        _save_cache(cache)

    out = []
    for v in items:
        lo, hi = parse_salary(v.get("salary", ""))
        v = {**v, "salary_from": lo, "salary_to": hi}
        if min_salary:
            # Use the highest figure the vacancy commits to. "от 120 000"
            # promises 120k, not "maybe 250k", so it must not pass a 200k ask.
            top = hi if hi is not None else lo
            if top is None or top < min_salary:
                continue
        out.append(v)
    return out
