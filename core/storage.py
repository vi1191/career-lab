"""Хранилище профилей.

Раньше это были JSON-файлы: один файл на человека плюс index.json. При двух
одновременных сохранениях они молча затирали друг друга — оба читали список,
оба дописывали, второй перезаписывал первого, и часть данных исчезала.
Теперь данные лежат в SQLite (core/db.py), а этот модуль — тонкая обёртка
с прежним набором функций, поэтому остальной код менять не пришлось.

Старые JSON-профили при первом запуске переносятся в базу и остаются на
месте как резервная копия.
"""
from __future__ import annotations

import json
import os
import re
import shutil

from core import db

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(os.path.dirname(HERE), "data")
PROFILES = os.path.join(DATA, "profiles")
LEGACY = os.path.join(DATA, "profile.json")


def _ensure():
    """Создать схему и один раз перенести старые JSON-профили."""
    db.init()
    db.migrate_json_profiles(PROFILES)


def slug_base(name: str, birth: str) -> str:
    """Детерминированная часть id профиля: транслит имени + дата рождения.

    Полный id добавляет к ней случайный суффикс (находка Б1 аудита), поэтому
    поиск «того же человека» ведут по этой части: одна и та же пара имя+дата
    даёт один и тот же префикс при любом суффиксе.
    """
    translit = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
    # Обрезаем имя до 60 символов (лимит из validate).
    name = (name or "")[:60]
    base = "".join(translit.get(ch, ch) for ch in name.lower())
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-") or "profile"
    return f"{base}-{birth}"


def slugify(name: str, birth: str) -> str:
    """Генерирует уникальный id профиля.

    Добавляет случайный суффикс, чтобы id нельзя было угадать по имени и дате
    (находка Б1 аудита: предсказуемый pid позволял занять чужие данные).
    Поиск «тот же человек, другие данные» — через slug_base +
    find_profile_by_person, а не точным совпадением id.
    """
    import secrets
    # Случайный суффикс 8 символов — делает pid непредсказуемым.
    suffix = secrets.token_hex(4)
    return f"{slug_base(name, birth)}-{suffix}"


def find_profile_by_person(name: str, birth: str) -> dict | None:
    """Существующая анкета того же человека (имя + дата) при любом суффиксе.

    Блокировку «анкета уже сохранена и не редактируется» нельзя проверять
    точным id: slugify каждый раз даёт новый случайный суффикс, и load_profile
    никогда не нашёл бы ранее сохранённую анкету — блокировка молча
    перестала бы работать (так и вышло после находки Б1). Ищем по
    детерминированной части id — тому правилу, по которому старый slugify
    совпадал бы для одной и той же пары имя+дата.
    """
    pid = db.find_profile_id_by_prefix(slug_base(name, birth) + "-")
    return load_profile(pid) if pid else None


# ------------------------------------------------------------------- CRUD

def save_profile(prof: dict, owner_id: int | None = None) -> dict:
    """Записать профиль и вернуть его. owner_id — кому он принадлежит."""
    pid = prof.get("id") or slugify(prof["birth"]["name"], prof["birth"]["date"])
    prof["id"] = pid
    return db.save_profile(prof, owner_id=owner_id)


def load_profile(pid: str) -> dict | None:
    return db.load_profile(pid)


def profile_version(pid: str) -> str:
    """Отметка изменения анкеты — для кэша расчётов."""
    return db.profile_version(pid)


def delete_profile(pid: str) -> bool:
    return db.delete_profile(pid)


def list_profiles(owner_id: int | None = None) -> list:
    """owner_id=None — все профили (локальный режим)."""
    return db.list_profiles(owner_id)


def active_profile(owner_id: int | None = None) -> dict | None:
    return db.active_profile(owner_id)


def owner_of(pid: str) -> int | None:
    return db.owner_of(pid)


def claim(pid: str, owner_id: int) -> bool:
    """Привязать бесхозный профиль к аккаунту."""
    return db.claim(pid, owner_id)


# ---------------------------------------------------------------- import

def import_profile(blob: dict, owner_id: int | None = None) -> dict:
    """Принять профиль из файла, полученного с другого компьютера."""
    if not isinstance(blob, dict) or "birth" not in blob:
        raise ValueError("это не файл профиля: нет поля birth")
    prof = dict(blob)
    prof.pop("id", None)  # новый id, чтобы не столкнуться с чужим
    return save_profile(prof, owner_id=owner_id)


def migrate_legacy():
    """Перенести самый старый data/profile.json в базу (однократно)."""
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
    if db.load_profile(pid):
        shutil.move(LEGACY, LEGACY + ".migrated")
        return pid
    save_profile(prof)
    shutil.move(LEGACY, LEGACY + ".migrated")
    return pid


def migrate_traits() -> int:
    """Пересчитать traits и сохранённую «Обучаемость» по текущим формулам.

    Анкета хранит готовые traits и результат теста `learning`; когда веса
    слоёв или формула скорости меняются (см. traits.TRAITS_VERSION), старые
    анкеты показывают прежнюю сводку. Здесь они пересчитываются по текущим
    правилам, только производные поля (небо, матрицу и имя не трогаем — они
    от весов не зависят).

    «Обучаемость» пересчитывается из сохранённых correct/total/seconds:
    раньше скорость всегда получалась 50 из-за ловушки в `_pct(25, 4)`,
    и старые анкеты хранят завышенный score. Пересчёт идемпотентен:
    повторный запуск даёт тот же результат и ничего не сохраняет.

    Ошибка одной анкеты не должна ронять запуск: пропускаем и идём дальше.
    """
    from core.profile import recompute_traits
    from core.tests import rescore_learning
    from core.traits import TRAITS_VERSION

    updated = 0
    for entry in db.list_profiles(None):
        pid = entry["id"]
        try:
            prof = db.load_profile(pid)
            if not prof:
                continue
            changed = False
            tests = prof.get("tests") or {}
            if tests.get("learning"):
                fixed = rescore_learning(tests["learning"])
                if fixed != tests["learning"]:
                    tests["learning"] = fixed
                    prof["tests"] = tests
                    changed = True
            # Пересчёт нужен и при смене формулы черт, и когда в анкете
            # неполное небо: анкеты до версии 4 хранили только Солнце, Луну,
            # ASC и MC, и без планет оставалось колесо неба во вкладке
            # «Профиль». traits_v при этом уже совпадал с TRAITS_VERSION,
            # поэтому одной метки версии недостаточно — проверяем небо явно.
            sky = prof.get("sky") or {}
            if prof.get("traits_v") != TRAITS_VERSION or "mercury" not in sky:
                prof = recompute_traits(prof)
                changed = True
            if changed:
                db.save_profile(prof)
                updated += 1
        except Exception:
            continue
    return updated
