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
from core import typology                                              # noqa: E402
from core.profile import build, CITIES, _default_profile, validate   # noqa: E402
from core import space, forecast, cosmos                          # noqa: E402


WEB = os.path.join(HERE, "web")
PORT = 8010

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


RE_PROFILE = re.compile(r"^/api/profiles/([^/]+)$")
RE_PORTRAIT = re.compile(r"^/api/profiles/([^/]+)/portrait$")
RE_TESTS = re.compile(r"^/api/profiles/([^/]+)/tests$")
RE_SPACE = re.compile(r"^/api/profiles/([^/]+)/space$")
RE_EXPORT = re.compile(r"^/api/profiles/([^/]+)/export$")
RE_FORECAST = re.compile(r"^/api/profiles/([^/]+)/forecast$")
RE_TYPOLOGY = re.compile(r"^/api/profiles/([^/]+)/typology$")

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

        # Static star catalogue for the Космос tab — no profile needed,
        # no computation, so the browser may cache it aggressively.
        if path == "/api/sky":
            return self._json({"stars": cosmos.stars(),
                               "constellations": cosmos.sky_lines()})

        # ---------------------------------------------------------- cosmos
        if path == "/api/cosmos":
            pid = query.get("profile", [None])[0]
            if not pid:
                return self._error("нужен profile")
            prof = storage.load_profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)
            try:
                utc_raw = query.get("utc", [None])[0]
                payload = cosmos.cosmos(
                    prof,
                    date_iso=query.get("date", [None])[0],
                    time_str=query.get("time", [None])[0],
                    utc_override=float(utc_raw) if utc_raw not in (None, "") else None,
                    include_sky=False)
            except Exception as exc:
                return self._error(f"{type(exc).__name__}: {exc}")
            return self._json(payload)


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
            limit = max(5, min(700, int(query.get("limit", ["50"])[0])))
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

        if path == "/api/professions/tree":
            # Карьерное дерево профессии: вход, рост, соседние роли.
            pname = query.get("name", [None])[0]
            if not pname:
                return self._error("нужен name")
            tree = professions.tree_for(pname)
            if tree is None:
                return self._error(f"профессия не найдена: {pname}", 404)
            return self._json(tree)

        m = RE_PORTRAIT.match(path)
        if m:
            prof = storage.load_profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            with_tests = (query.get("tests", ["0"])[0] == "1")
            return self._json(portrait.build(prof, with_tests=with_tests))

        m = RE_TYPOLOGY.match(path)
        if m:
            prof = storage.load_profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            try:
                return self._json(typology.build(prof))
            except Exception as exc:
                return self._error(f"{type(exc).__name__}: {exc}")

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
            # Валидация на границе: раньше пустое имя/кривое время молча
            # подменялись дефолтами и профиль строился на чужих данных.
            bad = validate(data)
            if bad:
                return self._error("; ".join(bad), 400)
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

        m = RE_TESTS.match(path)
        if m:
            pid = m.group(1)
            prof = storage.load_profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)

            stored = dict(prof.get("tests") or {})
            now = time.strftime("%Y-%m-%dT%H:%M:%S")
            saved_keys = []

            try:
                # Один проход для всех банков: взрослые bigfive / riasec /
                # anchors / learning и школьные riasec_k1 / riasec_k2 отличаются
                # только ключом, поэтому ветвления по имени больше нет.
                known = testbank.bank()
                for key, payload in data.items():
                    if key not in known:
                        continue
                    scores = testbank.score_bank(key, payload)
                    scores["answered_at"] = now
                    scores["decode"] = testbank.decode(key, scores)
                    stored[key] = scores
                    saved_keys.append(key)
            except Exception as exc:
                return self._error(f"{type(exc).__name__}: {exc}")

            if not saved_keys:
                return self._error("в запросе нет известных ключей тестов")

            # Rebuild so the traits engine picks the new tests up
            src = {**prof["birth"], "bac": prof.get("bac"), "tests": stored}
            rebuilt = build(src)
            rebuilt["id"] = pid
            out = storage.save_profile(rebuilt)
            out["saved_tests"] = saved_keys
            return self._json(out)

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
