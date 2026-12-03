"""Ежедневная кампания поиска работы: поиск -> дорога -> скоринг -> письма -> отклики.

Один запуск = одна живая сессия браузера. Процессы Chromium не плодятся.

    python campaign.py plan              найти, отобрать, написать письма, показать
    python campaign.py plan --refresh    игнорировать кэш
    python campaign.py apply --n 10      отправить отклики по последнему плану
    python campaign.py status            сверить список откликов на hh.ru
    python campaign.py daily             plan + apply (для запуска по расписанию)

План кладётся в data/campaign/plan.json, отчёты об откликах —
в data/campaign/applied.json (не перезаписывается, а дописывается: видно,
что и когда уже отправлено, повторные отклики исключаются).

Критерии отбора зашиты под Валерия: руководящие производственные роли,
от 150 000 ₽, дорога от Скандинавского б-ра 9 (Коммунарка) не абсурдная.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from core import commute, cover, hh_live, storage, vacancy  # noqa: E402

PROFILE_ID = "valeriy-1991-04-11"
OUT_DIR = os.path.join(HERE, "data", "campaign")
PLAN = os.path.join(OUT_DIR, "plan.json")
APPLIED = os.path.join(OUT_DIR, "applied.json")

# Роли, по которым реально искать: пересекают 14 лет управления производством
# и последнюю работу диспетчером парка.
QUERIES = [
    "руководитель производства",
    "начальник производства",
    "технический директор",
    "директор по производству",
    "операционный директор",
    "руководитель службы эксплуатации",
    "главный инженер",
    "начальник участка",
]
AREA = 1                      # Москва (НАО/ТиНАО входят в Москву)
PAGES_PER_QUERY = 2
MIN_SALARY = 130_000          # ниже не имеет смысла при целевых 150 000
TARGET_SALARY = 150_000
ENRICH_TOP = 40               # сколько кандидатов расшить деталями
MAX_COMMUTE = 75              # минут в одну сторону — жёсткий предел
# Города/районы, которые считаем приемлемыми по логистике.
OK_ADDR = ("москв", "коммунарк", "солнцев", "внук", "одинц", "подольск",
           "климовск", "щербинк", "кокошк", "бутов", "сосен", "воскресенск")


def _log(msg: str) -> None:
    print(msg, flush=True)


def _load_profile() -> dict:
    prof = storage.load_profile(PROFILE_ID)
    if not prof:
        raise SystemExit(f"профиль {PROFILE_ID} не найден")
    return prof


def _sync_resume(prof: dict) -> bool:
    """Pull the live hh.ru resume into the profile before writing letters.

    Письма нельзя собирать из устаревших достижений: если в резюме текст
    поменяли, а в профиле лежат старые строки (QGIS и т.п.), HR увидит
    противоречие между письмом и резюме. Берём живой дамп и перезаписываем
    resume-блок профиля через тот же парсер, что и веб-приложение.
    """
    url = (prof.get("resume") or {}).get("url") or ""
    if not url:
        _log("      в профиле нет ссылки на резюме — пропускаю синхронизацию")
        return False
    from core import hh
    raw = hh_live.resume(url)
    if not raw or raw.get("error"):
        _log(f"      не удалось прочитать резюме ({raw.get('error', 'пусто')}) — "
             "письма из того, что есть в профиле")
        return False
    parsed = hh.parse_resume(raw)
    parsed["url"] = url
    prof["resume"] = parsed
    storage.save_profile(prof)
    _log(f"      резюме синхронизировано: {len(parsed.get('achievements') or [])} "
         "достижений, опыт {0} мест".format(len(parsed.get("experience") or [])))
    return True


def _applied_ids() -> set[str]:
    if not os.path.isfile(APPLIED):
        return set()
    try:
        with open(APPLIED, encoding="utf-8") as fh:
            blob = json.load(fh)
        return {str(r.get("vacancy_id")) for r in blob.get("sent", [])}
    except Exception:
        return set()


def _geo_ok(v: dict) -> bool:
    """Оставляем Москву и ближний пояс; Андижан/Тамбов из выдачи hh — мусор."""
    text = f"{v.get('address','')} {v.get('area','')}".lower()
    return any(k in text for k in OK_ADDR)


def cmd_plan(args) -> dict:
    prof = _load_profile()
    t0 = time.time()
    if getattr(args, "sync", False):
        _log("[0/5] синхронизация резюме с hh.ru ...")
        _sync_resume(prof)

    _log(f"[1/5] поиск {len(QUERIES)} запросов, area={AREA} ...")
    pool = hh_live.search(QUERIES, area=AREA, pages=PAGES_PER_QUERY,
                          refresh=args.refresh)
    _log(f"      сырых вакансий: {len(pool)}")

    pool = [v for v in pool if _geo_ok(v)]
    _log(f"[2/5] после гео-фильтра: {len(pool)}")

    from core.hh import parse_salary
    fresh = []
    for v in pool:
        lo, hi = v.get("salary_from"), v.get("salary_to")
        if lo is None and hi is None:
            lo, hi = parse_salary(v.get("salary", ""))
        top = hi if hi is not None else lo
        if top is not None and top < MIN_SALARY:
            continue
        v["salary_top"] = top
        fresh.append(v)
    _log(f"[3/5] после фильтра зарплаты >= {MIN_SALARY}: {len(fresh)}")

    queries = vacancy.suggest_queries(prof, 3) + QUERIES[:3]
    ranked = vacancy.rank(fresh, prof, {"salary": TARGET_SALARY}, 0,
                          queries=list(dict.fromkeys(queries)))
    _log(f"[4/5] скоринг по профилю: топ-{ENRICH_TOP} расшиваем деталями")

    todo = [v for v in ranked if v.get("url") and v.get("id")][:ENRICH_TOP]
    details = hh_live.details([v["url"] for v in todo])
    _log(f"      деталей получено: {len(details)}")

    merged = []
    for v in todo:
        d = details.get(v["id"]) or {}
        v = {**v, **{k: val for k, val in d.items() if val not in ("", None, [])}}
        v = commute.apply(v)
        if v.get("already_applied"):
            continue
        if v.get("questions"):
            v["needs_answers"] = True
        if v.get("commute_min") and v["commute_min"] > MAX_COMMUTE:
            continue
        v["score"] = max(0, int(v.get("score", 0)) - int(v.get("commute_penalty", 0)))
        # Названная вилка важнее анонимной: «до 400 000» без низа — это торг вниз.
        st = v.get("salary_top")
        if st is None:
            v["score"] -= 5
        elif st >= TARGET_SALARY:
            v["score"] += 6
        merged.append(v)

    merged.sort(key=lambda x: -x.get("score", 0))
    plan = {"made_at": time.strftime("%Y-%m-%d %H:%M"),
            "profile": PROFILE_ID,
            "stats": {"raw": len(pool), "after_geo": len(pool),
                      "after_salary": len(fresh), "enriched": len(details),
                      "kept": len(merged), "seconds": round(time.time() - t0, 1)}}

    done = _applied_ids()
    for i, v in enumerate(merged):
        v["letter"] = cover.build(prof, v, salary=TARGET_SALARY,
                                  variant=i)["text"]
        v["seen_before"] = v["id"] in done

    plan["items"] = merged
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(PLAN, "w", encoding="utf-8") as fh:
        json.dump(plan, fh, ensure_ascii=False, indent=1)

    _log(f"[5/5] готово за {plan['stats']['seconds']} c, в шорт-листе {len(merged)}\n")
    _print_plan(merged, args.show)
    return plan


def _print_plan(items: list[dict], show: int) -> None:
    head = f"{'#':>3} {'оценка':>6} {'дорога':>8} {'зарплата':>22}  вакансия"
    print(head)
    print("-" * 100)
    for i, v in enumerate(items[:show], 1):
        sal = (v.get("salary") or "—").replace("\n", " ")[:22]
        mins = v.get("commute_min")
        route = f"{mins}м" if mins else "?"
        flag = " [уже откликались]" if v.get("seen_before") else \
               (" [вопросы]" if v.get("needs_answers") else "")
        print(f"{i:>3} {v.get('score', 0):>6} {route:>8} {sal:>22}  "
              f"{v['name'][:40]} · {v.get('employer','')[:22]}{flag}")
        print(f"{'':>3} {'':>6} {v.get('commute_label',''):>8} "
              f"{v.get('address','')[:22]}  {v.get('url','')}")
    print("-" * 100)
    print(f"Показано {min(show, len(items))} из {len(items)}. "
          f"Полный план: {PLAN}")


def cmd_apply(args) -> None:
    if not os.path.isfile(PLAN):
        raise SystemExit("сначала запусти: python campaign.py plan")
    with open(PLAN, encoding="utf-8") as fh:
        plan = json.load(fh)
    done = _applied_ids()
    only = {x.strip() for x in (getattr(args, "only", "") or "").split(",")
            if x.strip()}
    items = [v for v in plan["items"]
             if not v.get("seen_before") and not v.get("needs_answers")
             and v.get("id") not in done
             and (not only or v.get("id") in only)][: args.n]
    if not items:
        raise SystemExit("нечего отправлять: все уже отправлены или требуют ответов")

    if not args.yes:
        _log(f"Собираюсь откликнуться на {len(items)} вакансий:\n")
        for v in items:
            _log("=" * 90)
            _log(f"{v['name']} | {v.get('employer','')} | "
                 f"{v.get('commute_label','')} {v.get('commute_min') or '?'} мин")
            _log(v.get("url", ""))
            _log("-" * 90)
            _log(v.get("letter", ""))
            _log("")
        raise SystemExit("подтверди флаг --yes, чтобы отправить")

    payload = [{"vacancyId": v["id"], "apply_url": v.get("apply_url") or "",
                "letter": v.get("letter", ""), "title": v.get("name", "")}
               for v in items]
    _log(f"отправляю {len(payload)} откликов ...")
    res = hh_live.apply(payload)
    by_id = {v["id"]: v for v in items}
    for r in res:
        v = by_id.get(str(r.get("vacancy_id"))) or {}
        r["name"] = v.get("name", "")
        r["employer"] = v.get("employer", "")
        r["url"] = v.get("url", "")
        r["at"] = time.strftime("%Y-%m-%d %H:%M")
        _log(f"  {r['status']:>12}  {r.get('name','')[:44]} {r.get('error','')}")

    blob = {"sent": []}
    if os.path.isfile(APPLIED):
        try:
            with open(APPLIED, encoding="utf-8") as fh:
                blob = json.load(fh)
        except Exception:
            blob = {"sent": []}
    blob.setdefault("sent", []).extend(res)
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(APPLIED, "w", encoding="utf-8") as fh:
        json.dump(blob, fh, ensure_ascii=False, indent=1)
    ok = sum(1 for r in res if r.get("status") == "sent")
    _log(f"\nотправлено {ok} из {len(res)}. лог: {APPLIED}")


def cmd_status(args) -> None:
    """Сверка с реальной страницей откликов + отметка, что из нашего списка долетело."""
    out = hh_live.applications()
    rows = out.get("rows") or []
    _log(f"страница откликов: {out.get('url')}  (записей: {len(rows)})\n")
    on_hh = {str(r.get("id")) for r in rows if r.get("id")}

    sent = {}
    if os.path.isfile(APPLIED):
        try:
            with open(APPLIED, encoding="utf-8") as fh:
                for r in json.load(fh).get("sent", []):
                    # unconfirmed = hh не показал тост, но отклик долетает:
                    # сверяем и его, иначе список врёт о потерях.
                    if r.get("status") in ("sent", "unconfirmed"):
                        sent[str(r.get("vacancy_id"))] = r
        except Exception:
            sent = {}
    if sent:
        landed = [vid for vid in sent if vid in on_hh]
        lost = [vid for vid in sent if vid not in on_hh]
        _log(f"наших отправок: {len(sent)}, подтверждено на hh: {len(landed)}")
        for vid in lost:
            _log(f"  НЕ НАЙДЕНО: {sent[vid].get('name','')[:50]} {sent[vid].get('url','')}")
        _log("")

    for r in rows[: args.n]:
        _log(f"  {r.get('date','')[:12]:<12} {r.get('status',''):<12} "
             f"{r.get('vacancy','')[:46]:<46} {r.get('company','')[:24]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("plan", help="найти, отобрать, написать письма")
    p.add_argument("--refresh", action="store_true", help="без кэша")
    p.add_argument("--sync", action="store_true",
                   help="перед письмами подтянуть актуальный текст резюме с hh.ru")
    p.add_argument("--show", type=int, default=20)
    p.set_defaults(fn=cmd_plan)

    a = sub.add_parser("apply", help="отправить отклики по плану")
    a.add_argument("--n", type=int, default=10)
    a.add_argument("--only", default="",
                   help="только эти id вакансий через запятую (для теста на одной)")
    a.add_argument("--yes", action="store_true", help="без подтверждения")
    a.set_defaults(fn=cmd_apply)

    s = sub.add_parser("status", help="сверить отклики на hh.ru")
    s.add_argument("--n", type=int, default=25)
    s.set_defaults(fn=cmd_status)

    d = sub.add_parser("daily", help="plan + apply")
    d.add_argument("--n", type=int, default=10)
    d.add_argument("--refresh", action="store_true")
    d.add_argument("--sync", action="store_true")
    d.add_argument("--show", type=int, default=10)
    d.set_defaults(fn=lambda args: (cmd_plan(args),
                                    setattr(args, "yes", True),
                                    cmd_apply(args)))

    args = ap.parse_args()
    if not getattr(args, "fn", None):
        args = argparse.Namespace(cmd="plan", fn=cmd_plan, refresh=False, show=20)
    args.fn(args)


if __name__ == "__main__":
    main()
