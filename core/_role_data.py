"""Данные ролей: обязанности и карьерный путь.

Загружает ROLE_DUTIES и ROLE_PATHS из JSON-файлов в data/.
Формат:
- role_duties.json: [{"key": str, "duties": [str]}, ...]
- role_paths.json: [{"key": str, "start": [str], "up": [str]}, ...]
"""
import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_DATA = _ROOT / "data"


def _load_duties() -> list[tuple[str, list[str]]]:
    """Загрузить ROLE_DUTIES из JSON."""
    path = _DATA / "role_duties.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [(item["key"], item["duties"]) for item in data]


def _load_paths() -> list[tuple[str, list[str], list[str]]]:
    """Загрузить ROLE_PATHS из JSON."""
    path = _DATA / "role_paths.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [(item["key"], item["start"], item["up"]) for item in data]


# Публичные константы
ROLE_DUTIES: list[tuple[str, list[str]]] = _load_duties()
ROLE_PATHS: list[tuple[str, list[str], list[str]]] = _load_paths()
