# -*- coding: utf-8 -*-
"""Направление — объект расчёта, условия работы — вне процента.

Зачем. Раньше направление в меню оценивалось максимумом по его профессиям:
это статистика, растущая с размером выборки, — у 267 инженерных направлений
максимум почти всегда выше, чем у 12 «красоты», при одном и том же человеке.
Перекос каталога (70 % — технические направления) выходил в ответ. Теперь
направление сравнивается с типовым профилем (`DIRECTION_AXES`) тем же
центрированным косинусом, что и профессии, и оценка от размера каталога не
зависит.

Второе: условия работы раньше смешивались с процентом подбора
(`blend_with_base`, λ = 0.25 · confidence), и у 645 из 1194 профессий
разметка по названию правила тем же числом, которое человек читает как
измерение. Теперь условия — описание среды в карточке («совпало N из 12
шкал»), а не часть процента.

Проверяет:
  1. `directions_match` отдаёт 21 направление, сортировку по убыванию
     похожести, проценты в 0..97, у каждого — число профессий.
  2. Оценка направления не зависит от каталога: копия профессии в направление
     меняет `match`, но не меняет `directions_match`.
  3. Условия не входят в подбор: в записи `match` нет `conditions_score`;
     `conditions_detail` отдаёт `matched` из `total`, и `matched` ≤ `total`.
  4. Фронт не считает максимум по направлению: `profDirBest` в `web/app.js`
     не осталось, а блок «Твои направления» подключён к `#profDirections`.

Запуск:
    python tools/check_directions.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _harness import check, summary  # noqa: E402

from core import professions as prof  # noqa: E402
from core.profile import build  # noqa: E402
from core.work_conditions import CONDITIONS_AXES  # noqa: E402

# Три разных профиля: разная дата, время и город — оценка направлений обязана
# считаться для любого, а не только для «удобного» примера.
PROFILES = (
    {"name": "Алексей", "date": "1989-11-18", "time": "14:30", "place": "Москва",
     "lat": 55.7558, "lon": 37.6173, "utc": 3},
    {"name": "Анна", "date": "2007-03-14", "time": "07:40", "place": "Казань",
     "lat": 55.796, "lon": 49.106, "utc": 3},
    {"name": "Сергей", "date": "1963-08-02", "time": "21:15", "place": "Новосибирск",
     "lat": 55.0084, "lon": 82.9357, "utc": 7},
)


def check_shape() -> None:
    """1. Форма ответа: 21 направление, сортировка, проценты."""
    for data in PROFILES:
        profile = build(data)
        rows = prof.directions_match(profile)
        who = data["name"]
        check(len(rows) == len(prof.DIRECTIONS),
              f"{who}: направлений {len(rows)} из {len(prof.DIRECTIONS)}")
        cos = [r["cos"] for r in rows]
        check(cos == sorted(cos, reverse=True),
              f"{who}: направления отсортированы по убыванию похожести")
        check(all(0 <= r["score"] <= prof._SIM_MAX for r in rows),
              f"{who}: проценты в 0..{prof._SIM_MAX}")
        check(all(r.get("count", 0) > 0 for r in rows),
              f"{who}: у каждого направления есть число профессий")
        check(len({r["id"] for r in rows}) == len(rows),
              f"{who}: направления без дублей")


def check_catalog_independent() -> None:
    """2. Оценка направления не зависит от того, сколько в нём профессий.

    Добавляем в направление фиктивную профессию, идеально совпадающую с
    профилем человека: `match` обязан её поставить в топ, а `directions_match`
    не должен измениться — он считается по `DIRECTION_AXES`, а не по каталогу.
    """
    data = PROFILES[0]
    profile = build(data)
    direction = "beauty"  # самое маленькое направление — перекос виднее всего
    person = prof._profile_axes(profile, True)
    fake = {"name": "Тестовая профессия (проверка)", "direction": direction,
            "axes": {k: float(v) for k, v in person.items()},
            "riasec": {k: 50.0 for k in prof.RIASEC}, "duties": []}

    def shape(rows: list[dict]) -> list[tuple]:
        return [(r["id"], r["score"], r["cos"]) for r in rows]

    before_dirs = prof.directions_match(profile)
    before_names = {p["name"] for p in prof.PROFESSIONS}
    prof.PROFESSIONS.append(fake)
    prof.DIRECTION_MAP[direction]["professions"].append(fake["name"])
    try:
        after_dirs = prof.directions_match(profile)
        check(shape(before_dirs) == shape(after_dirs),
              "оценка направления не меняется от добавленной профессии")

        top = prof.match(profile, direction, 5, True)
        check(any(m["name"] == fake["name"] for m in top),
              "match видит добавленную профессию (каталог читается)")
    finally:
        prof.PROFESSIONS.remove(fake)
        prof.DIRECTION_MAP[direction]["professions"].remove(fake["name"])
        check({p["name"] for p in prof.PROFESSIONS} == before_names,
              "каталог восстановлен после проверки")


def check_conditions_out_of_score() -> None:
    """3. Условия не входят в процент подбора."""
    data = PROFILES[0]
    profile = build(data)
    rows = prof.match(profile, None, 30, True)
    check(rows and all("conditions_score" not in m for m in rows),
          "в подборе нет поля conditions_score")

    with_cond = next((m["name"] for m in rows
                      if prof._prof_conditions(m["name"])
                      and prof._prof_conditions(m["name"]).get("conditions")), None)
    check(with_cond is not None, "в выборке есть профессии с условиями")
    if with_cond:
        detail = prof.conditions_detail(profile, with_cond)
        check(detail is not None and detail.get("available"),
              f"условия профессии доступны: {with_cond}")
        if detail and detail.get("available"):
            check(detail["total"] == len(CONDITIONS_AXES),
                  f"шкал условий {detail['total']} из {len(CONDITIONS_AXES)}")
            check(0 <= detail["matched"] <= detail["total"],
                  f"совпало шкал {detail['matched']} из {detail['total']}")
            check("score" not in detail,
                  "в условиях карточки нет процента — только число шкал")


def check_front() -> None:
    """4. Фронт не считает максимум по направлению."""
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check("profDirBest" not in js, "в app.js не осталось profDirBest")
    check("directions_match" in js, "app.js читает directions_match с сервера")
    check("renderProfDirections" in js, "app.js рисует блок «Твои направления»")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    check('id="profDirections"' in html, "в index.html есть #profDirections")


def main() -> int:
    check_shape()
    check_catalog_independent()
    check_conditions_out_of_score()
    check_front()
    return summary("направление — объект расчёта; условия вне процента")


if __name__ == "__main__":
    raise SystemExit(main())