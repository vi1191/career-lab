"""Анонимная статистика: кто заходил, что смотрел, где остановился.

Принцип: у посетителя нет имени — только случайный номер в cookie.
Для консоли владельца дополнительно пишутся IP и User-Agent: без них
нельзя отличить бота от человека и увидеть, откуда пришёл гость.
Персональных данных в журнале нет (ни имени, ни почты), поэтому он
не подпадает под 152-ФЗ; IP и UA видит только владелец в консоли.

Формат: одна строка — одно событие, файл на месяц.

    data/analytics/events-2026-12.jsonl

    {"t": "2026-12-07T14:03:11", "cid": "a1b2c3", "ev": "visit",
     "src": "vk", "dev": "phone", "tab": "", "ip": "1.2.3.4",
     "ua": "Mozilla/5.0 …", "uid": "7"}

`uid` — номер аккаунта, если человек вошёл: по нему события гостя
связываются с его строкой в таблице посетителей. `el` и `path` —
куда кликнули (событие `click`).

Append-only: строки только дописываются, никогда не перезаписываются.
Это делает запись безопасной при параллельных запросах — в отличие от
JSON-файлов профилей, где два сохранения затирали друг друга.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
# KL_DATA_DIR задаёт отдельное хранилище — так демонстрационный экземпляр
# пишет свою статистику, а не в боевую.
DATA = os.environ.get("KL_DATA_DIR") or os.path.join(os.path.dirname(HERE), "data")
ANALYTICS = os.path.join(DATA, "analytics")

# События, которые мы понимаем. Всё остальное отбрасываем: иначе через
# /api/track можно набить журнал мусором.
EVENTS = {"visit", "tab", "test", "buy_click", "pay", "signup", "export",
          "click"}

# Метки источников: короткие, чтобы не раздувать журнал.
# «share» — переход по ссылке, которой человек поделился (кнопка «Поделиться»).
SOURCES = {"vk", "tg", "yandex", "google", "direct", "other", "school",
           "share"}

TABS = {"profile", "tests", "portrait", "professions", "people",
        "matrix", "cosmos", "plans"}

_LOCK = threading.Lock()

# Потолок одного месячного журнала (Б9): ~100 тысяч строк в день — это
# очень много; если файл больше — запись прекращается, диск не заполняем.
MAX_MONTH_BYTES = 64 * 1024 * 1024

RE_CID = re.compile(r"^[a-f0-9]{16}$")


def new_cid() -> str:
    """Случайный номер посетителя. Не связан ни с чем личным."""
    return secrets.token_hex(8)


def valid_cid(cid: str) -> bool:
    return bool(RE_CID.match(cid or ""))


# ------------------------------------------------------------------ запись

def _month_path(when: datetime | None = None) -> str:
    when = when or datetime.now()
    return os.path.join(ANALYTICS, f"events-{when:%Y-%m}.jsonl")


def _append(line: str, when: datetime | None = None):
    """Дописать строку в журнал. Безопасно при параллельных запросах.

    Защита диска (Б9): журнал append-only и растёт бесконечно, при этом
    cid может подделываться. Если месячный файл разросся сверх предела —
    пиши не будем: потеря хвоста статистики лучше заполнения диска.
    """
    os.makedirs(ANALYTICS, exist_ok=True)
    path = _month_path(when)
    data = (line + "\n").encode("utf-8")
    with _LOCK:
        try:
            if os.path.getsize(path) > MAX_MONTH_BYTES:
                return
        except OSError:
            pass
        # os.open + O_APPEND: ядро само ставит запись в конец файла, поэтому
        # два потока не перезапишут друг друга даже без нашего лока.
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        flags |= getattr(os, "O_BINARY", 0)
        fd = os.open(path, flags, 0o644)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)


# Поля события и их предел длины. IP короткий, User-Agent длинный, а
# «куда кликнули» — среднее: всё обрезается, чтобы одна строка журнала
# не раздувалась. uid — номер аккаунта (строкой, чтобы не терять ведущие
# нули и не завязываться на тип).
_FIELDS = {
    "src": 40, "dev": 40, "tab": 40, "id": 40, "from": 40, "to": 40,
    "days": 40, "ip": 45, "ua": 200, "uid": 12, "path": 100, "el": 80,
    # Метка кампании из адреса: utm_source/utm_medium/utm_campaign одной
    # строкой и ref (кто поделился ссылкой или откуда перешли).
    "utm": 160, "ref": 80,
    # Откуда пришёл: адрес сайта-источника для переходов с других сайтов
    # («Другие сайты» распаковывается в конкретные адреса) и признак
    # «переход внутри сайта» — ход по сайту, а не новый приход.
    "refhost": 80, "refint": 2,
}


def record(ev: str, cid: str, **props):
    """Записать событие. Лишние поля отбрасываются, значения укорачиваются."""
    if ev not in EVENTS or not valid_cid(cid):
        return False
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "cid": cid, "ev": ev}
    for key, limit in _FIELDS.items():
        val = props.get(key)
        if val in (None, ""):
            continue
        row[key] = str(val)[:limit]
    if row.get("src") and row["src"] not in SOURCES:
        row["src"] = "other"
    if row.get("tab") and row["tab"] not in TABS:
        row["tab"] = "other"
    _append(json.dumps(row, ensure_ascii=False))
    return True


# ------------------------------------------------------------------ чтение

def _read_month(year: int, month: int) -> list[dict]:
    path = os.path.join(ANALYTICS, f"events-{year:04d}-{month:02d}.jsonl")
    if not os.path.isfile(path):
        return []
    rows = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue  # оборванная строка от аварийной остановки
                if isinstance(row, dict) and row.get("t"):
                    rows.append(row)
    except OSError:
        return []
    return rows


def read_range(days: int = 30) -> list[dict]:
    """Все события за последние N дней, от старых к новым."""
    today = date.today()
    first = today - timedelta(days=days - 1)
    rows = []
    year, month = first.year, first.month
    while (year, month) <= (today.year, today.month):
        rows.extend(_read_month(year, month))
        month += 1
        if month > 12:
            month = 1
            year += 1
    cut = first.isoformat()
    return [r for r in rows if r["t"][:10] >= cut]


def read_all() -> list[dict]:
    """Все события из всех месячных журналов, от старых к новым.

    Нужно таблице посетителей: она показывает гостей за всё время, а не
    только за последний месяц. Файлы читаются по порядку имён, поэтому
    события идут хронологически.
    """
    if not os.path.isdir(ANALYTICS):
        return []
    rows: list[dict] = []
    for name in sorted(os.listdir(ANALYTICS)):
        m = re.match(r"^events-(\d{4})-(\d{2})\.jsonl$", name)
        if not m:
            continue
        rows.extend(_read_month(int(m.group(1)), int(m.group(2))))
    return rows


# Кто перед нами: человек, поисковый бот, ИИ-краулер или непонятно кто.
# Списки короткие и узнаваемые: цель — пометить в консоли, а не дать
# стопроцентную классификацию.
_RE_AI = re.compile(
    r"(gptbot|chatgpt|oai-searchbot|openai|claudebot|claude-web|anthropic|"
    r"perplexity|ccbot|commoncrawl|google-extended|googleother|bytespider|"
    r"bytedance|yandexgpt|copilot|gemini|meta-externalagent|amazonbot|"
    r"applebot-extended|mistral|cohere|ai2bot|deepseek|qwen)", re.I)
_RE_BOT = re.compile(
    r"(bot|spider|crawl|slurp|scrape|curl|wget|python-requests|python-urllib|"
    r"go-http-client|okhttp|apache-httpclient|libwww|java/|httpclient|"
    r"headlesschrome|phantomjs|selenium|puppeteer|playwright|lighthouse|"
    r"pagespeed|facebookexternalhit|telegrambot|whatsapp|discordbot|"
    r"twitterbot|linkedinbot|pinterestbot|redditbot|embedly|quora|monitor|"
    r"checker|scanner|nikto|nmap|masscan|zgrab|sqlmap|nessus|acunetix|"
    # Скрипты и мониторинг: проверки деплоя (PowerShell/curl), uptimerobot
    # и подобные. У них нет «Mozilla», но браузером их не назовёшь.
    r"powershell|invoke-webrequest|winhttp|node-fetch|axios|undici|got/|"
    r"reqwest|httpx|aiohttp|httpie|postman|insomnia|rest-client|scrapy|"
    r"mechanize|httpunit|symfony|deno|uptimerobot|pingdom|site24x7|"
    r"statuscake|hetorix|betterstack|check_http|nagios|zabbix|netdata|"
    # Сканеры, которые присылают «настоящий» браузерный UA и всё равно
    # видны по названию: Censys (скан интернета), мониторинг хостинга Beget,
    # университетские сканеры favicon, Morado.
    r"censys|uptimecheck|beget-status|morado|deckris|internet-scanner|"
    r"shodan|binaryedge|onyphe|c99|leakix|zoomeye|greynoise)", re.I)
_RE_BROWSER = re.compile(
    r"(mozilla|chrome|safari|firefox|edg/|opera|android|iphone|ipad|"
    r"yabrowser)", re.I)


def ua_kind(ua: str) -> str:
    """Тип клиента по User-Agent: ai | bot | human | other.

    Пустой UA — «other»: старые события писались без него, и называть
    такого гостя человеком было бы враньём.
    """
    u = (ua or "").strip()
    if not u:
        return "other"
    if _RE_AI.search(u):
        return "ai"
    if _RE_BOT.search(u):
        return "bot"
    if _RE_BROWSER.search(u):
        return "human"
    return "other"


def ua_sign(ua: str) -> str:
    """Какое имя нашлось в строке браузера: «GPTBot», «curl», «Censys».

    Нужно консоли: тип гостя («бот», «ИИ») мало что говорит владельцу,
    а «бот: curl» или «ИИ: GPTBot» объясняет решение сразу. Пустая строка
    — имя не найдено (строка распознана как браузер или не распознана).
    """
    u = (ua or "").strip()
    if not u:
        return ""
    m = _RE_AI.search(u) or _RE_BOT.search(u)
    return m.group(0) if m else ""


# ------------------------------------------------------------------ сводка

def _device(w: str) -> str:
    return {"phone": "телефон", "tablet": "планшет"}.get(w, "компьютер")


def summary(days: int = 30) -> dict:
    """Готовые цифры для консоли: без сырых событий.

    Боты и ИИ в цифры не входят: их заходы — не люди. События без
    User-Agent остаются: это серверные шаги (например, «оплатил» приходит
    из вебхука, где браузера нет) и старые записи до введения UA.
    """
    rows = [r for r in read_range(days)
            if ua_kind(r.get("ua") or "") not in ("bot", "ai")]
    today = date.today()
    today_iso = today.isoformat()

    visits = [r for r in rows if r["ev"] == "visit"]
    uniq_all = {r["cid"] for r in rows}
    uniq_today = {r["cid"] for r in visits if r["t"][:10] == today_iso}
    visits_today = [r for r in visits if r["t"][:10] == today_iso]

    # Посещения по дням: нули тоже нужны, иначе график врёт о перерывах.
    by_day = defaultdict(lambda: {"visits": 0, "people": set()})
    for r in visits:
        d = r["t"][:10]
        by_day[d]["visits"] += 1
        by_day[d]["people"].add(r["cid"])
    series = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        item = by_day.get(d)
        series.append({
            "date": d,
            "visits": item["visits"] if item else 0,
            "people": len(item["people"]) if item else 0,
        })

    # Источники: первый источник человека за период, а не каждый заход.
    # Сначала запоминаем (src, refhost, refint) первого захода — по ним
    # «Другие сайты» раскрываются в конкретные адреса, а «Прямой заход»
    # распаковывается на «по адресу» и «внутри сайта».
    first_src = {}
    first_ref = {}
    for r in visits:
        if r["cid"] not in first_src and r.get("src"):
            first_src[r["cid"]] = r["src"]
            first_ref[r["cid"]] = (r.get("refhost") or "",
                                   r.get("refint") or "")
    src_counts = Counter(first_src.values())
    src_visits = Counter()
    for r in visits:
        if r.get("src"):
            src_visits[r["src"]] += 1
    sources = [{"src": k, "people": v, "visits": src_visits.get(k, 0)}
               for k, v in src_counts.most_common()]

    # С каких адресов шли «другие сайты»: адрес первого захода человека.
    host_counts = Counter()
    for cid, src in first_src.items():
        if src == "other":
            host = first_ref.get(cid, ("", ""))[0]
            if host:
                host_counts[host] += 1
    source_hosts = [{"host": h, "people": n}
                    for h, n in host_counts.most_common(12)]

    # «Прямой заход» распакован: зашли по адресу (без реферера) или
    # перешли со страницы самого сайта (ходьба по сайту, а не приход).
    direct_split = {"no_ref": 0, "internal": 0}
    for cid, src in first_src.items():
        if src != "direct":
            continue
        if first_ref.get(cid, ("", ""))[1]:
            direct_split["internal"] += 1
        else:
            direct_split["no_ref"] += 1

    # Кампании: первый заход человека с utm-меткой за период. Нужно, чтобы
    # сравнивать между собой рекламу, посты и партнёрские ссылки.
    first_camp = {}
    for r in visits:
        if r["cid"] not in first_camp and r.get("utm"):
            first_camp[r["cid"]] = r["utm"]
    camp_counts = Counter(first_camp.values())
    campaigns = [{"utm": k, "people": v}
                 for k, v in camp_counts.most_common()]

    devices = Counter(_device(r.get("dev", "")) for r in visits)

    # Воронка: сколько людей дошло до каждого шага.
    step_people = defaultdict(set)
    for r in rows:
        if r["ev"] == "visit":
            step_people["visit"].add(r["cid"])
        elif r["ev"] == "tab":
            step_people["tab"].add(r["cid"])
        elif r["ev"] == "test":
            step_people["test"].add(r["cid"])
        elif r["ev"] == "buy_click":
            step_people["buy_click"].add(r["cid"])
        elif r["ev"] == "pay":
            step_people["pay"].add(r["cid"])

    def pct(a, b):
        return round(100.0 * a / b, 1) if b else 0.0

    base = len(step_people["visit"])
    funnel = []
    for key, label in (("visit", "Зашли на сайт"),
                       ("tab", "Открыли любую вкладку"),
                       ("test", "Прошли тест"),
                       ("buy_click", "Нажали «купить»"),
                       ("pay", "Оплатили")):
        n = len(step_people[key])
        funnel.append({"step": key, "label": label, "people": n,
                       "share": pct(n, base)})

    tab_counts = Counter(r["tab"] for r in rows
                         if r["ev"] == "tab" and r.get("tab"))
    tab_rows = [{"tab": k, "people": len({r["cid"] for r in rows
                                          if r["ev"] == "tab" and r.get("tab") == k}),
                 "views": v}
                for k, v in tab_counts.most_common()]

    # Сколько человек вернулись на второй день и позже.
    days_by_cid = defaultdict(set)
    for r in visits:
        days_by_cid[r["cid"]].add(r["t"][:10])
    returning = sum(1 for s in days_by_cid.values() if len(s) > 1)

    return {
        "days": days,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "totals": {
            "visits": len(visits),
            "people": len(uniq_all),
            "visits_today": len(visits_today),
            "people_today": len(uniq_today),
            "returning": returning,
            "returning_share": pct(returning, len(days_by_cid)),
            "paid": len(step_people["pay"]),
            "conversion": pct(len(step_people["pay"]), base),
        },
        "series": series,
        "sources": sources,
        "source_hosts": source_hosts,
        "direct_split": direct_split,
        "campaigns": campaigns,
        "devices": [{"name": k, "people": v} for k, v in devices.most_common()],
        "funnel": funnel,
        "tabs": tab_rows,
        "has_data": bool(rows),
    }


def purge_old(keep_months: int = 12) -> int:
    """Удалить журналы старше N месяцев. Возвращает число файлов."""
    if not os.path.isdir(ANALYTICS):
        return 0
    cut = date.today() - timedelta(days=keep_months * 31)
    removed = 0
    for name in os.listdir(ANALYTICS):
        m = re.match(r"^events-(\d{4})-(\d{2})\.jsonl$", name)
        if not m:
            continue
        if date(int(m.group(1)), int(m.group(2)), 1) < cut.replace(day=1):
            try:
                os.remove(os.path.join(ANALYTICS, name))
                removed += 1
            except OSError:
                pass
    return removed
