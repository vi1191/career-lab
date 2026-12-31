"""Экспорт ROLE_DUTIES и ROLE_PATHS в JSON для выноса из professions.py.

Запуск: python tools/export_role_data.py
Создаёт: data/role_duties.json, data/role_paths.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import professions as prof

def main():
    data_dir = ROOT / "data"
    data_dir.mkdir(exist_ok=True)

    # ROLE_DUTIES: список (ключ, [обязанности])
    duties = [
        {"key": key, "duties": duties_list}
        for key, duties_list in prof.ROLE_DUTIES
    ]
    duties_path = data_dir / "role_duties.json"
    duties_path.write_text(
        json.dumps(duties, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print(f"✓ ROLE_DUTIES → {duties_path} ({len(duties)} записей)")

    # ROLE_PATHS: список (ключ, [вход], [рост])
    paths = [
        {"key": key, "start": start_list, "up": up_list}
        for key, start_list, up_list in prof.ROLE_PATHS
    ]
    paths_path = data_dir / "role_paths.json"
    paths_path.write_text(
        json.dumps(paths, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print(f"✓ ROLE_PATHS → {paths_path} ({len(paths)} записей)")

if __name__ == "__main__":
    main()
