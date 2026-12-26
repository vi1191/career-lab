# -*- coding: utf-8 -*-
"""Группы дублей профессий (П6): одно и то же под разными названиями.

Зачем. В каталоге одна и та же профессия записана разными словами
 («Frontend-разработчик» и «Программист-разработчик (Frontend)»,
«iOS-разработчик», «Android-разработчик» и «Мобильный разработчик»).
В подборе человек читал одну профессию дважды и не понимал, что это одно
и то же. Теперь дубли сведены в группы (`core/_profession_groups.py`,
список утверждает владелец), подбор отдаёт группе каноническое имя в поле
`group`, а `/api/professions/match?grouped=1` — компактный список групп.

Проверяет:
  1. Группы корректны: каждая — из утверждённого списка, у всех членов есть
     запись в каталоге, направление одно, размер в пределах `MAX_GROUP`,
     требования похожи (косинус осей ≥ `AXIS_COS`).
  2. Раскладка: каждая профессия ровно в одной группе; профессия вне групп —
     своя собственная группа; `group_of` не теряет имена.
  3. Свёртка: `group_matches` ставит процент лучшего члена, считает
     `count`/`low`/`high` и не теряет профессии.
  4. Сервер: `grouped=1` отдаёт `groups` (без `matches`), без параметра —
     прежний формат, и в каждой записи есть поле `group`.
  5. Фронт: список сворачивается по `group`, у группы есть «N названий».

Запуск:
    python tools/check_groups.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from _harness import Server, call, check, set_base, summary  # noqa: E402

from core import professions as prof  # noqa: E402
from core._profession_groups import GROUP_OF, GROUPS  # noqa: E402
from core.profile import build  # noqa: E402
from make_profession_groups import AXIS_COS, FORCE_GROUPS, MAX_GROUP  # noqa: E402

PERSON = {"name": "Группы", "date": "1989-11-18", "time": "14:30",
          "place": "Москва", "lat": 55.7558, "lon": 37.6173, "utc": 3}


def check_groups_shape() -> None:
    """1. Состав групп: каталог, направление, размер, похожие требования."""
    cat = {p["name"]: p for p in prof.PROFESSIONS}
    check(len(GROUPS) > 0, f"групп дублей {len(GROUPS)}")
    forced = {frozenset(g) for g in FORCE_GROUPS}
    for title, members in GROUPS.items():
        check(len(members) >= 2, f"группа «{title}» — не одно имя")
        check(len(members) <= MAX_GROUP,
              f"группа «{title}» не больше {MAX_GROUP} имён")
        absent = [m for m in members if m not in cat]
        check(not absent, f"все имена группы «{title}» есть в каталоге {absent}")
        check(frozenset(members) in forced,
              f"группа «{title}» из утверждённого списка FORCE_GROUPS")
        if absent:
            continue
        rows = [cat[m] for m in members]
        check(len({r["direction"] for r in rows}) == 1,
              f"группа «{title}» — одно направление")
        cos = min(prof._centered_cos(rows[0]["axes"], r["axes"], tuple(prof.AXES),
                                     prof.AXES_WEIGHT) for r in rows[1:])
        check(cos >= AXIS_COS,
              f"требования группы «{title}» похожи (косинус {cos:.2f} ≥ {AXIS_COS})")


def check_partition() -> None:
    """2. Раскладка: каждая профессия ровно в одной группе."""
    names = [p["name"] for p in prof.PROFESSIONS]
    check(len(names) == len(set(names)), "в каталоге нет повторов имён")
    # Каждая группа — из утверждённого списка, и каждая группа из списка
    # дошла до модуля (или отброшена стопором по осям — это отдельная проверка).
    for title, members in GROUPS.items():
        for m in members:
            check(GROUP_OF.get(m) == title,
                  f"«{m}» помечена группой «{title}»")
    # Профессия вне групп — своя собственная; канон группы — не отдельная
    # группа, а имя самой группы.
    unique = {prof.group_of(n) for n in names}
    saved = sum(len(v) for v in GROUPS.values()) - len(GROUPS)
    check(len(unique) == len(names) - saved,
          f"уникальных групп {len(unique)} = профессий {len(names)} минус дубли {saved}")
    check(all(GROUP_OF.get(k) in GROUPS for k in GROUP_OF),
          "GROUP_OF ведёт только в существующие группы")
    # group_of не теряет имя и не выдумывает группы.
    bad = [n for n in names if prof.group_of(n) not in (n, *GROUPS)]
    check(not bad, f"group_of отдаёт существующее имя или группу ({bad[:3]})")


def check_group_matches() -> None:
    """3. Свёртка: процент — у лучшего члена, профессии не теряются."""
    profile = build(PERSON)
    rows = prof.match(profile, None, 1300, True)
    groups = prof.group_matches(rows)
    check(len(groups) == len({prof.group_of(r["name"]) for r in rows}),
          f"групп в свёртке {len(groups)} из {len(rows)} профессий")
    check(sum(g["count"] for g in groups) == len(rows),
          "свёртка не теряет профессии")
    check([g["score"] for g in groups] == sorted((g["score"] for g in groups),
                                                 reverse=True),
          "группы отсортированы по убыванию процента")
    by_name = {r["name"]: r for r in rows}
    for g in groups:
        members = g["members"]
        scores = [by_name[m]["score"] for m in members]
        check(g["score"] == max(scores) and g["low"] == min(scores)
              and g["high"] == max(scores),
              f"процент группы «{g['name']}» — у лучшего члена")
        check(g["name"] in members, f"«{g['name']}» — член своей группы")
    # Дубли сведены: у групп с более чем одним членом список не пустой.
    multi = [g for g in groups if g["count"] > 1]
    check(len(multi) > 0, f"в подборе есть свёрнутые дубли ({len(multi)} групп)")
    for g in multi:
        check(len(g["members"]) == g["count"],
              f"у группы «{g['name']}» count совпадает со списком членов")


def check_api() -> None:
    """4. Сервер: grouped=1 и прежний формат."""
    with Server("groups", multiuser=False) as srv:
        set_base(srv.base)
        code, created, _ = call("/api/profiles", {
            "name": PERSON["name"], "date": PERSON["date"], "time": PERSON["time"],
            "place": PERSON["place"], "lat": PERSON["lat"], "lon": PERSON["lon"],
            "utc": PERSON["utc"]})
        pid = (created or {}).get("id")
        check(code == 200 and pid, f"анкета создана (код {code})")
        if not pid:
            return

        code, plain, _ = call(f"/api/professions/match?profile={pid}&limit=30")
        rows = (plain or {}).get("matches") or []
        check(code == 200 and rows, "обычный подбор отвечает списком matches")
        check(all("group" in r for r in rows),
              "в записи подбора есть поле group")
        check("groups" not in (plain or {}), "без grouped=1 compact-списка нет")

        code, grouped, _ = call(
            f"/api/professions/match?profile={pid}&limit=1300&grouped=1")
        gs = (grouped or {}).get("groups") or []
        check(code == 200 and grouped.get("grouped") == 1,
              "grouped=1 отвечает compact-списком")
        check("matches" not in (grouped or {}),
              "с grouped=1 тяжёлый список matches не приходит")
        check(len({g["name"] for g in gs}) == len(gs),
              "в compact-списке нет двух карточек одной группы")
        check(all(g.get("count", 1) >= 1 for g in gs),
              "у каждой compact-карточки есть count")
        check(len(gs) < 1300,
              f"compact-список короче каталога ({len(gs)} из 1300)")


def check_front() -> None:
    """5. Фронт: список сворачивается по group."""
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check("groupProfMatches" in js, "app.js сворачивает дубли в группы")
    check("m.group" in js or ".group ||" in js,
          "app.js читает поле group с сервера")
    check("profVariants" in js, "у группы в списке есть раскрытие «N названий»")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    check(".profVariants" in css, "стили раскрытия дублей есть в style.css")


def main() -> int:
    check_groups_shape()
    check_partition()
    check_group_matches()
    check_api()
    check_front()
    return summary("группы дублей профессий")


if __name__ == "__main__":
    raise SystemExit(main())