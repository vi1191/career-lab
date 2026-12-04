"""Downscale the downloaded NASA texture pack to what the canvas can use.

The source pack is 2048x1024 per body. On screen a planet is at most ~110 px
across, so a 1024-wide map is already generous; halving it again would start to
look soft when the user zooms in close. JPEG quality is chosen per body: gas
giants and Earth keep detail, the smooth ice giants do not need it.

Run once after re-downloading the pack:

    python tools/shrink_textures.py
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "web" / "data" / "textures"
OUT = ROOT / "web" / "data" / "textures"

# name -> (out width, quality). The ring alpha map stays PNG: it is the only
# file with transparency and it is already tiny.
PLAN = {
    "2k_sun.jpg": (1024, 82),
    "2k_mercury.jpg": (1024, 80),
    "2k_venus_surface.jpg": (1024, 80),
    "2k_earth_daymap.jpg": (1024, 86),
    "2k_earth_clouds.jpg": (1024, 82),
    "2k_earth_nightmap.jpg": (1024, 84),
    "2k_mars.jpg": (1024, 82),
    "2k_jupiter.jpg": (1024, 86),
    "2k_saturn.jpg": (1024, 82),
    "2k_uranus.jpg": (1024, 78),
    "2k_neptune.jpg": (1024, 78),
    "2k_moon.jpg": (1024, 82),
    "2k_stars_milky_way.jpg": (2048, 78),
}


def main() -> int:
    total = 0
    for name, (width, quality) in PLAN.items():
        src = SRC / name
        if not src.exists():
            print(f"  MISSING  {name}")
            continue
        img = Image.open(src)
        mode = img.mode
        # The 2k maps are 2048x1024 equirectangular. Keep the ratio.
        h = max(1, round(img.height * width / img.width))
        img = img.resize((width, h), Image.LANCZOS)
        # The night map has a black background that must stay exactly black,
        # otherwise the dark side of Earth gets a grey haze over the city
        # lights. Keep it RGB, no alpha tricks.
        if mode == "RGBA":
            img = img.convert("RGBA")
        else:
            img = img.convert("RGB")
        tmp = OUT / (name + ".tmp")
        img.save(tmp, "JPEG", quality=quality, optimize=True, progressive=True)
        tmp.replace(src)
        size = src.stat().st_size
        total += size
        print(f"  {name:28} {width}x{h}  {size // 1024:5} KB")
    print(f"TOTAL {total / 1048576:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
