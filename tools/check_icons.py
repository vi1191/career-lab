"""Проверка ярлыка и логотипа.

Что проверяется:
  * все файлы значка отдаются сервером с правильным типом;
  * браузер действительно загрузил favicon и не получил 404;
  * manifest читается браузером и содержит иконки 192 и 512;
  * og:image и прочие метатеги на месте (иначе мессенджер покажет голый адрес).

Запуск:  .venv\\Scripts\\python.exe tools\\check_icons.py
"""
from __future__ import annotations

import json
import sys
import urllib.request as request

from playwright.sync_api import sync_playwright

import _harness  # общий каркас: свободный порт, сохранение улик при провале

FAIL: list = []
BASE = "http://127.0.0.1:8010"   # переопределяется на адрес своего сервера


def check(label, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'}  {label}" + (f": {detail}" if detail else ""))
    if not cond:
        FAIL.append(label)


def head(path):
    with request.urlopen(BASE + path, timeout=5) as r:
        return r.status, r.headers.get("Content-Type", ""), len(r.read())


def main() -> int:
    # Свой сервер в отдельной папке данных: набор проверяет раздачу статики,
    # а не состояние чужого сервера на 8010.
    global BASE
    with _harness.Server("icons") as srv:
        # `with` уже поднял сервер (__enter__ зовёт start).
        BASE = srv.base
        return _check()


def _check() -> int:
    print("=== 1. Файлы отдаются с правильным типом ===")
    want = {
        "/favicon.svg": "image/svg+xml",
        "/favicon.ico": "image/x-icon",
        "/apple-touch-icon.png": "image/png",
        "/icon-192.png": "image/png",
        "/icon-512.png": "image/png",
        "/og-image.png": "image/png",
        "/manifest.webmanifest": "application/manifest+json",
    }
    for path, ctype in want.items():
        try:
            code, got, size = head(path)
            check(f"{path} -> {got}", code == 200 and got.startswith(ctype)
                  and size > 200, f"{size} байт")
        except Exception as exc:
            check(f"{path}", False, str(exc))

    print("\n=== 2. Браузер загрузил значок без ошибок ===")
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(bypass_csp=True, viewport={"width": 1400, "height": 900})
        failed, errors = [], []
        page.on("requestfailed", lambda r: failed.append(r.url))
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}")
                if r.status >= 400 else None)
        page.goto(BASE + "/", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(1500)

        icon_links = page.evaluate("""() => {
          const out = [];
          for (const l of document.querySelectorAll('link[rel*="icon"]'))
            out.push({rel: l.rel, href: l.getAttribute('href'), type: l.type});
          return out;
        }""")
        check("ссылки на значок в head", len(icon_links) >= 2,
              f"{len(icon_links)} шт.")
        check("есть SVG-значок",
              any("svg" in (i["type"] or "") for i in icon_links))
        # Адреса значков идут с версией кэша (?v=…), поэтому сравниваем путь
        # без запроса — иначе endswith(".ico") всегда ложный провал.
        _path = lambda h: (h or "").split("?", 1)[0]
        check("есть .ico запасной", any(_path(i["href"]).endswith(".ico") for i in icon_links))
        check("есть apple-touch-icon",
              any(_path(i["href"]).endswith("apple-touch-icon.png") for i in icon_links))
        check("есть manifest",
              page.evaluate("() => !!document.querySelector('link[rel=manifest]')"))

        og = page.evaluate("""() => {
          const g = (p) => {
            const m = document.querySelector(`meta[property="${p}"]`);
            return m ? m.content : null;
          };
          return {title: g('og:title'), desc: g('og:description'),
                  image: g('og:image'), type: g('og:type')};
        }""")
        check("og:title заполнен", bool(og["title"]), og["title"] or "")
        check("og:description заполнен", bool(og["desc"]))
        check("og:image заполнен", bool(og["image"]), og["image"] or "")

        mf = page.evaluate("""async () => {
          const l = document.querySelector('link[rel=manifest]');
          if (!l) return null;
          try { return await (await fetch(l.href)).json(); } catch (e) { return null; }
        }""")
        check("manifest разбирается как JSON", bool(mf))
        if mf:
            sizes = {i.get("sizes") for i in mf.get("icons", [])}
            check("в manifest есть 192 и 512",
                  "192x192" in sizes and "512x512" in sizes, str(sorted(sizes)))
            check("в manifest задано имя", bool(mf.get("name")), mf.get("name", ""))

        real = page.evaluate("""async () => {
          const l = document.querySelector('link[rel="icon"][type="image/svg+xml"]');
          if (!l) return null;
          const r = await fetch(l.href);
          return {ok: r.ok, type: r.headers.get('content-type')};
        }""")
        check("SVG-значок реально скачивается", bool(real and real["ok"]),
              json.dumps(real, ensure_ascii=False))

        page.screenshot(path="C:/Temp/icons_page.png")
        b.close()

    print("\n=== 3. Ошибок загрузки нет ===")
    check("нет ответов 4xx/5xx", not errors, str(errors[:4]))
    check("нет оборванных запросов", not failed, str(failed[:4]))

    print()
    if FAIL:
        print(f"ПРОВАЛЕНО: {len(FAIL)}")
        for f in FAIL:
            print("  -", f)
        return 1
    print("все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
