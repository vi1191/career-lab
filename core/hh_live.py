"""Fast hh.ru worker: ONE browser session for the whole campaign.

Why this file exists
--------------------
core/hh_worker.py starts a fresh Chromium per invocation and reads every
vacancy card through locators, i.e. ~10 CDP round-trips per card. A campaign
(search -> details -> apply to 10 vacancies) therefore meant many browser
launches and minutes of waiting.

This worker keeps one persistent context alive for the whole run and pulls
all data from a page in a single evaluate() call. Fixed sleeps are replaced
by explicit waits on the element that actually matters.

Modes (JSON via --json, same shape as hh_worker.py for search/details):

    {"mode":"search","queries":[...],"area":1,"pages_list":[2,2],"per_page":20}
    {"mode":"details","urls":[...],"concurrency":3}
    {"mode":"apply","items":[{"vacancyId":"1","employerId":"2","letter":"..."}]}
    {"mode":"applications"}          # list own responses (negotiations)

`details` additionally returns ``apply_url`` (the response link with
employerId) and ``has_questions`` so that `apply` needs no extra page load.

Run directly for debugging:

    python core/hh_live.py --json '{"mode":"search","queries":["аналитик"],"area":1}'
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

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from hh_worker import (PROFILE_DIR, RESUME_JS, UA, _extract_vid,  # noqa: E402
                       _find_address_obj)

BASE = "https://hh.ru"
# How many SERP/detail pages may be open at once. hh.ru rate-limits hard
# above ~4 concurrent requests from one IP, so stay conservative.
CONCURRENCY = 3
# Minimum gap between two page loads of the same kind, seconds.
POLITE = 0.5


# --------------------------------------------------------------- page readers
# One evaluate() per page: everything the campaign needs, no round-trips.

SERP_JS = """(limit) => {
  const q = (root, sel) => { const e = root.querySelector(sel);
    return e ? (e.textContent || '').trim() : ''; };
  const cards = Array.from(
    document.querySelectorAll('[data-qa="vacancy-serp__vacancy"]')).slice(0, limit);
  return cards.map((c) => {
    const a = c.querySelector('[data-qa="serp-item__title"]');
    let href = a ? (a.getAttribute('href') || '') : '';
    if (href && !/^https?:/i.test(href)) href = '%s' + href;
    const comp = c.querySelector('[data-qa^="vacancy-serp__vacancy-compensation"]');
    const exp = c.querySelector('[data-qa^="vacancy-serp__vacancy-work-experience"]');
    const skills = Array.from(c.querySelectorAll('[data-qa="skill-item"]'))
      .slice(0, 8).map((e) => (e.textContent || '').trim()).filter(Boolean);
    // Salary lives in <data value="150000"> inside the compensation block —
    // exact numbers, no regex on text needed.
    const box = c.querySelector('[class*="compensation-labels"]');
    const first = box ? box.querySelector('span') : null;
    const nums = box ? Array.from(box.querySelectorAll('data[value]'))
        .map((d) => parseInt(d.getAttribute('value'), 10))
        .filter((n) => Number.isFinite(n)) : [];
    return {
      id: (href.match(/vacancy\\/(\\d+)/) || [])[1] || '',
      name: a ? (a.textContent || '').trim() : '',
      url: href,
      address: q(c, '[data-qa="vacancy-serp__vacancy-address"]'),
      metro: q(c, '[data-qa="address-metro-station-name"]'),
      employer: q(c, '[data-qa="vacancy-serp__vacancy-employer-text"]')
                || q(c, '[data-qa="vacancy-serp__vacancy-employer"]'),
      salary: first ? (first.textContent || '').replace(/\\s+/g, ' ').trim() : '',
      salary_from: nums.length ? Math.min.apply(null, nums) : null,
      salary_to: nums.length ? Math.max.apply(null, nums) : null,
      pays: comp ? (comp.textContent || '').trim() : '',
      schedule: q(c, '[data-qa="vacancy-serp__vacancy-schedule"]'),
      experience: exp ? (exp.textContent || '').trim() : '',
      skills: skills,
      snippet: (q(c, '[data-qa="vacancy-serp__vacancy_snippet_requirement"]') + ' ' +
                q(c, '[data-qa="vacancy-serp__vacancy_snippet_responsibility"]')).trim(),
      area: q(c, '[data-qa="vacancy-area"]'),
    };
  });
}""" % BASE

DETAIL_JS = """() => {
  const q = (sel) => { const e = document.querySelector(sel);
    return e ? (e.textContent || '').trim() : ''; };
  const resp = document.querySelector('[data-qa="vacancy-response-link-top"]');
  const body = document.body.innerText || '';
  const questions = Array.from(document.querySelectorAll(
      '[data-qa="vacancy-questions"], [data-qa^="question"]'))
    .filter((e) => e.offsetHeight > 0)
    .map((e) => (e.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 200))
    .filter(Boolean);
  const skills = Array.from(document.querySelectorAll(
      '[data-qa="skills-element"], [data-qa="bloko-tag__text"]'))
    .slice(0, 15).map((e) => (e.textContent || '').trim()).filter(Boolean);
  return {
    apply_url: resp ? resp.getAttribute('href') : '',
    already_applied: /вы уже откликались|отклик отправлен/i.test(body),
    questions: questions,
    description: q('[data-qa="vacancy-description"]'),
    skills: skills,
    schedule: q('[data-qa="vacancy-schedule"]'),
    experience: q('[data-qa="vacancy-experience-required"]'),
    company: q('[data-qa="vacancy-company-name"]') || q('[data-qa="employer-name"]'),
    area: q('[data-qa="vacancy-area"]'),
    test: /тестовое задание/i.test(body),
  };
}"""

BLOCKED_JS = """() => {
  const url = location.href;
  const t = (document.title || '') + ' ' + (document.body ? document.body.innerText : '');
  return /captcha|robot|smart-captcha|accessdenied|too many/i.test(url) ||
         /\\u043f\\u043e\\u0434\\u0442\\u0432\\u0435\\u0440\\u0434\\u0438\\u0442\\u0435, \\u0447\\u0442\\u043e|\\u0430\\u0432\\u0442\\u043e\\u043c\\u0430\\u0442\\u0438\\u0447\\u0435\\u0441\\u043a\\u0438\\u0435 \\u0437\\u0430\\u043f\\u0440\\u043e\\u0441\\u044b/i.test(t)
         ? (url.slice(0, 120)) : '';
}"""


class Blocked(Exception):
    """hh.ru shows a captcha / rate-limit wall — stop, do not hammer."""


def _norm_url(u: str) -> str:
    if not u:
        return ""
    return u if re.match(r"^https?://", u) else BASE + u


async def _guard(pg):
    bad = await pg.evaluate(BLOCKED_JS)
    if bad:
        raise Blocked(f"hh.ru заблокировал запрос: {bad}")


async def _goto(pg, url: str, wait_sel: str = "", timeout: int = 30000):
    await pg.goto(url, wait_until="domcontentloaded", timeout=timeout)
    if wait_sel:
        try:
            await pg.wait_for_selector(wait_sel, timeout=timeout)
        except Exception:
            pass
    await _guard(pg)


# --------------------------------------------------------------------- search

async def run_search(cfg: dict) -> list[dict]:
    """Scrape SERP for every query/page inside ONE session."""
    from playwright.async_api import async_playwright

    queries = [q for q in (cfg.get("queries") or []) if q and q.strip()]
    area = int(cfg.get("area", 1))
    per_page = int(cfg.get("per_page", 20))
    pages_list = cfg.get("pages_list") or [cfg.get("pages", 1)] * len(queries)
    areas = cfg.get("areas") or [area]

    out: list[dict] = []
    seen: set[str] = set()
    async with async_playwright() as p:
        ctx = await _open(p, headless=bool(cfg.get("headless", True)))
        sem = asyncio.Semaphore(int(cfg.get("concurrency", CONCURRENCY)))

        async def one(q: str, area_id: int, page_num: int):
            url = (f"{BASE}/search/vacancy?text={quote(q)}&area={area_id}"
                   f"&items_on_page={per_page}&page={page_num}"
                   "&order_by=relevance")
            async with sem:
                pg = await ctx.new_page()
                try:
                    await _goto(pg, url, '[data-qa="vacancy-serp__vacancy"]')
                    items = await pg.evaluate(SERP_JS, per_page)
                    for it in items:
                        key = it.get("id") or it.get("url")
                        if not key or key in seen:
                            continue
                        seen.add(key)
                        it["found_by"] = q
                        it["area_id"] = area_id
                        out.append(it)
                    return len(items)
                finally:
                    await pg.close()
                    await asyncio.sleep(POLITE)

        jobs = []
        for q, pages in zip(queries, pages_list):
            for area_id in areas:
                for n in range(max(1, int(pages))):
                    jobs.append((q, area_id, n))
        # gather in small batches so a captcha aborts early instead of piling up
        for i in range(0, len(jobs), 6):
            await asyncio.gather(*(one(*j) for j in jobs[i:i + 6]))
        await ctx.close()
    return out


# -------------------------------------------------------------------- details

async def run_details(cfg: dict) -> dict:
    """Detail pages -> address, marker coords, full text, apply link."""
    from playwright.async_api import async_playwright

    urls = [u for u in (cfg.get("urls") or []) if u]
    results: dict[str, dict] = {}
    async with async_playwright() as p:
        ctx = await _open(p, headless=True)
        sem = asyncio.Semaphore(int(cfg.get("concurrency", CONCURRENCY)))

        async def one(url: str):
            async with sem:
                pg = await ctx.new_page()
                try:
                    await _goto(pg, url, '[data-qa="vacancy-description"]')
                    html = await pg.content()
                    d = await pg.evaluate(DETAIL_JS)
                    addr = _find_address_obj(html) or {}
                    marker = addr.get("marker") or {}
                    vid = _extract_vid(url)
                    address = addr.get("displayName") or ""
                    if not address:
                        address = ", ".join(
                            x for x in (addr.get("city"), addr.get("street"),
                                        addr.get("building")) if x)
                    stations = (addr.get("metroStations") or {}).get("metro") or []
                    d.update({"id": vid, "address": address,
                              "lat": marker.get("lat"), "lng": marker.get("lng"),
                              "metro": d.get("metro") or (
                                  stations[0].get("name") if stations else ""),
                              "apply_url": _norm_url(d.get("apply_url") or "")})
                    if vid:
                        results[vid] = d
                except Blocked:
                    raise
                except Exception:
                    pass
                finally:
                    await pg.close()
                    await asyncio.sleep(POLITE)

        for i in range(0, len(urls), 6):
            await asyncio.gather(*(one(u) for u in urls[i:i + 6]))
        await ctx.close()
    return results


# ---------------------------------------------------------------------- apply

APPLY_JS = """(text) => {
  const ta = document.querySelector(
      '[data-qa="vacancy-response-popup-form-letter-input"]');
  if (!ta) return 'no_textarea';
  const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
  set.call(ta, text);
  ta.dispatchEvent(new Event('input', {bubbles: true}));
  ta.dispatchEvent(new Event('change', {bubbles: true}));
  return 'filled:' + ta.value.length;
}"""

# После отправки hh успевает показать и тост «отклик отправлен», и перейти на
# negotiations — раньше мы ждали только первую фразу и дважды давали
# unconfirmed там, где отклик реально ушёл.
DONE_JS = """(vid) => {
  const t = document.body.innerText || '';
  if (/\\u043e\\u0442\\u043a\\u043b\\u0438\\u043a \\u043e\\u0442\\u043f\\u0440\\u0430\\u0432\\u043b\\u0435\\u043d|\\u0432\\u044b \\u043e\\u0442\\u043a\\u043b\\u0438\\u043a\\u043d\\u0443\\u043b\\u0438|\\u0441\\u043f\\u0430\\u0441\\u0438\\u0431\\u043e \\u0437\\u0430 \\u043e\\u0442\\u043a\\u043b\\u0438\\u043a|\\u043e\\u0442\\u043a\\u043b\\u0438\\u043a \\u043f\\u043e\\u0434\\u0442\\u0432\\u0435\\u0440\\u0436\\u0434\\u0435\\u043d/i.test(t))
    return 'sent';
  if (/\\/applicant\\/negotiations/.test(location.href)) return 'sent';
  if (vid && document.querySelector('[data-qa="negotiations-item-vacancy"]'))
    return 'sent';
  if (!document.querySelector('[data-qa="vacancy-response-submit-popup"]'))
    return 'gone';
  return '';
}"""


async def run_apply(cfg: dict) -> list[dict]:
    """Send responses. Each item: {vacancyId, employerId?, letter, apply_url?}."""
    from playwright.async_api import async_playwright

    items = cfg.get("items") or []
    results: list[dict] = []
    async with async_playwright() as p:
        ctx = await _open(p, headless=bool(cfg.get("headless", True)))
        for it in items:
            vid = str(it.get("vacancyId") or it.get("id") or "")
            res = {"vacancy_id": vid, "status": "error"}
            url = it.get("apply_url") or ""
            if not url:
                emp = it.get("employerId") or ""
                url = (f"{BASE}/applicant/vacancy_response?vacancyId={vid}"
                       + (f"&employerId={emp}" if emp else "")
                       + "&hhtmFrom=vacancy")
            pg = await ctx.new_page()
            try:
                await _goto(pg, url, '[data-qa="vacancy-response-submit-popup"]')
                # questions the employer requires an answer to -> skip, never guess
                qs = await pg.evaluate("""() => Array.from(document.querySelectorAll(
                    'input[type=radio],select,[role=radio]'))
                    .filter(e => e.offsetHeight > 0).length""")
                blocked = await pg.evaluate("""() => {
                    const w = document.querySelector('[data-qa="hidden-resume-warning"]');
                    return (w && w.offsetHeight > 0) ? 'resume_hidden' : '';
                }""")
                if blocked:
                    res["status"] = blocked
                elif qs:
                    res["status"] = "needs_answers"
                    res["controls"] = qs
                else:
                    letter = (it.get("letter") or "").strip()[:2000]
                    if letter:
                        tg = await pg.query_selector(
                            '[data-qa="vacancy-response-letter-toggle"]')
                        if tg and not await pg.query_selector(
                                '[data-qa="vacancy-response-popup-form-letter-input"]'):
                            await tg.click()
                            await pg.wait_for_selector(
                                '[data-qa="vacancy-response-popup-form-letter-input"]',
                                timeout=10000)
                        got = await pg.evaluate(APPLY_JS, letter)
                        res["letter"] = got
                    btn = await pg.query_selector(
                        '[data-qa="vacancy-response-submit-popup"]')
                    if not btn:
                        res["status"] = "no_submit_button"
                    else:
                        await btn.click()
                        try:
                            await pg.wait_for_function(DONE_JS, arg=vid,
                                                      timeout=20000)
                            res["status"] = "sent"
                        except Exception:
                            res["status"] = "unconfirmed"
                            res["url"] = pg.url
            except Blocked as e:
                res["status"] = "blocked"
                res["error"] = str(e)
                results.append(res)
                await pg.close()
                break                      # stop the whole campaign on a wall
            except Exception as e:
                res["status"] = "error"
                res["error"] = f"{type(e).__name__}: {str(e)[:150]}"
            results.append(res)
            await pg.close()
            await asyncio.sleep(float(cfg.get("delay", 4.0)))
        await ctx.close()
    return results


# --------------------------------------------------------------------- resume
#
# The cover letter must not contradict the live resume. hh_worker reads a
# resume in a separate browser launch; here it is one page in the same
# persistent context, so `campaign.py plan --sync` costs ~4 seconds.

async def run_resume(cfg: dict) -> dict:
    from playwright.async_api import async_playwright

    url = cfg.get("url") or ""
    if not url:
        return {"error": "resume url is required"}
    async with async_playwright() as p:
        ctx = await _open(p, headless=True)
        pg = await ctx.new_page()
        try:
            await _goto(pg, url, '[data-qa="content"]')
            if await pg.locator('[data-qa="resume-access-denied"]').count():
                return {"error": "need_login", "url": url}
            data = await pg.evaluate(RESUME_JS)
            data["url"] = url
            data["page_title"] = await pg.title()
            return data
        finally:
            await ctx.close()


# ------------------------------------------------------------- own responses

# Реальная разметка /applicant/negotiations (проверено живым зондом):
# [data-qa="negotiations-item"] с вложенными:
#   negotiations-item-vacancy (ссылка на вакансию),
#   negotiations-item-company,
#   negotiations-item-date,
#   тег статуса через CSS-класс: negotiations-item-not-viewed / -viewed /
#   -discard / -interview. Текст статуса (Не просмотрен, Собеседование…)
#   есть в innerText элемента.

NEG_JS = """() => Array.from(
    document.querySelectorAll('[data-qa="negotiations-item"]')).slice(0, 60)
  .map((e) => {
    const t = (sel) => { const x = e.querySelector(sel);
      return x ? (x.innerText || '').replace(/\\s+/g, ' ').trim() : ''; };
    const a = e.querySelector('[data-qa="negotiations-item-vacancy"] a, a[href*="/vacancy/"]');
    const href = a ? (a.getAttribute('href') || '') : '';
    const vid = (href.match(/vacancy\\/(\\d+)/) || [])[1] || '';
    // Статус: тег висит отдельным элементом, у которого data-qa содержит
    // два токена — "negotiations-tag negotiations-item-discard". Ищем именно
    // по слову (~=), иначе текст кнопки «Отказаться» попадает как отказ.
    const TAGS = {
      'negotiations-item-interview': 'собеседование',
      'negotiations-item-discard': 'отказ',
      'negotiations-item-invited': 'приглашение',
      'negotiations-item-response': 'ответ',
      'negotiations-item-not-viewed': 'не просмотрен',
      'negotiations-item-viewed': 'просмотрен',
    };
    const found = [];
    for (const key in TAGS) {
      if (e.querySelector('[data-qa~="' + key + '"]')) found.push(TAGS[key]);
    }
    // Просмотрен/не просмотрен — второстепенно, показываем только исход.
    let status = found.filter((s) => s !== 'просмотрен' && s !== 'не просмотрен');
    status = status.length ? status.join('+') : (found.join('+') || '');
    return {
      vacancy: t('[data-qa="negotiations-item-vacancy"]'),
      company: t('[data-qa="negotiations-item-company"]'),
      date: t('[data-qa="negotiations-item-date"]'),
      status: status,
      id: vid,
      href: href,
      text: (e.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 200),
    };
  }).filter((r) => r.vacancy)"""


async def run_applications(cfg: dict) -> dict:
    """Read own response list so the campaign can verify what actually landed."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        ctx = await _open(p, headless=True)
        pg = await ctx.new_page()
        try:
            # /applicant/negotiations тянет за собой статистику работодателей и
            # легко выходит за 30 с — страница откликов грузится дольше прочих.
            await _goto(pg, f"{BASE}/applicant/negotiations",
                        '[data-qa="negotiations-item"]', timeout=60000)
            rows = await pg.evaluate(NEG_JS)
            return {"url": pg.url, "rows": rows}
        finally:
            await ctx.close()


# --------------------------------------------------------------------- plumbing

async def _open(p, headless: bool):
    os.makedirs(PROFILE_DIR, exist_ok=True)
    return await p.chromium.launch_persistent_context(
        PROFILE_DIR,
        headless=headless,
        args=["--disable-blink-features=AutomationControlled",
              "--no-first-run", "--no-default-browser-check",
              "--disable-background-networking", "--disable-sync"],
        user_agent=UA,
        locale="ru-RU",
        viewport={"width": 1400, "height": 1000},
    )


MODES = {
    "search": lambda cfg: run_search(cfg),
    "details": lambda cfg: run_details(cfg),
    "apply": lambda cfg: run_apply(cfg),
    "applications": lambda cfg: run_applications(cfg),
    "resume": lambda cfg: run_resume(cfg),
}


# ------------------------------------------------------------------ thin client
#
# Cache-compatible with core/hh.py so the web app and a campaign share one
# store: a vacancy enriched by the app is not fetched again by the campaign.


def _search_cached(queries, area, pages, refresh):
    from hh import _load_cache, _save_cache

    cache = _load_cache()
    key = f"live|{'|'.join(sorted(queries))}|{area}|{pages}"
    if not refresh and key in cache:
        return cache[key]["items"], True
    items = asyncio.run(run_search({"queries": queries, "area": area,
                                   "pages_list": [pages] * len(queries)}))
    if isinstance(items, dict) and items.get("error"):
        raise RuntimeError(items["error"])
    cache[key] = {"ts": time.time(), "items": items}
    _save_cache(cache)
    return items, False


def search(queries, area: int = 1, pages: int = 2, refresh: bool = False) -> list[dict]:
    return _search_cached(list(queries), area, pages, refresh)[0]


def details(urls, refresh: bool = False) -> dict:
    from hh import _load_details, _save_details

    cache = _load_details() if not refresh else {}
    todo, out = [], {}
    for u in urls:
        vid = _extract_vid(u)
        if not vid:
            continue
        if vid in cache:
            out[vid] = cache[vid]
        else:
            todo.append(u)
    if todo:
        got = asyncio.run(run_details({"urls": todo}))
        if not isinstance(got, dict):
            raise RuntimeError(f"details: неожиданный ответ {type(got).__name__}")
        if got.get("error"):
            raise RuntimeError(str(got["error"]))
        for vid, d in got.items():
            if vid == "seconds" or not isinstance(d, dict):
                continue
            cache[vid] = {"ts": time.time(), **d}
            out[vid] = d
        _save_details(cache)
    return out


def apply(items, delay: float = 4.0) -> list[dict]:
    return asyncio.run(run_apply({"items": items, "delay": delay}))


def applications() -> dict:
    return asyncio.run(run_applications({}))


def resume(url: str) -> dict:
    """Raw resume page in the same fast path as the rest of the campaign."""
    return asyncio.run(run_resume({"url": url}))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="", help="inline config (avoid on Windows: "
                                              "PowerShell mangles non-ASCII)")
    ap.add_argument("--file", default="", help="path to a JSON config file (UTF-8)")
    ap.add_argument("--out", default="", help="write the result to this file too")
    args = ap.parse_args()
    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            cfg = json.load(fh)
    elif args.json:
        cfg = json.loads(args.json)
    else:
        cfg = {}
    mode = cfg.get("mode", "search")
    fn = MODES.get(mode)
    if fn is None:
        payload = {"error": f"unsupported mode: {mode}"}
    else:
        t0 = time.time()
        try:
            payload = asyncio.run(fn(cfg))
        except Blocked as e:
            payload = {"error": "blocked", "detail": str(e)}
        except Exception as exc:
            payload = {"error": f"{type(exc).__name__}: {exc}"}
        if isinstance(payload, (list, dict)) and not (
                isinstance(payload, dict) and payload.get("error")):
            if isinstance(payload, list):
                payload = {"items": payload, "seconds": round(time.time() - t0, 1)}
            else:
                payload.setdefault("seconds", round(time.time() - t0, 1))
    sys.stdout.buffer.write(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
