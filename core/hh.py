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
DETAILS_FILE = os.path.join(DATA, "hh_details.json")
WORKER = os.path.join(HERE, "hh_worker.py")

TTL = 30 * 60          # cache lifetime, seconds
DETAILS_TTL = 7 * 86400  # detail cache, 7 days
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

def _run_worker(cfg: dict, timeout: int = 300) -> dict | list:
    """Run hh_worker.py in the Playwright-enabled interpreter."""
    python = find_playwright_python()
    if not python:
        raise RuntimeError(
            "Не найден Python с Playwright. Установите его командой "
            "«pip install playwright» и затем «playwright install chromium», "
            "либо запустите приложение из папки, где Playwright уже есть."
        )

    proc = subprocess.run(
        [python, WORKER, "--json", json.dumps(cfg, ensure_ascii=False)],
        capture_output=True, timeout=timeout,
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


# ------------------------------------------------------------- details cache

def _load_details() -> dict:
    if not os.path.isfile(DETAILS_FILE):
        return {}
    try:
        with open(DETAILS_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    now = time.time()
    return {k: v for k, v in data.items()
            if isinstance(v, dict) and now - v.get("ts", 0) < DETAILS_TTL}


def _save_details(cache: dict) -> None:
    os.makedirs(DATA, exist_ok=True)
    try:
        with open(DETAILS_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
    except Exception:
        pass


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

def search(queries: list[str], area: int = 1, pages: int = 2,
           min_salary: int = 0, refresh: bool = False) -> list[dict]:
    """Search hh.ru for every query, deduplicate, filter by salary."""
    queries = [q.strip() for q in queries if q and q.strip()]
    if not queries:
        return []

    key = f"v3|{'|'.join(sorted(queries))}|{area}|{pages}"
    cache = _load_cache()

    if not refresh and key in cache:
        items = cache[key]["items"]
    else:
        # Spread the requested number of pages across queries so that
        # "40 вакансий" does not turn into 120 page loads.
        n = len(queries)
        if n > 1:
            per = max(1, pages // n)
            extra = max(0, pages - per * n)
            pages_list = [per + (1 if i < extra else 0) for i in range(n)]
        else:
            pages_list = [pages]

        payload = _run_worker({
            "mode": "search",
            "queries": queries,
            "area": area,
            "pages_list": pages_list,
            "per_page": 20,
        })
        items = payload if isinstance(payload, list) else []

        seen = set()
        unique = []
        for v in items:
            vid = v.get("id") or v.get("url")
            if vid in seen:
                continue
            seen.add(vid)
            unique.append(v)
        items = unique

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


def enrich(items: list[dict], ids: list[str] | None = None,
           limit: int = 30) -> None:
    """Add exact address, map coordinates and full text from detail pages.

    The search list only shows the city and metro; the vacancy page has the
    street, building and marker coordinates, plus the full description that
    makes scoring much more accurate. Details are cached for a week.

    ``items`` is mutated in place. When ``ids`` is given, only those
    vacancies are enriched (the caller's strongest candidates).
    """
    by_id = {v.get("id"): v for v in items if v.get("id")}

    targets: list[dict] = []
    seen: set[str] = set()

    if ids is not None:
        for vid in ids:
            v = by_id.get(vid)
            if v and vid not in seen:
                seen.add(vid)
                targets.append(v)
                if len(targets) >= limit:
                    break
    else:
        for v in items:
            vid = v.get("id")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            if v.get("lat") is not None and v.get("lng") is not None:
                continue
            targets.append(v)
            if len(targets) >= limit:
                break

    if not targets:
        return

    cache = _load_details()
    urls: list[str] = []

    for v in targets:
        vid = v["id"]
        d = cache.get(vid)
        if d:
            _apply_detail(v, d)
        else:
            urls.append(v.get("url", ""))

    urls = [u for u in urls if u]
    if not urls:
        return

    payload = _run_worker({"mode": "details", "urls": urls, "concurrency": 4})
    details = payload.get("details", {}) if isinstance(payload, dict) else {}

    by_id = {v["id"]: v for v in targets}
    for vid, d in details.items():
        v = by_id.get(vid)
        if v:
            _apply_detail(v, d)
            cache[vid] = {"ts": time.time(), **d}

    _save_details(cache)


def _apply_detail(v: dict, d: dict) -> None:
    """Copy detail fields onto a vacancy without wiping search-list data."""
    if d.get("address"):
        v["address"] = d["address"]
    if d.get("lat") is not None and d.get("lng") is not None:
        v["lat"] = d["lat"]
        v["lng"] = d["lng"]
    if d.get("metro"):
        v["metro"] = d["metro"]
    if d.get("description"):
        v["description"] = d["description"]
    if d.get("skills"):
        v["skills"] = d["skills"]
    if d.get("schedule"):
        v["schedule"] = d["schedule"]
    if d.get("experience"):
        v["experience"] = d["experience"]


# --------------------------------------------------------------- own resume

RE_RESUME_URL = re.compile(r"^https?://(?:[a-z]+\.)?hh\.ru/resume/[0-9a-f]+(?:\?.*)?$", re.I)
SESSION_DIR = os.path.join(DATA, "hh_profile")


def resume_login(timeout: int = 300) -> dict:
    """Open a visible Chromium window and wait for the user to sign in.

    The browser profile is kept in data/hh_profile, so the login survives
    restarts and the app can read the resume without ever seeing the
    password.
    """
    return _run_worker({"mode": "resume", "action": "login",
                        "timeout": timeout}, timeout=timeout + 60)


def resume_list() -> list[dict]:
    """Return the owner's own resume links (titles + urls) using the session."""
    out = _run_worker({"mode": "resume", "action": "list"})
    if isinstance(out, dict) and out.get("error") == "need_login":
        raise RuntimeError("сессия hh.ru не найдена — сначала войдитесь в аккаунт")
    return out.get("resumes", []) if isinstance(out, dict) else []


def resume_fetch(url: str, probe: bool = False) -> dict:
    """Read one public/private resume page and return structured text."""
    if not RE_RESUME_URL.match(url or ""):
        raise RuntimeError("нужна ссылка вида https://hh.ru/resume/<хеш>")
    out = _run_worker({"mode": "resume", "action": "fetch", "url": url,
                       "probe": probe})
    if isinstance(out, dict) and out.get("error") == "need_login":
        raise RuntimeError("hh.ru просит войти — нажмите «Подключить hh.ru» ещё раз")
    return out if isinstance(out, dict) else {}


def session_exists() -> bool:
    """True if a hh.ru browser profile has been saved on disk."""
    return os.path.isdir(SESSION_DIR) and bool(os.listdir(SESSION_DIR))


# ------------------------------------------------------- resume -> profile

_MONTH = r"(?:янв|фев|мар|апр|май|июн|июл|авг|сен|окт|ноя|дек)"
# Braces are doubled: this is an f-string, and {1,2} would otherwise be read
# as a format field instead of a regex quantifier.
RE_PERIOD = re.compile(
    rf"({_MONTH}[а-яё]*\.?\s*\d{{4}})\s*[—–\-]{{1,2}}\s*"
    rf"({_MONTH}[а-яё]*\.?\s*\d{{4}}|сейчас|не\s*указано)", re.I)
RE_BULLET = re.compile(r"^\s*[•\-–—]\s+", re.M)


def _split_bullets(text: str) -> list[str]:
    """Achievement lines out of one blob of resume text."""
    out = []
    for chunk in RE_BULLET.split(text or ""):
        for line in chunk.splitlines():
            s = re.sub(r"\s+", " ", line).strip(" .—-")
            # A real achievement carries a verb or a number; section labels
            # ("Обязанности:") and one-word bullets are noise.
            if len(s) < 25:
                continue
            if s.endswith(":"):
                continue
            out.append(s)
    return out


def _section(sections: list[dict], *keys: str) -> str:
    """First section whose title mentions any of the keywords."""
    for s in sections:
        t = (s.get("title") or "").lower()
        if any(k in t for k in keys):
            return s.get("body") or ""
    return ""


def parse_resume(raw: dict) -> dict:
    """Turn scraped resume text into the fields the app actually uses.

    Kept separate from scraping so that a layout change in hh.ru is fixed
    here, not in the browser code.
    """
    sections = raw.get("sections") or []
    jobs = raw.get("jobs") or []

    exp: list[dict] = []
    for j in jobs:
        exp.append({
            "company": j.get("company") or "",
            "position": j.get("position") or "",
            "period": j.get("dates") or "",
            "duties": j.get("description") or "",
            "achievements": _split_bullets(j.get("achievements")
                                           or j.get("description")),
        })

    # Fallback: no data-qa blocks — rebuild history from the period markers.
    # hh prints each job as "company \n position \n period \n bullets", so the
    # two last lines before a period are the header of that job.
    if not exp:
        body = _section(sections, "опыт работы", "опыт")
        marks = list(RE_PERIOD.finditer(body or ""))
        regions = []
        for k, m in enumerate(marks):
            end = marks[k + 1].start() if k + 1 < len(marks) else len(body)
            head = body[marks[k - 1].end() if k else 0:m.start()]
            lines = [l.strip() for l in head.splitlines()
                     if l.strip()
                     and not l.strip().endswith(":")
                     and not re.fullmatch(r"\(.*\)", l.strip())]
            regions.append(body[m.end():end])
            exp.append({
                "company": lines[-2] if len(lines) > 1 else "",
                "position": lines[-1] if lines else "",
                "period": re.sub(r"\s+", " ", m.group(0)),
                "duties": "",
                "achievements": [],
            })

        # A job's text stops where the next job's company line begins.
        for k, e in enumerate(exp):
            region = regions[k] if k < len(regions) else ""
            nxt = exp[k + 1]["company"] if k + 1 < len(exp) else ""
            if nxt and nxt in region:
                region = region[:region.index(nxt)]
            e["duties"] = region.strip()
            e["achievements"] = _split_bullets(region)

    achievements = []
    for e in exp:
        achievements.extend(e.get("achievements") or [])
    if not achievements:
        achievements = _split_bullets(_section(sections, "достижения", "проекты")
                                      or body_of(raw, "достижения"))

    return {
        "url": raw.get("url") or "",
        "title": raw.get("title") or "",
        "salary": raw.get("salary") or "",
        "headline": (raw.get("sections") or [{}])[0].get("body", "")[:300]
        if sections else "",
        "experience": exp,
        "about": _section(sections, "обо мне", "о себе", "обо мне"),
        "skills": _section(sections, "навык", "компетенц"),
        "education": _section(sections, "образован"),
        "languages": _section(sections, "язык"),
        "achievements": achievements[:12],
        "sections": [s.get("title") for s in sections if s.get("title")],
        "text": raw.get("full") or "",
        "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def body_of(raw: dict, key: str) -> str:
    for s in raw.get("sections") or []:
        if key in (s.get("title") or "").lower():
            return s.get("body") or ""
    return ""

