# -*- coding: utf-8 -*-
"""Выгрузка: страницы печати A4 и таблица Excel.

Зачем. Раньше разбор уходил в .docx, и его проверяли как ZIP-пакет:
Word не открывает файл с пропущенной связью или неподдерживаемым
расширением, а пишет «документ повреждён». Теперь разбор — HTML-страница
печати (решение владельца: в Word полосы из символов █ рендерятся
ступенчатыми блоками, а утверждённый макет с гладкими полосами и двумя
колонками воспроизводится там только таблицами с залитыми ячейками),
поэтому проверяется страница, а не пакет. Excel остался ZIP с XML, и
его проверка — пакетная.

Проверяет:
  1. Excel-пакет: обязательные части, разбор каждого XML, цели
     Relationship, `[Content_Types].xml`;
  2. страницы печати: полная HTML-страница с @page A4, знак и имя в
     шапке, гладкие CSS-полосы вместо █, данные из `portrait.build`,
     детерминизм;
  3. короткий портрет короче полного минимум вдвое — иначе «одна
     страница» на деле растянется на четыре;
  4. полный разбор содержит все разделы портрета и приложение с цифрами
     — свой набор фраз в выгрузке держать нельзя;
  5. кнопки выгрузки в интерфейсе просят fmt=full/brief/tests.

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

XLSX_PARTS = ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
              "xl/_rels/workbook.xml.rels", "xl/styles.xml",
              "xl/worksheets/sheet1.xml")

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


def _ru_date(iso: str) -> str:
    """1991-04-11 -> 11 апреля 1991 (та же строка, что в шапке разбора)."""
    months = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля",
              "августа", "сентября", "октября", "ноября", "декабря")
    y, m, d = (str(iso).split("-") + ["0", "0", "0"])[:3]
    return f"{int(d)} {months[int(m) - 1]} {int(y)}"


def check_full(p: dict) -> None:
    """Полный разбор: HTML-страница печати на нескольких листах A4.

    Это тот же текст, что на вкладке «Портрет», только целиком. Поэтому
    проверяется не вёрстка, а полнота и происхождение: все разделы
    портрета на месте, метод в конце, приложение с цифрами есть, и ни
    одной своей фразы — иначе выгрузка разошлась бы с сайтом.
    """
    blob = exporter.to_full_html(p)
    check(len(blob) > 8000, f"полный разбор собирается ({len(blob)} байт)")
    text = blob.decode("utf-8")
    pt = portrait.build(p)

    check(text.startswith("<!DOCTYPE html>"), "полный разбор — полная HTML-страница")
    check("@page" in text and "size: A4" in text,
          "полный разбор печатается на листе A4 (@page)")
    check("print-color-adjust" in text,
          "цветные полосы печатаются без галочки «фоновые изображения»")
    check('class="badge"' in text and "<svg" in text,
          "в шапке разбора знак сайта")
    b = p.get("birth") or {}
    check(bool(b.get("name")) and b["name"] in text,
          "имя человека в шапке разбора")
    # Дата есть: разбор — документ, его показывают тому, кто человека не
    # видел, и через месяц файл нужно опознать.
    check(bool(b.get("date")) and _ru_date(b["date"]) in text,
          "дата рождения в шапке разбора (документ, а не превью)")

    # Разделы портрета: заголовки и текст сильных сторон — из расчёта.
    check("В чём ты силён" in text, "в разборе есть блок сильных сторон")
    for s in pt.get("strengths") or []:
        check((s.get("label") or "") in text,
              f"в разборе есть сильная сторона «{s.get('label')}»")
    for sec in pt.get("sections") or []:
        title = sec.get("title") or ""
        if not title or sec.get("kind") == "strengths":
            continue
        check(title in text, f"в разборе есть раздел «{title}»")
    check("Что попробовать" in text, "в разборе есть «Что попробовать»")
    check("Темп и сила" in text, "в разборе есть «Темп и сила»")
    check("Подходящие профессии" in text, "в разборе есть подбор профессий")
    check("Матрица, небо и имя" in text, "в разборе есть «Матрица, небо и имя»")
    check("Откуда данные" in text, "в разборе есть «Откуда данные»")
    check("Приложение: цифры профиля" in text,
          "в разборе есть приложение с цифрами")
    if pt.get("disclaimer"):
        check(pt["disclaimer"] in text,
              "предостережение из портрета напечатано дословно")

    # Свой набор фраз держать нельзя: числа и полосы — из расчёта.
    axes = ((p.get("traits") or p.get("traits_base") or {}).get("axes") or [])
    if axes:
        first = axes[0].get("label") or ""
        check(bool(first) and first in text,
              f"в приложении есть ось «{first}» из профиля")
    check("█" not in text,
          "в разборе нет ступенчатых полос (█) — из-за них и перешли на HTML")
    check('class="bar"' in text and "linear-gradient" in text,
          "в разборе гладкие CSS-полосы")

    # многостраничный: листы режет браузер, поэтому числа страниц не
    # зашиваются — неверное число было бы хуже пустого.
    check("Стр. 1 из 1" not in text,
          "в разборе нет зашитого числа страниц: их считает браузер")

    # Тот же профиль — тот же файл: времени сборки в странице нет.
    check(exporter.to_full_html(p) == blob,
          "тот же профиль — тот же разбор (детерминизм)")
    made = exporter.build(p, "full")
    check(made and made[1] == "html" and "text/html" in made[2],
          "полный разбор отдаётся как html (fmt=full)")
    # Старые ссылки на fmt=docx (закладки, письма) не должны умирать.
    check(exporter.build(p, "docx") == made,
          "fmt=docx по-прежнему отвечает той же страницей")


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
    full_text = re.sub(r"<style>.*?</style>", " ",
                       exporter.to_full_html(p).decode("utf-8"), flags=re.S)
    full_chars = len(" ".join(re.sub(r"<[^>]+>", " ", full_text).split()))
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
    """Кнопки выгрузки внизу портрета: человек дочитал и забирает разбор
    с собой, а не ищет выгрузку в блоке «Данные и удаление».

    Кнопок три: короткий портрет на одной странице (его берут чаще),
    полный разбор и отдельный файл с цифрами — результаты тестов. Все три
    — страницы печати, поэтому в интерфейсе нет слова «Word»: обещание
    Word-файла, которого больше нет, было бы обманом.
    """
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check("ptExport" in js, "блок кнопки вынесен в отдельную карточку")
    check("fmt=brief" in js, "кнопка портрета на одной странице просит fmt=brief")
    check("ptExpBrief" in js, "у кнопки портрета на одной странице есть свой id")
    check("fmt=full" in js, "кнопка полного разбора просит fmt=full")
    check("ptExpFull" in js, "у кнопки полного разбора есть свой id")
    check("fmt=tests" in js, "кнопка результатов тестов просит fmt=tests")
    check("ptExpTests" in js, "у кнопки результатов тестов есть свой id")
    # Кнопка в блоке «Данные и выгрузка» на вкладке «Профиль» — та же
    # страница печати, а не .docx.
    check("expFull" in js, "на вкладке «Профиль» есть кнопка полного разбора")
    check("expDocx" not in js and "ptExpDocx" not in js,
          "старых кнопок под fmt=docx в интерфейсе нет")
    check("Скачать Word" not in js,
          "обещания Word-файла в интерфейсе нет")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    check(".ptExport" in css, "у блока кнопки есть стили")


def main() -> int:
    p = build(ADULT)
    check_full(p)
    check_brief(p)
    check_tests(p)
    check_xlsx(p)
    check_button()
    return summary("выгрузка: страницы печати A4 и таблица Excel")


if __name__ == "__main__":
    raise SystemExit(main())