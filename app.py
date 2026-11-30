"""Career Lab — local web application.

    python app.py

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

from core import storage, portrait, tests as testbank, glossary, professions   # noqa: E402
from core.profile import build, CITIES, _default_profile           # noqa: E402
from core import hh, vacancy, geocode as geo, space, forecast     # noqa: E402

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
RE_SPACE = re.compile(r"^/api/profiles/([^/]+)/space$")
RE_EXPORT = re.compile(r"^/api/profiles/([^/]+)/export$")
RE_VACANCIES = re.compile(r"^/api/vacancies(/meta)?$")
RE_FORECAST = re.compile(r"^/api/profiles/([^/]+)/forecast$")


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

        # -------------------------------------------------------- professions
        if path == "/api/professions":
            direction_id = query.get("direction", [None])[0]
            if direction_id:
                profs = professions.get_professions_by_direction(direction_id)
                return self._json({"direction": direction_id, "professions": profs})
            return self._json({"directions": professions.get_directions(),
                               "count": len(professions.PROFESSIONS)})

        if path == "/api/professions/match":
            pid = query.get("profile", [None])[0]
            if not pid:
                return self._error("нужен profile")
            prof = storage.load_profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)
            direction_id = query.get("direction", [None])[0]
            limit = max(5, min(600, int(query.get("limit", ["50"])[0])))
            results = professions.match(prof, direction_id, limit)
            return self._json({
                "matches": results,
                "count": len(results),
                "total": len(professions.PROFESSIONS),
                "directions": professions.get_directions(),
            })

        if path == "/api/professions/axes":
            return self._json({"axes": professions.AXES,
                               "axes_ru": professions.AXES_RU,
                               "riasec": professions.RIASEC_NAMES})

        if path == "/api/professions/compare":
            pid = query.get("profile", [None])[0]
            pname = query.get("name", [None])[0]
            if not pid or not pname:
                return self._error("нужны profile и name")
            prof = storage.load_profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)
            result = professions.match_by_name(prof, pname)
            if not result:
                return self._error(f"профессия не найдена: {pname}")
            axes = professions._profile_axes(prof)
            result["profile_axes"] = {k: round(v) for k, v in axes.items()}
            return self._json(result)

        if path == "/api/vacancies/meta":
            py = hh.find_playwright_python()
            pid = query.get("profile", [None])[0]
            prof = storage.load_profile(pid) if pid else None
            if not prof:
                items = storage.list_profiles()
                prof = storage.load_profile(items[0]["id"]) if items else None
            return self._json({
                "areas": hh.area_list(),
                "weights": vacancy.explain_weights(),
                "cache": hh.cache_stats(),
                "playwright": bool(py),
                "playwright_python": py or "",
                "suggestions": vacancy.suggest_queries(prof, 6) if prof else [],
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

        m = RE_SPACE.match(path)
        if m:
            prof = storage.load_profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            try:
                utc_raw = query.get("utc", [None])[0]
                scene = space.scene(
                    prof,
                    date_iso=query.get("date", [None])[0],
                    time_str=query.get("time", [None])[0],
                    utc_override=float(utc_raw) if utc_raw not in (None, "") else None)
            except Exception as exc:
                return self._error(f"{type(exc).__name__}: {exc}")
            return self._json(scene)

        m = RE_FORECAST.match(path)
        if m:
            prof = storage.load_profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            try:
                date_iso = query.get("date", [None])[0]
                from datetime import date as _date
                d = _date.fromisoformat(date_iso) if date_iso else _date.today()
                f = forecast.build(prof, on_date=d)
            except Exception as exc:
                return self._error(f"{type(exc).__name__}: {exc}")
            return self._json(f)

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
        q = (query.get("query", [""])[0] or "").strip()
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

        # Empty query means "подбери по профилю": the matrix and traits are
        # not IT-specific, so the search must not be either.
        if q:
            queries = [q]
        else:
            queries = vacancy.suggest_queries(prof, 3)
            if not queries:
                queries = ["менеджер"]

        try:
            raw = hh.search(queries, area, pages, min_salary, refresh=refresh)
        except RuntimeError as exc:
            return self._json({"error": str(exc), "need_playwright": True}, 503)

        # The search list hides the street and map marker; fetch details for
        # the strongest candidates before the final scoring pass.
        prefs = {"min_salary": min_salary, "work_format": work_format}
        prelim = vacancy.rank(raw, prof, prefs, 0, queries=queries)
        hh.enrich(raw, ids=[v.get("id") for v in prelim[:40]], limit=40)

        ranked = vacancy.rank(raw, prof, prefs, min_score, queries=queries)

        # Geocode only what the map will actually show (Nominatim is 1 req/sec).
        # Detail pages already carry exact marker coordinates, so most points
        # skip the network entirely.
        for v in ranked[:40]:
            if v.get("lat") is not None and v.get("lng") is not None:
                v["geo"] = {"lat": v["lat"], "lon": v["lng"],
                            "precision": "exact", "query": v.get("address", "")}
            else:
                v["geo"] = geo.geocode(v.get("address", ""), hh.area_name(area))

        return self._json({
            "query": q,
            "queries_used": queries,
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
            # Keep the tests and B-ac answers when the same person is saved
            # again: editing the birth form must not wipe measured results.
            pid = storage.slugify(data.get("name") or "Без имени",
                                  data.get("date") or "1991-04-11")
            old = storage.load_profile(pid)
            if old:
                if not data.get("tests") and old.get("tests"):
                    data["tests"] = old["tests"]
                if not data.get("bac") and old.get("bac"):
                    data["bac"] = old["bac"]
                data["id"] = pid
            try:
                prof = build(data)
            except Exception as exc:
                return self._error(f"{type(exc).__name__}: {exc}")
            if old:
                prof["id"] = pid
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


class NoReuseHTTPServer(ThreadingHTTPServer):
    """HTTPServer without SO_REUSEADDR.

    On Windows SO_REUSEADDR lets a second process bind an already-listening
    port, so two instances silently split incoming connections and the app
    starts behaving randomly. Failing fast here makes a double launch an
    explicit error instead of a hidden corruption.
    """
    allow_reuse_address = False
    daemon_threads = True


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
        srv = NoReuseHTTPServer(("127.0.0.1", PORT), Handler)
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
    try:
        main()
    except Exception:
        # run.bat launches us under pythonw.exe, which has no console at all.
        # Without this a startup failure would be completely invisible.
        import traceback
        try:
            with open(os.path.join(HERE, "careerlab.log"), "a",
                      encoding="utf-8") as fh:
                fh.write(traceback.format_exc())
        except OSError:
            pass
        raise
