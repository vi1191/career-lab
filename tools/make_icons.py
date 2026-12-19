"""Генерация иконок и картинки-превью для сайта.

Берёт эмблему бренда (web/img/logo-mark.png — её делает tools/make_logo.py из
исходного логотипа) и кладёт её на тёмную скруглённую плитку в набор файлов,
которые просят браузеры и мессенджеры:

    web/favicon.svg               значок вкладки: плитка вектором, эмблема PNG
    web/favicon.ico               16/32/48 — старые браузеры и Windows
    web/icon-192.png              PWA, Android
    web/icon-512.png              PWA, Android, магазины
    web/apple-touch-icon.png      180×180 — ярлык на домашнем экране iOS
    web/og-image.png              1200×630 — превью ссылки в Telegram/VK/WhatsApp
    web/manifest.webmanifest      описание приложения для установки

Запуск:  .venv\\Scripts\\python.exe tools\\make_icons.py

Зачем скрипт, а не готовые файлы: через полгода понадобится поменять логотип
или цвет. С картинками это правка вслепую, со скриптом — один запуск.

Эмблема со свечением Солнца и планет — готовая картинка: перерисовать её
вектором без потери вида нельзя, поэтому и в PNG, и в SVG она встраивается
как PNG (в SVG — в base64). Плитка под эмблемой — цвет сайта из style.css.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
MARK = WEB / "img" / "logo-mark.png"

# Палитра из web/style.css.
BG_TOP = (13, 21, 36)        # #0d1524
BG_BOT = (10, 15, 28)        # #0a0f1c
ACCENT = (56, 189, 248)      # #38bdf8
TEXT = (231, 238, 251)       # #e7eefb
MUTED = (139, 160, 192)      # #8ba0c0

# Поле вокруг эмблемы — доля стороны плитки.
PAD_FRAC = 0.10
# На малых размерах тонкие линии гаснут: альфу поднимаем гаммой < 1.
ALPHA_GAMMA = 0.72
BASE = 512


def _lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _rounded_bg(size: int, radius_frac: float = 0.22) -> Image.Image:
    """Фон: вертикальный градиент в скруглённом квадрате.

    Маску рисуем в 4× и уменьшаем: ImageDraw не сглаживает края, и на 16
    пикселях углы плитки получились бы рваными.
    """
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grad = Image.new("RGBA", (1, size))
    px = grad.load()
    for y in range(size):
        px[0, y] = _lerp(BG_TOP, BG_BOT, y / max(1, size - 1)) + (255,)
    grad = grad.resize((size, size), Image.BILINEAR)

    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size * 4 - 1, size * 4 - 1],
        radius=int(size * 4 * radius_frac), fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    img.paste(grad, (0, 0), mask)
    return img


def _glow(size: int, spots, blur: float) -> Image.Image:
    """Слой свечения: рисуем пятна и размываем."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for (x, y, r, color, alpha) in spots:
        d.ellipse([x - r, y - r, x + r, y + r], fill=color + (alpha,))
    return layer.filter(ImageFilter.GaussianBlur(blur))


def _load_mark() -> Image.Image:
    """Эмблема бренда на прозрачном фоне."""
    if not MARK.exists():
        raise SystemExit(
            f"нет эмблемы: {MARK} — сначала запустите tools/make_logo.py")
    return Image.open(MARK).convert("RGBA")


def _emblem(max_w: int, max_h: int) -> Image.Image:
    """Эмблема, вписанная в max_w × max_h, с поднятой альфой."""
    m = _load_mark()
    m.thumbnail((max_w, max_h), Image.LANCZOS)
    r, g, b, a = m.split()
    a = a.point(lambda v: int(255 * (v / 255) ** ALPHA_GAMMA))
    return Image.merge("RGBA", (r, g, b, a))


def render_mark(size: int = BASE) -> Image.Image:
    """Эмблема бренда на тёмной скруглённой плитке — значок сайта."""
    img = _rounded_bg(size)
    pad = max(2, int(size * PAD_FRAC))
    m = _emblem(size - 2 * pad, size - 2 * pad)
    img.paste(m, ((size - m.width) // 2, (size - m.height) // 2), m)
    return img


def _hex(c) -> str:
    return "#%02x%02x%02x" % c


def write_svg() -> None:
    """Значок вкладки: плитка вектором, эмблема встроена PNG в base64.

    SVG браузеры берут первым делом для вкладки — он резкий на любом экране.
    Плитка (градиент и скругление) здесь векторная, а эмблема со свечением
    вставлена картинкой: перерисовка вектором потеряла бы вид логотипа.
    """
    import base64
    import io

    pad = round(BASE * PAD_FRAC)
    m = _emblem(BASE - 2 * pad, BASE - 2 * pad)
    buf = io.BytesIO()
    m.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    x = (BASE - m.width) // 2
    y = (BASE - m.height) // 2
    rx = round(BASE * 0.22)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {BASE} {BASE}" width="{BASE}" height="{BASE}" role="img" aria-label="Career Lab">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{_hex(BG_TOP)}"/>
      <stop offset="1" stop-color="{_hex(BG_BOT)}"/>
    </linearGradient>
  </defs>

  <rect width="{BASE}" height="{BASE}" rx="{rx}" fill="url(#bg)"/>

  <!-- эмблема бренда: PNG в base64, вписана в плитку с полем 10% -->
  <image x="{x}" y="{y}" width="{m.width}" height="{m.height}" href="data:image/png;base64,{b64}"/>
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

    for size in (192, 512, 180):
        im = render_mark(size)
        name = "apple-touch-icon.png" if size == 180 else f"icon-{size}.png"
        im.save(WEB / name, optimize=True)
        print(f"  {name:<24} {size}×{size}")

    # .ico держит несколько размеров в одном файле.
    ico_sizes = [16, 32, 48]
    base = render_mark(256)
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
