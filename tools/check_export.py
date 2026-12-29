# -*- coding: utf-8 -*-
"""Выгрузка: Word, Excel и страницы печати A4.

Зачем. .docx — это ZIP с XML внутри, и его нечем проверить «на глаз»:
Word не открывает файл с пропущенной связью или неподдерживаемым
расширением, а пишет «документ повреждён» — и человек думает, что разбор
пропал. Логотип в шапке добавляет ровно такие места, где ошибка видна
только в Word: часть `word/media/logo.png`, пункт про `png` в
`[Content_Types].xml`, связь `rId2` в `word/_rels/document.xml.rels` и
`r:embed` внутри `document.xml`. Пропало любое — файл не откроется.

Компактные выгрузки (портрет на одной странице и результаты тестов) —
HTML-страницы печати: владелец утвердил макет с гладкими цветными
полосами, а в Word полосы из символов (█) рендерятся ступенчатыми
блоками. Их проверяют не как пакет, а как страницу: структура, данные
из `portrait.build`, полосы и детерминизм.

Проверяет:
  1. пакет открывается, на месте все обязательные части;
  2. каждый XML разбирается `xml.etree` (без этого Word молчит о битом
     XML тем же «повреждено»);
  3. каждая цель Relationship существует в пакете;
  4. каждое расширение файла покрыто `[Content_Types].xml`;
  5. каждый `r:embed` в `document.xml` объявлен в связях;
  6. логотип: файл в пакете, `wp:inline` с положительными размерами и
     уникальным `docPr id`;
  7. текст сильных и слабых сторон берётся из `portrait.build` — свой
     набор фраз в выгрузке держать нельзя, документ обязан говорить то
     же, что сайт;
  8. детерминизм: тот же профиль — тот же файл (подпись со временем
     вырезается), иначе «тот же профиль — тот же документ» не выполняется;
  9. кнопка «Скачать Word» есть в конце портрета;
 10. страницы печати: полная HTML-страница с @page A4, знак и имя в
     шапке, гладкие CSS-полосы вместо █, данные из расчёта, детерминизм.

Запуск:
    python tools/check_export.py
"""
from __future__ import annotations

import io
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from _harness import born_aged, check, summary  # noqa: E402

from core import exporter, portrait  # noqa: E402
from core.profile import build  # noqa: E402

ADULT = {"name": "Сергей", "date": born_aged(41), "time": "14:30",
         "place": "Москва", "lat": 55.7558, "lon": 37.6173, "utc": 3}

DOCX_PARTS = ("[Content_Types].xml", "_rels/.rels", "word/document.xml",
              "word/_rels/document.xml.rels", "word/footer1.xml")
XLSX_PARTS = ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
              "xl/_rels/workbook.xml.rels", "xl/styles.xml",
              "xl/worksheets/sheet1.xml")

# Подпись «Сформировано … 27.12.2026 14:03» — единственное, что меняется
# от запуска к запуску намеренно.
_STAMP_RE = re.compile(r"\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}")


def _rels_of(z: zipfile.ZipFile, part: str) -> dict[str, str]:
    """Связи части: Id → Target (для `_rels/.rels` — корня пакета)."""
    rels_path = (part.rsplit("/", 1)
                 if "/" in part else "(not)")
    if rels_path == "(not)":
        rels_name = "_rels/.rels"
        base = ""
    else:
        folder, name = part.rsplit("/", 1)
        rels_name = f"{folder}/_rels/{name}.rels"
        base = folder
    if rels_name not in z.namelist():
        return {}
    tree = ElementTree.fromstring(z.read(rels_name))
    out: dict[str, str] = {}
    for rel in tree:
        target = rel.get("Target") or ""
        if rel.get("TargetMode") == "External":
            out[rel.get("Id") or ""] = target
            continue
        # Target отсчитывается от папки части; начинается с "/" — от корня.
        if target.startswith("/"):
            out[rel.get("Id") or ""] = target.lstrip("/")
        else:
            out[rel.get("Id") or ""] = f"{base}/{target}" if base else target
    return out


def _package(name: str, blob: bytes, parts: tuple[str, ...]) -> None:
    """Общее для .docx и .xlsx: пакет, XML, связи, типы содержимого."""
    try:
        z = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile:
        check(False, f"{name}: пакет не открывается как ZIP")
        return
    names = set(z.namelist())
    missing = [p for p in parts if p not in names]
    check(not missing, f"{name}: все обязательные части на месте"
          + (f" (нет: {missing})" if missing else ""))
    if missing:
        return

    broken = []
    for part in sorted(names):
        if not part.endswith((".xml", ".rels")):
            continue
        try:
            ElementTree.fromstring(z.read(part))
        except ElementTree.ParseError as e:
            broken.append(f"{part}: {e}")
    check(not broken, f"{name}: каждый XML разбирается"
          + (f" ({broken[:1]})" if broken else ""))

    # Цели связей: файл обязан быть внутри пакета, иначе Word спотыкается
    # на первом же открытии.
    for part in ("_rels/.rels", "word/_rels/document.xml.rels",
                 "xl/_rels/workbook.xml.rels"):
        if part not in names:
            continue
        rels = _rels_of(z, part)
        absent = [t for t in rels.values()
                  if not t.startswith("http") and t not in names]
        check(not absent,
              f"{name}: связи {part} ведут на существующие файлы"
              + (f" (нет: {absent})" if absent else ""))

    # Расширение файла обязано быть объявлено: Default по расширению или
    # Override по PartName. Не объявлено — Word отказывается открывать.
    types = ElementTree.fromstring(z.read("[Content_Types].xml"))
    ns = "{http://schemas.openxmlformats.org/package/2006/content-types}"
    defaults = {d.get("Extension", "").lower() for d in types.findall(ns + "Default")}
    overrides = {o.get("PartName") for o in types.findall(ns + "Override")}
    uncovered = []
    for part in sorted(names):
        if part == "[Content_Types].xml":
            continue
        ext = part.rsplit(".", 1)[-1].lower() if "." in part else ""
        if ext in defaults or f"/{part}" in overrides:
            continue
        uncovered.append(part)
    check(not uncovered,
          f"{name}: каждое расширение объявлено в [Content_Types].xml"
          + (f" (нет: {uncovered})" if uncovered else ""))

    # Лишних Default-пунктов тоже не бывает: обещанный png без файла —
    # это тот же сломанный пакет. Проверяется только картинка: в Word
    # она единственная, и появляется ровно тогда, когда найден логотип.
    has_default = "png" in defaults
    has_file = "word/media/logo.png" in names
    check(has_default == has_file,
          f"{name}: пункт про png объявлен ровно тогда, когда файл внутри")


def check_docx(p: dict) -> None:
    blob = exporter.to_docx(p)
    check(len(blob) > 20000, f"docx собирается ({len(blob)} байт)")
    _package("docx", blob, DOCX_PARTS)

    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = set(z.namelist())
        doc = z.read("word/document.xml").decode("utf-8")

        # Логотип: файл, связь и ссылка внутри документа.
        check("word/media/logo.png" in names, "логотип лежит в пакете")
        rels = _rels_of(z, "word/document.xml")
        embeds = re.findall(r'r:embed="([^"]+)"', doc)
        check(len(embeds) == 1, f"в документе одна картинка ({len(embeds)})")
        check(all(e in rels for e in embeds),
              "каждый r:embed объявлен в связях документа")
        check(any(t == "word/media/logo.png" for t in rels.values()),
              "связь ведёт на файл логотипа")
        check('<wp:inline' in doc and '<a:blip' in doc,
              "картинка собрана как wp:inline с a:blip")
        sizes = re.findall(r'<wp:extent cx="(\d+)" cy="(\d+)"/>', doc)
        check(bool(sizes) and all(int(a) > 0 and int(b) > 0 for a, b in sizes),
              f"размеры логотипа заданы в EMU ({sizes})")
        ids = re.findall(r'<wp:docPr id="(\d+)"', doc)
        check(len(ids) == len(set(ids)),
              f"docPr id уникальны ({ids})")
        # Пропорции: высота фиксирована, ширина — из файла, а не из константы.
        w_px, h_px = exporter._png_size(z.read("word/media/logo.png"))
        check(w_px > 0, f"размер PNG читается без Pillow ({w_px}×{h_px})")
        if sizes:
            cx, cy = int(sizes[0][0]), int(sizes[0][1])
            check(abs(cx / cy - w_px / h_px) < 0.01,
                  "пропорции логотипа сохранены")

        # Текст сильных и слабых — из portrait.build, не свой.
        pt = portrait.build(p)
        plain = re.sub(r"<[^>]+>", "", doc)
        for s in (pt.get("strengths") or [])[:2]:
            check((s.get("label") or "") in plain,
                  f"в документе есть сильная сторона «{s.get('label')}»")
        drained = [s for s in pt["sections"]
                   if s.get("title") == "Что забирает силы — и что помогает"]
        check(bool(drained), "в документе есть раздел про то, что забирает силы")
        if drained:
            label = (pt.get("risks") or [{}])[0].get("label")
            check(not label or label in plain,
                  f"в документе есть «что помогает» по оси «{label}»")

    # Детерминизм: тот же профиль — тот же файл.
    again = exporter.to_docx(p)
    with zipfile.ZipFile(io.BytesIO(blob)) as a, zipfile.ZipFile(io.BytesIO(again)) as b:
        same = (a.namelist() == b.namelist() and all(
            _STAMP_RE.sub("", a.read(n).decode("utf-8"))
            == _STAMP_RE.sub("", b.read(n).decode("utf-8"))
            for n in a.namelist() if n.endswith((".xml", ".rels"))))
    check(same, "тот же профиль — тот же документ (кроме времени в подписи)")


def check_xlsx(p: dict) -> None:
    blob = exporter.to_xlsx(p)
    check(len(blob) > 3000, f"xlsx собирается ({len(blob)} байт)")
    _package("xlsx", blob, XLSX_PARTS)


def check_brief(p: dict) -> None:
    """Портрет на одну страницу (HTML): человек и его цифры, без метода.

    Отдельная проверка нужна потому, что портрет собирается из тех же
    расчётов, что и полный портрет, но режется по длине: если обрезка
    сломается, человек получит «одну страницу», которая на деле растянется
    на четыре. HTML вместо Word — решение владельца: в Word макет с
    гладкими полосами делается только таблицами с залитыми ячейками, а
    символьные полосы (█) выходили ступенчатыми блоками. Поэтому здесь
    проверяется и страница целиком, и то, чего в ней быть не должно.
    """
    blob = exporter.to_brief_html(p)
    check(len(blob) > 4000, f"портрет на одной странице собирается ({len(blob)} байт)")
    text = blob.decode("utf-8")
    pt = portrait.build(p)

    check(text.startswith("<!DOCTYPE html>"), "портрет — полная HTML-страница")
    check("@page" in text and "size: A4" in text,
          "портрет печатается на листе A4 (@page)")
    check("print-color-adjust" in text,
          "цветные полосы печатаются без галочки «фоновые изображения»")
    check('class="badge"' in text and "<svg" in text,
          "в шапке портрета знак сайта")
    b = p.get("birth") or {}
    check(bool(b.get("name")) and b["name"] in text,
          "имя человека в шапке портрета")
    check(not b.get("date") or b["date"] not in text,
          "даты рождения в портрете нет (решение владельца)")

    # Плюс и минус — то, ради чего короткий портрет и берут.
    check("Сильные стороны" in text, "в портрете есть блок сильных сторон")
    check("Что забирает силы" in text,
          "в портрете есть блок «что забирает силы»")
    check("Что помогает" in text,
          "минус сопровождается опорой «что помогает»")
    for s in (pt.get("strengths") or [])[:2]:
        check((s.get("label") or "") in text,
              f"в портрете есть сильная сторона «{s.get('label')}»")

    # Гладкие полосы: градиентный CSS-блок, а не ступенчатые █ из Word-версии.
    check("█" not in text,
          "в портрете нет ступенчатых полос (█) — из-за них и перешли на HTML")
    check('class="bar"' in text and "linear-gradient" in text,
          "в портрете гладкие CSS-полосы")

    # Чего в портрете быть не должно: метод, приложение с цифрами,
    # разбор расхождений. Это содержимое полного портрета.
    for banned in ("Откуда числа", "Как это посчитано", "Где данные расходятся"):
        check(banned not in text,
              f"в портрете нет блока «{banned}»: он остаётся в полном портрете")

    # Одна страница: раскладка фиксирована (две колонки, компактные шрифты),
    # поэтому проверяем, что текст не вырвался — видимых знаков меньше,
    # чем в половине полного портрета. CSS из счёта исключается: это
    # оформление, а не текст страницы.
    plain = re.sub(r"<style>.*?</style>", " ", text, flags=re.S)
    plain = re.sub(r"<[^>]+>", " ", plain)
    chars = len(" ".join(plain.split()))
    full = exporter.to_docx(p)
    with zipfile.ZipFile(io.BytesIO(full)) as zf:
        full_chars = len(" ".join(
            t for t in re.findall(
                r"<w:t[^>]*>(.*?)</w:t>",
                zf.read("word/document.xml").decode("utf-8"), re.S)
                if t.strip()))
    check(chars < 4000, f"портрет короткий ({chars} знаков текста)")
    check(full_chars and chars < full_chars // 2,
          f"портрет минимум вдвое короче полного портрета "
          f"({chars} против {full_chars})")

    # Тот же профиль — тот же портрет: расчёт детерминированный.
    check(exporter.to_brief_html(p) == blob, "тот же профиль — тот же портрет")
    made = exporter.build(p, "brief")
    check(made and made[1] == "html" and "text/html" in made[2],
          "портрет отдаётся как html (fmt=brief)")


def check_tests(p: dict) -> None:
    """Отдельный файл «Результаты тестов» (HTML): только цифры, страница цела.

    Смысл файла — отдать специалисту сами оценки (12 осей и шкалы тестов),
    не заставляя его выдёргивать их из портрета. Поэтому здесь проверяется
    ровно обратное портрету: цифры есть, разбора нет. Как и у портрета,
    это HTML-страница печати: полосы гладкие (CSS), а не ступенчатые (█).

    Проверяются два случая: анкета без тестов (шкал нет — файл честно
    говорит об этом) и анкета с пройденными тестами (шкалы в файле есть).
    """
    # --- анкета без тестов
    blob = exporter.to_tests_html(p)
    check(len(blob) > 3000, f"файл результатов тестов собирается ({len(blob)} байт)")
    text = blob.decode("utf-8")

    axes_rows, arc_rows, test_rows = exporter._numbers_rows(p)
    check(bool(axes_rows), "в файле результатов есть 12 осей профиля")
    check(not test_rows, "без тестов шкал нет — файл не выдумывает числа")

    check(text.startswith("<!DOCTYPE html>"),
          "файл результатов — полная HTML-страница")
    check("@page" in text and "size: A4" in text,
          "файл результатов печатается на листе A4 (@page)")
    b = p.get("birth") or {}
    check(bool(b.get("name")) and b["name"] in text,
          "имя человека в шапке файла результатов")

    # Цифры действительно в файле, а не только в расчёте. Ось печатается
    # как «название + число + полоса», без «/ 100», поэтому сверяем
    # название и само число, а не строку значения целиком.
    check("12 осей профиля" in text, "в файле результатов есть блок осей")
    for label, value in (axes_rows or [])[:2]:
        num = re.search(r"\d+", str(value))
        check(label in text and bool(num) and num.group() in text,
              f"в файле результатов есть ось «{label}»")
    check("█" not in text, "в файле результатов нет ступенчатых полос (█)")
    check('class="bar"' in text, "в файле результатов CSS-полосы")
    # Разбора здесь нет: он остаётся в портрете.
    for banned in ("Сильные стороны", "Что забирает силы", "Темп и сила"):
        check(banned not in text,
              f"в файле результатов нет блока «{banned}»: он остаётся в портрете")
    check("Тесты ещё не пройдены" in text,
          "без тестов файл честно пишет, что шкал пока нет")

    # Тот же профиль — тот же файл (подписи со временем нет).
    check(exporter.to_tests_html(p) == blob,
          "тот же профиль — тот же файл результатов")
    made = exporter.build(p, "tests")
    check(made and made[1] == "html" and "text/html" in made[2],
          "результаты тестов отдаются как html (fmt=tests)")

    # --- анкета с тестами: шкалы должны появиться
    from core import tests as testbank
    p2 = dict(p)
    stored = {}
    for key, payload in (("bigfive", [3] * 50), ("riasec", [4] * 60),
                         ("anchors", [3] * 24),
                         ("learning", {"answers": [1, 0, 2, 1, 0, 2, 1, 0,
                                                   0, 1, 2, 0],
                                       "seconds": 120})):
        scores = testbank.score_bank(key, payload)
        scores["decode"] = testbank.decode(key, scores)
        stored[key] = scores
    p2["tests"] = stored
    _, _, test_rows2 = exporter._numbers_rows(p2)
    check(len(test_rows2) >= 10,
          f"с тестами шкал много ({len(test_rows2)} строк)")
    blob2 = exporter.to_tests_html(p2)
    text2 = blob2.decode("utf-8")
    check("Шкалы тестов" in text2, "с тестами в файле есть блок шкал")
    # Шкалы сгруппированы по тестам: название теста — строка-группа,
    # шкала — под ней, поэтому проверяем обе части первой строки.
    first_title, _, first_scale = test_rows2[0][0].partition(": ")
    check(exporter._he(first_title) in text2
          and exporter._he(first_scale or first_title) in text2,
          "первая шкала из расчёта в документе (название теста и шкала)")
    check('class="g"' in text2 and 'class="gT"' in text2,
          "шкалы сгруппированы по тестам")
    check("█" not in text2, "шкалы в файле результатов с гладкими CSS-полосами")


def check_button() -> None:
    """Кнопка «Скачать Word» внизу портрета: человек дочитал и забирает
    разбор с собой, а не ищет выгрузку в блоке «Данные и удаление».

    Кнопок три: портрет на одной странице (его берут чаще), полный портрет
    и отдельный файл с цифрами — результаты тестов.
    """
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check("id = \"ptExpDocx\"" in js or 'id = "ptExpDocx"' in js
          or "ptExpDocx" in js, "кнопка Word есть в конце портрета")
    check("ptExport" in js, "блок кнопки вынесен в отдельную карточку")
    check("fmt=brief" in js, "кнопка портрета на одной странице просит fmt=brief")
    check("ptExpBrief" in js, "у кнопки портрета на одной странице есть свой id")
    check("fmt=tests" in js, "кнопка результатов тестов просит fmt=tests")
    check("ptExpTests" in js, "у кнопки результатов тестов есть свой id")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    check(".ptExport" in css, "у блока кнопки есть стили")


def main() -> int:
    p = build(ADULT)
    check_docx(p)
    check_brief(p)
    check_tests(p)
    check_xlsx(p)
    check_button()
    return summary("выгрузка: Word, Excel и страницы печати A4")


if __name__ == "__main__":
    raise SystemExit(main())