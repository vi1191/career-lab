"""hh.ru search scraper — run by core/hh.py in a subprocess.

Uses the interpreter that has playwright installed. Prints a JSON array to stdout.

    python hh_worker.py --json '{"query":"Python","area":1,"page":0,"per_page":20}'

Kept as a separate file so that the main server (stdlib only) does not
need playwright imported into its own process.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from urllib.parse import quote

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


async def run(query: str, area: int, page: int, per_page: int) -> list[dict]:
    from playwright.async_api import async_playwright

    url = ("https://hh.ru/search/vacancy?text=" + quote(query)
           + f"&area={area}&items_on_page={per_page}&page={page}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        try:
            ctx = await browser.new_context(locale="ru-RU", user_agent=UA,
                                            viewport={"width": 1500, "height": 950})
            pg = await ctx.new_page()
            await pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            await pg.wait_for_timeout(3500)

            cards = pg.locator('[data-qa="vacancy-serp__vacancy"]')
            n = min(await cards.count(), per_page)
            out: list[dict] = []

            for i in range(n):
                c = cards.nth(i)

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

                vid = ""
                if "/vacancy/" in href:
                    tail = href.split("/vacancy/", 1)[1]
                    vid = tail.split("?", 1)[0].split("/", 1)[0]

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

                out.append({
                    "id": vid,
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
                })
            return out
        finally:
            await browser.close()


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
        items = asyncio.run(run(cfg["query"], int(cfg.get("area", 1)),
                                int(cfg.get("page", 0)), int(cfg.get("per_page", 20))))
    except Exception as exc:
        payload = {"error": f"{type(exc).__name__}: {exc}"}
        sys.stdout.buffer.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        return

    sys.stdout.buffer.write(
        json.dumps(items, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


if __name__ == "__main__":
    main()
