r"""Связка «Матрица ↔ Профессии»: данные таблицы 22 арканов видны в приложении.

Зачем. Карточка вкладки «Матрица» показывает «про работу» (сильные стороны,
направления, примеры профессий) для любого аркана, блок вкладки «Профессии»
называет аркан занятости и ведёт в эту карточку. Данные берутся из
core.traits, но таблица /matrica-professii — статичный HTML: правка строки
без словаря (или наоборот) ломала бы связь молча. Проверка сверяет словарь
со всеми тремя колонками таблицы и смотрит, что человек видит своё прямо в
приложении — и не вытеснен на другую страницу.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_arcana_link.py
"""
from __future__ import annotations

import json
import re
import sys
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _harness import Server, call, check, set_base, summary  # noqa: E402

TABLE = ROOT / "web" / "matrica-professii.html"
# Колонка таблицы -> ключ словаря в core.traits и разделитель в ячейке.
COLS = (("strengths", "Сильные стороны", ","),
        ("directions", "Направления", "·"),
        ("professions", "Примеры профессий", ";"))


def parse_table() -> dict[int, dict[str, list[str]]]:
    """Строки таблицы: n -> {strengths, directions, professions}."""
    html = unescape(TABLE.read_text(encoding="utf-8"))
    out: dict[int, dict[str, list[str]]] = {}
    for m in re.finditer(r'<tr data-n="(\d+)" id="arc-\1">(.*?)</tr>', html, re.S):
        n, body = int(m.group(1)), m.group(2)
        row: dict[str, list[str]] = {}
        for key, label, sep in COLS:
            cell = re.search(rf'data-l="{label}">(.*?)</td>', body, re.S)
            row[key] = [s.strip() for s in cell.group(1).split(sep)] if cell else []
        out[n] = row
    return out


def main() -> int:
    from core.traits import (ARCANA_DIRECTIONS, ARCANA_PROFESSIONS,
                             arcana_directions, arcana_professions,
                             arcana_strengths)

    # 1. Словари совпадают со всеми тремя колонками таблицы.
    table = parse_table()
    check(len(table) == 22, f"в таблице 22 строки (получено {len(table)})")
    for title, getter, key in (
            ("сильные стороны", arcana_strengths, "strengths"),
            ("направления", arcana_directions, "directions"),
            ("примеры профессий", arcana_professions, "professions")):
        bad = [n for n in range(1, 23)
               if getter(n) != table.get(n, {}).get(key)]
        check(not bad, f"{title} совпадают с таблицей (расходятся: {bad})")
    check(len(ARCANA_DIRECTIONS) == 22 and len(ARCANA_PROFESSIONS) == 22,
          "в словарях по одному набору на каждый аркан")

    # 2. Живой сервер: payload, карточка, блок.
    with Server("arcana_link", multiuser=False) as srv:
        set_base(srv.base)
        code, prof, _ = call("/api/profiles", {
            "name": "Связка", "date": "1991-04-11", "time": "12:00",
            "place": "Москва", "lat": 55.75, "lon": 37.62, "utc": 3})
        pid = (prof or {}).get("id")
        check(code == 200 and pid, f"анкета создана (код {code})")
        if not pid:
            return summary("связка арканов и профессий")

        _, full, _ = call(f"/api/profiles/{pid}")
        career = ((full or {}).get("matrix", {}).get("labels", {})
                  .get("career", {}).get("value"))
        check(bool(career), f"аркан занятости в профиле = {career}")

        _, scene, _ = call(f"/api/profiles/{pid}/space")
        arcana = (scene or {}).get("arcana", [])
        check(len(arcana) == 22, f"в payload 22 аркана (получено {len(arcana)})")
        gaps = [a.get("value") for a in arcana
                if not (a.get("strengths") and a.get("directions")
                        and a.get("professions"))]
        check(not gaps, f"у всех арканов есть данные «про работу» (пусто: {gaps})")
        check(arcana[career - 1].get("directions") == ARCANA_DIRECTIONS[career],
              "направления в payload равны словарю")

        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 900},
                                      locale="ru-RU")
            ctx.add_init_script(
                "localStorage.setItem('careerlab.profile', %s);" % json.dumps(pid))
            page = ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            # Карточка «Матрица»: блок «Про работу» прямо в карточке и без
            # ссылок на страницу таблицы.
            page.goto(srv.base + "/?show=matrix", wait_until="networkidle")
            page.wait_for_selector(".spMatrixRow", timeout=25000)
            row = page.locator(".spMatrixRow", has_text="Занятость")
            check(row.count() == 1, "в списке точек есть строка «Занятость»")
            row.first.click()
            page.wait_for_selector(".arcWork", timeout=8000)
            # Заголовки в CSS верхним регистром: inner_text приходит КАК
            # ОТРИСОВАНО, поэтому сравниваем без учёта регистра.
            ctext = page.locator(".arcWork").first.inner_text()
            for cap in ("Сильные стороны", "Направления", "Примеры профессий"):
                check(cap.upper() in ctext.upper(), f"в карточке есть «{cap}»")
            check("аркан занятости" in ctext.lower(),
                  "карточка помечает, что это аркан занятости")
            check(page.locator('#spaceInfo a[href*="matrica-professii"]').count() == 0,
                  "в карточке нет ссылки на страницу таблицы")

            # Блок виден и у аркана, который не стоит в матрице человека.
            page.goto(srv.base + "/?show=matrix&spaceArc=13",
                      wait_until="networkidle")
            page.wait_for_selector(".arcWork", timeout=15000)
            check("примеры профессий" in
                  page.locator(".arcWork").first.inner_text().lower(),
                  "блок «Про работу» показан и для чужого аркана (13)")

            # Блок «Профессии»: аркан занятости и переход в карточку,
            # а не на страницу таблицы.
            page.goto(srv.base + "/?show=professions", wait_until="networkidle")
            note = page.locator("#profMatrixNote")
            page.wait_for_function(
                "() => { const el = document.getElementById('profMatrixNote');"
                " return el && !el.hidden; }", timeout=20000)
            check(note.is_visible(), "в «Профессиях» блок «аркан занятости» виден")
            nhref = note.locator("a").get_attribute("href") or ""
            check("show=matrix" in nhref and f"spaceArc={career}" in nhref,
                  f"блок ведёт в карточку аркана на вкладке «Матрица» ({nhref})")
            check("matrica-professii" not in nhref,
                  "блок не уводит на страницу таблицы")

            check(not errors, f"ошибок страницы нет: {errors}")
            browser.close()

    return summary("связка арканов и профессий")


if __name__ == "__main__":
    raise SystemExit(main())