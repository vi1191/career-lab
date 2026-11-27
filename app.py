"""Career Lab — local web application.

    python career_lab/app.py

Serves the UI on http://127.0.0.1:8010 and opens the browser.
Standard library only: nothing to install.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from core import storage, portrait, tests as testbank, glossary   # noqa: E402
from core.profile import build, CITIES, _default_profile           # noqa: E402
from core import hh, vacancy, geocode as geo                       # noqa: E402

WEB = os.path.join(HERE, "web")
PORT = 8010

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}

RE_PROFILE = re.compile(r"^/api/profiles/([^/]+)$")
RE_PORTRAIT = re.compile(r"^/api/profiles/([^/]+)/portrait$")
RE_TESTS = re.compile(r"^/api/profiles/([^/]+)/tests$")
RE_EXPORT = re.compile(r"^/api/profiles/([^/]+)/export$")
RE_VACANCIES = re.compile(r"^/api/vacancies(/meta)?$")


class Handler(BaseHTTPRequestHandler):
    server_version = "CareerLab/1.0"

    def log_message(self, fmt, *args):
        pass

    # ---------------------------------------------------------- plumbing
    def _send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _error(self, msg: str, code: int = 400):
        self._json({"error": msg}, code)

    def do_GET(self):
        try:
            self._get()
        except BrokenPipeError:
            pass
        except Exception as exc:
            try:
                self._error(f"{type(exc).__name__}: {exc}", 500)
            except Exception:
                pass

    def _get(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path == "/api/profiles":
            return self._json(storage.list_profiles())

        if path == "/api/tests":
            return self._json(testbank.bank())

        if path == "/api/glossary":
            return self._json(glossary.dump())

        if path == "/api/cities":
            return self._json({k: {"lat": v[0], "lon": v[1], "utc": v[2]}
                               for k, v in CITIES.items()})

        if path == "/api/default":
            return self._json(_default_profile())

        if path == "/api/vacancies/meta":
            py = hh.find_playwright_python()
            return self._json({
                "areas": hh.area_list(),
                "weights": vacancy.explain_weights(),
                "cache": hh.cache_stats(),
                "playwright": bool(py),
                "playwright_python": py or "",
            })

        if path == "/api/vacancies":
            return self._vacancies(query)

        m = RE_PORTRAIT.match(path)
        if m:
            prof = storage.load_profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            with_tests = (query.get("tests", ["0"])[0] == "1")
            return self._json(portrait.build(prof, with_tests=with_tests))

        m = RE_EXPORT.match(path)
        if m:
            prof = storage.load_profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            body = json.dumps(prof, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition",
                             f'attachment; filename="{m.group(1)}.json"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        m = RE_PROFILE.match(path)
        if m:
            prof = storage.load_profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            return self._json(prof)

        # Static files
        if path == "/":
            path = "/index.html"
        rel = os.path.normpath(path.lstrip("/")).replace("\\", "/")
        full = os.path.join(WEB, rel)
        if not os.path.abspath(full).startswith(os.path.abspath(WEB)) or not os.path.isfile(full):
            return self._send(404, b"not found")
        ext = os.path.splitext(full)[1].lower()
        with open(full, "rb") as f:
            self._send(200, f.read(), MIME.get(ext, "application/octet-stream"))

    # -------------------------------------------------------- vacancies
    def _vacancies(self, query: dict):
        q = (query.get("query", ["Python"])[0] or "Python").strip()
        try:
            area = int(query.get("area", ["1"])[0])
            pages = max(1, min(5, int(query.get("pages", ["2"])[0])))
            min_score = max(0, min(100, int(query.get("min_score", ["60"])[0])))
            min_salary = max(0, int(query.get("min_salary", ["0"])[0]))
        except ValueError:
            return self._error("некорректные параметры поиска")
        work_format = (query.get("work_format", ["any"])[0] or "any").lower()
        refresh = query.get("refresh", ["0"])[0] == "1"

        pid = query.get("profile", [None])[0]
        if pid:
            prof = storage.load_profile(pid)
        else:
            items = storage.list_profiles()
            prof = storage.load_profile(items[0]["id"]) if items else None
        if not prof:
            return self._error("профиль не найден", 404)

        try:
            raw = hh.search(q, area, pages, min_salary, refresh=refresh)
        except RuntimeError as exc:
            return self._json({"error": str(exc), "need_playwright": True}, 503)

        prefs = {"min_salary": min_salary, "work_format": work_format}
        ranked = vacancy.rank(raw, prof, prefs, min_score, query=q)

        # Geocode only what the map will actually show (Nominatim is 1 req/sec).
        for v in ranked[:40]:
            v["geo"] = geo.geocode(v.get("address", ""), hh.area_name(area))

        return self._json({
            "query": q,
            "area": area,
            "area_name": hh.area_name(area),
            "fetched": len(raw),
            "kept": len(ranked),
            "vacancies": ranked,
            "distribution": vacancy.distribution(ranked),
            "weights": vacancy.explain_weights(),
            "cache": hh.cache_stats(),
        })

    # ------------------------------------------------------------- POST
    def do_POST(self):
        try:
            self._post()
        except BrokenPipeError:
            pass
        except Exception as exc:
            try:
                self._error(f"{type(exc).__name__}: {exc}", 500)
            except Exception:
                pass

    def _post(self):
        path = unquote(urlparse(self.path).path)

        try:
            data = self._body()
        except Exception as exc:
            return self._error(f"плохой JSON: {exc}")

        if path == "/api/profiles":
            try:
                prof = build(data)
            except Exception as exc:
                return self._error(f"{type(exc).__name__}: {exc}")
            return self._json(storage.save_profile(prof))

        if path == "/api/import":
            try:
                prof = storage.import_profile(data)
            except Exception as exc:
                return self._error(f"{type(exc).__name__}: {exc}")
            return self._json(prof)

        if path == "/api/vacancies/clear_cache":
            hh.clear_cache()
            return self._json({"cleared": True, "cache": hh.cache_stats()})

        m = RE_TESTS.match(path)
        if m:
            pid = m.group(1)
            prof = storage.load_profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)

            stored = dict(prof.get("tests") or {})
            now = time.strftime("%Y-%m-%dT%H:%M:%S")

            try:
                if "bigfive" in data:
                    stored["bigfive"] = testbank.score_bigfive(data["bigfive"])
                    stored["bigfive"]["answered_at"] = now
                if "riasec" in data:
                    stored["riasec"] = testbank.score_riasec(data["riasec"])
                    stored["riasec"]["answered_at"] = now
                if "learning" in data:
                    payload = data["learning"]
                    stored["learning"] = testbank.score_learning(
                        payload.get("answers", []), float(payload.get("seconds", 0)))
                    stored["learning"]["answered_at"] = now
            except Exception as exc:
                return self._error(f"{type(exc).__name__}: {exc}")

            # Rebuild so the traits engine picks the new tests up
            src = {**prof["birth"], "bac": prof.get("bac"), "tests": stored}
            rebuilt = build(src)
            rebuilt["id"] = pid
            return self._json(storage.save_profile(rebuilt))

        return self._send(404, b"not found")

    # ----------------------------------------------------------- DELETE
    def do_DELETE(self):
        try:
            self._delete()
        except Exception as exc:
            try:
                self._error(f"{type(exc).__name__}: {exc}", 500)
            except Exception:
                pass

    def _delete(self):
        path = unquote(urlparse(self.path).path)
        m = RE_PROFILE.match(path)
        if not m:
            return self._send(404, b"not found")
        if storage.delete_profile(m.group(1)):
            return self._json({"deleted": m.group(1)})
        return self._error("профиль не найден", 404)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    storage._ensure()
    storage.migrate_legacy()

    if not storage.list_profiles():
        storage.save_profile(build(_default_profile()))

    url = f"http://127.0.0.1:{PORT}/"

    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as exc:
        print(f"Не удалось занять порт {PORT}: {exc}")
        print("Закройте прошлый запуск или смените PORT в app.py")
        return

    items = storage.list_profiles()
    print("=" * 64)
    print("  CAREER LAB")
    print("=" * 64)
    print(f"  {url}")
    print(f"  профилей в хранилище: {len(items)}")
    for e in items:
        mark = " + тесты" if e.get("has_tests") else ""
        print(f"    · {e['name']}, {e['date']} — согласованность {e['confidence']}{mark}")
    print("  Ctrl+C — остановить")
    print("=" * 64)

    if "--no-browser" not in sys.argv:
        webbrowser.open(url)

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nостановлено")


if __name__ == "__main__":
    main()
