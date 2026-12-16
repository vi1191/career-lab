"""Знак бренда из логотипа logo-career-lab-dark.png.

Исходник — логотип 1600×1600 на тёмном градиентном фоне: звёзды, эмблема
(орбита, Солнце и планеты) и надписи CAREER LAB / КАРЬЕРНАЯ ЛАБОРАТОРИЯ.
Разным местам нужны разные части:

    web/img/logo-mark.png    только эмблема, фон прозрачный — шапка сайта
    web/img/logo-full.png    логотип целиком, фон прозрачный — первая страница
    web/img/career-lab.ico   эмблема на тёмной плитке — ярлык на рабочем столе

Фон снимается по отклонению от гладкой модели (даунскейл → квадратичная
плоскость → апсемпл): зерно исходника не превышает 6 уровней, а надписи и
эмблема начинаются с 10, поэтому фон становится полностью прозрачным без
крапа, а картинки вписываются в цвет сайта, а не лежат прямоугольником.

Запуск:  .venv\\Scripts\\python.exe tools\\make_logo.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "img"
SRC = Path(__file__).resolve().parent / "assets" / "logo-career-lab-dark.png"

# Палитра из web/style.css: плитка под эмблемой — цвет сайта.
BG_TOP = (13, 21, 36)        # #0d1524
BG_BOT = (10, 15, 28)        # #0a0f1c

BG_TOL = 10          # меньше — пиксель считаем фоном при подборе модели
INK = 14             # больше — плотные чернила (границы вырезки)
LO, HI = 6.0, 26.0   # отклонение → альфа: фон прозрачен, чернила плотны
PAD = 40             # запас вокруг вырезки: свечение Солнца не обрезается


def _load() -> Image.Image:
    if not SRC.exists():
        raise SystemExit(f"нет исходника: {SRC}")
    return Image.open(SRC).convert("RGB")


def _background(img: Image.Image) -> np.ndarray:
    """Гладкая оценка фона для всего кадра (H×W×3).

    Фон исходника зернистый: прямая подгонка плоскости оставляет до 9
    уровней шума, и он проступил бы крапом в прозрачном фоне. Подгонка по
    уменьшенной копии усредняет зерно — модель выходит гладкой.
    """
    w, h = img.size
    small = np.asarray(img.resize((200, 200), Image.BOX)).astype(float)
    med = np.median(small.reshape(-1, 3), axis=0)
    bgm = (np.abs(small - med).max(axis=2) < BG_TOL).ravel()
    yy, xx = np.mgrid[0:200, 0:200]
    x = xx.ravel() / 199
    y = yy.ravel() / 199
    a = np.column_stack([np.ones(40000), x, y, x * x, y * y, x * y])
    flat = small.reshape(-1, 3)
    yy2, xx2 = np.mgrid[0:h, 0:w]
    xs = xx2 / (w - 1)
    ys = yy2 / (h - 1)
    out = np.empty((h, w, 3))
    for c in range(3):
        coef, *_ = np.linalg.lstsq(a[bgm], flat[bgm, c], rcond=None)
        out[..., c] = (coef[0] + coef[1] * xs + coef[2] * ys
                       + coef[3] * xs * xs + coef[4] * ys * ys
                       + coef[5] * xs * ys)
    return out


def _rgba(img: Image.Image, bg: np.ndarray, box: tuple) -> Image.Image:
    """Вырезка RGBA: фон прозрачный, чернила плотные, свечение полупрозрачное."""
    a = np.asarray(img).astype(float)
    dev = np.abs(a - bg).max(axis=2)
    alpha = np.clip((dev - LO) / (HI - LO), 0.0, 1.0)
    out = np.dstack([a, alpha * 255.0]).astype(np.uint8)
    return Image.fromarray(out, "RGBA").crop(box)


def _runs(mask: np.ndarray, gap: int = 25) -> list[tuple[int, int]]:
    """Сплошные отрезки строк «чернил», разделённые разрывами больше gap."""
    rows = np.where(mask.any(axis=1))[0]
    if not len(rows):
        return []
    out = []
    start = prev = int(rows[0])
    for r in rows[1:]:
        r = int(r)
        if r - prev > gap:
            out.append((start, prev))
            start = r
        prev = r
    out.append((start, prev))
    return out


def _emblem_box(dev: np.ndarray, pad: int) -> tuple[int, int, int, int]:
    """Границы эмблемы: самый высокий отрезок строк чернил.

    Звёзды сверху и надписи снизу — отрезки короче, поэтому самый высокий
    отрезок и есть эмблема.
    """
    ink = dev > INK
    y0, y1 = max(_runs(ink), key=lambda t: t[1] - t[0])
    cols = np.where(ink[y0:y1 + 1].any(axis=0))[0]
    h, w = dev.shape
    return (max(0, int(cols.min()) - pad), max(0, y0 - pad),
            min(w, int(cols.max()) + 1 + pad), min(h, y1 + 1 + pad))


def _full_box(dev: np.ndarray, pad: int) -> tuple[int, int, int, int]:
    """Границы всего логотипа (звёзды + эмблема + надписи) с запасом."""
    ys, xs = np.where(dev > INK)
    h, w = dev.shape
    return (max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
            min(w, int(xs.max()) + 1 + pad), min(h, int(ys.max()) + 1 + pad))


def _tile(mark: Image.Image, size: int) -> Image.Image:
    """Эмблема на тёмной скруглённой плитке — значок сайта и ярлыка."""
    grad = Image.new("RGB", (1, size))
    px = grad.load()
    for y in range(size):
        t = y / max(1, size - 1)
        px[0, y] = tuple(round(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t)
                         for i in range(3))
    grad = grad.resize((size, size), Image.BILINEAR)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=int(size * 0.22), fill=255)
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    tile.paste(grad, (0, 0), mask)

    # Эмблема широкая (≈2:1): вписываем в ширину плитки с полем 10%.
    pad = int(size * 0.10)
    m = mark.copy()
    m.thumbnail((size - 2 * pad, size - 2 * pad), Image.LANCZOS)
    # На малых размерах тонкие линии гаснут: альфу поднимаем гаммой < 1.
    r, g, b, a = m.split()
    a = a.point(lambda v: int(255 * (v / 255) ** 0.72))
    m = Image.merge("RGBA", (r, g, b, a))
    tile.paste(m, ((size - m.width) // 2, (size - m.height) // 2), m)
    return tile


def main() -> int:
    img = _load()
    bg = _background(img)
    dev = np.abs(np.asarray(img).astype(float) - bg).max(axis=2)
    WEB.mkdir(parents=True, exist_ok=True)

    mark = _rgba(img, bg, _emblem_box(dev, PAD))
    # В шапке знак показывается в ~26 пикселей: 512 по большой стороне —
    # с запасом для ретина-экранов, а файл остаётся лёгким.
    mark.thumbnail((512, 512), Image.LANCZOS)
    mark.save(WEB / "logo-mark.png")

    tight = _emblem_box(dev, 16)
    mark_tight = _rgba(img, bg, tight)

    full = _rgba(img, bg, _full_box(dev, PAD))
    # Первая страница показывает логотип в ~340 пикселей: 1024 хватает
    # для ретина и не раздувает страницу.
    full.thumbnail((1024, 1024), Image.LANCZOS)
    full.save(WEB / "logo-full.png")

    tile = _tile(mark_tight, 256)
    tile.save(WEB / "career-lab.ico",
              sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256)])

    for name in ("logo-mark.png", "logo-full.png", "career-lab.ico"):
        p = WEB / name
        print(f"{p.relative_to(ROOT)}  {p.stat().st_size // 1024} КБ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())