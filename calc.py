"""calc.py — полный расчёт по одному человеку: все слои, все числа.

Запуск (из любой папки):
    python calc.py --name Анна --date 1987-09-23 --time 06:45 --place Новосибирск
    python calc.py --name "Пётр" --date 1975-12-31 --time 23:30 --place "Улан-Удэ"
    python calc.py --name Иван --date 2000-01-01 --time 12:00 --place Москва --json ivan.json
    python calc.py --name Иван --date 2000-01-01 --time 12:00 --place Москва --save

Что считает:
  • Матрица судьбы — все числа и арканы
  • Небо — Солнце, Луна, асцендент, MC + чувствительность к сдвигу пояса
  • Китайский календарь — животное, стихия, инь/ян, столп, дата Нового года
  • Тайна имени — буквы, числа души/личности, этимология
  • Сводка черт — 12 осей: значение, разброс, согласие слоёв, источники

Город может быть любым: сначала локальный справочник, потом OpenStreetMap
(Nominatim). Часовой пояс берётся исторический — тот, что действовал
на дату рождения, а не сегодняшний.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from core.profile import build, validate          # noqa: E402
from core.place import resolve, historical_utc    # noqa: E402
from core import storage                          # noqa: E402


def _line(ch: str = "─", width: int = 78) -> str:
    return ch * width


def _h(title: str) -> str:
    return f"\n{_line('═')}\n  {title}\n{_line('═')}"


def _src_label(layer: str) -> str:
    return {
        "матрица": "Матрица",
        "небо": "Небо",
        "планеты": "Планеты",
        "китай": "Китай",
        "имя": "Имя",
        "b-ac": "B-ac",
        "bigfive": "Big Five",
        "riasec": "RIASEC",
        "learning": "Обучаемость",
    }.get(layer, layer)


def report(prof: dict, place_info: dict) -> str:
    out: list[str] = []
    b = prof["birth"]

    out.append(_h("ДАННЫЕ РОЖДЕНИЯ"))
    out.append(f"  Имя:            {b['name']}")
    out.append(f"  Дата:           {b['date']}")
    out.append(f"  Время:          {b['time']} (местное)")
    out.append(f"  Место:          {b['place']}")
    out.append(f"  Координаты:     {b['lat']:.4f}, {b['lon']:.4f}"
               f"  (источник: {b.get('place_source', '—')})")
    out.append(f"  Часовой пояс:   UTC+{b['utc']}  ({b.get('utc_note', '—')})")

    # ------------------------------------------------------------- matrix
    mat = prof["matrix"]["raw"]
    lab = prof["matrix"]["labels"]
    out.append(_h("МАТРИЦА СУДЬБЫ"))
    out.append(f"  День:     {mat['day']:>3}  «{lab['day']['name']}» — {lab['day']['meaning']}")
    out.append(f"  Месяц:    {mat['month']:>3}  «{lab['month']['name']}» — {lab['month']['meaning']}")
    out.append(f"  Год:      {mat['year']:>3}  «{lab['year']['name']}» — {lab['year']['meaning']}")
    out.append(f"  Карма:    {mat['karma']:>3}  «{lab['karma']['name']}» — {lab['karma']['meaning']}")
    out.append(f"  Центр:    {mat['center']:>3}  «{lab['center']['name']}» — {lab['center']['meaning']}")
    out.append(f"  Комфорт:  {mat['comfort']:>3}  «{lab['comfort']['name']}» — {lab['comfort']['meaning']}")
    out.append(f"  Карьера:  {mat['career']:>3}  «{lab['career']['name']}» — {lab['career']['meaning']}")
    out.append(f"  Деньги:   {mat['money']:>3}  «{lab['money']['name']}» — {lab['money']['meaning']}")
    tal = ", ".join(f"{t} «{lab['talents'][i]['name']}»"
                    for i, t in enumerate(mat["talents"]))
    out.append(f"  Таланты:  {tal}")
    anc = mat["ancestral"]
    out.append(f"  Род:      отец-муж {anc['father_male']} «{lab['father_male']['name']}», "
               f"отец-жен {anc['father_female']} «{lab['father_female']['name']}»")
    out.append(f"            мать-муж {anc['mother_male']} «{lab['mother_male']['name']}», "
               f"мать-жен {anc['mother_female']} «{lab['mother_female']['name']}»")

    # ---------------------------------------------------------------- sky
    sky = prof["sky"]
    out.append(_h("НЕБО (астрономический расчёт)"))
    for key, label in (("sun", "Солнце"), ("moon", "Луна"),
                       ("asc", "Асцендент"), ("mc", "MC (середина неба)")):
        s = sky.get(key, {})
        out.append(f"  {label:<20} {s.get('sign', '—'):<12} {s.get('degree', '—')}°")

    out.append("\n  Чувствительность асцендента к ошибке пояса:")
    for off, s in prof.get("sky_sensitivity", {}).items():
        out.append(f"    {off:<8} {s['sign']:<12} {s['degree']}°")

    # ------------------------------------------------------------ chinese
    ch = prof["chinese"]
    out.append(_h("КИТАЙСКИЙ КАЛЕНДАРЬ"))
    out.append(f"  Год:            {ch['year']}")
    out.append(f"  Животное:       {ch['animal']}")
    out.append(f"  Стихия:         {ch['element']} ({ch['yin_yang']})")
    out.append(f"  Столп:          {ch['pillar']}  ({ch['pillar_ru']})")
    out.append(f"  Новый год:      {ch['new_year']}")

    # --------------------------------------------------------------- name
    nm = prof["name"]
    st = nm["stats"]
    out.append(_h("ТАЙНА ИМЕНИ"))
    out.append(f"  Имя:            {nm['name']}")
    out.append(f"  Букв:           {nm['letter_count']}")
    out.append(f"  Этимология:     {nm['etymology']['origin']} — {nm['etymology']['meaning']}")
    out.append("")
    out.append("  Буквы:")
    for item in nm["meanings"]:
        out.append(f"    {item['letter'].upper()}  = {item['value']}   {item['meaning']}")
    out.append("")
    out.append(f"  Сумма всех букв:        {st['total']:>3} -> {st['total_r']}")
    out.append(f"  Душа (гласные):         {st['soul']:>3} -> {st['soul_r']}")
    out.append(f"  Личность (согласные):   {st['personality']:>3} -> {st['personality_r']}")

    # ------------------------------------------------------------- traits
    traits = prof["traits"]
    out.append(_h("СВОДКА ЧЕРТ (12 ОСЕЙ)"))
    out.append(f"  Согласованность слоёв: {prof['confidence']} из 100")
    out.append(f"  Вывод: {prof['verdict']}")
    out.append("")
    out.append(f"  {'Ось':<26} {'Итог':>4} {'Мин':>4} {'Макс':>5} {'Разброс':>7} {'Согласие':>8}  Источники")
    out.append("  " + _line("─", 76))
    for a in traits["axes"]:
        src = ", ".join(f"{_src_label(s['layer'])}={s['value']}" for s in a["sources"])
        out.append(f"  {a['label']:<26} {a['mean']:>4} {a['min']:>4} {a['max']:>5} "
                   f"{a['spread']:>7} {a['agreement']:>7}%  {src}")

    if traits.get("layers"):
        out.append(f"\n  Слои в расчёте: {', '.join(_src_label(l) for l in traits['layers'])}")

    if prof.get("tests"):
        out.append("\n  Тесты: " + ", ".join(prof["tests"].keys()))

    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Полный расчёт всех слоёв для любого человека")
    ap.add_argument("--name", required=True, help="имя (любое)")
    ap.add_argument("--date", required=True, help="дата рождения YYYY-MM-DD")
    ap.add_argument("--time", default="12:00", help="время рождения HH:MM (по умолчанию 12:00)")
    ap.add_argument("--place", default="Москва", help="город рождения (любой)")
    ap.add_argument("--lat", type=float, default=0, help="широта вручную")
    ap.add_argument("--lon", type=float, default=0, help="долгота вручную")
    ap.add_argument("--utc", type=int, default=None,
                    help="часовой пояс вручную (по умолчанию исторический по дате)")
    ap.add_argument("--json", metavar="FILE", help="сохранить полный профиль в JSON-файл")
    ap.add_argument("--save", action="store_true",
                    help="сохранить профиль в data/profiles (появится в приложении)")
    ap.add_argument("--tests", metavar="FILE",
                    help="JSON с результатами тестов {bigfive, riasec, learning}")
    args = ap.parse_args(argv)

    data = {
        "name": args.name,
        "date": args.date,
        "time": args.time,
        "place": args.place,
        "lat": args.lat,
        "lon": args.lon,
        "utc": args.utc,
    }

    if args.tests:
        with open(args.tests, encoding="utf-8") as f:
            data["tests"] = json.load(f)

    # Та же проверка, что и в HTTP-API: вместо трейсбека — понятная строка.
    bad = validate(data)
    if bad:
        print("Не могу посчитать профиль:", file=sys.stderr)
        for b in bad:
            print(f"  • {b}", file=sys.stderr)
        return 2

    place_info = resolve(args.place, lat=args.lat, lon=args.lon, utc=args.utc)
    prof = build(data)

    print(report(prof, place_info))

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(prof, f, ensure_ascii=False, indent=2)
        print(f"\nJSON сохранён: {args.json}")

    if args.save:
        saved = storage.save_profile(prof)
        print(f"Профиль сохранён в приложении: {saved['id']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
