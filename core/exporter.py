"""Выгрузка анкеты: Word, Excel и страницы печати — без сторонних библиотек.

JSON понимает программист, а не родитель, который хочет показать разбор
школьному психологу или распечатать. Поэтому выгрузка — это файл, который
открывается двойным щелчком: страница для печати и таблица Excel.

Все три выгрузки о человеке — HTML-страницы печати (портрет на одной
странице, полный портрет и результаты тестов). Утверждённый владельцем
макет (гладкие цветные полосы и две колонки) в Word воспроизводится
только таблицами с залитыми ячейками, а полосы из символов выходили
ступенчатыми блоками — владелец увидел это и попросил HTML. Страница
самодостаточна: стили и знак внутри файла, открывается в любом браузере
и печатается через Ctrl+P.

Excel остаётся ZIP с XML внутри, а zipfile входит в стандартную
библиотеку. Поэтому здесь нет ни python-docx, ни openpyxl: проект
принципиально живёт без зависимостей.

JSON-выгрузка остаётся отдельным форматом: она нужна для переноса анкеты
на другое устройство (импорт), и её формат трогать нельзя.
"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime
from html import escape as _html_escape
from html import unescape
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


# ------------------------------------------------------------- текст и даты

# Дата записи zip. Без неё файл собирался бы каждым разом разным: zipfile
# кладёт время записи в заголовок, и правило «тот же профиль — тот же
# файл» ломалось бы из-за секунды.
_ZIP_DATE = (2026, 1, 1, 0, 0, 0)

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


def _zip_add(z: zipfile.ZipFile, name: str, data: bytes) -> None:
    """Запись в zip с фиксированным временем: см. `_ZIP_DATE`."""
    info = zipfile.ZipInfo(name, date_time=_ZIP_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o600 << 16
    z.writestr(info, data)


# Группы портрета в порядке чтения: сначала человек, потом практика,
# и только в конце — метод. Так же расставлены вкладки на сайте.
_DOC_GROUPS = (
    ("self", "Кто ты"),
    ("energy", "Энергия и люди"),
    ("career", "Тесты и направления"),
    ("method", "Откуда данные"),
)


# ------------------------------------------------- HTML: страницы печати A4
#
# Утверждённый владельцем макет выгрузок (прототипы: data/_tmp/
# print-portrait.html и print-tests.html) — это страницы печати: гладкие
# цветные полосы, две колонки, шапка со знаком слева и именем справа. В
# Word тот же макет делается только таблицами с залитыми ячейками, а
# полосы из символов (█) рендерятся ступенчатыми блоками — владелец
# увидел это на скриншоте и попросил HTML. Поэтому все выгрузки, кроме
# Excel, — HTML: файл самодостаточен (стили и знак внутри), открывается в
# любом браузере и печатается через Ctrl+P (поля браузер берёт из @page,
# а print-color-adjust печатает фон без галочки «фоновые изображения»).
#
# Стили разделены на общую базу и две обёртки: одностраничные выгрузки
# держат всё в .page фиксированной высоты с нулевым полем, а полный
# портрет течёт потоком и режется браузером на листы сам — ему нужны
# обычные поля страницы и стили длинного документа (заголовки, списки,
# таблицы).

_HTML_BASE_CSS = """\
  * { box-sizing: border-box; }
  html, body { margin: 0; background: #e8ebf2; color: #1c2333;
    font: 13px/1.45 "Segoe UI", system-ui, -apple-system, sans-serif;
    -webkit-print-color-adjust: exact; print-color-adjust: exact; }

  .head { display: flex; align-items: center; gap: 14px;
    border-bottom: 2px solid #1c2333; padding-bottom: 10px; }
  .badge { width: 54px; height: 54px; border-radius: 13px; overflow: hidden;
    flex: none; }
  .kicker { font-size: 10px; letter-spacing: .2em; color: #6b7590;
    text-transform: uppercase; font-weight: 700; }
  .who { margin-left: auto; text-align: right; }
  .who .name { font-size: 19px; font-weight: 800; }

  .cols { display: flex; gap: 24px; margin-top: 14px; flex: 1; }
  .colL { width: 45%; flex: none; }
  .colR { flex: 1; min-width: 0; }

  .sec { margin-bottom: 12px; }
  .secT { font-size: 10.5px; font-weight: 800; letter-spacing: .09em;
    text-transform: uppercase; display: flex; align-items: center; gap: 8px;
    margin: 0 0 7px; }
  .secT::after { content: ""; height: 1px; background: #e2e7f1; flex: 1; }

  .strength { border: 1px solid #e2e7f1; border-left: 3px solid #17804d;
    border-radius: 8px; padding: 7px 10px; margin-bottom: 7px;
    background: #f6f8fc; }
  .strength .t { font-weight: 700; font-size: 12.5px; }
  .strength .sc { color: #17804d; font-weight: 800; font-size: 11.5px; }
  .strength p { margin: 3px 0 0; font-size: 11px; color: #333d52; }

  .txt { margin: 0 0 8px; font-size: 11.5px; color: #333d52; }
  .txt.warm { border-left: 3px solid #b4530a; padding-left: 9px; }
  .txt.help { color: #17804d; margin: -4px 0 8px 12px; font-size: 11px; }
  .txt b { color: #1c2333; }

  /* Число шкалы и опора «что помогает» приходят из портрета тегами:
     без оформления число липнет к последнему слову и читается как его
     часть, а опора слипается с абзацем. Классы в базе — чтобы обе
     выгрузки подавали текст одинаково. */
  .num { color: #6b7590; font-weight: 700; }
  .help { display: block; margin-top: 2px; color: #17804d; font-size: 11px; }

  .row { display: grid; grid-template-columns: 1fr 50px 116px;
    align-items: center; gap: 8px; padding: 2.5px 0; }
  .row .n { font-size: 11.5px; color: #333d52; }
  .row .v { font-size: 11.5px; font-weight: 800; text-align: right; }
  .bar { height: 6px; border-radius: 4px; background: #edf0f8;
    overflow: hidden; }
  .bar i { display: block; height: 100%; border-radius: 4px;
    background: linear-gradient(90deg, #5b5bd6, #2fa8e0); }

  .axes { display: grid; grid-template-columns: 1fr 1fr; gap: 0 18px; }
  .axes .row { grid-template-columns: 1fr 34px 66px; }
  .axes .row .n { font-size: 10.5px; }

  .types { display: flex; gap: 8px; }
  .type { flex: 1; border: 1px solid #e2e7f1; border-radius: 10px;
    padding: 7px 9px; background: #f6f8fc; }
  .type .t { font-size: 12px; font-weight: 800; }
  .type .pc { color: #5b5bd6; font-weight: 800; font-size: 12px; }
  .type small { display: block; color: #6b7590; font-size: 9.5px;
    line-height: 1.35; margin-top: 2px; }

  /* Шкалы — в две колонки, иначе десятки строк не умещаются на страницу */
  .scales { columns: 2; column-gap: 22px; column-fill: auto; }
  .g { break-inside: avoid; }
  .gT { font-size: 9.5px; font-weight: 800; color: #5b5bd6;
    letter-spacing: .07em; text-transform: uppercase; margin: 7px 0 2px; }
  .g:first-child .gT { margin-top: 0; }
  .scales .row { grid-template-columns: 1fr 44px 96px; gap: 7px;
    padding: 1.5px 0; }
  .scales .row .n { font-size: 11px; }
  .scales .row .v { font-size: 11px; }

  .foot { margin-top: auto; padding-top: 8px; border-top: 1px solid #e2e7f1;
    font-size: 9.5px; color: #6b7590; display: flex;
    justify-content: space-between; }
"""

# Одностраничные выгрузки: лист задан вручную (210×297 мм, поле «Нет»),
# поэтому контент держится во flex-колонке и подвал прижат к низу.
_HTML_CSS = """\
  @page { size: A4; margin: 0; }
  .page { width: 210mm; min-height: 296mm; margin: 14px auto 30px;
    background: #fff; padding: 12mm 13mm 10mm; display: flex;
    flex-direction: column; box-shadow: 0 4px 24px rgba(10,15,28,.18); }
  @media print {
    html, body { background: #fff; }
    .page { margin: 0; box-shadow: none; }
  }
""" + _HTML_BASE_CSS

# Полный портрет: длинный документ. Поля ставит браузер (@page), а не
# паддинг .page — иначе на печати они удвоились бы. Блоки просят не
# разрывать себя между листами: заголовок раздела без своего текста
# читается как обрыв вёрстки.
_FULL_CSS = """\
  @page { size: A4; margin: 15mm 14mm 13mm; }
  .page { width: 210mm; margin: 14px auto 30px; background: #fff;
    padding: 15mm 14mm 13mm; box-shadow: 0 4px 24px rgba(10,15,28,.18); }
  @media print {
    html, body { background: #fff; }
    .page { margin: 0; box-shadow: none; padding: 0; }
  }

  .sub { margin: 7px 0 0; font-size: 11px; color: #6b7590; }
  .lead { margin: 15px 0 9px; font-size: 15px; font-weight: 700;
    line-height: 1.4; }
  .h3 { font-size: 12.5px; font-weight: 800; margin: 13px 0 5px;
    break-after: avoid; }
  .p { margin: 0 0 7px; font-size: 11.5px; line-height: 1.5; color: #333d52; }
  .p b { color: #1c2333; }
  .list { margin: 0 0 8px; padding-left: 17px; font-size: 11.5px;
    line-height: 1.5; color: #333d52; }
  .list li { margin-bottom: 3px; }
  .note { font-size: 11px; color: #6b7590; margin: 0 0 8px; }

  .call { border: 1px solid #dfe4f0; border-radius: 10px; background: #f6f8fc;
    padding: 9px 11px; margin: 0 0 11px; break-inside: avoid; }
  .call ul { margin: 0; padding-left: 17px; font-size: 11.5px;
    line-height: 1.5; color: #333d52; }
  .call li { margin-bottom: 3px; }

  .tbl { width: 100%; border-collapse: collapse; margin: 0 0 11px;
    font-size: 11.5px; }
  .tbl th { text-align: left; font-size: 9.5px; letter-spacing: .07em;
    text-transform: uppercase; color: #6b7590; background: #f6f8fc;
    border-bottom: 1px solid #e2e7f1; padding: 5px 8px; }
  .tbl td { border-bottom: 1px solid #eef1f7; padding: 5px 8px;
    color: #333d52; vertical-align: top; }
  .tbl td.pc { white-space: nowrap; text-align: right; font-weight: 700;
    color: #5b5bd6; width: 1%; }
  .tbl tr { break-inside: avoid; }

  .strength, .type, .g { break-inside: avoid; }
  .secT { break-after: avoid; }
  .foot { margin-top: 16px; }
""" + _HTML_BASE_CSS

# Знак сайта в шапке — тот же, что на витрине, но встроенный SVG: файл
# выгрузки самодостаточен и открывается без интернета и рядом файлов.
_BADGE_SVG = (
    '<svg width="54" height="54" viewBox="0 0 64 64" aria-label="Career Lab">'
    '<rect width="64" height="64" rx="14" fill="#0a0f1c"/>'
    '<g transform="rotate(-16 32 32)">'
    '<ellipse cx="32" cy="32" rx="25" ry="12" fill="none" stroke="#d9a441" '
    'stroke-width="1.5" opacity=".95"/>'
    '<ellipse cx="32" cy="32" rx="16" ry="7.5" fill="none" stroke="#d9a441" '
    'stroke-width="1.1" opacity=".6"/></g>'
    '<circle cx="32" cy="32" r="8" fill="#ffd479" opacity=".22"/>'
    '<circle cx="32" cy="32" r="4.2" fill="#ffe3a3"/>'
    '<circle cx="13.5" cy="41.5" r="3.6" fill="#d9a441"/>'
    '<ellipse cx="13.5" cy="41.5" rx="6.4" ry="1.9" fill="none" '
    'stroke="#ffd479" stroke-width="1" transform="rotate(-14 13.5 41.5)"/>'
    '<circle cx="51" cy="21" r="2.3" fill="#38bdf8"/>'
    '<circle cx="47" cy="45" r="1.6" fill="#8ba0c0"/>'
    '<circle cx="21" cy="15" r="1.4" fill="#8ba0c0"/>'
    '<circle cx="55" cy="34" r="1.1" fill="#8ba0c0"/></svg>')

_HTML_FOOT = ("Career Lab · kariernayalab.ru — числа описывают человека, "
              "а не ставят диагноз")


def _he(text) -> str:
    """Текст, безопасный внутри HTML."""
    return _html_escape(str(text if text is not None else ""))


def _num_of(value) -> str:
    """Первое число из значения: «66 / 100» -> «66», «80 %» -> «80»."""
    m = re.search(r"\d+", str(value or ""))
    return m.group() if m else ""


def _html_text(html_text: str) -> str:
    """HTML портрета -> HTML страницы печати.

    <b> остаётся <b>; подсказки к шкалам (span.muted) отбрасываются вместе
    с содержимым — числа уже стоят рядом со шкалами. Остальные span
    оформляются: число шкалы (span.ptScore) берётся в скобки и приглушается,
    опора «что помогает» (span.ptHelp) уходит с новой строки зелёным —
    иначе «…и это не осторожность. 52 из 100 Что помогает: знать…» читается
    как одна фраза. Сущности раскрываются и экранируются заново, иначе
    текст удваивает escape.
    """
    text = str(html_text or "")
    out: list[str] = []
    bold = 0
    skip = False
    score = False
    help_open = False
    pos = 0
    for m in _TAG_RE.finditer(text):
        chunk = text[pos:m.start()]
        closing, tag, attrs = m.group(1), m.group(2).lower(), m.group(3).lower()
        if chunk and not skip:
            out.append(_html_escape(unescape(chunk)))
        if tag in ("b", "strong"):
            if not skip:
                if closing:
                    if bold:
                        bold -= 1
                        out.append("</b>")
                else:
                    bold += 1
                    out.append("<b>")
        elif tag == "span":
            if closing:
                if score:
                    out.append(")</span>")
                    score = False
                if help_open:
                    out.append("</span>")
                    help_open = False
                skip = False
            elif "muted" in attrs:
                skip = True
            elif "ptscore" in attrs:
                score = True
                out.append('<span class="num"> (')
            elif "pthelp" in attrs:
                help_open = True
                out.append('<span class="help">')
        pos = m.end()
    if text[pos:] and not skip:
        out.append(_html_escape(unescape(text[pos:])))
    return "".join(out)


def _scale_row(label: str, value, suffix: str = "") -> str:
    """Строка шкалы: название, число и гладкая CSS-полоса.

    Полоса — залитый блок шириной в процент, а не строка из символов:
    в Word символьная полоса выходила ступенчатой, на странице она гладкая
    (утверждённый прототип — именно такой).
    """
    num = _num_of(value)
    pct = max(0, min(100, int(num))) if num else 0
    return (f'<div class="row"><span class="n">{_he(label)}</span>'
            f'<span class="v">{_he(num)}{_he(suffix)}</span>'
            f'<span class="bar"><i style="width:{pct}%"></i></span></div>')


def _html_page(title: str, kicker: str, name: str, body: str,
               css: str = "", sub: str = "", pages: str = "Стр. 1 из 1") -> bytes:
    """Страница A4 целиком: шапка, тело, подвал.

    Файл детерминированный: времени сборки в нём нет, тот же профиль даёт
    тот же файл. Даты рождения в шапке компактных выгрузок нет (решение
    владельца): человек и дата уже известны, а строка съедает место,
    нужное качеству. У полного портрета она есть — это документ, его
    показывают тому, кто человека не видел.

    `css` — обёртка (`_HTML_CSS` для листа на одну страницу, `_FULL_CSS`
    для длинного документа), `sub` — строка под шапкой, `pages` — правая
    часть подвала (у многостраничного документа числа страниц нет: их
    считает браузер, и зашивать неверное число было бы хуже, чем ничего).
    """
    return (
        "<!DOCTYPE html>\n"
        '<html lang="ru">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_he(title)}</title>\n"
        f"<style>\n{css or _HTML_CSS}</style>\n</head>\n<body>\n"
        '<div class="page">\n'
        '<div class="head">\n'
        f'<span class="badge">{_BADGE_SVG}</span>\n'
        f'<div><div class="kicker">{_he(kicker)}</div></div>\n'
        f'<div class="who"><div class="name">{_he(name)}</div></div>\n'
        "</div>\n"
        + (f'<div class="sub">{sub}</div>\n' if sub else "")
        + f"{body}\n"
        '<div class="foot"><span>' + _he(_HTML_FOOT) + "</span>"
        f"<span>{_he(pages)}</span></div>\n"
        "</div>\n</body>\n</html>\n"
    ).encode("utf-8")


def to_brief_html(prof: dict) -> bytes:
    """Портрет на одной странице (HTML): человек и его цифры.

    Утверждённый владельцем макет: одна страница A4, две колонки. Слева —
    текстовые разделы (сильные стороны, как принимает решения, как учится,
    что забирает силы и с кем легче работать), справа — шкалы тестов, темп
    и 12 осей профиля. Это «короткий портрет»: полный (`to_docx`) остаётся
    подробным, с разбором каждого раздела и приложением с числами.

    Данные — те же расчёты, что и на вкладке «Портрет»: свой набор фраз
    здесь держать нельзя, иначе выгрузка разойдётся с сайтом.
    """
    from core import portrait as portrait_mod
    from core import typology as typology_mod

    b = prof.get("birth") or {}
    name = b.get("name") or "Анкета"
    pt = portrait_mod.build(prof, with_tests=bool(prof.get("tests")))
    ty = typology_mod.build(prof)

    left: list[str] = []
    right: list[str] = []

    # Сильные стороны: топ-2 с полным текстом — это якорь страницы.
    strengths = (pt.get("strengths") or [])[:2]
    if strengths:
        cards = []
        for s in strengths:
            text = _cap(s.get("text") or "")
            if text and not text.endswith("."):
                text += "."
            cards.append(
                '<div class="strength">'
                f'<span class="t">{_he(s.get("label"))}</span> '
                f'<span class="sc">— {_he(_num_of(s.get("value")))} из 100</span>'
                f"<p>{_html_escape(unescape(text))}</p></div>")
        left.append('<div class="sec"><div class="secT">Сильные стороны</div>'
                    + "".join(cards) + "</div>")

    # Как человек принимает решения и учится: по одному абзацу на раздел,
    # иначе текст не умещается на страницу вместе со шкалами.
    for src, head in (("Как ты принимаешь решения", "Как принимает решения"),
                      ("Как ты учишься", "Как учится")):
        sec = next((s for s in pt.get("sections") or []
                    if s.get("title") == src), None)
        if sec and sec.get("paragraphs"):
            text = _html_text(_doc_text(sec["paragraphs"][0], b.get("date")))
            left.append(f'<div class="sec"><div class="secT">{_he(head)}</div>'
                        f'<p class="txt">{text}</p></div>')

    # Что забирает силы: минус и сразу опора. Минус без опоры демотивирует,
    # поэтому «что помогает» печатается под каждым пунктом.
    risks = (pt.get("risks") or [])[:2]
    if risks:
        blocks = []
        for r in risks:
            text = _cap(r.get("text") or "")
            if text and not text.endswith("."):
                text += "."
            blocks.append(
                f'<p class="txt warm"><b>{_he(r.get("label"))}.</b> '
                f"{_html_escape(unescape(text))}</p>")
            help_text = portrait_mod.REST_TEXT.get(r.get("axis") or "", "")
            if help_text:
                blocks.append(
                    '<p class="txt help">Что помогает: '
                    + _html_escape(unescape(_cap(help_text) + ".")) + "</p>")
        left.append('<div class="sec"><div class="secT">Что забирает силы</div>'
                    + "".join(blocks) + "</div>")

    ww = next((s for s in pt.get("sections") or []
               if s.get("title") == "С кем тебе легче работать"), None)
    if ww and ww.get("paragraphs"):
        text = _html_text(_doc_text(ww["paragraphs"][0], b.get("date")))
        left.append('<div class="sec"><div class="secT">С кем легче работать</div>'
                    f'<p class="txt">{text}</p></div>')

    # --- правая колонка: шкалы тестов, темп и оси профиля
    tests = prof.get("tests") or {}
    bf = (tests.get("bigfive") or {}).get("decode") or {}
    rs: dict = {}
    for key in ("riasec", "riasec_k1", "riasec_k2", "riasec_k0"):
        if (tests.get(key) or {}).get("decode"):
            rs = tests[key]["decode"]
            break
    if bf.get("rows"):
        rows = "".join(_scale_row(r.get("name") or "", r.get("score"), "%")
                       for r in bf["rows"])
        right.append('<div class="sec">'
                     '<div class="secT">Что показали тесты · Big Five</div>'
                     + rows + "</div>")
    if rs.get("rows"):
        rows = "".join(_scale_row(r.get("name") or "", r.get("score"), "%")
                       for r in rs["rows"])
        right.append('<div class="sec">'
                     '<div class="secT">Профессиональные интересы · RIASEC</div>'
                     + rows + "</div>")
    if ty.get("rows"):
        # Три типа карточками: имя, процент и пояснение — как в прототипе.
        cards = []
        for r in ty["rows"][:3]:
            why = r.get("why")
            cards.append(
                '<div class="type"><span class="t">«'
                + _he(r.get("name")) + "»</span> "
                + f'<span class="pc">{_he(_num_of(r.get("score")))}%</span>'
                + (f"<small>{_he(why)}</small>" if why else "")
                + "</div>")
        right.append('<div class="sec"><div class="secT">Темп и сила</div>'
                     '<div class="types">' + "".join(cards) + "</div></div>")
    axes = ((prof.get("traits") or prof.get("traits_base") or {})
            .get("axes") or [])
    if axes:
        rows = "".join(_scale_row(a.get("label") or "", a.get("mean"))
                       for a in axes)
        right.append('<div class="sec"><div class="secT">12 осей профиля</div>'
                     '<div class="axes">' + rows + "</div></div>")

    body = ('<div class="cols"><div class="colL">' + "".join(left)
            + '</div><div class="colR">' + "".join(right) + "</div></div>")
    return _html_page(f"Career Lab · Портрет — {name}",
                      "Career Lab · Портрет", name, body)


def _tests_groups_html(test_rows: list) -> str:
    """Шкалы всех тестов, сгруппированные по тестам (гладкие CSS-полосы).

    Один код для полного портрета и файла результатов: два места не должны
    разойтись в том, как показаны одни и те же числа. CSS-колонки
    раскладывают блоки по двум столбцам сами, разводить их руками не
    нужно.
    """
    groups: list[tuple[str, list[tuple[str, str]]]] = []
    current = None
    for label, value in test_rows:
        title, _, scale = str(label).partition(": ")
        if title != current:
            current = title
            groups.append((title, []))
        groups[-1][1].append((scale or title, value))
    gs = []
    for title, scales in groups:
        rows = "".join(_scale_row(s, v, " %") for s, v in scales)
        gs.append(f'<div class="g"><div class="gT">{_he(title)}</div>'
                  + rows + "</div>")
    return '<div class="scales">' + "".join(gs) + "</div>"


def to_full_html(prof: dict) -> bytes:
    """Полный портрет: HTML-страница печати на нескольких листах A4.

    Тот же текст, что на вкладке «Портрет», но целиком: с разбором каждого
    раздела, темпом и силой, профессиями, методом и приложением с числами.
    Раньше это был .docx — владелец попросил HTML: в Word полосы шкал
    выходили ступенчатыми блоками, а макет не совпадал с утверждённым
    прототипом. Поэтому документ течёт потоком и режется браузером на
    листы сам, а не зашивается в фиксированную страницу.

    Данные — те же расчёты, что и на сайте (`portrait.build`,
    `typology.build`, `_numbers_rows`): свой набор фраз здесь держать
    нельзя, иначе выгрузка разойдётся с вкладкой «Портрет».
    """
    from core import portrait as portrait_mod
    from core import typology as typology_mod

    b = prof.get("birth") or {}
    name = b.get("name") or "Анкета"
    pt = portrait_mod.build(prof, with_tests=bool(prof.get("tests")))
    ty = typology_mod.build(prof)

    conf = pt.get("confidence") or 0
    conf_word = ("источники согласны" if conf >= 70
                 else "есть расхождения" if conf >= 50
                 else "источники спорят")
    mode = "с тестами" if pt.get("mode") == "full" else "без тестов"

    # Под шапкой: кто, когда и в каком чтении. В документе, который
    # показывают психологу или родителям, дата нужна: без неё файл
    # через месяц нельзя опознать.
    sub = " · ".join(x for x in (
        _he(_ru_date(b.get("date"))), b.get("time") or "время не указано",
        _he(b.get("place") or "")) if x)
    sub += f'<br>{_he(mode)} · {_he(conf_word)} · согласованность {_num(conf)}'

    body: list[str] = []

    # Главная мысль и сводка: с них документ начинается.
    if pt.get("headline"):
        body.append(f'<p class="lead">{_html_text(pt["headline"])}</p>')
    for para in pt.get("summary") or []:
        body.append('<p class="p">'
                    + _html_text(_doc_text(para, b.get("date"))) + "</p>")

    # Сильные стороны: якорь документа. Все, а не топ-2 — короткий
    # портрет режет список, полный обязан быть полным.
    strengths = pt.get("strengths") or []
    if strengths:
        cards = []
        for s in strengths:
            cards.append(
                '<div class="strength">'
                f'<span class="t">{_he(s.get("label"))}</span> '
                f'<span class="sc">— {_he(_num_of(s.get("value")))} из 100</span>'
                f"<p>{_html_text(_cap(s.get('text') or ''))}.</p></div>")
        body.append('<div class="sec"><div class="secT">В чём ты силён</div>'
                    + "".join(cards) + "</div>")

    # Разделы портрета по группам. Метод — в самом конце, сильные стороны
    # уже напечатаны блоком выше.
    sections = pt.get("sections") or []
    for gid, glabel in _DOC_GROUPS:
        if gid == "method":
            continue
        group = [s for s in sections
                 if s.get("group") == gid and s.get("kind") != "strengths"]
        if not group:
            continue
        parts = [f'<div class="sec"><div class="secT">{_he(glabel)}</div>']
        for s in group:
            parts.append(f'<div class="h3">{_he(s.get("title"))}</div>')
            for para in s.get("paragraphs") or []:
                parts.append('<p class="p">'
                             + _html_text(_doc_text(para, b.get("date")))
                             + "</p>")
            bullets = s.get("bullets") or []
            if bullets:
                parts.append('<ul class="list">' + "".join(
                    "<li>" + _html_text(_doc_text(bl, b.get("date"))) + "</li>"
                    for bl in bullets) + "</ul>")
        parts.append("</div>")
        body.append("".join(parts))

    # Что попробовать: практический выход документа. Заголовок без «на этой
    # неделе»: список считается из анкеты и от недели не меняется.
    actions = pt.get("actions") or []
    if actions:
        body.append('<div class="sec"><div class="secT">Что попробовать</div>'
                    '<div class="call"><p class="note">Шаги собраны из твоего '
                    "профиля — по осям, которые сейчас выделяются сильнее "
                    "всего. Не обязательно всё сразу: выбери один пункт.</p><ul>"
                    + "".join("<li>" + _html_text(a) + "</li>"
                              for a in actions)
                    + "</ul></div></div>")

    # Темп и сила: вердикт, три ближайших типа и признаки, из которых они
    # собраны. На сайте типы — карточки с полосками, здесь те же карточки.
    if ty.get("rows"):
        parts = ['<div class="sec"><div class="secT">Темп и сила</div>',
                 '<p class="p">'
                 + _html_text((ty.get("verdict") or {}).get("text") or "")
                 + "</p>"]
        cards = []
        for r in ty["rows"][:3]:
            roles = " · ".join((r.get("roles") or [])[:2])
            cards.append(
                '<div class="type"><span class="t">«' + _he(r.get("name"))
                + "»</span> "
                + f'<span class="pc">{_he(_num_of(r.get("score")))}%</span>'
                + (f"<small>{_he(r.get('why'))}</small>" if r.get("why") else "")
                + (f"<small>{_he(roles)}</small>" if roles else "") + "</div>")
        parts.append('<div class="types">' + "".join(cards) + "</div>")
        signals = ty.get("signals") or []
        if signals:
            parts.append('<div class="h3">Из чего это: пять признаков</div>')
            parts.append("".join(
                _scale_row(f'{s.get("label")} — {s.get("word")}', s.get("value"))
                for s in signals))
        notes = ty.get("kid_notes") or {}
        if notes:
            parts.append('<div class="h3">Что делать прямо сейчас</div>')
            parts.append('<p class="p">'
                         + _html_text(notes.get("now") or "") + "</p>")
            if notes.get("subjects"):
                parts.append('<ul class="list"><li>Предметы в помощь: '
                             + _he(", ".join(notes["subjects"])) + "</li></ul>")
        if ty.get("honest"):
            parts.append(f'<p class="note">{_he(ty["honest"])}</p>')
        parts.append("</div>")
        body.append("".join(parts))

    # Подходящие профессии: подбор по форме профиля, как на вкладке
    # «Профессии». Процент — похожесть, потолок 97 (см. ALGORITHM.md).
    top = _top_professions(prof)
    if top:
        rows = "".join(
            f"<tr><td>{_he(n)}</td><td class=\"pc\">{_he(s)}</td>"
            f"<td>{_he(d)}</td></tr>" for n, s, d in top)
        body.append('<div class="sec"><div class="secT">Подходящие профессии'
                    "</div><table class=\"tbl\"><tr><th>Профессия</th>"
                    '<th style="text-align:right">Похожесть</th>'
                    "<th>Направление</th></tr>" + rows + "</table></div>")

    # Матрица, небо и имя: те же короткие выводы, что во вкладке «Профиль»
    # (core/readings.py). Свой набор фраз держать нельзя — документ обязан
    # говорить то же, что сайт.
    rd = prof.get("readings") or {}
    readings = [str(rd.get(k) or "").strip() for k in ("matrix", "sky", "name")]
    readings = [t for t in readings if t]
    if readings:
        body.append('<div class="sec"><div class="secT">Матрица, небо и имя</div>'
                    + "".join('<p class="p">'
                              + _html_text(_doc_text(t, b.get("date"))) + "</p>"
                              for t in readings) + "</div>")

    # Откуда данные: метод, подробности по слоям и дисклеймер. В конце —
    # как на сайте: сначала человек, потом способ его описания.
    method = [s for s in sections if s.get("group") == "method"]
    if method or pt.get("details") or pt.get("disclaimer"):
        parts = ['<div class="sec"><div class="secT">Откуда данные</div>']
        for s in method:
            parts.append(f'<div class="h3">{_he(s.get("title"))}</div>')
            for para in s.get("paragraphs") or []:
                parts.append('<p class="p">'
                             + _html_text(_doc_text(para, b.get("date")))
                             + "</p>")
        for d in pt.get("details") or []:
            if not isinstance(d, dict):
                continue
            parts.append(f'<div class="h3">{_he(d.get("title"))}</div>')
            parts.append('<p class="p">' + _html_text(
                _doc_text(d.get("text") or "", b.get("date"))) + "</p>")
        if pt.get("disclaimer"):
            parts.append(f'<p class="note">{_he(pt["disclaimer"])}</p>')
        parts.append("</div>")
        body.append("".join(parts))

    # Приложение: сами числа. Текст читает человек, а цифры нужны тому,
    # кому документ показывают — психологу или методисту. Тот же код, что
    # у файла «Результаты тестов», поэтому два файла не разойдутся.
    axes_rows, arc_rows, test_rows = _numbers_rows(prof)
    if axes_rows or arc_rows or test_rows:
        parts = ['<div class="sec"><div class="secT">Приложение: цифры '
                 "профиля</div>",
                 f'<p class="note">Согласованность слоёв — {_num(conf)} из 100'
                 f" · режим: {_he(mode)}.</p>"]
        if axes_rows:
            parts.append('<div class="h3">12 осей профиля</div><div class="axes">'
                         + "".join(_scale_row(l, v) for l, v in axes_rows)
                         + "</div>")
        if arc_rows:
            parts.append('<div class="h3">Матрица судьбы</div><table class="tbl">'
                         + "".join(f"<tr><td>{_he(l)}</td>"
                                   f'<td class="pc">{_he(v)}</td></tr>'
                                   for l, v in arc_rows) + "</table>")
        if test_rows:
            parts.append('<div class="h3">Тесты: шкалы</div>'
                         + _tests_groups_html(test_rows))
        parts.append("</div>")
        body.append("".join(parts))

    return _html_page(f"Career Lab · Полный портрет — {name}",
                      "Career Lab · Полный портрет", name, "".join(body),
                      css=_FULL_CSS, sub=sub, pages="")


def to_tests_html(prof: dict) -> bytes:
    """Отдельный файл: сами цифры профиля — 12 осей и шкалы тестов (HTML).

    Утверждённый владельцем макет: одна страница A4. Сверху — 12 осей в
    две колонки, ниже — шкалы всех тестов, сгруппированные по тестам (тоже
    в две колонки). Разбора здесь нет — он остаётся в портрете; матрицу
    судьбы тоже нет: это не тест, а данные даты рождения.

    Цифры строит `_numbers_rows` — тот же код, что и у приложения полного
    портрета, поэтому два файла не разойдутся.
    """
    b = prof.get("birth") or {}
    name = b.get("name") or "Анкета"
    axes_rows, _arc_rows, test_rows = _numbers_rows(prof)

    body: list[str] = []

    # 12 осей: сетка в две колонки, как в прототипе.
    if axes_rows:
        rows = "".join(_scale_row(l, v) for l, v in axes_rows)
        body.append('<div class="sec" style="margin-top:14px">'
                    '<div class="secT">12 осей профиля</div>'
                    '<div class="axes">' + rows + "</div></div>")

    # Шкалы: группы по тестам — тот же код, что и в приложении полного
    # портрета, чтобы два файла не разошлись в подаче одних и тех же чисел.
    if test_rows:
        body.append('<div class="sec"><div class="secT">Шкалы тестов</div>'
                    + _tests_groups_html(test_rows) + "</div>")
    else:
        body.append('<div class="sec" style="margin-top:14px">'
                    '<p class="txt">Тесты ещё не пройдены — шкал нет. '
                    "Пройди тесты, и файл дополнится.</p></div>")
    if not (axes_rows or test_rows):
        body.append('<div class="sec"><p class="txt">Данных для цифр пока '
                    "нет: заполни анкету и пройди тесты.</p></div>")

    return _html_page(f"Career Lab · Результаты тестов — {name}",
                      "Career Lab · Результаты тестов", name, "".join(body))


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


# ---------------------------------------------------------------- dispatch

def build(prof: dict, fmt: str) -> tuple[bytes, str, str] | None:
    """Собрать файл: (тело, расширение, mime). None — неизвестный формат."""
    fmt = (fmt or "").lower()
    if fmt == "brief":
        # Портрет на одной странице: HTML-страница печати (утверждённый
        # макет: гладкие полосы и две колонки). В Word полосы выходили
        # ступенчатыми блоками, поэтому владелец разрешил HTML.
        return to_brief_html(prof), "html", "text/html; charset=utf-8"
    if fmt in ("full", "docx", "word", "doc"):
        # Полный портрет: HTML-страница печати на нескольких листах A4.
        # Параметры `docx` и `word` остаются принятыми: на них могли
        # остаться старые закладки и ссылки из писем. Файл теперь html.
        return to_full_html(prof), "html", "text/html; charset=utf-8"
    if fmt == "tests":
        # Отдельный файл с цифрами: 12 осей и шкалы всех тестов.
        # Портрет и полный портрет — про человека, этот — про числа.
        return to_tests_html(prof), "html", "text/html; charset=utf-8"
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
