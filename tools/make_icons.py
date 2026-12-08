"""Генерация иконок и картинки-превью для сайта.

Рисует знак «орбита с точкой рождения» и раскладывает его в набор файлов,
которые просят браузеры и мессенджеры:

    web/favicon.svg               векторный значок (вкладка, современные браузеры)
    web/favicon.ico               16/32/48 — старые браузеры и Windows
    web/icon-192.png              PWA, Android
    web/icon-512.png              PWA, Android, магазины
    web/apple-touch-icon.png      180×180 — ярлык на домашнем экране iOS
    web/og-image.png              1200×630 — превью ссылки в Telegram/VK/WhatsApp
    web/manifest.webmanifest      описание приложения для установки

Запуск:  .venv\\Scripts\\python.exe tools\\make_icons.py

Зачем скрипт, а не готовые файлы: через полгода понадобится поменять цвет или
надпись. С картинками это правка вслепую, со скриптом — одна константа и
повторный запуск.

Почему рисунок такой простой: значок живёт в 16 пикселях во вкладке. Всё, что
мельче кольца и точки, там превращается в грязь, поэтому деталей ровно две —
наклонная орбита и яркая точка на ней. Палитра взята из style.css, чтобы
иконка не спорила с интерфейсом.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"

# Палитра из web/style.css.
BG_TOP = (13, 21, 36)        # #0d1524
BG_BOT = (10, 15, 28)        # #0a0f1c
ACCENT = (56, 189, 248)      # #38bdf8
ACCENT_DIM = (30, 96, 138)   # тот же голубой, приглушённый для внешнего кольца
SUN = (255, 212, 121)        # #ffd479
WHITE = (255, 255, 255)
TEXT = (231, 238, 251)       # #e7eefb
MUTED = (139, 160, 192)      # #8ba0c0

# Всё рисуется в большом размере и уменьшается: так края остаются гладкими без
# ручного сглаживания.
SS = 8
BASE = 512


def _lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _rounded_bg(size: int, radius_frac: float = 0.22) -> Image.Image:
    """Фон: вертикальный градиент в скруглённом квадрате."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grad = Image.new("RGBA", (1, size))
    px = grad.load()
    for y in range(size):
        px[0, y] = _lerp(BG_TOP, BG_BOT, y / max(1, size - 1)) + (255,)
    grad = grad.resize((size, size), Image.BILINEAR)

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=int(size * radius_frac), fill=255)
    img.paste(grad, (0, 0), mask)
    return img


def _orbit_points(cx, cy, rx, ry, tilt_deg, n=720):
    """Точки наклонного эллипса."""
    t = math.radians(tilt_deg)
    ct, st = math.cos(t), math.sin(t)
    out = []
    for i in range(n + 1):
        a = 2 * math.pi * i / n
        x = rx * math.cos(a)
        y = ry * math.sin(a)
        out.append((cx + x * ct - y * st, cy + x * st + y * ct))
    return out


def _glow(size: int, spots, blur: float) -> Image.Image:
    """Слой свечения: рисуем пятна и размываем."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for (x, y, r, color, alpha) in spots:
        d.ellipse([x - r, y - r, x + r, y + r], fill=color + (alpha,))
    return layer.filter(ImageFilter.GaussianBlur(blur))


def render_mark(size: int = BASE, detailed: bool = True) -> Image.Image:
    """Основной знак: орбита, Солнце в центре, точка рождения на орбите."""
    S = size * SS
    img = _rounded_bg(S)

    cx = cy = S / 2
    # Орбита заметно вытянута и наклонена: круг читался бы как «кольцо», а
    # наклон даёт узнаваемый силуэт даже в 16 пикселях.
    rx, ry = S * 0.315, S * 0.196
    tilt = -22

    pts = _orbit_points(cx, cy, rx, ry, tilt)

    # Свечение под линией орбиты — чтобы она не выглядела нарисованной поверх,
    # а будто светилась изнутри.
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    width_glow = max(2, int(S * 0.030))
    gd.line(pts, fill=ACCENT + (110,), width=width_glow, joint="curve")
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.022))
    img = Image.alpha_composite(img, glow)

    # Сама орбита. Толщина подобрана так, чтобы в 16 px осталось ровно 1.5 px.
    d = ImageDraw.Draw(img)
    d.line(pts, fill=ACCENT + (235,), width=max(2, int(S * 0.013)), joint="curve")

    # Солнце в центре: маленькое, тёплое, с ореолом.
    sun_r = S * 0.052
    img = Image.alpha_composite(img, _glow(S, [(cx, cy, sun_r * 1.7, SUN, 90)],
                                           S * 0.013))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - sun_r, cy - sun_r, cx + sun_r, cy + sun_r], fill=SUN)

    # Точка рождения — на правой стороне орбиты («вы здесь»). Раньше она стояла
    # в верхней четверти и в 16 px прилипала к краю значка; справа у неё есть
    # воздух вокруг и она читается как точка НА линии, а не как обрезанный блик.
    # -32°, а не 0°: ровно справа ореол упирался в правый край плитки и
    # срезался им; в верхней правой четверти у точки есть воздух со всех сторон.
    ang = math.radians(-32)
    bx = cx + rx * math.cos(ang) * math.cos(math.radians(tilt)) \
        - ry * math.sin(ang) * math.sin(math.radians(tilt))
    by = cy + rx * math.cos(ang) * math.sin(math.radians(tilt)) \
        + ry * math.sin(ang) * math.cos(math.radians(tilt))

    dot_r = S * 0.034
    if detailed:
        # Ореол вдвое больше ядра, а не втрое: при большем свечении точка
        # читается как второе солнце и спорит с настоящим в центре.
        img = Image.alpha_composite(
            img, _glow(S, [(bx, by, dot_r * 2.1, ACCENT, 140)], S * 0.014))
        img = Image.alpha_composite(
            img, _glow(S, [(bx, by, dot_r * 1.25, WHITE, 225)], S * 0.006))
    d = ImageDraw.Draw(img)
    d.ellipse([bx - dot_r, by - dot_r, bx + dot_r, by + dot_r], fill=WHITE)

    return img.resize((size, size), Image.LANCZOS)


def render_simple(size: int) -> Image.Image:
    """Упрощённый знак для мелких размеров: толще линия, крупнее точка.

    В 16 px подробный вариант теряет точку в размытии, поэтому здесь меньше
    деталей и больше контраста.
    """
    S = size * SS
    img = _rounded_bg(S, 0.20)
    cx = cy = S / 2
    # Чуть меньше, чем у подробного знака: в 16 px ореол точки не должен
    # упираться в край плитки, иначе значок выглядит обрезанным.
    rx, ry = S * 0.255, S * 0.158
    tilt = -22
    pts = _orbit_points(cx, cy, rx, ry, tilt)

    d = ImageDraw.Draw(img)
    d.line(pts, fill=ACCENT + (245,), width=max(3, int(S * 0.030)), joint="curve")

    sun_r = S * 0.062
    d.ellipse([cx - sun_r, cy - sun_r, cx + sun_r, cy + sun_r], fill=SUN)

    # +18°, а не -24°: в 16 px точка обязана стоять справа посередине, где у
    # неё есть воздух. В верхней четверти её ореол упирался в скругление плитки
    # и значок выглядел обрезанным.
    ang = math.radians(-32)
    ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    bx = cx + rx * math.cos(ang) * ct - ry * math.sin(ang) * st
    by = cy + rx * math.cos(ang) * st + ry * math.sin(ang) * ct
    dot_r = S * 0.060
    img = Image.alpha_composite(img, _glow(S, [(bx, by, dot_r * 1.45, ACCENT, 170)],
                                           S * 0.009))
    d = ImageDraw.Draw(img)
    d.ellipse([bx - dot_r, by - dot_r, bx + dot_r, by + dot_r], fill=WHITE)
    return img.resize((size, size), Image.LANCZOS)


def write_svg() -> None:
    """Векторная версия — та же геометрия, но в координатах 0..512.

    SVG нужен первым делом: браузеры берут его для вкладки и он остаётся
    резким на любом экране. Геометрия повторяет растр один в один.
    """
    cx = cy = 256.0
    rx, ry, tilt = 161.3, 100.4, -22.0
    ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    ang = math.radians(-32)
    bx = cx + rx * math.cos(ang) * ct - ry * math.sin(ang) * st
    by = cy + rx * math.cos(ang) * st + ry * math.sin(ang) * ct

    def hexc(c):
        return "#%02x%02x%02x" % c

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512" role="img" aria-label="Career Lab">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{hexc(BG_TOP)}"/>
      <stop offset="1" stop-color="{hexc(BG_BOT)}"/>
    </linearGradient>
    <radialGradient id="dot" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="{hexc(WHITE)}"/>
      <stop offset="55%" stop-color="{hexc(WHITE)}" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="{hexc(ACCENT)}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="sun" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="{hexc(SUN)}"/>
      <stop offset="45%" stop-color="{hexc(SUN)}" stop-opacity="0.85"/>
      <stop offset="100%" stop-color="{hexc(SUN)}" stop-opacity="0"/>
    </radialGradient>
    <filter id="soft" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="9"/>
    </filter>
  </defs>

  <rect width="512" height="512" rx="113" fill="url(#bg)"/>

  <!-- орбита: сначала размытая копия для свечения, потом чёткая линия -->
  <g transform="rotate({tilt} {cx} {cy})">
    <ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none"
             stroke="{hexc(ACCENT)}" stroke-opacity="0.42" stroke-width="15"
             filter="url(#soft)"/>
    <ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none"
             stroke="{hexc(ACCENT)}" stroke-opacity="0.92" stroke-width="6.6"/>
  </g>

  <!-- Солнце -->
  <circle cx="{cx}" cy="{cy}" r="34" fill="url(#sun)"/>
  <circle cx="{cx}" cy="{cy}" r="26.6" fill="{hexc(SUN)}"/>

  <!-- точка рождения -->
  <circle cx="{bx:.1f}" cy="{by:.1f}" r="30" fill="url(#dot)"/>
  <circle cx="{bx:.1f}" cy="{by:.1f}" r="17.4" fill="{hexc(WHITE)}"/>
</svg>
"""
    (WEB / "favicon.svg").write_text(svg, encoding="utf-8")


def write_og() -> None:
    """Превью 1200×630 для мессенджеров и соцсетей."""
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), BG_BOT)
    # Мягкое голубое пятно слева — чтобы плоский фон не выглядел мёртвым.
    halo = _glow(max(W, H), [(300, 315, 300, ACCENT, 40)], 140).resize((W, H))
    img = Image.alpha_composite(img.convert("RGBA"), halo)

    mark = render_mark(380)
    img.paste(mark, (86, (H - 380) // 2), mark)

    d = ImageDraw.Draw(img)
    bold = _font(78, bold=True)
    reg = _font(33)
    small = _font(26)

    x = 530
    d.text((x, 205), "CAREER LAB", font=bold, fill=TEXT)
    d.text((x, 300), "Портрет, профессии и космос", font=reg, fill=ACCENT)
    d.text((x, 352), "по дате рождения и тестам", font=reg, fill=ACCENT)
    d.text((x, 430), "Три независимых слоя сходятся в один профиль.", font=small,
           fill=MUTED)

    img.convert("RGB").save(WEB / "og-image.png", optimize=True)


def _font(size: int, bold: bool = False):
    name = "segoeuib.ttf" if bold else "segoeui.ttf"
    for base in (Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype")):
        p = base / name
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size)
            except OSError:
                pass
    return ImageFont.load_default()


def main() -> int:
    WEB.mkdir(parents=True, exist_ok=True)

    write_svg()
    write_og()

    detailed = {192: render_mark(192), 512: render_mark(512),
                180: render_mark(180)}
    for size, im in detailed.items():
        name = "apple-touch-icon.png" if size == 180 else f"icon-{size}.png"
        im.save(WEB / name, optimize=True)
        print(f"  {name:<24} {size}×{size}")

    # .ico держит несколько размеров в одном файле; мелкие — упрощённые.
    ico_sizes = [16, 32, 48]
    base = render_simple(256)
    base.save(WEB / "favicon.ico", sizes=[(s, s) for s in ico_sizes])
    print(f"  {'favicon.ico':<24} {', '.join(map(str, ico_sizes))}")

    (WEB / "manifest.webmanifest").write_text(
        '{\n'
        '  "name": "Career Lab",\n'
        '  "short_name": "Career Lab",\n'
        '  "description": "Портрет, профессии и космос по дате рождения и тестам",\n'
        '  "lang": "ru",\n'
        '  "dir": "ltr",\n'
        '  "start_url": "/",\n'
        '  "scope": "/",\n'
        '  "display": "standalone",\n'
        '  "background_color": "#0a0f1c",\n'
        '  "theme_color": "#0a0f1c",\n'
        '  "icons": [\n'
        '    { "src": "/icon-192.png", "sizes": "192x192", "type": "image/png",\n'
        '      "purpose": "any" },\n'
        '    { "src": "/icon-512.png", "sizes": "512x512", "type": "image/png",\n'
        '      "purpose": "any" },\n'
        '    { "src": "/icon-512.png", "sizes": "512x512", "type": "image/png",\n'
        '      "purpose": "maskable" }\n'
        '  ]\n'
        '}\n', encoding="utf-8")
    print(f"  {'manifest.webmanifest':<24} ok")
    print(f"  {'favicon.svg':<24} ok")
    print(f"  {'og-image.png':<24} 1200×630")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
