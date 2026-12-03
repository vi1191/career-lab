"""hh.ru scraper — run by core/hh.py in a subprocess.

Uses the interpreter that has playwright installed. Prints JSON to stdout.

Search (one browser session for every query/page):

    python hh_worker.py --json '{"queries":["аналитик","логист"],"area":1,"pages":2}'

Vacancy details — exact address and map coordinates that the search list
hides, plus the full description:

    python hh_worker.py --json '{"mode":"details","urls":["https://hh.ru/vacancy/123"]}'

Own resume. hh.ru shows a resume only to a logged-in employer/owner, so
these modes use a persistent browser profile kept under data/hh_profile:

    python hh_worker.py --json '{"mode":"resume","action":"login"}'   # user logs in once
    python hh_worker.py --json '{"mode":"resume","action":"fetch","url":"https://hh.ru/resume/..."}'
    python hh_worker.py --json '{"mode":"resume","action":"probe","url":"https://hh.ru/resume/..."}'

Kept as a separate file so that the main server (stdlib only) does not
need playwright imported into its own process.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from urllib.parse import quote

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# Persistent profile: hh.ru login lives here, so the user authorises once
# and the app never sees the password.
HERE = os.path.dirname(os.path.abspath(__file__))
PROFILE_DIR = os.path.join(os.path.dirname(HERE), "data", "hh_profile")


def _extract_vid(url: str) -> str:
    m = re.search(r"/vacancy/(\d+)", url or "")
    return m.group(1) if m else ""


def _parse_json_at(text: str, start: int) -> tuple[dict | None, int]:
    """Parse a JSON object starting at ``text[start] == '{'``.

    Returns (obj, end) or (None, start + 1) when the braces do not balance
    or the slice is not valid JSON. String contents and escapes are skipped.
    """
    depth = 0
    in_str = False
    escape = False
    end = start
    for i in range(start, min(len(text), start + 12000)):
        c = text[i]
        if escape:
            escape = False
            continue
        if c == "\\":
            escape = True
            continue
        if c == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    else:
        return None, start + 1
    try:
        return json.loads(text[start:end]), end
    except json.JSONDecodeError:
        return None, start + 1


def _find_address_obj(html: str) -> dict | None:
    """Find the vacancy address object (city/street/building/marker)."""
    pos = 0
    while True:
        idx = html.find('"address"', pos)
        if idx < 0:
            return None
        colon = html.find(":", idx + 9)
        if colon < 0:
            return None
        start = html.find("{", colon)
        if start < 0:
            return None
        obj, _end = _parse_json_at(html, start)
        if obj and "displayName" in obj and "marker" in obj:
            return obj
        pos = idx + 9


async def _extract_card(c) -> dict:
    async def text(qa: str) -> str:
        loc = c.locator(f'[data-qa="{qa}"]')
        if not await loc.count():
            return ""
        return (await loc.first.inner_text()).strip()

    href = ""
    title_loc = c.locator('[data-qa="serp-item__title"]')
    if await title_loc.count():
        href = await title_loc.first.get_attribute("href") or ""
        title = (await title_loc.first.inner_text()).strip()
    else:
        title = ""

    if href and not href.startswith("http"):
        href = "https://hh.ru" + href

    skills = []
    sk = c.locator('[data-qa="skill-item"]')
    for s in range(min(await sk.count(), 8)):
        skills.append((await sk.nth(s).inner_text()).strip())

    snippet = ""
    for qa in ("vacancy-serp__vacancy_snippet_requirement",
               "vacancy-serp__vacancy_snippet_responsibility"):
        loc = c.locator(f'[data-qa="{qa}"]')
        if await loc.count():
            snippet += " " + (await loc.first.inner_text()).strip()

    # Salary has no data-qa in the current layout — it lives in the
    # card text as "от 200 000 ₽ за месяц". Pull the whole line.
    card_text = await c.inner_text()
    salary = ""
    for line in card_text.splitlines():
        if "₽" in line:
            salary = line.strip()
            break

    metro = ""
    ml = c.locator('[data-qa="address-metro-station-name"]')
    if await ml.count():
        metro = (await ml.first.inner_text()).strip()

    experience = await text("vacancy-serp__vacancy-work-experience")
    if not experience:
        exp_loc = c.locator('[data-qa^="vacancy-serp__vacancy-work-experience"]')
        if await exp_loc.count():
            experience = (await exp_loc.first.inner_text()).strip()

    return {
        "id": _extract_vid(href),
        "name": title,
        "url": href,
        "address": await text("vacancy-serp__vacancy-address"),
        "metro": metro,
        "employer": await text("vacancy-serp__vacancy-employer"),
        "salary": salary,
        "schedule": await text("vacancy-serp__vacancy-schedule"),
        "experience": experience,
        "skills": skills,
        "snippet": snippet.strip(),
    }


async def run_search(queries: list[str], area: int, pages_list: list[int],
                     per_page: int) -> list[dict]:
    """Scrape SERP for every query in one browser session."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        try:
            ctx = await browser.new_context(locale="ru-RU", user_agent=UA,
                                            viewport={"width": 1500, "height": 950})
            out: list[dict] = []
            seen: set[str] = set()

            for q, pages in zip(queries, pages_list):
                for page_num in range(max(1, pages)):
                    url = ("https://hh.ru/search/vacancy?text=" + quote(q)
                           + f"&area={area}&items_on_page={per_page}&page={page_num}")
                    pg = await ctx.new_page()
                    try:
                        await pg.goto(url, wait_until="domcontentloaded", timeout=45000)
                        await pg.wait_for_timeout(3500)

                        cards = pg.locator('[data-qa="vacancy-serp__vacancy"]')
                        n = min(await cards.count(), per_page)
                        for i in range(n):
                            item = await _extract_card(cards.nth(i))
                            vid = item.get("id") or item.get("url")
                            if vid and vid in seen:
                                continue
                            seen.add(vid)
                            item["found_by"] = q
                            out.append(item)
                    finally:
                        await pg.close()
                    await asyncio.sleep(0.8)  # be polite to hh.ru

            return out
        finally:
            await browser.close()


async def _parse_detail(pg, html: str, vid: str) -> dict | None:
    addr_obj = _find_address_obj(html) or {}
    marker = addr_obj.get("marker") or {}

    address = addr_obj.get("displayName") or ""
    if not address:
        parts = [addr_obj.get("city"), addr_obj.get("street"),
                 addr_obj.get("building")]
        address = ", ".join(x for x in parts if x)

    metro = ""
    stations = (addr_obj.get("metroStations") or {}).get("metro") or []
    if stations:
        metro = stations[0].get("name") or ""

    async def text(qa: str) -> str:
        loc = pg.locator(f'[data-qa="{qa}"]')
        if not await loc.count():
            return ""
        return (await loc.first.inner_text()).strip()

    skills = []
    for qa in ("skills-element", "bloko-tag__text"):
        loc = pg.locator(f'[data-qa="{qa}"]')
        n = await loc.count()
        if n:
            for i in range(min(n, 15)):
                t = (await loc.nth(i).inner_text()).strip()
                if t:
                    skills.append(t)
            break

    return {
        "id": vid,
        "address": address,
        "lat": marker.get("lat"),
        "lng": marker.get("lng"),
        "metro": metro,
        "description": await text("vacancy-description"),
        "skills": skills,
        "schedule": await text("vacancy-schedule"),
        "experience": await text("vacancy-experience-required"),
    }


async def run_details(urls: list[str], concurrency: int = 4) -> dict:
    """Fetch detail pages concurrently; return {id: detail}."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        try:
            ctx = await browser.new_context(locale="ru-RU", user_agent=UA,
                                            viewport={"width": 1500, "height": 950})
            sem = asyncio.Semaphore(concurrency)
            results: dict[str, dict] = {}

            async def fetch(url: str):
                async with sem:
                    pg = await ctx.new_page()
                    try:
                        await pg.goto(url, wait_until="domcontentloaded",
                                      timeout=30000)
                        await pg.wait_for_timeout(900)
                        html = await pg.content()
                        vid = _extract_vid(url)
                        detail = await _parse_detail(pg, html, vid)
                        if detail:
                            results[vid] = detail
                    except Exception:
                        pass
                    finally:
                        await pg.close()
                    await asyncio.sleep(0.3)

            await asyncio.gather(*(fetch(u) for u in urls if u))
            return results
        finally:
            await browser.close()


# ------------------------------------------------------------- own resume
#
# A resume on hh.ru is visible only to its owner (or to a logged-in
# employer), so these modes drive a persistent Chromium profile stored in
# data/hh_profile. The user logs in there once, by hand; the app reads the
# cookies back from disk and never touches the password.

RESUME_JS = """() => {
  const norm = (s) => (s || '')
    .replace(/\\u00a0/g, ' ')
    .replace(/[ \\t]+\\n/g, '\\n')
    .replace(/\\n[ \\t]+/g, '\\n')
    .replace(/\\n{3,}/g, '\\n\\n')
    .trim();
  const one = (sel) => { const e = document.querySelector(sel); return e ? norm(e.innerText) : ''; };
  const many = (sel) => Array.from(document.querySelectorAll(sel)).map(e => norm(e.innerText)).filter(Boolean);

  const root = document.querySelector('[data-qa="content"]')
            || document.querySelector('main') || document.body;

  // 1. Structured work history, when hh exposes its own blocks.
  const jobEls = Array.from(document.querySelectorAll(
    '[data-qa="experience-experience"], [data-qa="resume-block-experience"]'));
  const jobs = jobEls.map((el) => ({
    company: norm((el.querySelector('[data-qa="experience-company-name"], [data-qa="resume-company-name"]') || {}).innerText),
    position: norm((el.querySelector('[data-qa="experience-position"], [data-qa="resume-position"]') || {}).innerText),
    dates: norm((el.querySelector('[data-qa="experience-date"], [data-qa="resume-date"]') || {}).innerText),
    description: norm((el.querySelector('[data-qa="experience-description"]') || {}).innerText),
    achievements: norm((el.querySelector('[data-qa="experience-achievements"]') || {}).innerText),
    text: norm(el.innerText),
  })).filter((j) => j.text);

  // 2. Heading-based fallback: works whatever hh names its attributes.
  const full = norm(root.innerText);
  const heads = Array.from(root.querySelectorAll('h1, h2, h3, h4, [data-qa="resume-block-title"]'))
    .map((h) => norm(h.innerText))
    .filter((t) => t && t.length <= 120);
  const marks = [];
  let from = 0;
  for (const t of heads) {
    const i = full.indexOf(t, from);
    if (i >= 0) { marks.push({ t, i }); from = i + t.length; }
  }
  const sections = [];
  for (let k = 0; k < marks.length; k++) {
    const start = marks[k].i + marks[k].t.length;
    const end = k + 1 < marks.length ? marks[k + 1].i : full.length;
    const body = norm(full.slice(start, end));
    if (body) sections.push({ title: marks[k].t, body });
  }

  return {
    title: one('h1'),
    salary: one('[data-qa="salary"]'),
    jobs,
    sections,
    full,
  };
}"""


async def _open_ctx(p, headless: bool):
    os.makedirs(PROFILE_DIR, exist_ok=True)
    return await p.chromium.launch_persistent_context(
        PROFILE_DIR,
        headless=headless,
        args=["--disable-blink-features=AutomationControlled"],
        user_agent=UA,
        locale="ru-RU",
        viewport={"width": 1500, "height": 950},
    )


async def _logged_in(pg) -> bool:
    """Applicant header appears once the session is live; the login wall does not."""
    if await pg.locator('[data-qa="resume-access-denied"]').count():
        return False
    if await pg.locator('a[href*="/applicant/"]').count():
        return True
    return "account/login" not in (pg.url or "") and "Войти" not in await pg.title()


async def run_login(timeout_s: int) -> dict:
    """Open a real window, let the user sign in, keep the session on disk."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        ctx = await _open_ctx(p, headless=False)
        try:
            pg = ctx.pages[0] if ctx.pages else await ctx.new_page()
            await pg.goto("https://hh.ru/account/login",
                          wait_until="domcontentloaded", timeout=45000)
            deadline = time.time() + max(60, timeout_s)
            while time.time() < deadline:
                await pg.wait_for_timeout(2500)
                if await _logged_in(pg):
                    return {"ok": True, "url": pg.url}
            return {"ok": False, "error": "не дождались входа в аккаунт"}
        finally:
            await ctx.close()


async def run_resumes_list() -> dict:
    """List the owner's own resumes so the user never pastes a link."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        ctx = await _open_ctx(p, headless=True)
        try:
            pg = await ctx.new_page()
            await pg.goto("https://hh.ru/applicant/resumes",
                          wait_until="domcontentloaded", timeout=45000)
            await pg.wait_for_timeout(3500)
            if await pg.locator('[data-qa="resume-access-denied"]').count():
                return {"error": "need_login"}
            rows = await pg.evaluate("""() => Array.from(
                document.querySelectorAll('a[href*="/resume/"]')).map(a => ({
                  href: a.href, title: (a.innerText || '').trim()
                })).filter(x => x.title && x.title.length > 2)""")
            seen, out = set(), []
            for r in rows:
                if r["href"] in seen:
                    continue
                seen.add(r["href"])
                out.append(r)
            return {"resumes": out}
        finally:
            await ctx.close()


async def run_resume(url: str, probe: bool = False) -> dict:
    """Read one resume page with the saved session."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        ctx = await _open_ctx(p, headless=True)
        try:
            pg = await ctx.new_page()
            await pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            await pg.wait_for_timeout(4000)
            if await pg.locator('[data-qa="resume-access-denied"]').count():
                return {"error": "need_login",
                        "url": url, "page_title": await pg.title()}
            data = await pg.evaluate(RESUME_JS)
            if probe:
                data["qa"] = await pg.evaluate("""() => {
                  const c = {};
                  document.querySelectorAll('[data-qa]').forEach(el => {
                    const k = el.getAttribute('data-qa');
                    c[k] = (c[k] || 0) + 1;
                  });
                  return c;
                }""")
            data["url"] = url
            data["page_title"] = await pg.title()
            return data
        finally:
            await ctx.close()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True)
    args = ap.parse_args()
    cfg = json.loads(args.json)

    try:
        mode = cfg.get("mode", "search")
        if mode == "details":
            details = asyncio.run(run_details(cfg.get("urls") or [],
                                             int(cfg.get("concurrency", 4))))
            payload = {"details": details}
        elif mode == "resume":
            action = cfg.get("action") or "fetch"
            if action == "login":
                payload = asyncio.run(run_login(int(cfg.get("timeout", 300))))
            elif action == "list":
                payload = asyncio.run(run_resumes_list())
            else:
                payload = asyncio.run(run_resume(cfg.get("url") or "",
                                                 probe=bool(cfg.get("probe"))))
        else:
            queries = cfg.get("queries") or []
            pages_list = cfg.get("pages_list") or [cfg.get("pages", 1)] * len(queries)
            items = asyncio.run(run_search(queries,
                                           int(cfg.get("area", 1)),
                                           [int(x) for x in pages_list],
                                           int(cfg.get("per_page", 20))))
            payload = items
    except Exception as exc:
        payload = {"error": f"{type(exc).__name__}: {exc}"}

    sys.stdout.buffer.write(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


if __name__ == "__main__":
    main()
