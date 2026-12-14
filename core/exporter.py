"""Выгрузка анкеты в Word и Excel — без сторонних библиотек.

JSON понимает программист, а не родитель, который хочет показать разбор
школьному психологу или распечатать. Поэтому основной формат выгрузки —
.docx и .xlsx: их открывает любой телефон и компьютер.

Оба формата — это ZIP с XML внутри, а zipfile входит в стандартную
библиотеку. Поэтому здесь нет ни python-docx, ни openpyxl: проект
принципиально живёт без зависимостей.

JSON-выгрузка остаётся отдельным форматом: она нужна для переноса анкеты
на другое устройство (импорт), и её формат трогать нельзя.
"""
from __future__ import annotations

import io
import zipfile
from datetime import datetime
from urllib.parse import quote
from xml.sax.saxutils import escape

from core import professions as professions_mod


# --------------------------------------------------------------- helpers

def _t(text) -> str:
    """Текст, безопасный внутри XML."""
    return escape(str(text if text is not None else ""))


def _num(value, digits: int = 0) -> str:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value or "—")
    if digits == 0:
        return f"{round(v):d}"
    return f"{v:.{digits}f}".rstrip("0").rstrip(".")


def _profile_lines(prof: dict) -> list[tuple[str, str]]:
    """Плоский список «показатель — значение» для Excel и оглавления."""
    b = prof.get("birth") or {}
    rows: list[tuple[str, str]] = [
        ("Имя", b.get("name") or ""),
        ("Дата рождения", b.get("date") or ""),
        ("Время рождения", b.get("time") or "не указано"),
        ("Место рождения", b.get("place") or ""),
        ("Часовой пояс", f"UTC+{b.get('utc')}" if b.get("utc") is not None else ""),
        ("Согласованность", prof.get("verdict") or ""),
        ("Уверенность", _num(prof.get("confidence")) + " %"),
    ]

    for axis in (prof.get("traits") or prof.get("traits_base") or {}).get("axes", []):
        rows.append(("Черта: " + str(axis.get("label") or axis.get("axis") or ""),
                     _num(axis.get("mean")) + " / 100"))

    mat = prof.get("matrix") or {}
    labels = mat.get("labels") or {}
    raw = mat.get("raw") or {}
    for key in ("center", "comfort", "career", "money", "karma"):
        if key in raw:
            lab = labels.get(key) or ""
            rows.append(("Матрица: " + key,
                         f"{raw[key]} — {lab}" if lab else str(raw[key])))

    ch = prof.get("chinese") or {}
    if ch:
        rows.append(("Китайский год",
                     str(ch.get("year_animal") or ch.get("animal") or "")))
        if ch.get("element"):
            rows.append(("Стихия", str(ch.get("element"))))

    for key, res in (prof.get("tests") or {}).items():
        dec = (res or {}).get("decode") or {}
        title = dec.get("title") or key
        verdict = (dec.get("verdict") or {}).get("text") or ""
        rows.append(("Тест: " + str(title), verdict or "пройден"))
        for row in dec.get("rows") or []:
            rows.append((f"  {title} · {row.get('name') or ''}",
                         _num(row.get("score")) + " %"))
        for rec in dec.get("recs") or []:
            rows.append((f"  {title} · совет", str(rec.get("text") or "")))
        if dec.get("fields"):
            rows.append((f"  {title} · направления",
                         ", ".join(str(f) for f in dec["fields"])))

    return rows


def _top_professions(prof: dict, limit: int = 15) -> list[tuple[str, str, str]]:
    try:
        matches = professions_mod.match(prof, None, limit)
    except Exception:
        return []
    return [(str(m.get("name") or ""),
             _num(m.get("score")) + " %",
             str(m.get("direction_name") or "")) for m in matches]


# ------------------------------------------------------------------ Word

_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


def _docx_par(text: str, bold: bool = False, size: int = 0,
              after: int = 100) -> str:
    props = f'<w:spacing w:after="{after}"/>'
    run_props = ""
    if bold:
        run_props += "<w:b/>"
    if size:
        run_props += f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    rpr = f"<w:rPr>{run_props}</w:rPr>" if run_props else ""
    return (f"<w:p><w:pPr>{props}</w:pPr><w:r>{rpr}"
            f'<w:t xml:space="preserve">{_t(text)}</w:t></w:r></w:p>')


def _docx_table(rows: list[tuple[str, str]]) -> str:
    if not rows:
        return ""
    out = ['<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr>'
           '<w:tblGrid><w:gridCol w:w="3200"/><w:gridCol w:w="5600"/></w:tblGrid>']
    for label, value in rows:
        out.append(
            "<w:tr>"
            "<w:tc><w:tcPr><w:tcW w:w=\"3200\" w:type=\"dxa\"/></w:tcPr>"
            f"{_docx_par(str(label), bold=True, after=20)}</w:tc>"
            "<w:tc><w:tcPr><w:tcW w:w=\"5600\" w:type=\"dxa\"/></w:tcPr>"
            f"{_docx_par(str(value), after=20)}</w:tc>"
            "</w:tr>")
    out.append("</w:tbl>")
    out.append(_docx_par("", after=60))
    return "".join(out)


def to_docx(prof: dict) -> bytes:
    b = prof.get("birth") or {}
    name = b.get("name") or "Анкета"
    body: list[str] = [
        _docx_par(f"Портрет: {name}", bold=True, size=36, after=160),
        _docx_par(f"{b.get('date') or ''} · {b.get('time') or 'время не указано'} · "
                  f"{b.get('place') or ''}", after=240),
        _docx_par(str(prof.get("verdict") or ""), after=240),
    ]

    body.append(_docx_par("Черты и матрица", bold=True, size=28, after=120))
    body.append(_docx_table(_profile_lines(prof)))

    top = _top_professions(prof)
    if top:
        body.append(_docx_par("Подходящие профессии", bold=True, size=28, after=120))
        body.append(_docx_table([(n, f"{s} · {d}") for n, s, d in top]))

    body.append(_docx_par(
        "Сформировано Career Lab · kariernayalab.ru · "
        + datetime.now().strftime("%d.%m.%Y %H:%M"), after=0))

    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document {_NS}><w:body>'
        + "".join(body)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
          '<w:pgMar w:top="1134" w:right="850" w:bottom="1134" w:left="1134" '
          'w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
          "</w:body></w:document>")

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-'
        'package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>")

    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", document)
    return buf.getvalue()


# ----------------------------------------------------------------- Excel

def _cell(ref: str, value, bold: bool = False) -> str:
    style = ' s="1"' if bold else ""
    return (f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">'
            f"{_t(value)}</t></is></c>")


def _col(index: int) -> str:
    """1 -> A, 27 -> AA."""
    out = ""
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def to_xlsx(prof: dict) -> bytes:
    rows: list[tuple[str, str, str]] = []
    for label, value in _profile_lines(prof):
        section = "Профиль"
        if label.startswith("Тест:") or label.startswith("  "):
            section = "Тесты"
        elif label.startswith("Матрица"):
            section = "Матрица"
        elif label.startswith("Черта"):
            section = "Черты"
        rows.append((section, label.strip(), str(value)))
    for n, s, d in _top_professions(prof):
        rows.append(("Профессии", n, f"{s} · {d}"))

    sheet_rows: list[str] = []
    head = ["Раздел", "Показатель", "Значение"]
    sheet_rows.append(
        '<row r="1">'
        + "".join(_cell(f"{_col(i + 1)}1", v, bold=True)
                  for i, v in enumerate(head))
        + "</row>")
    for r, (a, b, c) in enumerate(rows, start=2):
        sheet_rows.append(
            f'<row r="{r}">'
            + _cell(f"A{r}", a) + _cell(f"B{r}", b) + _cell(f"C{r}", c)
            + "</row>")

    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<cols><col min="1" max="1" width="16" customWidth="1"/>'
        '<col min="2" max="2" width="46" customWidth="1"/>'
        '<col min="3" max="3" width="60" customWidth="1"/></cols>'
        "<sheetData>" + "".join(sheet_rows) + "</sheetData></worksheet>")

    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Профиль" sheetId="1" r:id="rId1"/></sheets></workbook>')

    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>")

    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
        '<cellXfs count="2"><xf xfId="0"/><xf xfId="0" fontId="1" applyFont="1"/></cellXfs>'
        "</styleSheet>")

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-'
        'package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>")

    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/styles.xml", styles)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


# ---------------------------------------------------------------- dispatch

def build(prof: dict, fmt: str) -> tuple[bytes, str, str] | None:
    """Собрать файл: (тело, расширение, mime). None — неизвестный формат."""
    fmt = (fmt or "").lower()
    if fmt in ("docx", "word", "doc"):
        return to_docx(prof), "docx", (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document")
    if fmt in ("xlsx", "excel", "xls"):
        return to_xlsx(prof), "xlsx", (
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet")
    return None


def safe_filename(name: str, ext: str) -> str:
    """Имя файла только из латиницы, цифр и дефисов.

    Русские буквы в заголовок Content-Disposition ставить нельзя: HTTP-заголовки
    передаются латиницей, и кириллица обрывает ответ на середине. Полное имя
    с кириллицей уходит отдельно, в filename* (RFC 5987).
    """
    keep = []
    for ch in (name or ""):
        if ch.isascii() and (ch.isalnum() or ch in "-_"):
            keep.append(ch)
        elif ch.isspace():
            keep.append("-")
    base = "".join(keep).strip("-_") or "profile"
    return f"careerlab-{base}.{ext}"


def content_disposition(name: str, ext: str) -> str:
    """Заголовок Content-Disposition: имя файла и латиницей, и по-русски.

    filename= — латиница, чтобы заголовок не сломался;
    filename*=UTF-8''… — то же имя кириллицей, его читают браузеры.
    """
    ascii_name = safe_filename(name, ext)
    utf8_name = quote(f"careerlab-{(name or 'профиль').strip()}.{ext}", safe="")
    return (f'attachment; filename="{ascii_name}"; '
            f"filename*=UTF-8''{utf8_name}")
