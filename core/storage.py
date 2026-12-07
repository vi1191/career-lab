"""Profile storage: one JSON file per person, plus an index.

Layout:
    data/profiles/<id>.json    full profile, self-contained
    data/index.json            short list for the profile switcher

Every profile is portable: copy one file to another machine and it works.
No database, no lock files, nothing to migrate.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# KL_DATA_DIR позволяет запустить второй экземпляр на отдельной папке —
# так демонстрация для постороннего не видит настоящих профилей.
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(os.path.dirname(HERE), "data")
PROFILES = os.path.join(DATA, "profiles")
INDEX = os.path.join(DATA, "index.json")
LEGACY = os.path.join(DATA, "profile.json")


def _ensure():
    os.makedirs(PROFILES, exist_ok=True)


def slugify(name: str, birth: str) -> str:
    translit = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
    base = "".join(translit.get(ch, ch) for ch in name.lower())
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-") or "profile"
    return f"{base}-{birth}"


def _path(pid: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9._-]", "", pid)
    return os.path.join(PROFILES, safe + ".json")


# ------------------------------------------------------------------ index

def read_index() -> list:
    if not os.path.isfile(INDEX):
        return []
    try:
        with open(INDEX, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def write_index(items: list):
    _ensure()
    tmp = INDEX + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    os.replace(tmp, INDEX)


def _entry(prof: dict) -> dict:
    b = prof.get("birth", {})
    return {
        "id": prof.get("id"),
        "name": b.get("name"),
        "date": b.get("date"),
        "time": b.get("time"),
        "place": b.get("place"),
        "confidence": prof.get("confidence"),
        "has_tests": bool(prof.get("tests")),
        "updated_at": prof.get("saved_at"),
    }


def _upsert_index(prof: dict):
    items = [e for e in read_index() if e.get("id") != prof["id"]]
    items.append(_entry(prof))
    items.sort(key=lambda e: (e.get("name") or "", e.get("date") or ""))
    write_index(items)


# ------------------------------------------------------------------- CRUD

def save_profile(prof: dict) -> dict:
    """Write one profile and refresh the index. Returns the stored profile."""
    _ensure()
    pid = prof.get("id") or slugify(prof["birth"]["name"], prof["birth"]["date"])
    prof["id"] = pid
    prof["saved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")

    path = _path(pid)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(prof, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

    _upsert_index(prof)
    return prof


def load_profile(pid: str) -> dict | None:
    path = _path(pid)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def delete_profile(pid: str) -> bool:
    path = _path(pid)
    if not os.path.isfile(path):
        return False
    os.remove(path)
    write_index([e for e in read_index() if e.get("id") != pid])
    return True


def list_profiles() -> list:
    return read_index()


def active_profile() -> dict | None:
    """The most recently saved profile, used as the default on page load."""
    items = read_index()
    if not items:
        return None
    items.sort(key=lambda e: e.get("updated_at") or "", reverse=True)
    return load_profile(items[0]["id"])


# ---------------------------------------------------------------- import

def import_profile(blob: dict) -> dict:
    """Accept a profile JSON from another machine and store it."""
    if not isinstance(blob, dict) or "birth" not in blob:
        raise ValueError("это не файл профиля: нет поля birth")
    prof = dict(blob)
    prof.pop("id", None)  # re-slug, avoids clashes between machines
    return save_profile(prof)


def migrate_legacy():
    """Move an old single-file profile.json into the new store, once."""
    if not os.path.isfile(LEGACY):
        return None
    try:
        with open(LEGACY, encoding="utf-8") as f:
            prof = json.load(f)
    except Exception:
        return None
    if "birth" not in prof:
        return None
    pid = prof.get("id") or slugify(prof["birth"]["name"], prof["birth"]["date"])
    if os.path.isfile(_path(pid)):
        shutil.move(LEGACY, LEGACY + ".migrated")
        return pid
    save_profile(prof)
    shutil.move(LEGACY, LEGACY + ".migrated")
    return pid
