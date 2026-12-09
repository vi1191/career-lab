"""Screenshots of the Космос tab for a visual check.

Run:  python tools/shoot_cosmos.py      (server must be up on 8010)
Files land in C:/Temp/cz_*.png
"""
from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8010/?show=cosmos"
OUT = Path("C:/Temp")

LABEL_AIM = """
() => {
  const S = window.Cosmos.state;
  const r = document.querySelector('#cosmosStage').getBoundingClientRect();
  for (const it of (S._spaceLabels || [])) {
    if (it.kind !== 'const') continue;
    const el = it.el;
    if (el.style.display === 'none' || !el.isConnected) continue;
    const b = el.getBoundingClientRect();
    const x = b.left + b.width / 2, y = b.top + b.height / 2;
    if (b.width < 4 || x < r.left + 20 || x > r.left + r.width - 20) continue;
    if (y < r.top + 20 || y > r.top + r.height - 20) continue;
    if (el.dataset.con) return { x, y, con: el.dataset.con };
  }
  return null;
}
"""


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(bypass_csp=True, viewport={"width": 1600, "height": 1000})
        page.goto(BASE, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(5000)

        page.click("#czReset")
        page.wait_for_timeout(3500)
        page.screenshot(path=str(OUT / "cz_1_system_inner.png"))

        page.click('.czModeBtn[data-frame="full"]')
        page.wait_for_timeout(3500)
        page.screenshot(path=str(OUT / "cz_2_system_full.png"))

        page.click('.czModeBtn[data-frame="inner"]')
        page.wait_for_timeout(3000)

        lab = page.evaluate(LABEL_AIM)
        if lab:
            page.mouse.click(lab["x"], lab["y"])
            page.wait_for_timeout(900)
            page.screenshot(path=str(OUT / "cz_3_const_card.png"))
            page.click("#cosmosCardClose")
            page.wait_for_timeout(300)

        page.click("#czFlow")
        page.wait_for_timeout(900)
        page.screenshot(path=str(OUT / "cz_4_flow.png"))
        page.click("#cosmosCardClose")
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "cz_5_flow_scene.png"))
        page.click("#czFlow")
        page.wait_for_timeout(300)

        page.click('.czModeBtn[data-mode="sky"]')
        page.wait_for_timeout(2500)
        page.screenshot(path=str(OUT / "cz_6_sky.png"))

        # Constellation card with the star list open
        page.click('.czModeBtn[data-mode="system"]')
        page.wait_for_timeout(2500)
        page.click("#czReset")
        page.wait_for_timeout(3000)
        lab = page.evaluate(LABEL_AIM)
        if lab:
            page.mouse.click(lab["x"], lab["y"])
            page.wait_for_timeout(800)
            page.click("#cosmosCard .czConStars > summary")
            page.wait_for_timeout(400)
            page.screenshot(path=str(OUT / "cz_7_con_stars.png"))
            page.click("#cosmosCardClose")
            page.wait_for_timeout(300)

        # Birth callout over the Earth
        page.click('[data-body="earth"]')
        page.wait_for_timeout(4500)
        page.click("#cosmosCardClose")
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "cz_8_birth.png"))

        # Matrix: the arcana column on the right
        page.goto("http://127.0.0.1:8010/?show=matrix", wait_until="networkidle")
        page.wait_for_timeout(4500)
        page.screenshot(path=str(OUT / "cz_9_matrix.png"), full_page=True)

        browser.close()
    print("saved to", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
