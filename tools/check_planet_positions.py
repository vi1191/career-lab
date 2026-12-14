"""Does every planet actually get drawn where the sky says it should be?

Takes two screenshots of the solar system: one normal, one with every body
group hidden. Their difference contains only the bodies — stars, constellation
lines and the Milky Way cancel out. Each body's expected screen position
(projected through the live camera) must then have a blob of difference on it.

Why the difference and not «brightest pixel near the point»: in the full view
Neptune and Pluto are faint blue-grey dots, and a random background star inside
the search window was brighter than the planet. The test then reported «not in
its position» for a body that was drawn exactly right. Comparing against the
same frame without bodies removes the background entirely, so a failure now
means a real coordinate bug, not a bright neighbour.

Run:  .venv\\Scripts\\python.exe tools/check_planet_positions.py [inner|full]

Сервер поднимается сам: тест проверяет координаты тел, а не доступ, поэтому
ему нужны настоящие анкеты, и он не должен зависеть от чужого процесса.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
import _harness  # общий каркас: свободный порт, сохранение улик при провале
PORT = _harness.free_port()
BASE = f"http://127.0.0.1:{PORT}/?show=cosmos"
OUT = Path("C:/Temp")


def start_server():
    """Сервер с копией анкет. Режим локальный: гость должен видеть список."""
    data_dir = tempfile.mkdtemp(prefix="careerlab_planets_")
    src = ROOT / "data"
    for name in ("profiles", "index.json"):
        s = src / name
        if not s.exists():
            continue
        d = Path(data_dir) / name
        if s.is_dir():
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
    env = dict(os.environ, KL_PORT=str(PORT), KL_DATA_DIR=data_dir,
               PYTHONIOENCODING="utf-8")
    env.pop("KL_MULTIUSER", None)
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    log = open(Path(data_dir) / "server.log", "w", encoding="utf-8")
    proc = subprocess.Popen([str(py), str(ROOT / "app.py"), "--no-browser"],
                            cwd=str(ROOT), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    for _ in range(80):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/auth/me",
                                   timeout=2).read()
            return proc, data_dir
        except Exception:
            time.sleep(0.25)
    proc.terminate()
    raise RuntimeError("сервер не поднялся")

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

HIDE_BODIES = """() => {
  const S = window.Cosmos.state;
  for (const o of Object.values(S.objs)) if (o.group) o.group.visible = false;
}"""


def peak_near(px, w, h, cx, cy, search):
    """Brightest pixel of the difference image near (cx, cy)."""
    best, bx, by = -1.0, None, None
    for y in range(max(0, int(cy - search)), min(h - 1, int(cy + search)) + 1):
        for x in range(max(0, int(cx - search)), min(w - 1, int(cx + search)) + 1):
            r, g, b = px[x, y][:3]
            v = max(r, g, b)
            if v > best:
                best, bx, by = v, x, y
    return best, bx, by


def shoot(which: str):
    png_with = OUT / f"chk_{which}_with.png"
    png_without = OUT / f"chk_{which}_without.png"
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(bypass_csp=True, viewport={"width": 1600, "height": 1000})
        pg.goto(BASE, wait_until="networkidle", timeout=60000)
        pg.wait_for_timeout(6000)
        pg.click("#czReset")
        pg.wait_for_timeout(3000)
        if which == "full":
            pg.click('[data-frame="full"]')
            pg.wait_for_timeout(4500)
        # Labels are DOM text with their own glow, and the hint carries
        # backdrop-filter: blur — a 7 px beacon under it is blurred away. Both
        # are UI, not the sky, so they are hidden before measuring.
        pg.evaluate("""() => {
          window.Cosmos.state.showLabels = false;
          const h = document.querySelector('#cosmosHint');
          if (h) h.classList.add('gone');
        }""")
        pg.wait_for_timeout(1200)
        rows = pg.evaluate(PROBE)
        pg.screenshot(path=str(png_with))
        # Тот же кадр, но тел нет: что останется на разнице — только планеты.
        pg.evaluate(HIDE_BODIES)
        pg.wait_for_timeout(700)
        pg.screenshot(path=str(png_without))
        b.close()

    with Image.open(png_with) as a, Image.open(png_without) as c:
        diff = ImageChops.difference(a.convert("RGB"), c.convert("RGB"))
    return diff, rows


def main() -> int:
    which = sys.argv[1] if len(sys.argv) > 1 else "inner"
    proc, data_dir = start_server()
    try:
        diff, rows = shoot(which)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        _harness.cleanup([], data_dir,
                         os.path.join(data_dir, "server.log"))
    px = diff.load()
    w, h = diff.size

    sun = next((r for r in rows if r["n"] == "sun"), None)
    # In the overview the four inner planets are a few pixels from the Sun and
    # genuinely merge into its glare: at a true linear scale the inner system
    # *is* one bright knot. They are not errors, they are the physics.
    knot = 30.0 if (which == "full" and sun) else 0.0

    worst, fails, merged, offscreen = 0.0, [], [], []
    print(f"{which}: chk_{which}_with.png минус chk_{which}_without.png  "
          f"{w}x{h}  тел в кадре: {len(rows)}\n")
    print(f'{"тело":10s} {"ожидалось":>13s} {"пик сигнала":>15s} '
          f'{"сигнал":>6s}  результат')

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
        bright, bx, by = peak_near(px, w, h, cx, cy, search)
        if bx is None:
            # Тело честно за кадром (во внутреннем виде это Юпитер и Плутон):
            # проверять нечего, и это не ошибка. Раньше такой случай считался
            # провалом, и тест краснел на совершенно верной картинке.
            offscreen.append(it["n"])
            print(f'{it["n"]:10s} {f"{cx:.0f},{cy:.0f}":>13s} {"вне кадра":>15s}      —  проверять нечего')
            continue
        d = ((bx - cx) ** 2 + (by - cy) ** 2) ** 0.5
        worst = max(worst, d)
        # Порог 24 из255: тело, которое не нарисовалось вовсе, даёт на разнице
        # ноль, а слабый маяк Нептуна — около сотни. Между ними запас большой.
        ok = bright >= 24 and d <= 8.0
        if not ok:
            fails.append(it["n"])
        why = "" if ok else ("      тело не нарисовано" if bright < 24
                             else "      не в своей позиции")
        print(f'{it["n"]:10s} {f"{cx:.0f},{cy:.0f}":>13s} {f"{bx},{by}":>15s} '
              f'{bright:6.0f}  {"ок" if ok else "ОШИБКА"}{why}')

    print()
    if merged:
        print(f"В ореоле Солнца (верно для линейного масштаба): {', '.join(merged)}")
    if offscreen:
        print(f"За кадром в этом виде: {', '.join(offscreen)}")
    if fails:
        print(f"ПРОБЛЕМА: {', '.join(fails)} (макс. отклонение {worst:.1f} px)")
        return 1
    print(f"Все различимые тела нарисованы точно в своих позициях "
          f"(макс. отклонение {worst:.1f} px).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
