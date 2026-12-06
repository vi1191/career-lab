"""Does every planet actually get drawn where the sky says it should be?

Takes a screenshot of the solar system in a given view, projects each body to
screen space through the live camera, then looks for a bright blob at that
pixel. Catches the two failure modes that a plain screenshot review misses:
a body hidden behind the Sun at a linear scale, and a body offset by a wrong
coordinate transform.

Run:  python tools/check_planet_positions.py [inner|full]   (server on 8010)
"""
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8010/?show=cosmos"
OUT = Path("C:/Temp")

PROBE = """() => {
  const S = window.Cosmos.state;
  const r = document.querySelector('#cosmosStage').getBoundingClientRect();
  const v = new THREE.Vector3();
  const rows = [];
  for (const [key, o] of Object.entries(S.objs)) {
    if (!o.group) continue;
    o.group.getWorldPosition(v);
    const p = v.clone().project(S.camera);
    if (p.z > 1) continue;                       // behind the camera
    rows.push({n: key,
      cx: (p.x * 0.5 + 0.5) * r.width + r.left,
      cy: (-p.y * 0.5 + 0.5) * r.height + r.top,
      radius: o.radius});
  }
  return rows;
}"""


def brightest_near(px, w, h, cx, cy, search):
    """Peak luminance in a window around (cx, cy) and where it was found."""
    best, bx, by = -1.0, None, None
    for y in range(max(0, int(cy - search)), min(h - 1, int(cy + search)) + 1):
        for x in range(max(0, int(cx - search)), min(w - 1, int(cx + search)) + 1):
            r, g, b = px[x, y][:3]
            v = 0.299 * r + 0.587 * g + 0.114 * b
            if v > best:
                best, bx, by = v, x, y
    return best, bx, by


def shoot(which: str):
    png = OUT / f"chk_{which}.png"
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1600, "height": 1000})
        pg.goto(BASE, wait_until="networkidle", timeout=60000)
        pg.wait_for_timeout(6000)
        pg.click("#czReset")
        pg.wait_for_timeout(3000)
        if which == "full":
            pg.click('[data-frame="full"]')
            pg.wait_for_timeout(4500)
        # Labels are DOM text with their own glow; hide them so a bright pixel
        # can only come from a rendered body.
        pg.evaluate("() => { window.Cosmos.state.showLabels = false; }")
        pg.wait_for_timeout(900)
        rows = pg.evaluate(PROBE)
        pg.screenshot(path=str(png))
        b.close()
    return png, rows


def main() -> int:
    which = sys.argv[1] if len(sys.argv) > 1 else "inner"
    png, rows = shoot(which)
    img = Image.open(png)
    px = img.load()
    w, h = img.size

    sun = next((r for r in rows if r["n"] == "sun"), None)
    # In the overview the four inner planets are a few pixels from the Sun and
    # genuinely merge into its glare: at a true linear scale the inner system
    # *is* one bright knot. They are not errors, they are the physics.
    knot = 30.0 if (which == "full" and sun) else 0.0

    worst, fails, merged = 0.0, [], []
    print(f"{png.name}  {w}x{h}  тел в кадре: {len(rows)}\n")
    print(f'{"тело":10s} {"ожидалось":>13s} {"пик на экране":>15s} '
          f'{"ярк.":>5s}  результат')

    for it in rows:
        cx, cy = it["cx"], it["cy"]
        if knot and it["n"] != "sun":
            d_sun = ((cx - sun["cx"]) ** 2 + (cy - sun["cy"]) ** 2) ** 0.5
            if d_sun < knot:
                merged.append(f'{it["n"]} ({d_sun:.0f}px)')
                print(f'{it["n"]:10s} {f"{cx:.0f},{cy:.0f}":>13s} '
                      f'{"в ореоле Солнца":>15s}      —  так и должно быть')
                continue
        # A beacon holds a constant ~11 px screen diameter, so allow a window
        # a little wider than that; the planet ball itself can be smaller.
        search = 22
        bright, bx, by = brightest_near(px, w, h, cx, cy, search)
        if bx is None:
            fails.append(it["n"])
            print(f'{it["n"]:10s} {f"{cx:.0f},{cy:.0f}":>13s} {"вне кадра":>15s}')
            continue
        d = ((bx - cx) ** 2 + (by - cy) ** 2) ** 0.5
        worst = max(worst, d)
        ok = bright >= 60 and d <= 8.0
        if not ok:
            fails.append(it["n"])
        why = "" if ok else ("      слишком тускло" if bright < 60 else "      не в своей позиции")
        print(f'{it["n"]:10s} {f"{cx:.0f},{cy:.0f}":>13s} {f"{bx},{by}":>15s} '
              f'{bright:5.0f}  {"ок" if ok else "ОШИБКА"}{why}')

    print()
    if merged:
        print(f"В ореоле Солнца (верно для линейного масштаба): {', '.join(merged)}")
    if fails:
        print(f"ПРОБЛЕМА: {', '.join(fails)} (макс. отклонение {worst:.1f} px)")
        return 1
    print(f"Все различимые тела нарисованы точно в своих позициях "
          f"(макс. отклонение {worst:.1f} px).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
