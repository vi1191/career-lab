"""Build compact sky/land data for the Space tab.

Run once after downloading the raw catalogues into web/data/:
    python _gen_sky_data.py

Sources (public domain / MIT):
  * stars.6.json, constellations.lines.json, constellations.json, mw.json
    -- d3-celestial (https://github.com/ofrohn/d3-celestial), MIT
  * land.geojson (Natural Earth 110m land) -- public domain

Raw catalogues are kept next to the output so the files can be rebuilt.
The app only reads sky.json and land.json at runtime.
"""
from __future__ import annotations

import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "web", "data")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def norm360(x: float) -> float:
    return x % 360.0


def point_in_poly(x: float, y: float, poly) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            if x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
                inside = not inside
        j = i
    return inside


def build_stars():
    raw = load("stars.6.json")
    out = []
    for f in raw["features"]:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"]
        try:
            mag = float(p.get("mag", 6.0))
        except (TypeError, ValueError):
            mag = 6.0
        try:
            bv = float(p.get("bv", 0.6))
        except (TypeError, ValueError):
            bv = 0.6
        out.append((norm360(lon), lat, mag, bv))
    out.sort(key=lambda s: s[2])
    flat = []
    for lon, lat, mag, bv in out:
        flat += [round(lon, 2), round(lat, 2), round(mag, 1), round(bv, 1)]
    return flat


def build_constellations():
    lines_raw = load("constellations.lines.json")
    names_raw = load("constellations.json")

    meta = {}
    for f in names_raw["features"]:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"]
        meta[f["id"]] = {
            "ru": p.get("ru") or p.get("name") or f["id"],
            "label": [round(norm360(lon), 3), round(lat, 3)],
            "rank": int(p.get("rank") or 3),
        }

    out = []
    for f in lines_raw["features"]:
        cid = f["id"]
        if cid not in meta:
            continue
        m = meta[cid]
        segs = []
        for seg in f["geometry"]["coordinates"]:
            segs.append([[round(norm360(a), 3), round(b, 3)] for a, b in seg])
        out.append({"id": cid, "ru": m["ru"], "label": m["label"],
                    "rank": m["rank"], "lines": segs})
    return out


def build_mw():
    raw = load("mw.json")
    pts = []
    seen = set()
    for f in raw["features"]:
        geom = f["geometry"]
        polys = []
        if geom["type"] == "Polygon":
            polys = [geom["coordinates"]]
        elif geom["type"] == "MultiPolygon":
            polys = geom["coordinates"]
        for poly in polys:
            if not poly:
                continue
            ring = [(norm360(x), y) for x, y in poly[0]]
            xs = [p[0] for p in ring]
            ys = [p[1] for p in ring]
            x0, x1 = min(xs), max(xs)
            y0, y1 = min(ys), max(ys)
            step = 1.3
            y = y0
            while y <= y1:
                cosd = max(0.25, math.cos(math.radians(y)))
                sx = step / cosd
                x = x0
                while x <= x1:
                    if point_in_poly(x, y, ring):
                        key = (round(x * 2), round(y * 2))
                        if key not in seen:
                            seen.add(key)
                            pts.append([round(norm360(x), 2), round(y, 2)])
                    x += sx
                y += step
    flat = []
    for x, y in pts:
        flat += [x, y]
    return flat


def build_land():
    raw = load("land.geojson")
    polys = []
    for f in raw["features"]:
        geom = f["geometry"]
        parts = []
        if geom["type"] == "Polygon":
            parts = [geom["coordinates"]]
        elif geom["type"] == "MultiPolygon":
            parts = geom["coordinates"]
        for poly in parts:
            if not poly:
                continue
            ring = [[round(x, 2), round(y, 2)] for x, y in poly[0]]
            if len(ring) >= 4:
                polys.append(ring)
    return {"polys": polys}


def main():
    stars = build_stars()
    consts = build_constellations()
    mw = build_mw()
    land = build_land()

    sky = {"stars": stars, "constellations": consts, "mw": mw}
    with open(os.path.join(DATA, "sky.json"), "w", encoding="utf-8") as f:
        json.dump(sky, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(DATA, "land.json"), "w", encoding="utf-8") as f:
        json.dump(land, f, ensure_ascii=False, separators=(",", ":"))

    print(f"stars: {len(stars)}")
    print(f"constellations: {len(consts)}")
    print(f"milky way points: {len(mw)}")
    print(f"land polygons: {len(land['polys'])}")
    for n in ("sky.json", "land.json"):
        print(f"{n}: {os.path.getsize(os.path.join(DATA, n)) / 1024:.0f} KB")


if __name__ == "__main__":
    main()