"""Measure what a rendered frame actually looks like.

The reason this exists: I cannot see. A canvas of stars and an empty canvas are
both "a <canvas> element" to a DOM dump, so before this tool every claim about
visual quality was a guess. These metrics are proxies for the things a person
notices, chosen so that a regression shows up as a number:

  darkness      share of near-black pixels   — a frame that is all black means
                                               the scene failed to draw
  blown         share of near-white pixels   — a white blob means overexposure
  contrast      RMS contrast                 — "flat" vs "punchy"
  colorfulness  Hasler-Susstrunk             — "grey and dull" vs "alive"
  stars         count of separated bright blobs, and the largest one
  dead block    biggest uniform square       — a hole where nothing is drawn
  vignette      brightness profile by radius — whether the edges are empty

Usage:
    python tools/vision.py tools/shots/matrix_full.png
    python tools/vision.py tools/shots/*.png --fail       # exit 1 on red flags
    python tools/vision.py a.png --ref b.png              # pixel difference
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

# Thresholds are calibrated on the frames this project renders. The wheel frame
# sits near darkness=0.73, stars=90, colorfulness=14, contrast=0.07. The lower
# bound on darkness is low because a line diagram on a night background is
# mostly background by design.
LIMITS = {
    "darkness": (0.18, 0.90),      # outside = nothing drawn, or white-out
    "contrast": (0.05, None),      # below = flat grey picture
    "colorfulness": (8.0, None),   # below = monochrome
    "stars": (30, None),           # below = nothing drawn at all
    "blown": (None, 0.12),         # above = highlights clipped
}


def load(path: str | Path) -> np.ndarray:
    img = Image.open(path).convert("RGB")
    return np.asarray(img, dtype=np.float64)


def luminance(rgb: np.ndarray) -> np.ndarray:
    return (rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114) / 255.0


def colorfulness(rgb: np.ndarray) -> float:
    """Hasler & Susstrunk: std of the colour opponent channels."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    rg, yb = r - g, 0.5 * (r + g) - b
    return float(np.hypot(rg.std(), rg.mean() * 0 + yb.std())
                 + 0.3 * np.hypot(rg.mean(), yb.mean()))


def bright_blobs(lum: np.ndarray, thresh: float = 0.80, min_px: int = 2) -> tuple[int, int]:
    """Count separated bright blobs (stars, planets) via BFS labelling.

    Runs on a 2x-downscaled copy: we want the number of objects, not a
    pixel-perfect segmentation.
    """
    h, w = lum.shape
    small = lum[: h // 2 * 2, : w // 2 * 2].reshape(h // 2, 2, w // 2, 2).max(axis=(1, 3))
    mask = small > thresh
    seen = np.zeros_like(mask, dtype=bool)
    count = 0
    biggest = 0
    stack: list[tuple[int, int]] = []
    for y in range(mask.shape[0]):
        for x in range(mask.shape[1]):
            if not mask[y, x] or seen[y, x]:
                continue
            count += 1
            size = 0
            stack.append((y, x))
            seen[y, x] = True
            while stack:
                cy, cx = stack.pop()
                size += 1
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = cy + dy, cx + dx
                        if (0 <= ny < mask.shape[0] and 0 <= nx < mask.shape[1]
                                and mask[ny, nx] and not seen[ny, nx]):
                            seen[ny, nx] = True
                            stack.append((ny, nx))
            biggest = max(biggest, size * 4)
    return count, biggest


def dead_block(rgb: np.ndarray, step: int = 16, block: int = 48) -> int:
    """Largest uniform block run that is surrounded by something.

    A rendering hole (layer off, projection wrong, NaN coordinate) shows up as
    a large area where every pixel is identical to the background gradient.

    Runs that reach the left or right edge are ignored: a centred wheel in a
    wide frame leaves plain margins by design, and reporting those as a hole
    would only train everyone to ignore this number.
    """
    h, w, _ = rgb.shape
    flat = np.zeros((h // step, w // step), dtype=bool)
    for i in range(0, h - block, step):
        for j in range(0, w - block, step):
            patch = rgb[i:i + block, j:j + block]
            flat[i // step, j // step] = patch.std(axis=(0, 1)).max() < 1.0
    if not flat.any():
        return 0
    # walk each row in maximal runs; a run that reaches either edge of the frame
    # is a margin, not a hole
    best = 0
    cols = flat.shape[1]
    for row in flat:
        start = None
        for x in range(cols + 1):
            on = x < cols and row[x]
            if on and start is None:
                start = x
            elif not on and start is not None:
                if start > 0 and x - 1 < cols - 1:
                    best = max(best, x - start)
                start = None
    return best


def radial_profile(lum: np.ndarray, rings: int = 6) -> list[float]:
    """Mean brightness from the centre outwards: finds an empty frame edge."""
    h, w = lum.shape
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = w / 2, h / 2
    d = np.hypot(xx - cx, yy - cy)
    rmax = np.hypot(cx, cy)
    out = []
    for k in range(rings):
        band = (d >= rmax * k / rings) & (d < rmax * (k + 1) / rings)
        out.append(float(lum[band].mean()) if band.any() else 0.0)
    return out


def analyse(path: str | Path) -> dict:
    rgb = load(path)
    lum = luminance(rgb)
    stars, biggest = bright_blobs(lum)
    return {
        "file": Path(path).name,
        "size": f"{rgb.shape[1]}x{rgb.shape[0]}",
        "mean": float(lum.mean()),
        "p05": float(np.percentile(lum, 5)),
        "p95": float(np.percentile(lum, 95)),
        "darkness": float((lum < 0.05).mean()),
        "blown": float((lum > 0.95).mean()),
        "contrast": float(lum.std()),
        "colorfulness": colorfulness(rgb),
        "stars": stars,
        "biggest": biggest,
        "dead": dead_block(rgb),
        "rings": radial_profile(lum),
    }


def verdict(m: dict) -> list[str]:
    bad = []
    for key, (lo, hi) in LIMITS.items():
        v = m[key]
        if lo is not None and v < lo:
            bad.append(f"{key}={v:.3g} below {lo}")
        if hi is not None and v > hi:
            bad.append(f"{key}={v:.3g} above {hi}")
    # A starfield fills the frame, so a single flat 48px block there is a hole.
    # The matrix wheel is the opposite genre: sectors without a point are drawn
    # at 4% alpha and read as background, and the ring's centre is empty by
    # design, so a correct frame measures ~25 flat cells wide. Only a run that
    # spans nearly the whole frame can be a real hole at this point.
    if m["dead"] >= 30:
        bad.append(f"dead={m['dead']} uniform blocks (hole in the render?)")
    if m["biggest"] > 4000:
        bad.append(f"biggest={m['biggest']}px — one huge bright blob, likely a bug")
    return bad


def diff(a: str | Path, b: str | Path) -> dict:
    x, y = load(a), load(b)
    if x.shape != y.shape:
        return {"error": f"shape {x.shape} vs {y.shape}"}
    d = np.abs(x - y).mean(axis=2)
    return {
        "mean_abs": float(d.mean() / 255.0),
        "changed": float((d > 16).mean()),
        "max": float(d.max() / 255.0),
    }


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    fail_mode = "--fail" in argv
    ref = None
    if "--ref" in argv:
        ref = args.pop()
    if not args:
        print(__doc__)
        return 2

    code = 0
    for p in args:
        path = Path(p)
        if not path.exists():
            print(f"{p}: not found")
            code = 1
            continue
        m = analyse(path)
        bad = verdict(m)
        flag = "FAIL" if bad else "ok  "
        print(f"[{flag}] {m['file']:22} {m['size']:10} "
              f"mean={m['mean']:.3f} dark={m['darkness']:.2f} "
              f"blown={m['blown']:.3f} contrast={m['contrast']:.3f} "
              f"color={m['colorfulness']:.1f} stars={m['stars']} "
              f"dead={m['dead']}")
        print(f"        rings(inner->outer) = "
              + " ".join(f"{v:.3f}" for v in m["rings"]))
        for line in bad:
            print(f"        ! {line}")
            code = 1 if fail_mode else code
        if ref:
            d = diff(ref, path)
            print(f"        vs {Path(ref).name}: {d}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
