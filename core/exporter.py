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
import re
import struct
import zipfile
from datetime import datetime
from html import unescape
from pathlib import Path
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
    # labels[key] — словарь аркана ({"value", "name", "meaning"}). Раньше сюда
    # печатался он целиком: в файле было «7 — {'value': 7, 'name': ...}».
    for key, ru in (("center", "Центр"), ("comfort", "Комфорт"),
                    ("career", "Занятость"), ("money", "Деньги"),
                    ("karma", "Карма")):
        if key not in raw:
            continue
        lab = labels.get(key) or {}
        if isinstance(lab, dict):
            name_arc = lab.get("name") or ""
            meaning = lab.get("meaning") or ""
        else:
            name_arc, meaning = str(lab), ""
        value = f"{raw[key]} — {name_arc}" if name_arc else str(raw[key])
        if meaning:
            value += f" ({meaning})"
        rows.append(("Матрица: " + ru, value))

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


def _numbers_rows(prof: dict) -> tuple[list, list, list]:
    """Цифры профиля: 12 осей, матрица судьбы, шкалы тестов.

    Один источник для приложения полного портрета и для отдельного файла
    «Результаты тестов»: цифры не должны расходиться между файлами.
    """
    axes_rows = [(str(a.get("label") or a.get("axis") or ""),
                  f"{_num(a.get('mean'))} / 100")
                 for a in (prof.get("traits") or prof.get("traits_base")
                           or {}).get("axes", [])]
    mat = prof.get("matrix") or {}
    labels = mat.get("labels") or {}
    raw = mat.get("raw") or {}
    arc_rows = []
    for key, ru in (("center", "Центр"), ("comfort", "Комфорт"),
                    ("career", "Занятость"), ("money", "Деньги"),
                    ("karma", "Карма")):
        if key not in raw:
            continue
        lab = labels.get(key) or {}
        arc = lab.get("name") if isinstance(lab, dict) else str(lab)
        arc_rows.append((ru, f"{raw[key]} — {arc}" if arc else str(raw[key])))
    test_rows = []
    for key, res in (prof.get("tests") or {}).items():
        dec = (res or {}).get("decode") or {}
        title = str(dec.get("title") or key)
        for row in dec.get("rows") or []:
            test_rows.append((f"{title}: {row.get('name') or ''}",
                              _num(row.get("score")) + " %"))
    return axes_rows, arc_rows, test_rows


# ------------------------------------------------------------------ Word

# `wp`, `a`, `pic` нужны только для картинки в шапке: в них описаны
# привязка рисунка, его геометрия и сам изображение-блок.
_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
       'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
       'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')

# Логотип в шапке документа. Pillow в рантайме нет (правило проекта),
# поэтому в репозитории лежит готовый PNG — знак сайта, тот же, что в
# шапке страницы, — а его размеры читаются из заголовка IHDR. Путь от
# __file__: выгрузка обязана работать и из launchera, и из службы сервера.
_LOGO = Path(__file__).resolve().parent.parent / "web" / "img" / "logo-mark.png"
_LOGO_PART = "word/media/logo.png"
_LOGO_REL_ID = "rId2"
_LOGO_H_EMU = 504000          # высота 1.4 см; ширина — из пропорций файла
_EMU_PER_CM = 360000

# Дата записи zip. Без неё документ собирался бы каждым разом разным:
# zipfile кладёт время записи в заголовок, и правило «тот же профиль —
# тот же документ» ломалось бы из-за секунды.
_ZIP_DATE = (2026, 1, 1, 0, 0, 0)

# Палитра документа: тёмный текст, приглушённый серый, акцент сайта, зелёный
# «опоры» и цвет линий. Цвета читаются и на экране, и в печати.
_C_TEXT = "1F2937"
_C_MUTED = "6B7280"
_C_ACCENT = "0369A1"
_C_GREEN = "15803D"
_C_LINE = "CBD5E1"
_C_SHADE = "EFF6FF"
_C_CALL = "F0F9FF"

# Краткая выжимка: фиолетовый — фирменный цвет приложения (тема на сайте
# тёмная, здесь тот же акцент на белом). Плюс и минус различаются цветом:
# зелёный — сильные стороны, оранжевый — то, что забирает силы.
_C_BRAND = "6D5BD0"
_C_BRAND_SOFT = "F3F1FF"
_C_WARM = "C2410C"

_TAG_RE = re.compile(r"<(/?)(b|strong|span)([^>]*)>", re.IGNORECASE)

_MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня",
           "июля", "августа", "сентября", "октября", "ноября", "декабря")


def _ru_date(iso: str) -> str:
    """1991-04-11 -> 11 апреля 1991."""
    try:
        d = datetime.strptime(str(iso or ""), "%Y-%m-%d")
    except (TypeError, ValueError):
        return str(iso or "")
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"


def _cap(text: str) -> str:
    """Заглавная первая буква: тексты осей написаны как продолжение фразы."""
    text = str(text or "")
    return text[:1].upper() + text[1:] if text else text


def _doc_text(text: str, iso: str = "") -> str:
    """Текст портрета для бумаги: дата по-русски и без ссылок на интерфейс.

    В портрете на сайте есть фразы про элементы управления («в конце, под
    стрелкой»). В документе стрелки нет, поэтому такие места заменяются на
    название раздела — иначе читатель ищет на странице то, чего нет.
    """
    text = str(text or "")
    if iso:
        text = text.replace(str(iso), _ru_date(iso))
    return text.replace("в конце, под стрелкой",
                        "в разделе «Откуда данные»")


def _png_size(data: bytes) -> tuple[int, int]:
    """Размеры PNG из заголовка IHDR. Pillow в проекте нет, а размер
    нужен, чтобы ширина в EMU считалась по пропорциям файла, а не по
    зашитому числу, которое разъедется с логотипом при его замене."""
    if (len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n"
            and data[12:16] == b"IHDR"):
        w, h = struct.unpack(">II", data[16:24])
        if w and h:
            return int(w), int(h)
    return 0, 0


def _logo_bytes() -> bytes:
    """Логотип для документа. Нет файла — документа без картинки, а не
    сломанного: выгрузка важнее шапки."""
    try:
        return _LOGO.read_bytes()
    except OSError:
        return b""


def _drawing(data: bytes, doc_pr: int = 1, height_emu: int = 0) -> str:
    """Картинка, прибитая к абзацу (`wp:inline`).

    Порядок элементов внутри `wp:inline` задаёт схема OOXML, а не вкус:
    `wp:extent`, `wp:effectExtent`, `wp:docPr`, `wp:cNvGraphicFramePr`,
    `a:graphic`. `docPr id` обязан быть уникальным в документе — на нём
    Word опознаёт объект; здесь он один, поэтому id фиксирован.
    """
    w_px, h_px = _png_size(data)
    if not (w_px and h_px):
        return ""
    # В выжимке знак меньше: она держится на тексте, а шапка не должна
    # съедать строку, которая нужна качеству.
    cy = height_emu or _LOGO_H_EMU
    cx = round(cy * w_px / h_px)
    return (
        "<w:r><w:drawing>"
        f'<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        '<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:docPr id="{doc_pr}" name="Career Lab" descr="Логотип Career Lab"/>'
        '<wp:cNvGraphicFramePr>'
        '<a:graphicFrameLocks noChangeAspect="1"/>'
        '</wp:cNvGraphicFramePr>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/'
        'drawingml/2006/picture">'
        '<pic:pic>'
        '<pic:nvPicPr><pic:cNvPr id="0" name="logo.png"/>'
        '<pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{_LOGO_REL_ID}"/>'
        '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        '<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
        f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        '</pic:pic></a:graphicData></a:graphic>'
        '</wp:inline></w:drawing></w:r>')


def _zip_add(z: zipfile.ZipFile, name: str, data: bytes) -> None:
    """Запись в zip с фиксированным временем: см. `_ZIP_DATE`."""
    info = zipfile.ZipInfo(name, date_time=_ZIP_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o600 << 16
    z.writestr(info, data)


def _run(text: str, style: str = "", size: int = 20) -> str:
    """Один run Word: стиль — жирный, приглушённый, зелёный или обычный."""
    props = ""
    if style == "b":
        props += "<w:b/>"
    elif style == "m":
        props += f'<w:color w:val="{_C_MUTED}"/>'
    elif style == "g":
        props += f'<w:color w:val="{_C_GREEN}"/>'
    elif style == "a":
        props += f'<w:color w:val="{_C_ACCENT}"/>'
    elif style == "v":
        props += f'<w:color w:val="{_C_BRAND}"/>'
    elif style == "w":
        props += f'<w:color w:val="{_C_WARM}"/>'
    if size:
        props += f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    return (f"<w:r>{rpr}"
            f'<w:t xml:space="preserve">{_t(unescape(str(text)))}</w:t></w:r>')


def _runs(html_text: str) -> str:
    """HTML портрета -> runs Word.

    В тексте портрета встречаются <b> (жирный), <span class='ptScore'>
    (приглушённое число), <span class='ptHelp'> (зелёная опора) и
    <span class='muted'> (подсказка к шкале). На сайте они различаются
    цветом и позицией, здесь то же самое передается форматированием:

    - число берётся в скобки, иначе «…против них. 55 из 100 Что помогает…»
      читается как одна фраза;
    - «Что помогает» и «Вместо этого» начинают новую строку: это вывод
      из предыдущего предложения, а не его продолжение;
    - подсказки к шкалам отбрасываются: в предложении они повторяют
      то, что уже сказано словами.
    """
    text = str(html_text or "")
    out: list[str] = []
    bold = 0
    style = ""
    score = False
    skip = False
    pos = 0
    for m in _TAG_RE.finditer(text):
        chunk = text[pos:m.start()]
        closing, tag, attrs = m.group(1), m.group(2).lower(), m.group(3).lower()
        # Число берётся в скобки; лишний пробел перед ними убираем.
        if chunk and not closing and "ptscore" in attrs:
            chunk = chunk.rstrip()
        if chunk and not skip:
            out.append(_run(chunk, "b" if bold else style))
        if tag in ("b", "strong"):
            bold = max(0, bold - 1) if closing else bold + 1
        elif tag == "span":
            if closing:
                if score:
                    out.append(_run(")", "m"))
                    score = False
                if skip:
                    skip = False
                style = ""
            elif "ptscore" in attrs:
                style = "m"
                out.append(_run(" (", "m"))
                score = True
            elif "pthelp" in attrs:
                style = "g"
                out.append("<w:br/>")
            elif "muted" in attrs:
                # Пояснение к шкале теста. На сайте это подсказка рядом
                # с названием, а в документе она дублирует уже сказанное
                # («Общение даёт тебе энергию… (насколько ты заряжаешься)»).
                skip = True
            else:
                style = ""
        pos = m.end()
    tail = text[pos:]
    if tail and not skip:
        out.append(_run(tail, "b" if bold else style))
    return "".join(out)


def _p(inner: str, *, after: int = 90, before: int = 0, line: int = 280,
       rule: str = "", shade: str = "", indent: int = 0, hanging: int = 0,
       keep: bool = False) -> str:
    """Абзац с настраиваемым интервалом, линией, рамкой и фоном.

    Порядок элементов в pPr — по схеме OOXML (keepNext, pBdr, shd, spacing,
    ind): Word строго проверяет его и на другом порядке пишет «нечитаемое
    содержимое».
    """
    props: list[str] = []
    if keep:
        props.append("<w:keepNext/>")
    if rule:
        props.append(f'<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="6" '
                     f'w:color="{rule}"/></w:pBdr>')
    if shade:
        props.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{shade}"/>')
    props.append(f'<w:spacing w:before="{before}" w:after="{after}" '
                 f'w:line="{line}" w:lineRule="auto"/>')
    if indent or hanging:
        props.append(f'<w:ind w:left="{indent}" w:hanging="{hanging}"/>')
    return f"<w:p><w:pPr>{''.join(props)}</w:pPr>{inner}</w:p>"


def _h2(text: str) -> str:
    """Заголовок раздела: акцентный цвет, тонкая линия под ним."""
    return _p(_run(text.upper(), "a", 22), before=300, after=130,
              rule=_C_LINE, keep=True)


def _h3(text: str) -> str:
    return _p(_run(text, "b", 24), before=170, after=80, keep=True)


def _first_letter_up(text: str) -> str:
    """Поднять первую букву текста, пропустив ведущие теги и пробелы."""
    i, n = 0, len(text)
    while i < n and text[i] == "<":
        j = text.find(">", i)
        if j < 0:
            return text
        i = j + 1
    while i < n and text[i] in " \u00a0":
        i += 1
    if i >= n:
        return text
    return text[:i] + text[i].upper() + text[i + 1:]


def _body(html_text: str, *, muted: bool = False) -> str:
    # Тексты правил начинаются со строчной буквы («руководитель проекта,
    # продажи…») — в документе это выглядит как обрыв фразы.
    text = _first_letter_up(str(html_text or ""))
    return _p(_runs(text), after=110)


def _bullet(html_text: str) -> str:
    """Маркированный пункт с висячим отступом (без numbering.xml)."""
    return _p(_run("•  ", "a", 20) + _runs(html_text),
              indent=360, hanging=240, after=70)


def _tcell(text: str, width: int, bold: bool = False,
           shade: str = "", span: int = 0) -> str:
    """Ячейка таблицы. `span` — объединение ячеек (gridSpan): в схемах
    OOXML он идёт после tcW и до shd, поэтому порядок фиксирован."""
    shd = (f'<w:shd w:val="clear" w:color="auto" w:fill="{shade}"/>'
           if shade else "")
    grid = f'<w:gridSpan w:val="{span}"/>' if span > 1 else ""
    return (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{grid}{shd}</w:tcPr>'
            + _p(_run(str(text), "b" if bold else "", 19), after=20)
            + "</w:tc>")


def _table_sides() -> str:
    return "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" '
                   f'w:color="{_C_LINE}"/>'
                   for s in ("top", "left", "bottom", "right",
                             "insideH", "insideV"))


def _table(rows: list[tuple[str, str]],
           header: tuple[str, str] | None = None) -> str:
    """Двухколоночная таблица с рамками и заголовком на светлом фоне."""
    if not rows and not header:
        return ""
    out = ['<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
           f"<w:tblBorders>{_table_sides()}</w:tblBorders>"
           '<w:tblCellMar><w:top w:w="70" w:type="dxa"/>'
           '<w:bottom w:w="70" w:type="dxa"/>'
           '<w:left w:w="120" w:type="dxa"/><w:right w:w="120" w:type="dxa"/>'
           "</w:tblCellMar></w:tblPr>"
           '<w:tblGrid><w:gridCol w:w="3300"/><w:gridCol w:w="5500"/></w:tblGrid>']
    if header:
        out.append('<w:tr><w:trPr><w:tblHeader/></w:trPr>'
                   + _tcell(header[0], 3300, True, _C_SHADE)
                   + _tcell(header[1], 5500, True, _C_SHADE) + "</w:tr>")
    for label, value in rows:
        # Строка не должна разрываться между страницами: подпись без
        # значения читается как ошибка вёрстки.
        out.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>"
                   + _tcell(label, 3300) + _tcell(value, 5500) + "</w:tr>")
    out.append("</w:tbl>")
    out.append(_p("", after=60))
    return "".join(out)


def _bar_of(text: str, per: int = 5) -> str:
    """Полоса (█) из значения: один блок = 5 баллов, максимум 20.

    Цифры в файле читает специалист, а полоса даёт сравнить строки между
    собой с одного взгляда — то же, что полосы делают на сайте. В строке
    значение — первое число: «66 / 100» или «80 %».
    """
    m = re.search(r"\d+", str(text or ""))
    if not m:
        return ""
    return "█" * max(0, min(20, round(int(m.group()) / per)))


def _table_bars(rows: list[tuple[str, str, str, bool]],
                header: tuple[str, str, str] | None = None) -> str:
    """Трёхколоночная таблица: название, значение, полоса (█).

    Строка-группа (последний элемент True) — название теста: жирная и на
    светлом фоне, на всю ширину. Файл перечисляет шкалы всех тестов, и
    без группировки «Добросовестность» и «Исследователь» стояли бы в
    одном списке без объяснения, откуда каждая.
    """
    out = ['<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
           f"<w:tblBorders>{_table_sides()}</w:tblBorders>"
           '<w:tblCellMar><w:top w:w="70" w:type="dxa"/>'
           '<w:bottom w:w="70" w:type="dxa"/>'
           '<w:left w:w="120" w:type="dxa"/><w:right w:w="120" w:type="dxa"/>'
           "</w:tblCellMar></w:tblPr>"
           '<w:tblGrid><w:gridCol w:w="3300"/><w:gridCol w:w="1900"/>'
           '<w:gridCol w:w="4300"/></w:tblGrid>']
    if header:
        out.append('<w:tr><w:trPr><w:tblHeader/></w:trPr>'
                   + _tcell(header[0], 3300, True, _C_SHADE)
                   + _tcell(header[1], 1900, True, _C_SHADE)
                   + _tcell(header[2], 4300, True, _C_SHADE) + "</w:tr>")
    for label, value, bar, grp in rows:
        if grp:
            out.append('<w:tr><w:trPr><w:cantSplit/></w:trPr>'
                       + _tcell(label, 5200, True, _C_SHADE, span=2)
                       + _tcell("", 4300, False, _C_SHADE) + "</w:tr>")
        else:
            out.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>"
                       + _tcell(label, 3300) + _tcell(value, 1900)
                       + _tcell(bar, 4300) + "</w:tr>")
    out.append("</w:tbl>")
    out.append(_p("", after=60))
    return "".join(out)


# Группы портрета в порядке чтения: сначала человек, потом практика,
# и только в конце — метод. Так же расставлены вкладки на сайте.
_DOC_GROUPS = (
    ("self", "Кто ты"),
    ("energy", "Энергия и люди"),
    ("career", "Тесты и направления"),
    ("method", "Откуда данные"),
)


def to_docx(prof: dict) -> bytes:
    from core import portrait as portrait_mod
    from core import typology as typology_mod

    b = prof.get("birth") or {}
    name = b.get("name") or "Анкета"
    has_tests = bool(prof.get("tests"))
    # Документ собирается из тех же расчётов, что и вкладка «Портрет» на
    # сайте: один источник данных — одно и то же содержание.
    pt = portrait_mod.build(prof, with_tests=has_tests)
    ty = typology_mod.build(prof)

    conf = pt.get("confidence") or 0
    conf_word = ("источники согласны" if conf >= 70
                 else "есть расхождения" if conf >= 50
                 else "источники спорят")
    mode = "с тестами" if pt.get("mode") == "full" else "без тестов"

    body: list[str] = []
    logo = _logo_bytes()

    # --- шапка документа: сначала знак сайта, затем название и человек.
    # Логотип — не украшение: документ показывают психологу или родителям,
    # и по шапке видно, откуда он.
    if logo:
        body.append(_p(_drawing(logo), after=80))
    body.append(_p(_run("CAREER LAB · ПОРТРЕТ", "m", 16), after=90))
    body.append(_p(_run(name, "b", 44), after=70))
    sub = " · ".join(x for x in (
        _ru_date(b.get("date")), b.get("time") or "время не указано",
        b.get("place") or "") if x)
    body.append(_p(_run(sub, "m", 20), after=40))
    body.append(_p(_run(f"{mode} · {conf_word}", "m", 18),
                   after=200, rule=_C_LINE))

    # --- главная мысль и сводка
    body.append(_p(_runs(pt.get("headline") or ""), after=130))
    for p in pt.get("summary") or []:
        body.append(_body(_doc_text(p, b.get("date"))))

    # --- сильные стороны: якорь всего документа
    strengths = pt.get("strengths") or []
    if strengths:
        body.append(_h2("В чём ты силён"))
        for s in strengths:
            body.append(_p(
                _run(s.get("label") or "", "b", 21)
                + _run(f"   {s.get('value')} из 100", "m", 18),
                before=80, after=20, keep=True))
            body.append(_p(_runs(_cap(s.get("text") or "")) + _run("."),
                           after=110, indent=240))

    # --- разделы портрета по группам (метод — в самом конце)
    sections = pt.get("sections") or []
    for gid, glabel in _DOC_GROUPS:
        if gid == "method":
            continue
        # Сильные стороны уже напечатаны отдельным блоком выше.
        group_sections = [s for s in sections
                          if s.get("group") == gid and s.get("kind") != "strengths"]
        if not group_sections:
            continue
        body.append(_h2(glabel))
        for s in group_sections:
            body.append(_h3(s.get("title") or ""))
            for p in s.get("paragraphs") or []:
                body.append(_body(_doc_text(p, b.get("date"))))
            for bl in s.get("bullets") or []:
                body.append(_bullet(_doc_text(bl, b.get("date"))))

    # --- что попробовать: практический выход документа. Заголовок без
    # «на этой неделе»: список считается из анкеты и от недели не меняется.
    actions = pt.get("actions") or []
    if actions:
        body.append(_h2("Что попробовать"))
        body.append(_p(_run("Шаги собраны из твоего профиля — по осям, которые "
                            "сейчас выделяются сильнее всего. Не обязательно "
                            "всё сразу: выбери один пункт.",
                            "m", 19), shade=_C_CALL, after=80))
        for a in actions:
            body.append(_p(_run("•  ", "a", 20) + _runs(a),
                           indent=360, hanging=240, after=70, shade=_C_CALL))

    # --- темп и сила: вердикт и три ближайших типа
    if ty.get("rows"):
        body.append(_h2("Темп и сила"))
        body.append(_body(ty["verdict"].get("text") or ""))
        for r in ty["rows"][:3]:
            body.append(_p(
                _run(f"«{r.get('name')}»", "b", 20)
                + _run(f"   {r.get('score')}%", "m", 18),
                before=70, after=20, keep=True))
            body.append(_p(
                _runs(_cap(r.get("why") or ""))
                + _run("  ·  " + " · ".join((r.get("roles") or [])[:2]), "m", 18),
                after=90, indent=240))
        # Пять признаков, из которых собран тип: темп, сила, способность,
        # логика, давление. На сайте это полоски под карточками типов, на
        # бумаге — таблица: слово вместо числа читается быстрее.
        sig_rows = [(s.get("label") or "",
                     f"{s.get('word') or ''} · {_num(s.get('value'))}/100")
                    for s in (ty.get("signals") or [])]
        if sig_rows:
            body.append(_h3("Из чего это: пять признаков"))
            body.append(_table(sig_rows, header=("Признак", "Значение")))
        if ty.get("kid_notes"):
            n = ty["kid_notes"]
            body.append(_h3("Что делать прямо сейчас"))
            body.append(_body(n.get("now") or ""))
            if n.get("subjects"):
                body.append(_bullet("Предметы в помощь: "
                                    + ", ".join(n["subjects"])))
        body.append(_p(_run(ty.get("honest") or "", "m", 18),
                       before=60, after=120))

    # --- подходящие профессии
    top = _top_professions(prof)
    if top:
        body.append(_h2("Подходящие профессии"))
        body.append(_table([(n, f"{s} · {d}") for n, s, d in top],
                           header=("Профессия", "Совпадение · направление")))

    # --- матрица, небо и имя: те же короткие выводы, что во вкладке
    # «Профиль» (core/readings.py). Свой набор фраз здесь держать нельзя —
    # документ обязан говорить то же, что сайт.
    rd = prof.get("readings") or {}
    reading_texts = [str(rd.get(k) or "").strip()
                     for k in ("matrix", "sky", "name")]
    reading_texts = [t for t in reading_texts if t]
    if reading_texts:
        body.append(_h2("Матрица, небо и имя"))
        for text in reading_texts:
            body.append(_body(_doc_text(text, b.get("date"))))

    # --- откуда данные: метод, подробности и дисклеймер
    method_sections = [s for s in sections if s.get("group") == "method"]
    if method_sections or pt.get("details") or pt.get("disclaimer"):
        body.append(_h2("Откуда данные"))
        for s in method_sections:
            body.append(_h3(s.get("title") or ""))
            for p in s.get("paragraphs") or []:
                body.append(_body(_doc_text(p, b.get("date"))))
        if pt.get("details"):
            # Пункт — пара «заголовок + текст»: заголовок отдельным
            # подзаголовком, иначе на бумаге он сливается с абзацем.
            for d in pt["details"]:
                if not isinstance(d, dict):
                    continue
                body.append(_h3(str(d.get("title") or "")))
                body.append(_p(_runs(_doc_text(d.get("text") or "",
                                              b.get("date"))), after=90))
        if pt.get("disclaimer"):
            body.append(_p(_run(pt["disclaimer"], "m", 18),
                           shade=_C_CALL, after=140))

    # --- приложение: сами числа. Текст читает человек, а цифры нужны
    # специалисту, которому документ показывают: психологу, методисту.
    # Те же цифры уходят и в отдельный файл «Результаты тестов» — строит
    # их `_numbers_rows`, чтобы два файла не разошлись.
    axes_rows, arc_rows, test_rows = _numbers_rows(prof)
    if axes_rows or arc_rows or test_rows:
        body.append(_h2("Приложение: цифры профиля"))
        body.append(_p(_run(f"Согласованность слоёв — {_num(pt.get('confidence'))} из 100"
                            f" · режим: {mode}.", "m", 18), after=110))
        if axes_rows:
            body.append(_h3("12 осей профиля"))
            body.append(_table(axes_rows, header=("Ось", "Значение")))
        if arc_rows:
            body.append(_h3("Матрица судьбы"))
            body.append(_table(arc_rows, header=("Точка", "Число — аркан")))
        if test_rows:
            body.append(_h3("Тесты: шкалы"))
            body.append(_table(test_rows, header=("Тест и шкала", "Результат")))

    body.append(_p(
        _run("Сформировано Career Lab · kariernayalab.ru · "
             + datetime.now().strftime("%d.%m.%Y %H:%M"), "m", 16),
        before=200, after=0))

    footer = _footer_xml(name, page=True)
    return _pack(body, footer, logo,
                 margins='w:top="1134" w:right="850" w:bottom="1134" '
                         'w:left="1134" ')


def _footer_xml(name: str, page: bool = True) -> str:
    """Колонтитул. В полном документе номер страницы нужен (документ длинный),
    в выжимке он не нужен: одна страница, и «страница 1 из 1» только шумит."""
    num = ('<w:fldSimple w:instr=" PAGE "><w:r><w:rPr>'
           '<w:sz w:val="15"/><w:color w:val="' + _C_MUTED + '"/></w:rPr>'
           '<w:t>1</w:t></w:r></w:fldSimple>' if page else "")
    sep = _run("  ·  ", "m", 15) if page else ""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:ftr {_NS}><w:p><w:pPr><w:jc w:val="center"/>'
        '<w:spacing w:before="0" w:after="0"/></w:pPr>'
        + _run(f"{name} · Career Lab · kariernayalab.ru", "m", 15)
        + sep + num
        + "</w:p></w:ftr>")


def _pack(body: list, footer: str, logo: bytes, margins: str) -> bytes:
    """Собрать .docx из готовых абзацев, колонтитула и логотипа.

    Обвязка OOXML одинакова для полного портрета и для краткой выжимки,
    поэтому живёт здесь: разойтись версий пакета друг с другом нельзя.
    """
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document {_NS}><w:body>'
        + "".join(body)
        # footerReference обязан идти первым в sectPr — так требует схема.
        + '<w:sectPr><w:footerReference w:type="default" r:id="rId1"/>'
          '<w:pgSz w:w="11906" w:h="16838"/>'
          f'<w:pgMar {margins}'
          'w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
          "</w:body></w:document>")

    # Пункт про png появляется только если картинка действительно внутри:
    # Default Extension без файла — это тоже ошибка пакета, Word
    # сообщает о «повреждённом» документе.
    png_default = (
        '<Default Extension="png" ContentType="image/png"/>' if logo else "")

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-'
        'package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        + png_default
        + '<Override PartName="/word/document.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/footer1.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
        "</Types>")

    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>")

    # Связь на картинку объявляется только вместе с файлом: r:embed в
    # document.xml ссылается на rId2, и его отсутствие Word не прощает.
    logo_rel = (
        f'<Relationship Id="{_LOGO_REL_ID}" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/image" Target="media/logo.png"/>'
        if logo else "")

    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
        + logo_rel
        + "</Relationships>")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        _zip_add(z, "[Content_Types].xml", content_types)
        _zip_add(z, "_rels/.rels", rels)
        _zip_add(z, "word/document.xml", document)
        _zip_add(z, "word/_rels/document.xml.rels", doc_rels)
        _zip_add(z, "word/footer1.xml", footer)
        if logo:
            _zip_add(z, _LOGO_PART, logo)
    return buf.getvalue()


# ------------------------------------------------------- Word: выжимка

_LOGO_H_EMU_BRIEF = 288000    # знак в выжимке: 0.8 см вместо 1.4

# Сколько строк каждого блока попадает на страницу. Полный портрет может
# быть длинным, выжимка — нет: как только блок перестаёт влезать, страница
# перестаёт быть одной, и документ теряет смысл.
_BRIEF_STRENGTHS = 4
_BRIEF_RISKS = 3
_BRIEF_PROF = 5
_BRIEF_ACTIONS = 3


def _brief_headline(text: str, name: str) -> str:
    """Заголовок портрета без имени: в выжимке имя уже стоит в шапке.

    `portrait.build` печатает «Валерий: главное в профиле — …». Дублировать
    имя через строку после шапки нельзя — это повтор, а не акцент.
    """
    t = str(text or "").strip()
    if name and t.startswith(name + ":"):
        t = t[len(name) + 1:].lstrip()
    return _first_letter_up(t)


def _run_c(text: str, color: str, size: int = 19, bold: bool = False) -> str:
    """Run с явным цветом: в выжимке цвет несёт роль блока, а не только вид."""
    props = (f'<w:color w:val="{color}"/>'
             f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    if bold:
        props = "<w:b/>" + props
    return (f"<w:r><w:rPr>{props}</w:rPr>"
            f'<w:t xml:space="preserve">{_t(unescape(str(text)))}</w:t></w:r>')


def _brief_block(title: str, color: str) -> str:
    """Заголовок блока выжимки: цветная полоса слева и текст тем же цветом.

    Цвет несёт смысл: фиолетовый — нейтральные блоки, зелёный — сильные
    стороны, оранжевый — то, что забирает силы. На сайте те же роли играют
    `.ptScore`, `.ptHelp` и метки, поэтому палитра намеренно из приложения.
    """
    return (
        '<w:p><w:pPr>'
        f'<w:pBdr><w:left w:val="single" w:sz="18" w:space="8" '
        f'w:color="{color}"/></w:pBdr>'
        f'<w:shd w:val="clear" w:color="auto" w:fill="{_C_BRAND_SOFT}"/>'
        '<w:spacing w:before="150" w:after="70" w:line="240" '
        'w:lineRule="auto"/><w:ind w:left="90"/>'
        '<w:keepNext/>'
        '</w:pPr>'
        + _run_c(title.upper(), color, 19, bold=True)
        + "</w:p>")


def _brief_line(label: str, value, text: str) -> str:
    """Строка качества: «Лидерство и воля · 66 из 100» и текст под ней.

    Число выводится рядом с названием, а не в конце фразы: человек читает
    список сканирующим взглядом и ищет сначала название.
    """
    out = [
        _p(_run(f"{label}  ", "b", 20)
           + _run(f"· {value} из 100", "m", 17),
           before=60, after=10, line=240, keep=True),
    ]
    if text:
        out.append(_p(_run(_cap(text) + ".", "", 19), after=40, line=240,
                      indent=200))
    return "".join(out)


def to_brief(prof: dict) -> bytes:
    """Краткая выжимка: человек и его качества на одной странице.

    Полный портрет (`to_docx`) — для того, кто читает подробно. Здесь другое
    назначение: одну страницу, которую можно распечатать и держать перед
    собой. Поэтому внутри только качества (плюс и минус), темп, пять
    направлений и один шаг; метод, разбор расхождений и приложение с числами
    остались в полном документе.

    Данные — те же расчёты, что и на вкладке «Портрет»: свой набор фраз
    здесь держать нельзя, иначе выгрузка разойдётся с сайтом. Белый фон —
    это фон листа Word; «в стиле приложения» здесь означает палитру и
    порядок блоков, а не тёмную тему.
    """
    from core import portrait as portrait_mod
    from core import steps as steps_mod
    from core import typology as typology_mod

    b = prof.get("birth") or {}
    name = b.get("name") or "Анкета"
    has_tests = bool(prof.get("tests"))
    pt = portrait_mod.build(prof, with_tests=has_tests)
    ty = typology_mod.build(prof)

    conf = pt.get("confidence") or 0
    conf_word = ("разные источники о тебе почти не спорят" if conf >= 70
                 else "в источниках есть расхождения" if conf >= 50
                 else "источники о тебе говорят по-разному")

    body: list[str] = []
    logo = _logo_bytes()

    # --- шапка: знак, название, человек
    if logo:
        body.append(_p(_drawing(logo, height_emu=_LOGO_H_EMU_BRIEF), after=40))
    body.append(_p(_run("CAREER LAB · КРАТКАЯ ВЫПИСКА", "v", 17), after=60))
    body.append(_p(_run(name, "b", 40), after=40, line=260))
    sub = " · ".join(x for x in (
        _ru_date(b.get("date")),
        b.get("place") or "",
        "с тестами" if has_tests else "без тестов") if x)
    body.append(_p(_run(sub, "m", 18), after=60, rule=_C_LINE))

    # --- главное: один абзац, который отвечает на «и что это значит».
    # Согласованность в headline уже сказана («Разные источники о тебе
    # почти не спорят»), поэтому отдельной строкой её не повторяем —
    # только если в headline её нет.
    headline = _brief_headline(pt.get("headline") or "", name)
    body.append(_p(_runs(headline), after=30, line=250))
    if "источник" not in headline.lower():
        body.append(_p(_run(_first_letter_up(conf_word) + ".", "m", 18),
                       after=60))

    # --- сильные стороны: что работает
    strengths = (pt.get("strengths") or [])[:_BRIEF_STRENGTHS]
    if strengths:
        body.append(_brief_block("Сильные стороны", _C_GREEN))
        for s in strengths:
            body.append(_brief_line(s.get("label") or "", s.get("value"),
                                    s.get("text") or ""))

    # --- что забирает силы: минус и сразу опора. Минус без опоры
    # демотивирует, поэтому «что помогает» печатается под каждым пунктом.
    risks = (pt.get("risks") or [])[:_BRIEF_RISKS]
    if risks:
        body.append(_brief_block("Что забирает силы", _C_WARM))
        for r in risks:
            body.append(_brief_line(r.get("label") or "", r.get("value"),
                                    r.get("text") or ""))
            help_text = portrait_mod.REST_TEXT.get(r.get("axis") or "", "")
            if help_text:
                body.append(_p(
                    _run("Что помогает: ", "g", 18)
                    + _run(_cap(help_text) + ".", "g", 18),
                    after=40, line=240, indent=200))

    # --- темп и сила: вердикт, три ближайших типа и пять признаков. Это
    # тот блок, который человек хочет видеть в выжимке: он отвечает на
    # «какой у тебя темп, что тебе подходит, из чего ты сделан».
    if ty.get("rows"):
        body.append(_brief_block("Темп и сила", _C_BRAND))
        verdict = (ty.get("verdict") or {}).get("text") or ""
        if verdict:
            body.append(_p(_runs(_doc_text(verdict, b.get("date"))),
                           after=40, line=240))
        # Три типа одной строкой: вердикт уже назвал два из них, здесь —
        # полный список с процентами.
        types_line = " · ".join(f"«{r.get('name')}» {r.get('score')}%"
                                for r in ty["rows"][:3])
        body.append(_p(_run(types_line + ".", "m", 17),
                       after=30, line=240, indent=120))
        # Пять признаков одной строкой: короткое слово вместо числа.
        sig_words = [f"{s.get('label')} — {s.get('word')}"
                     for s in (ty.get("signals") or [])]
        if sig_words:
            body.append(_p(_run("Пять признаков: ", "m", 16)
                           + _run(", ".join(sig_words) + ".", "", 16),
                           after=40, line=240, indent=120))

    # --- направления: пять профессий вместо сорока. Список нужен как
    # точка старта, а не как каталог: каталог живёт на сайте.
    top = _top_professions(prof, _BRIEF_PROF)
    if top:
        body.append(_brief_block("Куда смотреть", _C_BRAND))
        body.append(_p(_run(
            " · ".join(f"{n} ({s})" for n, s, _d in top) + ".", "", 19),
            after=40, line=250))

    # --- с чего начать: одно действие. Три — это уже не «первый».
    step = steps_mod.build(prof)
    actions = (step or {}).get("steps") or []
    if actions:
        first = _first_letter_up(str(actions[0])).rstrip()
        body.append(_brief_block("С чего начать", _C_BRAND))
        body.append(_p(_run(first if first.endswith(".") else first + ".",
                            "", 19), after=30, line=250))
    else:
        acts = pt.get("actions") or []
        if acts:
            body.append(_brief_block("С чего начать", _C_BRAND))
            body.append(_p(_runs(str(acts[0])), after=30, line=250))

    # --- дисклеймер одной строкой: он короткий по замыслу
    if pt.get("disclaimer"):
        body.append(_p(_run(pt["disclaimer"], "m", 16), before=140, after=0,
                       line=240))

    return _pack(body, _footer_xml(name, page=False), logo,
                 margins='w:top="680" w:right="850" w:bottom="560" '
                         'w:left="850" ')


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
    # Практический выход: те же действия на неделю, что и в Word-версии.
    try:
        from core import portrait as portrait_mod
        pt = portrait_mod.build(prof, with_tests=bool(prof.get("tests")))
        for i, action in enumerate(pt.get("actions") or [], 1):
            rows.append(("Советы", f"Действие {i}", str(action)))
    except Exception:
        pass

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
        _zip_add(z, "[Content_Types].xml", content_types)
        _zip_add(z, "_rels/.rels", rels)
        _zip_add(z, "xl/workbook.xml", workbook)
        _zip_add(z, "xl/_rels/workbook.xml.rels", wb_rels)
        _zip_add(z, "xl/styles.xml", styles)
        _zip_add(z, "xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


# --------------------------------------------------- Word: результаты тестов

def to_tests(prof: dict) -> bytes:
    """Отдельный файл: сами цифры профиля — 12 осей, матрица, шкалы тестов.

    Выжимка (`to_brief`) и полный портрет (`to_docx`) — про человека:
    качества, темп, первый шаг. Числа нужны специалисту (психологу,
    методисту), которому документ показывают, и в выжимку их несут.
    Этот файл — только цифры, без разбора: всё, что печаталось в
    приложении полного портрета под «Приложение: цифры профиля», но
    отдельным файлом, чтобы выжимка осталась одной страницей.

    Цифры строит `_numbers_rows` — тот же код, что и у приложения полного
    портрета, поэтому два файла не разойдутся. У значений — полосы (█):
    один блок = 5 баллов, так строки сравниваются с одного взгляда.
    Шкалы сгруппированы по тестам: название теста — отдельная строка.
    """
    b = prof.get("birth") or {}
    name = b.get("name") or "Анкета"
    axes_rows, arc_rows, test_rows = _numbers_rows(prof)
    has_tests = bool(prof.get("tests"))

    body: list[str] = []
    logo = _logo_bytes()

    if logo:
        body.append(_p(_drawing(logo, height_emu=_LOGO_H_EMU_BRIEF), after=40))
    body.append(_p(_run("CAREER LAB · РЕЗУЛЬТАТЫ ТЕСТОВ", "m", 17), after=60))
    body.append(_p(_run(name, "b", 40), after=40, line=260))
    sub = " · ".join(x for x in (
        _ru_date(b.get("date")), b.get("place") or "",
        "с тестами" if has_tests else "без тестов") if x)
    body.append(_p(_run(sub, "m", 18), after=60, rule=_C_LINE))
    body.append(_p(_run(
        "Только цифры, без разбора: их показывают специалисту, которому "
        "нужны сами оценки. Разбор — в портрете.", "m", 17), after=140))

    if axes_rows:
        body.append(_h2("12 осей профиля"))
        body.append(_table_bars(
            [(label, value, _bar_of(value), False)
             for label, value in axes_rows],
            header=("Ось", "Значение", "Шкала")))
    if arc_rows:
        body.append(_h2("Матрица судьбы"))
        body.append(_table(arc_rows, header=("Точка", "Число — аркан")))
    if test_rows:
        body.append(_h2("Шкалы тестов"))
        # Строки `_numbers_rows` — «Название теста: шкала»; название
        # теста становится строкой-группой, шкала уходит под него.
        scale_rows: list[tuple[str, str, str, bool]] = []
        current = None
        for label, value in test_rows:
            title, _, scale = label.partition(": ")
            if title != current:
                current = title
                scale_rows.append((title, "", "", True))
            scale_rows.append((scale or title, value, _bar_of(value), False))
        body.append(_table_bars(scale_rows,
                                header=("Тест и шкала", "Результат", "Шкала")))
    else:
        body.append(_p(_run("Тесты ещё не пройдены — шкал нет. Пройди тесты, "
                            "и файл дополнится.", "m", 18), after=120))
    if not (axes_rows or arc_rows or test_rows):
        body.append(_p(_run("Данных для цифр пока нет: заполни анкету и "
                            "пройди тесты.", "m", 19), after=120))

    # Подписи со временем здесь нет (в отличие от полного портрета): файл
    # остаётся детерминированным — тот же профиль, тот же документ.
    return _pack(body, _footer_xml(name, page=True), logo,
                 margins='w:top="850" w:right="850" w:bottom="850" '
                         'w:left="850" ')


# ---------------------------------------------------------------- dispatch

def build(prof: dict, fmt: str) -> tuple[bytes, str, str] | None:
    """Собрать файл: (тело, расширение, mime). None — неизвестный формат."""
    fmt = (fmt or "").lower()
    if fmt in ("brief", "brief.docx"):
        # Выжимка на одну страницу: тот же Word, но только качества,
        # темп, направления и один шаг.
        return to_brief(prof), "docx", (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document")
    if fmt in ("docx", "word", "doc"):
        return to_docx(prof), "docx", (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document")
    if fmt in ("tests", "tests.docx"):
        # Отдельный файл с цифрами: 12 осей, матрица, шкалы тестов.
        # Выжимка и полный портрет — про человека, этот — про числа.
        return to_tests(prof), "docx", (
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
