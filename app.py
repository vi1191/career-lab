"""Career Lab — local web application.

    python app.py

Serves the UI on http://127.0.0.1:8010 and opens the browser.
Standard library only: nothing to install.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sys
import threading
import time
import webbrowser
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from core import storage, portrait, tests as testbank, glossary, professions   # noqa: E402
from core import typology                                              # noqa: E402
from core import cache as memo                                        # noqa: E402
from core.profile import build, CITIES, _default_profile, validate, ensure_sky   # noqa: E402
from core.place import datalist_cities, cities_by_country            # noqa: E402
from core import countries                                          # noqa: E402
from core import space, forecast, cosmos                          # noqa: E402
from core import analytics, adminauth, billing                     # noqa: E402
from core import accounts                                          # noqa: E402
from core import visitors                                          # noqa: E402
from core import mailer                                            # noqa: E402
from core import payments                                          # noqa: E402
from core import beget                                             # noqa: E402
from core import exporter                                          # noqa: E402
from core import backup                                            # noqa: E402
from core import load                                              # noqa: E402
from core import hosting                                           # noqa: E402
from core import live                                              # noqa: E402
from core import audit                                             # noqa: E402
from core import alerts                                            # noqa: E402
from core import api_auth                                          # noqa: E402
from core import ext                                               # noqa: E402
from core import readings                                          # noqa: E402
from core import symbols                                            # noqa: E402
from core.birth import aspects as birth_aspects                    # noqa: E402


WEB = os.path.join(HERE, "web")
# KL_PORT позволяет поднять второй экземпляр (например, демонстрационный)
# рядом с рабочим, не трогая код.
PORT = int(os.environ.get("KL_PORT") or 8010)
# KL_HOST=0.0.0.0 открывает приложение для других устройств в той же сети
# (показать с другого ноутбука). По умолчанию — только этот компьютер.
HOST = os.environ.get("KL_HOST") or "127.0.0.1"

# Демонстрационный режим: приложение показывает один профиль и не даёт
# ничего менять. Включается переменной KL_DEMO=1 — так безопасно дать
# ссылку постороннему человеку, не открывая чужие данные.
DEMO = os.environ.get("KL_DEMO") == "1"

# Многопользовательский режим: каждый видит только свои профили, вход по
# почте и паролю. Включается на сервере (KL_MULTIUSER=1). Локально, где
# компьютер один и принадлежит одному человеку, режим выключен — иначе
# пришлось бы логиниться, чтобы посмотреть собственный расчёт.
MULTIUSER = os.environ.get("KL_MULTIUSER") == "1" and not DEMO

# Витринный профиль для демонстрации: вымышленный человек. Настоящие данные
# владельца показывать постороннему незачем.
DEMO_PROFILE = {
    "name": "Анна",
    "date": "2007-03-14",
    "time": "07:40",
    "place": "Казань",
    "lat": 55.796,
    "lon": 49.106,
    "utc": 3,
}

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    # Без своего типа браузер отдал бы manifest как octet-stream и отказался
    # его читать — тогда «установить приложение» не появляется.
    ".webmanifest": "application/manifest+json",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    # robots.txt: без своего типа браузеры и краулеры считают его двоичным.
    ".txt": "text/plain; charset=utf-8",
    # sitemap.xml: поисковик читает карту сайта только с типом XML.
    ".xml": "application/xml; charset=utf-8",
}

# ------------------------------------------------------------------ caching
# Текстуры и картинки (≈7 МБ) не меняются — браузер берёт их один раз.
# HTML/JS/CSS переписываются при каждом релизе и хэша в имени нет, поэтому
# они отдаются с «проверь на сервере»: пустой ответ 304 вместо 654 КБ.
CACHE_IMMUTABLE = "public, max-age=31536000, immutable"
CACHE_REVALIDATE = "no-cache"
CACHE_NEVER = "no-store"
# Персональные данные: браузеру можно держать копию, но каждый раз
# переспрашивать. Это и даёт 304 вместо повторной загрузки портрета.
CACHE_PRIVATE = "private, no-cache"

# Текстовые ответы жмём: JSON глоссария и матрицы сжимается в ~5 раз.
# KL_NOGZIP=1 выключает сжатие — удобно при диагностике странных клиентов.
GZIP_MIN = 1024
GZIP_OFF = os.environ.get("KL_NOGZIP") == "1"
GZIP_TYPES = {"application/json", "text/html", "text/css",
              "application/javascript", "text/javascript", "image/svg+xml"}


def _cache_for(ext: str) -> str:
    # robots.txt и sitemap.xml правятся руками и должны подхватываться
    # сразу, а не через год: кэш «навсегда» тут только помешал бы.
    # favicon.ico тоже правится при смене логотипа: браузер кэширует его
    # отдельно и надолго, поэтому «проверь на сервере», а не «навсегда».
    if ext in (".html", "", ".js", ".css", ".txt", ".xml", ".ico"):
        return CACHE_REVALIDATE
    return CACHE_IMMUTABLE


# Файлы, чья версия попадает в адрес как ?v=…
_ASSET_FILES = ("early.js", "admin_early.js", "app.js", "account.js", "tests.js",
                "i18n.js", "matrix.js", "cosmos.js", "cosmos.css", "style.css", "admin.js", 
                "admin.html", "faq.js",
                "favicon.svg", "favicon.ico", "apple-touch-icon.png",
                "icon-192.png", "icon-512.png")

# Кэш версии ассетов (находка П8 аудита).
_ASSET_VER_CACHE: str | None = None
_ASSET_VER_MTIME: float = 0.0


def _asset_version() -> str:
    """Отпечаток версии JS и CSS.

    Нужен, чтобы скрипты и стили можно было кэшировать надолго. При изменении
    файла меняется параметр ?v= в адресе, браузер видит новый URL и скачивает
    его заново — без «проверь на сервере» на каждый запрос. Без версии js/css
    приходилось отдавать с no-cache: релиз с битым скриптом дороже, чем
    лишние 304.
    """
    global _ASSET_VER_CACHE, _ASSET_VER_MTIME
    # Кэш на 5 секунд (находка П8 аудита: _asset_version делал stat на каждый
    # HTML-запрос; при 1000 визитах/мин — 1000 лишних stat).
    now = time.time()
    if _ASSET_VER_CACHE and now - _ASSET_VER_MTIME < 5.0:
        return _ASSET_VER_CACHE
    total = 0
    for name in _ASSET_FILES:
        try:
            st = os.stat(os.path.join(WEB, name))
        except OSError:
            continue
        total = (total * 31 + int(st.st_mtime) + st.st_size) & 0xFFFFFFFF
    _ASSET_VER_CACHE = format(total, "x")
    _ASSET_VER_MTIME = now
    return _ASSET_VER_CACHE


def _rub(amount: int) -> str:
    """Цена для витрины: 1490 -> «1 490 ₽» (пробел как разделитель тысяч)."""
    return f"{int(amount):,}".replace(",", " ") + " ₽"


def _inject_prices(data: bytes) -> bytes:
    """Подставить актуальные цены в HTML витрины тарифов.

    В prices.html вместо чисел стоят метки __PRICE_ADULT__, __PERMONTH_ADULT__
    и т.п. — их заполняем из billing, чтобы страница и касса не разошлись
    (особенно в тестовом режиме KL_TEST_PRICE=1, когда всё по 1 ₽).
    """
    for plan in ("adult", "family"):
        tag = plan.upper()
        data = data.replace(
            f"__PRICE_{tag}__".encode("ascii"),
            _rub(billing.price(plan)).encode("utf-8"))
        data = data.replace(
            f"__PERMONTH_{tag}__".encode("ascii"),
            _rub(billing.per_month(plan)).encode("utf-8"))
        # Числовая цена для JSON-LD (schema.org Product/Offer ждёт число, а не «1 490 ₽»).
        data = data.replace(
            f"__PRICE_{tag}_NUM__".encode("ascii"),
            str(billing.price(plan)).encode("ascii"))
    return data


# ---------------------------------------------------------------- общий хром
# Шапка и подвал у всего сайта одинаковые. Раньше у статических страниц
# (/about, /prices и остальные) была своя шапка — точка вместо эмблемы и три
# ссылки вместо вкладок приложения, — и переход «О проекте» выглядел уходом на
# другой сайт. Разметка живёт здесь одним куском, страницы подставляют её
# метками __SITE_TOP__ и __SITE_FOOT__ (как __ORIGIN__ и __PROF_COUNT__):
# править хром в двенадцати файлах по отдельности значило разойтись снова.
#
# Вкладки — ссылки, а не кнопки: на статической странице нет приложения,
# которое их обрабатывает. ?show= открывает нужную вкладку при загрузке
# (early.js читает этот параметр раньше первой отрисовки).
# «Тарифы» ведут в приложение (`?show=plans`), а не на /prices: человек,
# читающий /about, ждёт кнопку оплаты, а не ещё одной текстовой страницы.
# /prices остаётся в подвале — это поисковая страница, ей нужен свой адрес.
_SITE_TABS = (
    ("/", "Профиль", "profile"),
    ("/?show=portrait", "Портрет", "portrait"),
    ("/?show=professions", "Профессии", "professions"),
    ("/?show=matrix", "Матрица", "matrix"),
    ("/?show=cosmos", "Космос", "cosmos"),
    ("/?show=plans", "Тарифы", "plans"),
    ("/about", "О проекте", "about"),
)

# Какая вкладка считается активной на каждой странице. Страницы, которым в
# навигации приложения нет (документы, поисковые статьи), остаются без
# подсветки: подсвечивать «Профессии» на /kuda-9-klass было бы неправдой —
# это не вкладка приложения.
_SITE_ACTIVE = {
    "/prices": "plans",
    "/about": "about",
}

# Правый слот шапки. Он нужен лендингу: тот идёт из рекламы, и кнопка «Пройти
# бесплатно» в шапке — единственный способ вернуться к форме с любого экрана.
# Остальным страницам слот не нужен: у них действие — сама форма на главной.
_SITE_EXTRA = {
    "/landing": '<div class="who">\n'
                '    <a class="priceBtn lpTop" href="/">Пройти бесплатно</a>\n'
                '  </div>',
}


# Вкладки, которые гостю не положены: в приложении их скрывает
# paintGuestTabs (web/account.js), а шапку статических страниц рисует
# сервер — там список режется тем же правилом, иначе гость с /about видел
# бы «Портрет», «Профессии» и «Матрицу» и попадал на них за стену
# регистрации, чего в приложении ему не показывают.
_SITE_GUEST_HIDDEN = ("portrait", "professions", "matrix")


def _site_top(path: str, guest: bool = False) -> bytes:
    """Шапка статической страницы: эмблема и вкладки, как в приложении."""
    active = _SITE_ACTIVE.get(path, "")
    tabs = "".join(
        f'<a class="tab{" on" if key == active else ""}" href="{href}">{label}</a>'
        for href, label, key in _SITE_TABS
        if not (guest and key in _SITE_GUEST_HIDDEN))
    extra = _SITE_EXTRA.get(path, "")
    tail = ("\n  " + extra) if extra else ""
    return (
        '<header class="topbar">\n'
        '  <a class="brand" href="/"><img class="brandMark" src="img/logo-mark.png"'
        ' alt="" width="39" height="18"> CAREER&nbsp;LAB</a>\n'
        f'  <nav class="tabs">\n    {tabs}\n  </nav>{tail}\n'
        '</header>'
    ).encode("utf-8")


def _site_foot() -> bytes:
    """Подвал сайта: реквизиты и ссылки на документы — на любой странице."""
    return (
        '<footer class="siteFoot">\n'
        '  © 2026 Career Lab · ИП Иванов Валерий Евгеньевич ·\n'
        '  ИНН 772978632816 · ОГРНИП 326774600927538 ·\n'
        '  <a href="mailto:info@kariernayalab.ru">info@kariernayalab.ru</a>\n'
        '  <span class="footAge" title="Сервис рассчитан на взрослых и школьников;'
        ' согласие на обработку данных с 14 лет человек даёт сам, младше 14 —'
        ' законный представитель">6+</span>\n'
        '  <br>\n'
        '  <a href="/prices">Тарифы</a> ·\n'
        '  <a href="/offer">Публичная оферта</a> ·\n'
        '  <a href="/privacy">Политика конфиденциальности</a> ·\n'
        '  <a href="/contacts">Реквизиты и контакты</a> ·\n'
        '  <a href="/kuda">Как выбрать профессию</a> ·\n'
        '  <a href="/matrica-professii">Матрица судьбы и профессия</a> ·\n'
        '  <a href="/kuda-9-klass">После 9 класса</a> ·\n'
        '  <a href="/kuda-11-klass">После 11 класса</a> ·\n'
        '  <a href="/professii-dlya-introvertov">Профессии для интровертов</a> ·\n'
        '  <a href="/smena-professii">Сменить профессию</a> ·\n'
        '  <a href="/about">О проекте</a>\n'
        '</footer>'
    ).encode("utf-8")


def _inject_chrome(data: bytes, path: str, guest: bool = False) -> bytes:
    """Подставить общий хром в статическую страницу.

    Возвращает данные как есть, если меток в файле нет: хром нужен не всем
    страницам (лендинг под рекламу живёт отдельно).
    """
    if b"__SITE_TOP__" in data:
        data = data.replace(b"__SITE_TOP__", _site_top(path, guest))
    if b"__SITE_FOOT__" in data:
        data = data.replace(b"__SITE_FOOT__", _site_foot())
    return data


# Отпечаток хрома для ETag страницы. Хром подставляется сервером, а ETag
# считается по файлу на диске: без этой метки правка вкладок оставила бы
# браузеру 304 со старым хромом. Считается один раз — состав хрома в
# рантайме не меняется, а на каждый запрос хэш считать незачем.
# Два отпечатка: гость и вошедший видят разный список вкладок, поэтому
# ETag обязан различаться — иначе браузер получил бы 304 с чужим хромом.
_CHROME_STAMP = hashlib.sha1(
    _site_top("/") + _site_foot()).hexdigest()[:8]
_CHROME_STAMP_GUEST = hashlib.sha1(
    _site_top("/", True) + _site_foot()).hexdigest()[:8]


# ----------------------------------------------------------------- analytics
# Источник визита определяется по переходу: с какой страницы человек пришёл.
# Свой адрес отбрасываем — это ход по сайту изнутри, а не новая волна.
SOURCE_HOSTS = (
    ("vk.com", "vk"), ("vk.ru", "vk"), ("t.me", "tg"), ("telegram", "tg"),
    ("yandex.", "yandex"), ("google.", "google"), ("dzen.ru", "other"),
    ("zen.yandex", "yandex"), ("youtube.com", "other"), ("ok.ru", "other"),
)


# Метки utm_source, которые узнаём в адресе. Сравниваем по вхождению, а не
# по первому слову домена: иначе «t.me» ловил бы любую метку с буквой «t».
_UTM_SOURCES = (
    ("vk", "vk"), ("vkontakte", "vk"), ("tg", "tg"), ("telegram", "tg"),
    ("yandex", "yandex"), ("google", "google"), ("direct", "direct"),
    ("share", "share"), ("school", "school"),
)


def _source_of(referer: str, host: str, utm: str) -> str:
    if utm:
        u = utm.strip().lower()
        for needle, name in _UTM_SOURCES:
            if needle in u:
                return name
        return "other"
    if not referer:
        return "direct"
    ref = referer.lower()
    if host and host.lower() in ref:
        return "direct"
    for needle, name in SOURCE_HOSTS:
        if needle in ref:
            return name
    return "other"


def _ref_parts(referer: str, host: str) -> tuple[str, str]:
    """Откуда пришёл: хост сайта-источника и признак «внутри сайта».

    Возвращает пару (refhost, refint). refhost — адрес чужого сайта, с
    которого перешли (чтобы «Другие сайты» в консоли раскрывались в
    конкретные адреса); refint — «1», если реферер — страница самого
    сайта (человек ходит по сайту, а это не новый приход). Пустая пара —
    заход без реферера: адрес в строке, закладка или ссылка без метки.
    """
    ref = (referer or "").strip()
    if not ref:
        return "", ""
    try:
        got = (urlparse(ref).netloc or "").lower()
    except ValueError:
        return "", ""
    if not got:
        return "", ""
    if host and got == host.lower():
        return got, "1"
    return got, ""


def _utm_of(query: dict) -> str:
    """Метка кампании из адреса одной строкой: utm_source/utm_medium/utm_campaign.

    Пустые части пропускаем, всё вместе обрезаем до 160 символов — это предел
    поля utm в журнале аналитики.
    """
    parts = []
    for key in ("utm_source", "utm_medium", "utm_campaign"):
        value = (query.get(key) or [""])[0].strip()
        if value:
            parts.append(value[:60])
    return "/".join(parts)[:160]


def _ref_of(query: dict) -> str:
    """Кто поделился ссылкой или откуда пришли: ?ref=... (до 80 символов)."""
    return (query.get("ref") or [""])[0].strip()[:80]


def _device_of(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if "ipad" in ua or "tablet" in ua:
        return "tablet"
    if "mobile" in ua or "android" in ua or "iphone" in ua:
        return "phone"
    return "desktop"


def _cookie(headers, name: str) -> str:
    raw = headers.get("Cookie") or ""
    for part in raw.split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value
    return ""


RE_IP = re.compile(r"^[0-9]{1,3}(\.[0-9]{1,3}){3}$|^[0-9a-fA-F:]{3,45}$")

# Вебхуки платёжной системы обрабатываются под общей блокировкой: два
# параллельных уведомления одного заказа иначе могут одновременно пройти
# проверку «ещё не оплачен» и дважды выдать тариф.
_WEBHOOK_LOCK = threading.Lock()

# Проверка статуса заказа при возвращении с оплаты: переспрашивать ЮKassa
# чаще раза в несколько секунд незачем, а страница возврата опрашивает
# статус несколько раз.
_ORDER_PROBE: dict[str, float] = {}
_ORDER_PROBE_LOCK = threading.Lock()
ORDER_PROBE_SECONDS = 5.0


def _visitor_ip(headers, remote: str) -> str:
    """Адрес клиента для учёта попыток входа.

    На сервере приложение стоит за nginx, и без этого все посетители
    выглядят как один адрес 127.0.0.1: одна неудачная попытка чужого
    человека блокировала бы вход всем. X-Forwarded-For берём только
    от соседа по машине — иначе его может подделать кто угодно.
    """
    if remote in ("127.0.0.1", "::1"):
        raw = headers.get("X-Forwarded-For") or ""
        first = raw.split(",")[0].strip()
        if RE_IP.match(first):
            return first
    return remote


# Наборы тестов по возрасту. Сервер отдаёт только тот, который человеку
# положен: иначе «детские» тесты взрослому можно было бы включить из консоли
# браузера, поменяв localStorage. Возраст берётся из даты рождения аккаунта.
KID_TESTS = ("riasec_k0", "riasec_k1", "riasec_k2")
ADULT_TESTS = ("bigfive", "riasec", "anchors", "learning", "temperament")
KID_MAX_AGE = 18
# 1–4 класс: формулировки старших наборов («профессия», «ЕГЭ») второкласснику
# не понятны, поэтому младшим отдаётся только младший набор riasec_k0.
K0_MAX_AGE = 9


def _age_from(iso: str) -> int | None:
    """Полных лет на сегодня по дате ГГГГ-ММ-ДД. None — если дата не понята."""
    try:
        d = date.fromisoformat((iso or "")[:10])
    except ValueError:
        return None
    today = date.today()
    return today.year - d.year - ((today.month, today.day) < (d.month, d.day))


def _is_kid(age: int | None) -> bool:
    return age is not None and age <= KID_MAX_AGE


def _wants_tests(query) -> bool:
    """Учитывать ли тесты в расчёте профессий.

    По умолчанию — да: тесты дают коррекцию формата и темпа. `tests=0` —
    чтение «по дате рождения»: только символические слои (traits_base).
    """
    return (query.get("tests", ["1"])[0] or "1") != "0"


def _kid_tests_for(age: int | None) -> tuple[str, ...]:
    """Какие школьные наборы положены по возрасту.

    6–9 лет (1–4 класс) — только младший набор: остальные написаны про
    старшую школу. 10–18 — оба школьных, как и раньше.
    """
    if age is not None and age <= K0_MAX_AGE:
        return ("riasec_k0",)
    return ("riasec_k1", "riasec_k2")


def _limits_for(plan: str) -> dict:
    """Сколько анкет и взрослых допускает тариф.

    Для плана вне витрины (устаревший «free» и т.п.) возвращаем name=None:
    интерфейс не должен рисовать «Школьный» у аккаунта без выбранного тарифа.
    """
    p = billing.PLANS.get(plan or "")
    return {
        "plan": plan or "",
        "name": p["name"] if p else None,
        "profiles": int(p.get("profiles", 1)) if p else 1,
        "adults": int(p.get("adults", 1)) if p else 1,
        "period_days": int(p.get("period_days", billing.PERIOD_DAYS)) if p else billing.PERIOD_DAYS,
    }


def _usage(owner_id: int) -> dict:
    """Сколько анкет уже занято и сколько из них взрослых."""
    items = storage.list_profiles(owner_id)
    adults = 0
    for it in items:
        age = _age_from(it.get("date") or "")
        if age is None or age > KID_MAX_AGE:
            adults += 1
    return {"total": len(items), "adults": adults}


def _family_brief(user: dict | None) -> dict:
    """Краткие признаки связей для шапки и вкладки «Семья».

    invited_by — кто пригласил (имя и почта): ребёнку это показывается
    уведомлением в профиле, чтобы не заходить ради него на отдельную вкладку.
    """
    st = accounts.family_state(user)
    inv = st.get("invited") or None
    return {"invited": bool(inv),
            "invited_by": ({"name": inv.get("parent_name") or "",
                            "email": inv.get("parent_email") or ""}
                           if inv else None),
            "parent": bool(st.get("parent")),
            "children": len(st.get("children") or [])}


def _family_profile(child_id: int) -> dict | None:
    """Краткая карточка анкеты ребёнка для вкладки «Семья».

    Полную анкету родитель получает через обычный /api/profiles/<id>:
    доступ туда открывает _profile — для подтверждённой связи.
    """
    items = storage.list_profiles(child_id)
    if not items:
        return None
    p = items[0]
    # Названия пройденных тестов: родителю видно, какие именно тесты прошёл
    # ребёнок, а не только «тесты есть».
    tests = []
    try:
        full = storage.load_profile(p.get("id")) or {}
        bank = testbank.bank()
        for key in (full.get("tests") or {}):
            info = bank.get(key) or {}
            tests.append(info.get("title") or key)
    except Exception:
        tests = []
    return {"id": p.get("id"), "name": p.get("name") or "",
            "date": p.get("date") or "", "place": p.get("place") or "",
            "has_tests": bool(p.get("has_tests")), "tests": tests,
            "confidence": p.get("confidence"),
            "updated_at": p.get("updated_at") or ""}


def _is_https(headers) -> bool:
    """Пришёл ли запрос по HTTPS.

    Приложение всегда стоит за nginx, поэтому схему сообщает заголовок
    X-Forwarded-Proto. Локальный запуск идёт по HTTP, и там Secure-куку
    браузер молча выбросил бы — вход перестал бы работать. Поэтому флаг
    включается только когда HTTPS действительно есть.
    """
    proto = (headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
    return proto == "https"


# Заголовки безопасности. Отдаются на каждый ответ, включая ошибки:
# без них браузер может угадывать тип файла, встраивать сайт в чужой
# iframe и отправлять адрес страницы наружу по Referer.
def _security_headers(headers) -> list[tuple[str, str]]:
    out = [
        # Запрет угадывать MIME: иначе .json можно выдать за HTML и выполнить.
        ("X-Content-Type-Options", "nosniff"),
        # Сайт нельзя встроить в чужую рамку — защита от кликджекинга.
        ("X-Frame-Options", "DENY"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
        # Геолокация, камера и микрофон приложению не нужны вовсе.
        ("Permissions-Policy", "geolocation=(), microphone=(), camera=()"),
        # Строгий CSP: скрипты только свои, кадров нет, форма уходит только
        # на свой адрес. 'unsafe-inline' оставлен для стилей — их в проекте
        # много и они задаются из JS через атрибут style.
        ("Content-Security-Policy",
         "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
         "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
         "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; "
         "form-action 'self'"),
    ]
    if _is_https(headers):
        # Браузер год не будет пробовать http для этого домена.
        out.append(("Strict-Transport-Security",
                    "max-age=31536000; includeSubDomains"))
    return out



RE_PROFILE = re.compile(r"^/api/profiles/([^/]+)$")
RE_PORTRAIT = re.compile(r"^/api/profiles/([^/]+)/portrait$")
RE_TESTS = re.compile(r"^/api/profiles/([^/]+)/tests$")
RE_SPACE = re.compile(r"^/api/profiles/([^/]+)/space$")
RE_EXPORT = re.compile(r"^/api/profiles/([^/]+)/export$")
RE_FORECAST = re.compile(r"^/api/profiles/([^/]+)/forecast$")
RE_TYPOLOGY = re.compile(r"^/api/profiles/([^/]+)/typology$")
RE_ORDER_STATUS = re.compile(r"^/api/orders/(o_[a-z0-9]{10,20})$")

# Юридические страницы: адрес без .html. Платёжная система, банк и человек
# ссылаются на «/offer», а не на «/offer.html».
PAGES = {
    "/prices": "/prices.html",
    "/offer": "/offer.html",
    "/privacy": "/privacy.html",
    "/contacts": "/contacts.html",
    "/about": "/about.html",
    "/kuda": "/faq.html",
    "/matrica-professii": "/matrica-professii.html",
    "/landing": "/landing.html",
    # Поисковые страницы под конкретные запросы: «кем стать после 9/11
    # класса», «профессии для интровертов», «сменить профессию».
    "/kuda-9-klass": "/kuda-9-klass.html",
    "/kuda-11-klass": "/kuda-11-klass.html",
    "/professii-dlya-introvertov": "/professii-dlya-introvertov.html",
    "/smena-professii": "/smena-professii.html",
}

# Публичные HTML-страницы, на которых считается визит: главная и всё из PAGES.
# Консоль (/admin) сюда не входит — её заходы владельца не статистика.
_VISIT_PAGES = {"/index.html", *PAGES.values()}



class _TooLarge(Exception):
    """Тело запроса больше допустимого. Отдельный класс, чтобы _post
    отвечал 413, а не 400 «плохой JSON»."""


class Handler(BaseHTTPRequestHandler):
    server_version = "CareerLab/1.0"
    # Потолок тела запроса. Тот же, что client_max_body_size в nginx:
    # приложение не должно зависеть от прокси — локально nginx нет, и без
    # этого лимита один запрос на несколько гигабайт положил бы сервер.
    MAX_BODY = 4 * 1024 * 1024
    # HTTP/1.1 включает keep-alive: один TCP-канал на пачку запросов вместо
    # нового рукопожатия на каждый файл. Content-Length отдаём везде, поэтому
    # соединение не зависает в ожидании конца тела.
    protocol_version = "HTTP/1.1"
    # Медленный клиент не должен держать поток вечно (slowloris).
    timeout = 30
    disable_nagle_algorithm = True

    def log_message(self, fmt, *args):
        # Отладочный журнал включается переменной KL_LOG=1: без неё сервер
        # молчит, чтобы не засорять консоль.
        if os.environ.get("KL_LOG") == "1":
            try:
                with open(os.path.join(HERE, "careerlab-requests.log"), "a",
                          encoding="utf-8") as f:
                    f.write(f"{time.strftime('%H:%M:%S')} [{threading.get_ident()}] "
                            f"{self.command} {self.path} -> {args[1] if len(args) > 1 else ''}\n")
            except OSError:
                pass

    # ---------------------------------------------------------- plumbing
    def _send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8",
              cache: str = CACHE_NEVER, etag: str | None = None,
              extra: list[tuple[str, str]] | None = None):
        # gzip только для текста и только если клиент умеет его читать.
        encoding = None
        base_type = ctype.split(";")[0]
        if (not GZIP_OFF and len(body) >= GZIP_MIN and base_type in GZIP_TYPES
                and "gzip" in (self.headers.get("Accept-Encoding") or "")):
            body = gzip.compress(body, compresslevel=6)
            encoding = "gzip"

        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        if etag:
            self.send_header("ETag", etag)
        if base_type in GZIP_TYPES:
            self.send_header("Vary", "Accept-Encoding")
        if encoding:
            self.send_header("Content-Encoding", encoding)
        for key, value in _security_headers(self.headers):
            self.send_header(key, value)
        for key, value in (extra or []):
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _not_modified(self, etag: str, cache: str,
                      extra: list[tuple[str, str]] | None = None):
        # 304 не имеет тела: браузер берёт файл из своего кэша. Заголовки
        # безопасности ставим и на него: браузер применяет их к кэшированной
        # копии, и без них защита зависит от того, какой ответ дошёл раньше.
        self.send_response(304)
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", cache)
        for key, value in _security_headers(self.headers):
            self.send_header(key, value)
        for key, value in (extra or []):
            self.send_header(key, value)
        self.end_headers()

    def _json(self, obj, code: int = 200, cache: str = CACHE_NEVER,
              extra: list[tuple[str, str]] | None = None,
              etag: str | None = None):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", cache, etag=etag,
                   extra=extra)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > self.MAX_BODY:
            raise _TooLarge()
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _fail(self, exc: Exception, code: int = 500,
              msg: str = "внутренняя ошибка сервера"):
        """Ошибка клиенту — нейтральная, детали — только в журнал сервера.

        Тип исключения и его текст выдают наружу пути к файлам, имена
        библиотек и фрагменты SQL: по ним строят дальнейшие атаки.
        """
        self.log_message("error: %s: %s", type(exc).__name__, exc)
        self._error(msg, code)

    def _error(self, msg: str, code: int = 400):
        self._json({"error": msg}, code)

    # ------------------------------------------------------- авторизация
    def _user(self) -> dict | None:
        """Аккаунт по куке сессии, или None."""
        return accounts.user_by_token(_cookie(self.headers, accounts.COOKIE))

    def _profile(self, pid: str) -> dict | None:
        """Единственная дверь к чужому профилю.

        В локальном режиме компьютер один, и проверка не нужна. На сервере
        профиль отдаётся только владельцу; чужой id возвращается как «нет
        такого» — так нельзя даже проверить, существует ли профиль с таким
        именем.
        """
        prof = storage.load_profile(pid)
        if not prof:
            return None
        # Небо старых анкет (сохранённых до появления 8 планет в celestial)
        # досчитываем на лету: иначе звёздная карта остаётся без планет.
        # Делается до readings/aspects — они строятся уже от полного неба.
        prof["sky"] = ensure_sky(prof)
        # Выводы по слоям (матрица, небо, имя) досчитываются на лету: у анкет,
        # сохранённых до этого поля, их нет, а формулировки текста могут
        # поменяться. Расчёт детерминированный и дешёвый, зато одна дверь
        # закрывает всех — и вкладку «Профиль», и выгрузку в Word.
        prof["readings"] = readings.build(prof)
        # Аспекты карты — для звёздной карты неба рождения во вкладке
        # «Профиль». У старых анкет поля нет, пересчитываем здесь же.
        prof["aspects"] = birth_aspects(prof.get("sky") or {})
        if not MULTIUSER:
            return prof
        user = self._user()
        if not user:
            return None
        # Закрытый аккаунт данных не получает: иначе блокировка обходилась бы
        # через /api/cosmos или любой другой маршрут, который отдаёт анкету.
        if not accounts.access_state(user).get("ok"):
            return None
        owner = storage.owner_of(pid)
        if owner is None:
            # Профиль создан до появления аккаунтов. Забрать его может
            # только владелец: адрес анкеты предсказуем (имя и дата
            # рождения), и по правилу «первому пришедшему» любой
            # зарегистрированный мог бы присвоить чужие старые данные.
            # Первый зарегистрированный аккаунт получает все такие анкеты
            # сразу при регистрации (см. accounts.register).
            if user.get("role") != "owner":
                return None
            storage.claim(pid, user["id"])
            return prof
        if owner == user["id"]:
            return prof
        # Родитель с семейным тарифом видит данные ребёнка из связанного
        # аккаунта: анкета, ответы тестов и расчёты. Связь подтверждает
        # сам ребёнок — кнопкой «Принять» в своём аккаунте
        # (см. accounts.family_accept).
        if accounts.family_can_view(user, owner):
            return prof
        return None

    def _auth_required(self):
        """None если вход есть, иначе True — ответ 401 уже отправлен."""
        if not MULTIUSER:
            return None
        if self._user():
            return None
        self._json({"error": "нужен вход", "auth": True}, 401)
        return True

    def _blocked(self, user: dict | None):
        """Готовый ответ, если аккаунт закрыт (вырос из школьного / истёк год).

        None — работать можно. Проверка стоит на данных, а не на всём сразу:
        войти, посмотреть тарифы, оплатить и удалить аккаунт закрытый
        человек может — иначе из блокировки не было бы выхода.
        """
        if not MULTIUSER or not user:
            return None
        state = accounts.access_state(user)
        if state.get("ok"):
            return None
        self._json({
            "error": state["message"],
            "blocked": True,
            "reason": state.get("reason") or "",
        }, 403)
        return True

    def _limit_error(self, user: dict, new_age: int | None = None):
        """Проверить лимит анкет тарифа. None — можно, иначе готовый ответ.

        Лимит живёт на сервере, а не в интерфейсе: иначе «до десяти человек»
        с витрины обходится одним запросом. Для семейного тарифа отдельно
        считается число взрослых — их не больше двух, остальные места детские.
        """
        limits = _limits_for(user.get("plan") or "school")
        usage = _usage(user["id"])
        if usage["total"] >= limits["profiles"]:
            self._json({
                "error": f"тариф «{limits['name']}»: не больше "
                         f"{limits['profiles']} анкет. Оформите семейный, "
                         f"чтобы добавить ещё людей.",
                "limit": True,
            }, 403)
            # Возвращаем True, а не результат _json: он пустой, и вызывающий
            # код принимал отказ за разрешение — анкета создавалась, хотя
            # человек уже получил 403.
            return True
        is_adult = new_age is None or new_age > KID_MAX_AGE
        if is_adult and usage["adults"] >= limits["adults"]:
            self._json({
                "error": f"в тарифе «{limits['name']}» взрослых не больше "
                         f"{limits['adults']}. Для ребёнка укажите его дату "
                         f"рождения.",
                "limit": True,
            }, 403)
            return True
        # Удаление анкеты место не возвращает: иначе «создал, удалил,
        # создал следующего» давало бы доступ любому числу людей за одну
        # оплату. Считаем созданные за оплаченный период (для платных
        # тарифов; школьный бесплатный и без этого ограничения).
        plan = user.get("plan") or "school"
        if billing.price(plan) > 0:
            used = accounts.slots_used(user["id"])
            if used >= limits["profiles"]:
                self._json({
                    "error": f"тариф «{limits['name']}»: за оплаченный период "
                             f"можно создать не больше {limits['profiles']} "
                             "анкет. Удалённая анкета место не возвращает. "
                             "Если нужен другой человек — напишите на "
                             "info@kariernayalab.ru.",
                    "limit": True,
                }, 403)
                return True
        return None

    def _writable(self, pid=None, new_age: int | None = None):
        """Может ли текущий пользователь писать анкету pid.

        pid=None — проверка «можно ли создавать новые анкеты» (для
        импорта). Возвращает (ответ-за-отказ, id владельца для записи).
        Отказ — всегда True, а не None: ответ уже отправлен.
        """
        if not MULTIUSER:
            return None, None
        user = self._user()
        if not user:
            self._auth_required()
            return True, None
        # Закрытый аккаунт (вырос из школьного тарифа или истёк оплаченный
        # год) новые анкеты не создаёт и старые не переписывает.
        if self._blocked(user):
            return True, None
        if pid is None:
            denied = self._limit_error(user, new_age)
            return (denied, None) if denied else (None, user["id"])
        owner = storage.owner_of(pid)
        if owner is not None and owner != user["id"]:
            self._json({"error": "анкета принадлежит другому"}, 403)
            return True, None
        if owner is None:
            # Анкеты ещё нет — это создание, значит действует лимит тарифа.
            denied = self._limit_error(user, new_age)
            if denied:
                return denied, None
        return None, user["id"]


    def _session_cookie(self, token: str, max_age: int | None = None) -> str:
        # HttpOnly — скрипт на странице токен не прочитает. SameSite=Lax
        # не отдаёт куку при переходе с чужого сайта (защита от CSRF).
        # Secure ставится только на HTTPS: по HTTP браузер такую куку
        # молча выбросит, и локальный запуск потеряет вход.
        age = max_age if max_age is not None else accounts.SESSION_DAYS * 86400
        secure = "; Secure" if _is_https(self.headers) else ""
        return (f"{accounts.COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; "
                f"Max-Age={age}{secure}")

    def _cookie(self, name: str) -> str:
        """Значение куки запроса (нужно маршрутам входа в core/api_auth.py)."""
        return _cookie(self.headers, name)

    @property
    def multiuser(self) -> bool:
        return MULTIUSER

    def _auth_routes(self, path: str, data: dict):
        """POST-маршруты входа и регистрации — в core/api_auth.py."""
        return api_auth.handle(self, path, data)


    def _payment_webhook(self, doc: dict):
        """Подтверждение оплаты от ЮKassa.

        Тело запроса — только подсказка «проверь этот платёж». Статус и сумму
        берём из ответа API ЮKassa: так подделанный вебхук не выдаст доступ
        бесплатно.
        """
        if not payments.configured():
            return self._error("оплата не настроена", 503)
        # Ограничение частоты: без него любой, кто знает адрес вебхука,
        # заставляет сервер переспрашивать ЮKassa и засоряет журнал.
        # Уведомлений от платёжки немного — 20 за 5 минут с адреса хватает.
        key = "webhook:" + self._ip()
        wait = accounts.hit(key)
        if wait:
            return self._json(
                {"ok": False,
                 "error": f"слишком много запросов, подождите {wait // 60 + 1} мин"},
                429)
        if not isinstance(doc, dict):
            return self._error("плохое уведомление", 400)
        event = str(doc.get("event") or "")
        obj = doc.get("object") or {}
        pid = str(obj.get("id") or "") if isinstance(obj, dict) else ""

        # Возврат средств: заказ помечается возвращённым, действие — в журнал.
        # Тариф автоматически не снимается: это решение владельца, но возврат
        # виден в кассе и журнале, и по нему можно принять решение вручную.
        if event.startswith("refund."):
            return self._refund_webhook(obj)

        if not pid or not event.startswith("payment."):
            # Не наше событие — отвечаем 200, иначе ЮKassa будет повторять.
            return self._json({"ok": True})

        try:
            payment = payments.fetch_payment(pid)
        except Exception as exc:
            # Детали ошибки платёжной системы — в журнал, клиенту — нейтрально.
            self.log_message("webhook: fetch failed: %s: %s",
                             type(exc).__name__, exc)
            return self._error("не удалось проверить платёж", 502)
        if not payment:
            return self._json({"ok": True})

        order_id = payments.order_from_payment(payment)
        self._grant_order(order_id, payment)
        return self._json({"ok": True})

    def _grant_order(self, order_id: str, payment: dict | None) -> dict:
        """Перепроверить платёж и выдать доступ. Один путь для всех случаев.

        Вызывается из двух мест: из вебхука ЮKassa и из проверки статуса
        заказа, когда человек вернулся со страницы оплаты. Второе нужно
        потому, что уведомление может не дойти: тогда заказ оставался
        «created», доступ не открывался, и человек платил без результата.
        Статус при этом всё равно берётся из ответа ЮKassa, а не из запроса:
        «оплачено» сервер ставит сам, после перепроверки.
        """
        out = {"status": "created", "plan": "", "granted": False}
        if not payments.configured() or not order_id:
            return out
        # Под блокировкой: два параллельных запроса одного заказа не должны
        # одновременно пройти проверку «ещё не оплачен» и дважды выдать тариф.
        with _WEBHOOK_LOCK:
            order = billing.find_order(order_id)
            if not order:
                audit.log("pay_ok", who="yookassa", ip=self._ip(),
                          order=order_id, note="заказ не найден")
                return out

            if str(order.get("status") or "") == "paid":
                # Заказ уже оплачен. ЮKassa может прислать одно и то же
                # уведомление повторно (ретраи, дубли) — без этой проверки
                # каждый повтор продлевал бы тариф ещё на год бесплатно:
                # grant_plan считает срок от текущего plan_until.
                out.update({"status": "paid",
                            "plan": str(order.get("plan") or "")})
                return out

            if not payments.is_paid(payment or {}):
                return out

            if payments.paid_amount(payment) < int(order.get("price") or 0):
                audit.log("pay_ok", who="yookassa", ip=self._ip(),
                          order=order_id, note="сумма меньше цены тарифа")
                return out

            plan = str(order.get("plan") or "")
            if plan not in billing.PLANS:
                return out

            user = None
            if order.get("user_id"):
                try:
                    user = accounts.by_id(int(order["user_id"]))
                except (TypeError, ValueError):
                    user = None
            if not user and order.get("email"):
                user = accounts.by_email(str(order["email"]))
            if not user:
                audit.log("pay_ok", who="yookassa", ip=self._ip(),
                          order=order_id, note="аккаунт для заказа не найден")
                return out

            days = int(billing.PLANS[plan].get("period_days") or billing.PERIOD_DAYS)
            billing.mark_paid(order_id, provider="yookassa",
                              receipt=str((payment or {}).get("id") or ""))
            if order.get("upgrade"):
                # Доплата: год уже оплачен старым тарифом — меняем только
                # тариф, срок не продлеваем (иначе доплата 1000 ₽ давала бы
                # второй год). Письмо объясняет, что именно изменилось.
                fresh = accounts.upgrade_plan(user["id"], plan)
                audit.log("pay_upgrade", who=str(user.get("email") or ""),
                          ip=self._ip(), order=order_id, plan=plan)
                try:
                    mailer.send_plan_upgraded(
                        fresh.get("email") or "", fresh.get("name") or "",
                        billing.PLANS[plan]["name"],
                        (fresh.get("plan_until") or "")[:10])
                except Exception:
                    pass
            else:
                accounts.grant_plan(user["id"], plan, days)
                audit.log("pay_ok", who=str(user.get("email") or ""), ip=self._ip(),
                          order=order_id, plan=plan, days=days)
            out.update({"status": "paid", "plan": plan, "granted": True,
                        "upgrade": bool(order.get("upgrade")),
                        "until": ""})
            # Шаг воронки «оплатил». Пишется сервером, а не браузером:
            # человек мог не вернуться на сайт, а вебхук приходит без
            # браузера — иначе воронка всегда пустая.
            cid = str(order.get("cid") or "")
            if analytics.valid_cid(cid):
                analytics.record("pay", cid, src="",
                                 uid=order.get("user_id") or "")
            return out

    def _order_status(self, order_id: str) -> tuple[int, dict] | None:
        """Статус заказа для человека, вернувшегося с оплаты.

        Отвечает только владельцу заказа: чужой номер не раскрывает ничего,
        кроме факта существования. Если заказ ещё «created» и ключи ЮKassa
        есть, статус переспрашивается у платёжной системы — доступ открывается
        и без вебхука.
        """
        user = self._user()
        if not user:
            return 401, {"error": "нужен вход"}
        order = billing.find_order(order_id)
        if not order:
            return 404, {"error": "заказ не найден"}
        if order.get("user_id") and int(order["user_id"]) != int(user["id"]):
            return 404, {"error": "заказ не найден"}
        status = str(order.get("status") or "created")
        granted = False
        # Статус самого платежа в ЮKassa. Нужен клиенту, чтобы не ждать:
        # «canceled» означает, что человек отменил оплату на странице банка,
        # и подтверждение не придёт никогда — крутить опрос незачем.
        pay_status = ""
        if status != "paid" and payments.configured():
            pid = str(order.get("payment") or "")
            # Переспрашивать чаще раза в несколько секунд незачем: страница
            # возврата опрашивает статус, а ЮKassa подтверждает не мгновенно.
            last = _ORDER_PROBE.get(order_id, 0.0)
            if time.time() - last >= ORDER_PROBE_SECONDS:
                with _ORDER_PROBE_LOCK:
                    _ORDER_PROBE[order_id] = time.time()
                try:
                    payment = payments.fetch_payment(pid)
                except Exception as exc:
                    self.log_message("order probe failed: %s: %s",
                                     type(exc).__name__, exc)
                    payment = None
                if payment:
                    pay_status = str(payment.get("status") or "")
                    res = self._grant_order(order_id, payment)
                    status = res.get("status") or status
                    granted = bool(res.get("granted"))
        return 200, {"order": order_id, "status": status, "paid": status == "paid",
                     "granted": granted, "plan": order.get("plan") or "",
                     "amount": int(order.get("price") or 0),
                     "payment_status": pay_status}

    def _refund_webhook(self, obj: dict):
        """Уведомление о возврате: пометить заказ возвращённым, записать в журнал.

        В объекте возврата — номер платежа, а не заказа: переспрашиваем
        ЮKassa, чтобы получить metadata с номером заказа.
        """
        pay_id = str(obj.get("payment_id") or "") if isinstance(obj, dict) else ""
        payment = payments.fetch_payment(pay_id) if pay_id else None
        order_id = payments.order_from_payment(payment) if payment else ""
        order = billing.find_order(order_id) if order_id else None
        if order and str(order.get("status") or "") == "paid":
            billing.mark_refunded(order_id, provider="yookassa", receipt=pay_id)
            audit.log("pay_refund", who="yookassa", ip=self._ip(),
                      order=order_id, note="платёж возвращён")
        return self._json({"ok": True})

    def _origin(self) -> str:
        """Полный адрес сайта для og:image: «https://домен/» с косой чертой.

        Домен берём из заголовка Host, а не из конфига: приложение одинаково
        работает и на 127.0.0.1, и на локальном IP, и на будущем сайте.
        За nginx схема приходит в X-Forwarded-Proto — иначе картинка уехала бы
        по http, а мессенджеры такое не принимают.
        """
        host = (self.headers.get("Host") or "").strip()
        # Только то, что бывает в имени хоста и порту. Всё прочее — подделка
        # заголовка или мусор: подставляем localhost, чтобы не сломать страницу.
        if not host or len(host) > 120 or any(
                c not in "abcdefghijklmnopqrstuvwxyz"
                        "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-:[]"
                for c in host):
            host = "127.0.0.1:8010"
        proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip()
        scheme = proto if proto in ("http", "https") else "http"
        return f"{scheme}://{host}/"

    def _same_origin(self) -> bool:
        """Разрешён ли этот изменяющий запрос.

        Браузер при POST с чужой страницы всегда ставит Origin (а старые
        версии — хотя бы Referer) с адресом той страницы. Если адрес чужой,
        запрос пришёл не с нашего сайта: например, форма на стороннем ресурсе
        пытается войти или удалить анкету от имени вошедшего человека.

        Отсутствие обоих заголовков не считается отказом: их не шлют
        консольные клиенты и часть тестов, а подделать отсутствие проще, чем
        подделать совпадение. Решающую роль играет кука SameSite=Lax,
        которая при межсайтовом POST вообще не уходит.
        """
        host = (self.headers.get("Host") or "").strip().lower()
        if not host:
            return True
        origin = (self.headers.get("Origin") or "").strip().lower()
        referer = (self.headers.get("Referer") or "").strip().lower()
        for raw in (origin, referer):
            if not raw:
                continue
            got = (urlparse(raw).netloc or "").lower()
            if got and got != host:
                return False
        return True

    def _visitor(self, query: dict) -> tuple[str, str | None]:
        """cid посетителя + кука, если его ещё нет. Пишет визит один раз.

        Визит фиксируется на сервере, а не скриптом в браузере: так он
        считается, даже если у человека отключён JavaScript или стоит
        блокировщик. События вкладок и тестов приходят отдельно, POST-ом.
        """
        if getattr(self, "_cid", None):
            return self._cid, None
        cid = _cookie(self.headers, "kl_cid")
        referer = self.headers.get("Referer") or ""
        utm = (query.get("utm_source") or [""])[0]
        src = _source_of(referer, self.server.server_name, utm)
        refhost, refint = _ref_parts(referer, self.server.server_name)
        camp = _utm_of(query)
        ref = _ref_of(query)
        dev = _device_of(self.headers.get("User-Agent") or "")
        cookie = None
        if not cid or not analytics.valid_cid(cid):
            cid = analytics.new_cid()
            # HttpOnly: счётчик читает только сервер, скрипту на странице он
            # не нужен — код посетителя не должен уметь подменять чужую
            # статистику.
            secure = "; Secure" if _is_https(self.headers) else ""
            cookie = (f"kl_cid={cid}; Path=/; HttpOnly; Max-Age=31536000; "
                      f"SameSite=Lax{secure}")
        if self.command != "HEAD":
            # Визиты владельца не считаем в статистику: консоль должна
            # показывать реальных посетителей, а не заходы администратора
            # и отладки. Проверяем по роли в сессии, а не по флагу фронта.
            user = self._user()
            if not accounts.is_owner(user):
                analytics.record("visit", cid, src=src, dev=dev,
                                 utm=camp, ref=ref,
                                 refhost=refhost, refint=refint,
                                 path=(self.path or "").split("?", 1)[0],
                                 ip=self._ip(),
                                 ua=self.headers.get("User-Agent") or "",
                                 uid=(user or {}).get("id") or "")
        self._cid = cid
        return cid, cookie

    def do_GET(self):
        # Запросы самой консоли не считаем: иначе автообновление блока
        # «Нагрузка» каждые 15 секунд выглядело бы как нагрузка сама по себе.
        if not self.path.startswith("/api/admin/"):
            load.note_request()
        try:
            self._get()
        except BrokenPipeError:
            pass
        except Exception as exc:
            try:
                self._fail(exc)
            except Exception:
                pass
            # Ответ мог оборваться на середине: соединение закрываем,
            # чтобы хвост не прочитался как начало следующего запроса.
            self.close_connection = True

    def do_HEAD(self):
        """HEAD как GET без тела.

        Без этого метода сервер отвечал 501 на любой HEAD, а так проверяют
        доступность сайта мониторинги и часть поисковых краулеров: для них
        «сайт лежит» выглядело как правда. Тело не отправляет _send, а
        события посещений HEAD не порождает: это не человек.
        """
        try:
            self._get()
        except Exception:
            self.close_connection = True

    def _get(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path == "/api/profiles":
            # В демонстрации показываем один витринный профиль: список
            # остальных не должен уходить наружу. В мультипользовательском
            # режиме каждый видит только свои анкеты.
            if DEMO:
                items = storage.list_profiles()[:1]
            elif MULTIUSER:
                user = self._user()
                if not user:
                    return self._json({"error": "нужен вход", "auth": True}, 401)
                if self._blocked(user):
                    return True
                items = storage.list_profiles(user["id"])
            else:
                items = storage.list_profiles()
            # Спрятать точные координаты из публичного API (находка П13 аудита:
            # lat/lon в ответе, хотя фронту нужны только название и время).
            # Точные координаты нужны только для расчёта неба, который считается
            # на сервере — наружу их отдавать не нужно.
            for item in items:
                birth = item.get("birth") or {}
                if "lat" in birth:
                    birth["lat"] = None
                if "lon" in birth:
                    birth["lon"] = None
            return self._json(items)

        if path == "/api/auth/me":
            # Кто вошёл. Фронт по этому ответу решает, показать ли экран
            # входа. В локальном режиме multiuser=false — экрана нет.
            user = self._user()
            # Напоминание о продлении: одно письмо на оплаченный срок, за
            # неделю до конца. Отметка в базе не даёт отправлять его при
            # каждом открытии страницы, а ошибка почты не должна ломать
            # ответ — доступ от этого не зависит.
            if user and accounts.renewal_due(user):
                accounts.mark_renewal_reminded(user["id"], user.get("plan_until"))
                try:
                    until = (user.get("plan_until") or "")[:10]
                    left = (date.fromisoformat(until) - date.today()).days
                    mailer.send_renewal(
                        user.get("email") or "", user.get("name") or "",
                        billing.PLANS.get(user.get("plan") or "", {}).get("name") or "",
                        until, left)
                except Exception:
                    pass
            # План показываем как есть (без подстановки «school» по умолчанию):
            # иначе у аккаунта без тарифа в интерфейсе светился бы
            # «Школьный», хотя на самом деле тариф не выбран.
            user_plan = (user or {}).get("plan") or ""
            # Доплата adult → family: кнопка нужна, пока взрослый тариф
            # оплачен и действует. Сумму считает billing — витрина и касса
            # не расходятся (в тестовом режиме это 1 ₽, а не 1000).
            upgrade = None
            if user and user_plan == "adult":
                until = (user.get("plan_until") or "").strip()
                if until and until >= date.today().isoformat():
                    upgrade = {"amount": billing.upgrade_price("family", "adult")}
            return self._json({
                "multiuser": MULTIUSER,
                "user": user,
                # Владелец — не по флагу в браузере, а по роли в базе.
                "owner": accounts.is_owner(user),
                "limits": _limits_for(user_plan)
                if user else None,
                "usage": _usage(user["id"]) if user else None,
                # Согласие родителя: нужно ли оно и стоит ли отметка.
                # Фронт показывает в профиле плашку, пока его нет.
                "parent": accounts.parent_status(user),
                # Своя почта: подтверждена ли. Для 14+ это и есть активация:
                # пока нет кода, доступ закрыт (см. access_state).
                "email_confirm": accounts.email_status(user),
                # Закрыт ли доступ: вырос из школьного тарифа или истёк
                # оплаченный год. По этому полю фронт показывает плашку
                # вместо приложения, а не ловит 403 на каждом запросе.
                "access": accounts.access_state(user),
                # Доплата до семейного тарифа (сумма) — None, если недоступна.
                "upgrade": upgrade,
                # Связи аккаунтов: приглашён ли человек, есть ли родитель и
                # сколько детей. По этому полю вкладка «Семья» видна и
                # ребёнку, которого пригласили, — ему нужно принять приглашение.
                "family": _family_brief(user),
            })

        if path == "/api/family":
            # Связи аккаунтов внутри семьи. Родитель с семейным тарифом
            # видит анкету и результаты тестов ребёнка — но только после
            # того, как ребёнок принял приглашение в своём аккаунте.
            user = self._user()
            if not user:
                return self._json({"error": "нужен вход", "auth": True}, 401)
            state = accounts.family_state(user)
            for kid in state["children"]:
                kid["profile"] = _family_profile(kid["id"])
            return self._json(state)

        if path == "/api/tests":
            # Набор по возрасту: школьнику — детские, взрослому — взрослые.
            # Владельцу — все, ему нужно видеть оба набора целиком. Раньше
            # фильтр жил только в браузере, и «лишние» тесты включались
            # одной строкой в консоли.
            bank = testbank.bank()
            user = self._user()
            if MULTIUSER and user and not accounts.is_owner(user):
                if self._blocked(user):
                    return True
                age = _age_from(user.get("birth_date") or "")
                allow = _kid_tests_for(age) if _is_kid(age) else ADULT_TESTS
                bank = {k: v for k, v in bank.items() if k in allow}
            # Банк зависит от того, кто смотрит: гостю — весь, школьнику —
            # только его набор. Поэтому кэш с ETag, а не max-age: браузер
            # обязан переспросить. Иначе после входа ребёнка он показал бы
            # гостевой (полный) банк из своего кэша — проверка это и поймала.
            raw = json.dumps(bank, ensure_ascii=False, sort_keys=True)
            etag = '"t' + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16] + '"'
            if self.headers.get("If-None-Match") == etag:
                return self._not_modified(etag, CACHE_PRIVATE)
            return self._json(bank, cache=CACHE_PRIVATE, etag=etag)

        if path == "/api/glossary":
            # ETag для кэширования (находка П3 аудита: no-store без ETag).
            data = glossary.dump()
            etag = '"glossary-' + hashlib.sha1(repr(data).encode()).hexdigest()[:12] + '"'
            return self._json(data, etag=etag)

        if path == "/api/symbols":
            # Паспорт смысла для звёздной карты героя (планеты и фазы Луны):
            # источник один — core/symbols.py, у фронта второй набор фраз нет.
            # Отдаём только то, что нужно карточке точки: имя, смысл и «почему».
            data = {
                "planets": {k: {"name": v["name"], "meaning": v["meaning"],
                                "why": v["why"]} for k, v in symbols.PLANETS.items()},
                "moon_phases": {k: {"meaning": v["meaning"]}
                                for k, v in symbols.MOON_PHASES.items()},
            }
            etag = '"symbols-' + hashlib.sha1(repr(data).encode()).hexdigest()[:12] + '"'
            return self._json(data, etag=etag)

        if path == "/api/cities":
            # Для автокомплита: Россия полностью + крупные города мира.
            # Полный мировой справочник (31 тыс.) лежит в резолве (place),
            # но в datalist его не льём — браузер утонет в опциях.
            # ?country=XX — только города выбранной страны (для привязки
            # «страна -> её города» в анкете).
            code = str(query.get("country", [""])[0]).strip().upper()
            if code:
                data = cities_by_country(code)
                etag = f'"cities-{code}-' + hashlib.sha1(repr(data).encode()).hexdigest()[:12] + '"'
                return self._json(data, etag=etag)
            data = datalist_cities()
            etag = '"cities-all-' + hashlib.sha1(repr(data).encode()).hexdigest()[:12] + '"'
            return self._json(data, etag=etag)

        if path == "/api/countries":
            # Справочник стран для поля «Страна»: ISO-код, русское название,
            # центроид (чтобы сразу предложить крупнейший город страны).
            data = countries.countries_list()
            etag = '"countries-' + hashlib.sha1(repr(data).encode()).hexdigest()[:12] + '"'
            return self._json(data, etag=etag)

        if path == "/api/plans":
            # Тарифы для окна выбора в приложении. Цены подставляются из
            # того же источника, что и на витрине /prices, — иначе окно и
            # страница тарифов могут разойтись после изменения цены.
            return self._json({
                "period_days": billing.PERIOD_DAYS,
                "plans": [{"id": k, "name": v["name"], "price": billing.price(k),
                           "per_month": billing.per_month(k),
                           "period_days": v.get("period_days"),
                           "note": v.get("note", ""),
                           "profiles": v.get("profiles", 1),
                           "adults": v.get("adults", 1)}
                          for k, v in billing.PLANS.items()],
            }, cache="private, max-age=300")

        # Static star catalogue for the Космос tab — no profile needed,
        # no computation, so the browser may cache it aggressively.
        if path == "/api/sky":
            return self._json({"stars": cosmos.stars(),
                               "constellations": cosmos.sky_lines()},
                              cache="public, max-age=86400")

        # --------------------------------------------------- analytics track
        if path == "/api/track":
            cid, cookie = self._visitor(query)
            if cookie:
                return self._json({"ok": True, "cid": cid},
                                  extra=[("Set-Cookie", cookie)])
            return self._json({"ok": True, "cid": cid})

        # --------------------------------------------------- admin console
        if path == "/admin" or path.startswith("/api/admin/"):
            # В демонстрации консоли нет вообще: чужому человеку там нечего
            # делать, а пароль от рабочей консоли не должен даже проверяться.
            if DEMO:
                return self._send(404, b"not found")
            if path == "/admin":
                # Страница входа. Данные за ней отдаёт только /api/admin/*,
                # и только при наличии подписанной куки kl_admin.
                html = os.path.join(WEB, "admin.html")
                if not os.path.isfile(html):
                    return self._send(404, b"console not installed")
                with open(html, "rb") as f:
                    body = f.read()
                # Версия скрипта подставляется, как в обычном отдаче HTML:
                # без неё адрес admin.js остаётся «admin.js?v=__ASSET_V__»,
                # сервер помечает его immutable и браузер держит старый
                # скрипт год — вкладка переключается, а контент старый.
                if b"__ASSET_V__" in body:
                    body = body.replace(b"__ASSET_V__",
                                        _asset_version().encode("ascii"))
                return self._send(200, body, MIME[".html"], CACHE_REVALIDATE)
            return self._admin_get(path, query)



        # ---------------------------------------------------------- cosmos
        if path == "/api/cosmos":
            pid = query.get("profile", [None])[0]
            date_iso = query.get("date", [None])[0]
            time_s = query.get("time", [None])[0]
            utc_raw = query.get("utc", [None])[0]
            try:
                utc_override = (float(utc_raw)
                                if utc_raw not in (None, "") else None)
            except ValueError:
                return self._error("пояс должен быть числом", 400)
            if pid:
                prof = self._profile(pid)
                if not prof:
                    return self._error("профиль не найден", 404)
                # Ключ — анкета и то, что меняет небо: дата, время, пояс.
                # Космос дороже портрета (эфемериды), а не меняется между
                # переключениями вкладок — поэтому кэш тот же, что у портрета.
                key = ("p", pid, storage.profile_version(pid),
                       memo.CACHE_VERSION, date_iso, time_s, utc_override)
            else:
                # Без анкеты тоже можно: «Космос» открыт всем и сразу, а
                # небо строится на сегодня. Как только человек выберет
                # анкету (или зарегистрируется), сюда придёт её дата
                # рождения — и планеты встанут на его день.
                def _q(name, default):
                    raw = (query.get(name) or [""])[0]
                    return raw or default

                # Валидация диапазонов (находка Б3 аудита: /api/cosmos без анкеты
                # парсил lat/lon/utc без проверки — lat=1e9 проходил).
                try:
                    lat = float(_q("lat", "55.7558"))
                    lon = float(_q("lon", "37.6173"))
                    utc = float(_q("utc", "3"))
                except ValueError:
                    lat, lon, utc = 55.7558, 37.6173, 3.0
                if not (-90.0 <= lat <= 90.0):
                    lat = 55.7558
                if not (-180.0 <= lon <= 180.0):
                    lon = 37.6173
                if not (-12.0 <= utc <= 14.0):
                    utc = 3.0
                # Обрезаем строки до разумной длины (защита от мегабайтных запросов).
                name = _q("name", "")[:60]
                place = _q("place", "")[:200]
                today = date.today().isoformat()
                # birth=1 — анкета гостя (предпросмотр): это его день и место
                # рождения, просто ещё не сохранённые. Без него — «небо
                # сейчас»: без метки рождения и фраз про «ваше место
                # рождения» (иначе это ложь: точка была бы в Москве по
                # умолчанию).
                is_birth = _q("birth", "") in ("1", "true", "yes")
                prof = {"birth": {
                    "name": name or ("Предпросмотр" if is_birth else "Небо сегодня"),
                    "date": _q("date", today),
                    "time": _q("time", time.strftime("%H:%M")),
                    "place": place or "Москва",
                    "lat": lat, "lon": lon, "utc": utc,
                }}
                if not is_birth:
                    prof["birth"]["now"] = True
                b = prof["birth"]
                key = ("n", b["date"], b["time"], round(lat, 4),
                       round(lon, 4), round(utc, 4), b["name"], b["place"],
                       is_birth, date_iso, time_s, utc_override)
            etag = ('"c' + hashlib.sha1(repr(key).encode()).hexdigest()[:16]
                    + '"')
            if self.headers.get("If-None-Match") == etag:
                return self._not_modified(etag, CACHE_PRIVATE)
            payload = memo.COSMOS.get(key)
            if payload is None:
                try:
                    payload = cosmos.cosmos(
                        prof, date_iso=date_iso, time_str=time_s,
                        utc_override=utc_override, include_sky=False)
                except Exception as exc:
                    return self._fail(exc, 400, "не удалось выполнить запрос")
                memo.COSMOS.put(key, payload)
            return self._json(payload, cache=CACHE_PRIVATE, etag=etag)


        # -------------------------------------------------------- professions
        if path == "/api/professions":
            direction_id = query.get("direction", [None])[0]
            if direction_id:
                profs = professions.get_professions_by_direction(direction_id)
                return self._json({"direction": direction_id, "professions": profs})
            return self._json({"directions": professions.get_directions(),
                               "count": len(professions.PROFESSIONS)})

        if path == "/api/professions/match":
            pid = query.get("profile", [None])[0]
            if not pid:
                return self._error("нужен profile")
            prof = self._profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)
            direction_id = query.get("direction", [None])[0]
            limit = max(5, min(1300, int(query.get("limit", ["50"])[0])))
            # tests=0 — чтение «по дате рождения»: только символические слои.
            # По умолчанию тесты учитываются (коррекция формата и темпа).
            with_tests = _wants_tests(query)
            # П10: согласованность слоёв этого же чтения. Ниже порога слои
            # говорят разное — список короче и с оговоркой «гипотеза»:
            # длинный список из расходящихся слоёв читается как точность.
            # П11: `slim=1` — строка списка без деталей карточки (1134
            # профессий с duties и разбивками весили 1.16 МБ, лёгкая строка
            # — 200 КБ). Детали приходят из /api/professions/compare.
            slim = query.get("slim", ["0"])[0] == "1"
            # ETag для кэширования (находка П1 аудита: no-store без ETag).
            # Ключ из pid, updated_at, параметров — повторный запрос с теми же
            # данными отдаёт 304.
            updated_at = prof.get("updated_at") or ""
            cache_key = f"{pid}:{updated_at}:{direction_id}:{limit}:{with_tests}:{slim}"
            etag = '"match-' + hashlib.sha1(cache_key.encode()).hexdigest()[:16] + '"'
            if self.headers.get("If-None-Match") == etag:
                return self._not_modified(etag, CACHE_PRIVATE)
            pick = professions.match_response(prof, direction_id, limit,
                                              with_tests, slim)
            agreement = pick["agreement"]
            agreement_low = pick["agreement_low"]
            limit = pick["limit"]
            # grouped=1 — компактный список групп дублей (П6): профессии
            # сворачиваются в группы, группа = лучший член; прежний формат
            # (`matches`) остаётся по умолчанию.
            if query.get("grouped", ["0"])[0] == "1":
                all_rows = professions.match(prof, direction_id, 1300, with_tests)
                groups = professions.group_matches(all_rows)[:limit]
                return self._json({
                    "groups": groups,
                    "count": len(groups),
                    "total": len(professions.PROFESSIONS),
                    "directions": professions.get_directions(),
                    "directions_match": professions.directions_match(prof, with_tests),
                    # Расхождение «дата против ответов» (П8): None, если
                    # тестов нет или топ-3 направлений совпали.
                    "directions_divergence": professions.directions_divergence(prof),
                    "tests": 1 if with_tests else 0,
                    "agreement": agreement,
                    "agreement_low": 1 if agreement_low else 0,
                    "grouped": 1,
                })
            results = professions.match(prof, direction_id, limit, with_tests,
                                        slim=slim)
            return self._json({
                "matches": results,
                "count": len(results),
                "total": len(professions.PROFESSIONS),
                "directions": professions.get_directions(),
                "directions_match": professions.directions_match(prof, with_tests),
                "directions_divergence": professions.directions_divergence(prof),
                "tests": 1 if with_tests else 0,
                "agreement": agreement,
                "agreement_low": 1 if agreement_low else 0,
            }, etag=etag)

        if path == "/api/professions/compare":
            pid = query.get("profile", [None])[0]
            pname = query.get("name", [None])[0]
            if not pid or not pname:
                return self._error("нужны profile и name")
            prof = self._profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)
            with_tests = _wants_tests(query)
            result = professions.match_by_name(prof, pname, with_tests)
            if not result:
                return self._error(f"профессия не найдена: {pname}")
            axes = professions._profile_axes(prof, with_tests)
            result["profile_axes"] = {k: round(v) for k, v in axes.items()}
            return self._json(result)

        if path == "/api/professions/tree":
            # Карьерное дерево профессии: вход, рост, соседние роли.
            pname = query.get("name", [None])[0]
            if not pname:
                return self._error("нужен name")
            tree = professions.tree_for(pname)
            if tree is None:
                return self._error(f"профессия не найдена: {pname}", 404)
            return self._json(tree)
        if path == "/api/professions/conditions":
            # Детали канала условий для карточки профессии: вектор человека и профессии.
            pid = query.get("profile", [None])[0]
            pname = query.get("name", [None])[0]
            if not pid or not pname:
                return self._error("нужны profile и name")
            prof = self._profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)
            detail = professions.conditions_detail(prof, pname)
            if detail is None:
                return self._error(f"профессия не найдена: {pname}", 404)
            return self._json(detail)


        m = RE_ORDER_STATUS.match(path)
        if m:
            # Возврат со страницы оплаты: человек спрашивает «а зачтено ли».
            # Ответ строится по перепроверенному платежу, а не по адресу.
            code, body = self._order_status(m.group(1))
            return self._json(body, code)

        m = RE_PORTRAIT.match(path)
        if m:
            pid = m.group(1)
            prof = self._profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)
            with_tests = (query.get("tests", ["0"])[0] == "1")
            # Портрет зависит только от анкеты: кэш по её отметке изменения.
            # ETag даёт 304 — браузер не качает тело заново при каждом
            # переключении вкладки, а сервер не считает секции заново.
            key = (pid, storage.profile_version(pid), memo.CACHE_VERSION,
                   with_tests)
            etag = '"p' + hashlib.sha1(repr(key).encode()).hexdigest()[:16] + '"'
            if self.headers.get("If-None-Match") == etag:
                return self._not_modified(etag, CACHE_PRIVATE)
            body = memo.PORTRAIT.get(key)
            if body is None:
                body = portrait.build(prof, with_tests=with_tests)
                memo.PORTRAIT.put(key, body)
            return self._json(body, cache=CACHE_PRIVATE, etag=etag)

        m = RE_TYPOLOGY.match(path)
        if m:
            pid = m.group(1)
            prof = self._profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)
            try:
                key = (pid, storage.profile_version(pid), memo.CACHE_VERSION)
                etag = ('"t'
                        + hashlib.sha1(repr(key).encode()).hexdigest()[:16]
                        + '"')
                if self.headers.get("If-None-Match") == etag:
                    return self._not_modified(etag, CACHE_PRIVATE)
                body = memo.TYPOLOGY.get(key)
                if body is None:
                    body = typology.build(prof)
                    memo.TYPOLOGY.put(key, body)
                return self._json(body, cache=CACHE_PRIVATE, etag=etag)
            except Exception as exc:
                return self._fail(exc, 400, "не удалось выполнить запрос")

        m = RE_SPACE.match(path)
        if m:
            prof = self._profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            try:
                utc_raw = query.get("utc", [None])[0]
                scene = space.scene(
                    prof,
                    date_iso=query.get("date", [None])[0],
                    time_str=query.get("time", [None])[0],
                    utc_override=float(utc_raw) if utc_raw not in (None, "") else None)
            except Exception as exc:
                return self._fail(exc, 400, "не удалось выполнить запрос")
            return self._json(scene)

        m = RE_FORECAST.match(path)
        if m:
            prof = self._profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            try:
                date_iso = query.get("date", [None])[0]
                from datetime import date as _date
                d = _date.fromisoformat(date_iso) if date_iso else _date.today()
                f = forecast.build(prof, on_date=d)
            except Exception as exc:
                return self._fail(exc, 400, "не удалось выполнить запрос")
            return self._json(f)

        m = RE_EXPORT.match(path)
        if m:
            prof = self._profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            fmt = (query.get("fmt", ["docx"])[0] or "docx").strip().lower()
            name = (prof.get("birth") or {}).get("name") or m.group(1)
            if fmt == "json":
                # JSON не для чтения, а для переноса: анкету можно скачать и
                # открыть на другом устройстве. Формат импорт принимает как есть.
                body = json.dumps(prof, ensure_ascii=False, indent=2).encode("utf-8")
                return self._send(
                    200, body, "application/json; charset=utf-8",
                    cache="no-store",
                    extra=[("Content-Disposition",
                            exporter.content_disposition(name, "json"))])
            made = exporter.build(prof, fmt)
            if not made:
                return self._error("формат выгрузки бывает full, brief, "
                                   "tests, xlsx или json", 400)
            blob, ext, mime = made
            return self._send(
                200, blob, mime, cache="no-store",
                extra=[("Content-Disposition",
                        exporter.content_disposition(name, ext))])

        m = RE_PROFILE.match(path)
        if m:
            prof = self._profile(m.group(1))
            if not prof:
                return self._error("профиль не найден", 404)
            return self._json(prof)

        # Static files
        url_path = path
        if path == "/":
            path = "/index.html"

        # Юридические страницы живут без .html в адресе: платёжные системы,
        # банки и покупатели ссылаются на «/offer», а не на «/offer.html».
        if path in PAGES:
            # Адрес до подстановки имени файла нужен хрому: активная вкладка
            # выбирается по «/about», а не по «/about.html».
            url_path = path
            path = PAGES[path]

        # Визит считаем на сервере, при выдаче любой публичной HTML-страницы:
        # так заход виден даже у человека с отключённым JavaScript или
        # блокировщиком, а UTM-метка из адреса не теряется при переходах.
        extra = []
        if path in _VISIT_PAGES:
            _, cookie = self._visitor(query)
            if cookie:
                extra = [("Set-Cookie", cookie)]

        rel = os.path.normpath(path.lstrip("/")).replace("\\", "/")
        # Соседняя папка с общим префиксом («webadmin» для «web») проходит
        # проверку через startswith без разделителя — сверяемся с путём
        # каталога целиком, с учётом разделителя.
        web_root = os.path.abspath(WEB)
        full = os.path.abspath(os.path.join(WEB, rel))
        if (full != web_root
                and not full.startswith(web_root + os.sep)) or not os.path.isfile(full):
            return self._send(404, b"not found")
        ext = os.path.splitext(full)[1].lower()
        cache = _cache_for(ext)
        # Файл с версией в адресе (?v=…) меняется только вместе с релизом,
        # поэтому его можно держать в браузере год.
        if ext in (".js", ".css") and (query.get("v") or [""])[0]:
            cache = CACHE_IMMUTABLE
        try:
            st = os.stat(full)
        except OSError:
            return self._send(404, b"not found")

        # В HTML подставляется полный адрес сайта (см. ниже), поэтому ответ
        # зависит от домена — и ETag обязан это учитывать, иначе браузер
        # получит 304 с картинкой от другого имени. Хеш считаем ДО проверки,
        # иначе клиент пришлёт изменённый ETag, тот не совпадёт с базовым, и
        # страница будет уходить целиком при каждом заходе.
        origin = None
        etag = f'"{int(st.st_mtime):x}-{st.st_size:x}"'
        guest = False
        if ext == ".html":
            # Гость на сервере: шапка режет вкладки, недоступные гостю (те же
            # portrait/professions/matrix, что paintGuestTabs скрывает в
            # приложении). В локальном режиме аккаунтов нет — гостя не бывает.
            guest = MULTIUSER and self._user() is None
            origin = self._origin()
            # Простая сумма байт, а не hash(): hash() в Python рандомизирован
            # между запусками, и после перезапуска сервера все браузеры зря
            # скачивали бы главную заново.
            stamp = sum(origin.encode("utf-8")) & 0xFFFF
            # В HTML подставляется ?v= версии скриптов. Если версия сменилась,
            # а ETag страницы остался прежним, браузер получит 304 со старым
            # HTML и пойдёт за старым скриптом, который закэширован как
            # immutable на год. Поэтому версия ассетов входит в ETag страницы.
            # Там же число профессий из каталога: изменился каталог — страница
            # должна прийти заново, а не 304 со старой цифрой в тексте.
            # И отпечаток общего хрома: шапку сервер подставляет сам, файла на
            # диске он не меняет, поэтому без метки правка вкладок осталась бы
            # невидимой — браузер получил бы 304 со старой шапкой. Отпечаток
            # стоит во всех HTML: страницы без хрома от него только один раз
            # перескачают, зато правка вкладок доходит до всех сразу.
            etag = (etag[:-1] + "-" + format(stamp, "x") + "-"
                    + _asset_version() + "-" + str(len(professions.PROFESSIONS))
                    + "-" + (_CHROME_STAMP_GUEST if guest else _CHROME_STAMP)
                    + '"')

        if self.headers.get("If-None-Match") == etag:
            return self._not_modified(etag, cache, extra)
        with open(full, "rb") as f:
            data = f.read()

        # Мессенджеры (Telegram, VK, WhatsApp) не понимают относительный путь
        # в og:image — им нужен полный адрес с https и доменом. Домен заранее
        # неизвестен, поэтому подставляем его из запроса: работает и на
        # 127.0.0.1, и на будущем сайте, без ручной правки после покупки.
        if origin is not None and b"__ORIGIN__" in data:
            data = data.replace(b"__ORIGIN__", origin.encode("utf-8"))

        # Версия скриптов и стилей подставляется в те же HTML: адрес
        # получается новый при каждом релизе, а старый кэш больше не мешает.
        if ext == ".html" and b"__ASSET_V__" in data:
            data = data.replace(b"__ASSET_V__", _asset_version().encode("ascii"))

        # Цены на странице тарифов берутся из billing, а не вписаны в вёрстку:
        # витрина и касса всегда показывают одно и то же, в том числе в
        # тестовом режиме KL_TEST_PRICE=1 (тогда везде 1 ₽).
        if ext == ".html" and b"__PRICE_" in data:
            data = _inject_prices(data)

        # Число профессий в текстах страниц — из каталога, а не цифрой в
        # вёрстке: каталог правят (слияние дублей, новые роли), и зашитое
        # число расходилось с тем, что человек видит в подборе. Метка
        # __PROF_COUNT__ даёт «1134 профессии», __PROF_COUNT_DAT__ и
        # __PROF_COUNT_INS__ — дательный и творительный падежи.
        if ext == ".html" and b"__PROF_COUNT" in data:
            for tag, case in ((b"__PROF_COUNT_INS__", "ins"),
                              (b"__PROF_COUNT_DAT__", "dat"),
                              (b"__PROF_COUNT__", "nom")):
                if tag in data:
                    data = data.replace(tag, professions.count_phrase(case).encode("utf-8"))

        # Общий хром (шапка и подвал) — из одного места на весь сайт.
        if ext == ".html" and (b"__SITE_TOP__" in data or b"__SITE_FOOT__" in data):
            data = _inject_chrome(data, url_path, guest)

        self._send(200, data, MIME.get(ext, "application/octet-stream"),
                   cache, etag, extra=extra)

    # ------------------------------------------------------- admin helpers
    def _admin_ok(self) -> bool:
        """Есть ли доступ к консоли.

        Два пути. Первый — пароль администратора (кука kl_admin): так заходят
        с чистого браузера, без аккаунта. Второй — вход под аккаунтом
        владельца: роль owner выдаётся один раз скриптом на сервере, и тогда
        не нужно помнить второй пароль и можно смотреть статистику, не
        выходя из приложения.
        """
        if adminauth.from_cookie(self.headers.get("Cookie")):
            return True
        return accounts.is_owner(self._user())

    def _who(self) -> str:
        """Кто совершает действие — для журнала администратора.

        кука kl_admin → «console»; аккаунт с ролью owner → его почта.
        """
        user = self._user()
        if user and accounts.is_owner(user):
            return str(user.get("email") or "owner")
        if adminauth.from_cookie(self.headers.get("Cookie")):
            return "console"
        return str((user or {}).get("email") or "—")

    def _ip(self) -> str:
        return _visitor_ip(self.headers, self.client_address[0])


    def _admin_get(self, path: str, query: dict):
        if path == "/api/admin/session":
            # Не 403: страница входа проверяет сессию при загрузке, и красная
            # ошибка в консоли браузера сбивала бы с толку.
            return self._json({"ok": self._admin_ok(),
                               "owner": accounts.is_owner(self._user())})
        if not self._admin_ok():
            return self._error("нужен вход", 403)
        if path == "/api/admin/stats":
            days = max(1, min(365, int(query.get("days", ["30"])[0])))
            return self._json(analytics.summary(days))
        if path == "/api/admin/overview":
            # Первый экран: тревоги, деньги, люди, посещаемость, аудитория,
            # снимки внешних кабинетов — одним ответом. Отдельные блоки
            # уже есть, но консоль открывают, чтобы за минуту понять
            # «всё ли в порядке», а не собрать это из пяти запросов на
            # пяти вкладках. Раньше здесь были ещё /api/admin/alerts и
            # /api/admin/audience — их данные целиком в этом ответе,
            # поэтому отдельные роуты убраны (никто, кроме проверок, не звал).
            days = max(1, min(365, int(query.get("days", ["30"])[0])))
            return self._json(alerts.overview(days))
        if path == "/api/admin/fee":
            # Комиссия платёжной системы: ставку меняет владелец, сумма
            # комиссии и «на руки» считаются в кассе (billing.revenue).
            return self._json({"rate": billing.fee_rate()})
        if path == "/api/admin/payments":
            # Кабинет ЮKassa: снимок из фонового потока (core/ext.py).
            # Здесь нет ни одного сетевого вызова — иначе страница консоли
            # ждала бы чужой API, а при недоступности висела бы минуту.
            doc = ext.read("yookassa")
            can = payments.configured()
            return self._json({
                "configured": can,
                "fetched_at": doc.get("fetched_at") or "",
                "ok": doc.get("ok") is not False,
                "error": doc.get("error") or "",
                "stale": bool(doc.get("stale")),
                "data": doc.get("data") if can else None,
                "note": "" if can else ("ЮKassa не настроена: задайте "
                                        "KL_YOOKASSA_SHOP_ID и KL_YOOKASSA_SECRET"),
            })
        if path == "/api/admin/beget":
            # Кабинет провайдера сервера: тариф, баланс, диск, сервер. Снимок
            # из фонового потока (core/ext.py) — здесь ни одного сетевого
            # вызова, иначе консоль ждала бы чужой API.
            doc = ext.read("beget")
            can = beget.configured()
            return self._json({
                "configured": can,
                "fetched_at": doc.get("fetched_at") or "",
                "ok": doc.get("ok") is not False,
                "error": doc.get("error") or "",
                "stale": bool(doc.get("stale")),
                "data": doc.get("data") if can else None,
                "note": "" if can else ("Кабинет Beget не настроен: задайте "
                                        "KL_BEGET_LOGIN и KL_BEGET_PASS"),
            })
        if path == "/api/admin/orders":
            days = max(1, min(365, int(query.get("days", ["30"])[0])))
            return self._json(billing.revenue(days))
        if path == "/api/admin/visitors":
            # Полная таблица посетителей: аккаунты и гости, IP, почта,
            # визиты по дням, клики, тип (человек/бот/ИИ), оплата и тариф.
            # Фильтр по периоду активности или регистрации: from/to
            # («ГГГГ-ММ-ДД», включительно) или period=today|week|month|year|all.
            frm = str(query.get("from", [""])[0]).strip()
            to = str(query.get("to", [""])[0]).strip()
            period = str(query.get("period", ["all"])[0]).strip().lower()
            who = str(query.get("who", [""])[0]).strip().lower()
            today = date.today()
            if not frm and period in ("today", "week", "month", "year"):
                back = {"today": 1, "week": 7, "month": 30, "year": 365}[period]
                frm = (today - timedelta(days=back - 1)).isoformat()
            try:
                return self._json(visitors.build(since=frm, until=to,
                                                 who=who))
            except Exception as exc:
                return self._fail(exc)
        if path == "/api/admin/emails":
            # Реестр писем с кодами подтверждения: строки (аккаунт, адрес,
            # назначение) и сводка по адресам. Один адрес на нескольких
            # детей — норма для семьи, поэтому число аккаунтов показывается
            # рядом, а `suspicious` — только пометка, не блокировка.
            return self._json({
                "rows": accounts.email_registry(limit=300),
                "by_address": accounts.email_by_address()[:300],
                "suspicious": accounts.email_suspicious(),
                "shared_accounts": accounts.EMAIL_SHARED_ACCOUNTS,
                "shared_ips": accounts.EMAIL_SHARED_IP_ADDRESSES,
            })
        if path == "/api/admin/backups":
            # Только имена и размеры: путь на сервере наружу не нужен.
            items = [{k: v for k, v in it.items() if k != "path"}
                     for it in backup.list_backups()]
            return self._json({"items": items, "keep": backup.KEEP,
                               "hours": backup.EVERY_HOURS})
        if path == "/api/admin/backup_download":
            # Скачать копию к себе. Имя сверяется со списком копий, а не
            # берётся из запроса как путь: иначе через параметр можно было
            # попросить любой файл сервера.
            name = str(query.get("file", [""])[0])
            for it in backup.list_backups():
                if it["file"] != name:
                    continue
                try:
                    with open(it["path"], "rb") as fh:
                        blob = fh.read()
                except OSError:
                    return self._error("файл не читается", 404)
                return self._send(200, blob, "application/octet-stream",
                                  extra=[("Content-Disposition",
                                          f'attachment; filename="{name}"')])
            return self._error("копия не найдена", 404)
        if path == "/api/admin/load":
            # Показания о нагрузке плюс готовый вердикт «пора ли менять
            # тариф». Считаются заранее фоновым потоком — здесь только отдача.
            snap = load.snapshot()
            return self._json({"load": snap, "verdict": load.verdict(snap)})
        if path == "/api/admin/hosting":
            # Тариф сервера и его оплата. Отдельно от /load: там числа,
            # здесь — деньги и календарь.
            return self._json(hosting.summary())
        if path == "/api/admin/live":
            # Живая панель владельца: маленький словарь, который приложение
            # обновляет раз в несколько секунд, не перезагружая страницу.
            return self._json(live.snapshot())
        if path == "/api/admin/audit":
            # Журнал действий: кто входил в консоль и что менял. Читают его
            # только те, кому открыта консоль, — отдельного пароля нет.
            return self._json({"items": audit.recent(200)})
        return self._error("неизвестный запрос", 404)

    def _admin_post(self, path: str, data: dict):
        if DEMO:
            return self._error("в демонстрации консоли нет", 404)
        if path == "/api/admin/login":
            key = _visitor_ip(self.headers, self.client_address[0])
            wait = adminauth.locked_out(key)
            if wait:
                return self._json({"ok": False,
                                   "error": f"слишком много попыток, подождите {wait // 60 + 1} мин"},
                                  code=429)
            pw = str(data.get("password") or "")
            if not adminauth.check_password(pw):
                adminauth.note_attempt(key, failed=True)
                audit.log("admin_login_fail", who="console", ip=key)
                return self._json({"ok": False, "error": "неверный пароль"}, 403)
            adminauth.note_attempt(key, failed=False)
            audit.log("admin_login", who="console", ip=key)
            token = adminauth.issue_token()
            secure = "; Secure" if _is_https(self.headers) else ""
            cookie = (f"{adminauth.COOKIE}={token}; Path=/; HttpOnly; "
                      f"Max-Age={adminauth.SESSION_DAYS * 86400}; SameSite=Lax{secure}")
            return self._json({"ok": True}, extra=[("Set-Cookie", cookie)])

        if not self._admin_ok():
            return self._error("нужен вход", 403)

        if path == "/api/admin/logout":
            cookie = f"{adminauth.COOKIE}=; Path=/; HttpOnly; Max-Age=0"
            return self._json({"ok": True}, extra=[("Set-Cookie", cookie)])

        if path == "/api/admin/password":
            try:
                adminauth.set_password(str(data.get("password") or ""))
            except ValueError as exc:
                return self._error(str(exc))
            audit.log("admin_password", who=self._who(), ip=self._ip())
            return self._json({"ok": True})

        if path == "/api/admin/backup":
            # Кнопка «сделать копию сейчас» в консоли.
            try:
                item = backup.make(note="из консоли")
            except Exception as exc:
                return self._fail(exc)
            audit.log("backup", who=self._who(), ip=self._ip(),
                      size=item.get("size_human") or item.get("size"))
            return self._json({"ok": True,
                               "item": {k: v for k, v in item.items()
                                        if k != "path"}})

        if path == "/api/admin/hosting":
            # Смена тарифа и отметка об оплате. Обе операции меняют один
            # файл, поэтому идут через один маршрут с полем action.
            action = str(data.get("action") or "")
            if action == "plan":
                pid = str(data.get("plan_id") or "")
                if pid not in {p["id"] for p in hosting.PLANS}:
                    return self._error("неизвестный тариф")
                price = data.get("price_rub")
                hosting.set_plan(pid, int(price) if price not in (None, "") else None)
            elif action == "paid":
                day = str(data.get("paid_at") or "").strip() or None
                if day:
                    try:
                        date.fromisoformat(day)
                    except ValueError:
                        return self._error("дата должна быть в виде 2026-12-08")
                price = data.get("price_rub")
                hosting.mark_paid(day, int(price) if price not in (None, "") else None)
            elif action == "price":
                st = hosting.state()
                price = data.get("price_rub")
                try:
                    st["price_rub"] = max(0, int(price))
                except (TypeError, ValueError):
                    return self._error("цена должна быть числом")
                hosting.save(st)
            elif action == "note":
                st = hosting.state()
                st["note"] = str(data.get("note") or "")[:400]
                hosting.save(st)
            else:
                return self._error("неизвестное действие")
            # Действие меняет деньги или тариф — фиксируем в журнале.
            audit.log("hosting_" + action, who=self._who(), ip=self._ip(),
                      plan=str(data.get("plan_id") or ""),
                      day=str(data.get("paid_at") or ""),
                      price=str(data.get("price_rub") or ""))
            # Пороги пересчитываются из тарифа, а показания закэшированы.
            load.invalidate()
            return self._json(hosting.summary())

        if path == "/api/admin/fee":
            # Ставка комиссии платёжной системы. Хранится отдельно от тарифов
            # (billing.PLANS): цены тарифов менять из консоли нельзя, а ставка
            # комиссии — это условие договора с провайдером, и оно меняется.
            try:
                rate = float(data.get("rate"))
            except (TypeError, ValueError):
                return self._error("ставка должна быть числом, в процентах")
            value = billing.set_fee_rate(rate)
            audit.log("fee_rate", who=self._who(), ip=self._ip(),
                      rate=str(value))
            return self._json({"ok": True, "rate": value})

        if path == "/api/admin/grant":
            # Выдать тариф вручную — пока оплата не подключена или если
            # человек заплатил переводом. Это действие владельца, поэтому
            # попадает в журнал как подтверждённая оплата.
            email = str(data.get("email") or "").strip().lower()
            plan = str(data.get("plan") or "")
            try:
                days = int(data.get("days") or billing.PERIOD_DAYS)
            except (TypeError, ValueError):
                return self._error("дней должно быть числом")
            if plan not in billing.PLANS:
                return self._error(f"неизвестный тариф: {plan}")
            user = accounts.by_email(email)
            if not user:
                return self._error("аккаунт с такой почтой не найден", 404)
            days = max(1, min(730, days))
            accounts.grant_plan(user["id"], plan, days)
            audit.log("pay_ok", who=self._who(), ip=self._ip(),
                      order="manual", plan=plan, days=days, email=email)
            return self._json({"ok": True, "email": email, "plan": plan,
                               "days": days})

        if path == "/api/admin/delete":
            # Удаление аккаунта по просьбе человека (забыл пароль, просил
            # стереть данные). В приложении это может сделать только сам
            # пользователь, а если он написал владельцу — нужен этот путь.
            # Владельца не удаляем: без него консоль осталась бы без входа.
            email = str(data.get("email") or "").strip().lower()
            user = accounts.by_email(email)
            if not user:
                return self._error("аккаунт с такой почтой не найден", 404)
            try:
                n = accounts.delete_account(user["id"])
            except ValueError as exc:
                return self._error(str(exc), 403)
            audit.log("account_delete", who=self._who(), ip=self._ip(),
                      email=email, profiles=n)
            return self._json({"ok": True, "email": email, "profiles": n})

        if path == "/api/admin/payments/refresh":
            # Кнопка «обновить»: ставит флаг, снимок делает фоновый поток.
            # Сети здесь нет — иначе страница ждала бы чужой API секундами,
            # а при его недоступности висела бы до таймаута.
            if not payments.configured():
                return self._error("ЮKassa не настроена: нечем обновлять")
            ext.wake("yookassa")
            audit.log("pay_sync", who=self._who(), ip=self._ip())
            return self._json({"ok": True,
                               "note": "обновление запущено — данные "
                                       "появятся через несколько секунд"})

        if path == "/api/admin/beget/refresh":
            # Кнопка «обновить»: ставит флаг, снимок делает фоновый поток.
            # Сети здесь нет — иначе страница ждала бы чужой API секундами.
            if not beget.configured():
                return self._error("кабинет Beget не настроен: нечем обновлять")
            ext.wake("beget")
            audit.log("beget_sync", who=self._who(), ip=self._ip())
            return self._json({"ok": True,
                               "note": "обновление запущено — данные "
                                       "появятся через несколько секунд"})

        if path == "/api/admin/order_check":
            # Перепроверить заказ в ЮKassa из консоли. Нужно для «брошенных»
            # заказов: человек мог оплатить, а вебхук не дошёл, и заказ
            # остался «created». Статус берётся только из ответа платёжной
            # системы, доступ выдаёт тот же _grant_order, что и вебхук.
            order_id = str(data.get("order") or "").strip()
            order = billing.find_order(order_id)
            if not order:
                return self._error("заказ не найден", 404)
            status = str(order.get("status") or "created")
            note = ""
            granted = False
            if status != "paid":
                pid = str(order.get("payment") or "")
                if not pid:
                    note = "к заказу не привязан платёж — человек не дошёл до банка"
                elif not payments.configured():
                    note = "ЮKassa не настроена — проверить статус нечем"
                else:
                    try:
                        payment = payments.fetch_payment(pid)
                    except Exception as exc:
                        self.log_message("order check failed: %s: %s",
                                         type(exc).__name__, exc)
                        note = "платёжная система не ответила"
                        payment = None
                    if payment:
                        res = self._grant_order(order_id, payment)
                        status = res.get("status") or status
                        granted = bool(res.get("granted"))
                        note = {"succeeded": "оплата найдена — доступ выдан",
                                "pending": "платёж в обработке",
                                "canceled": "человек отменил оплату в банке",
                                "failed": "платёж отклонён"}.get(
                                    str(payment.get("status") or ""),
                                    str(payment.get("status") or ""))
                    else:
                        note = "платежа в ЮKassa нет"
            audit.log("pay_check", who=self._who(), ip=self._ip(),
                      order=order_id, status=status, note=note)
            return self._json({"ok": True, "order": order_id, "status": status,
                               "paid": status == "paid", "granted": granted,
                               "plan": order.get("plan") or "",
                               "amount": int(order.get("price") or 0),
                               "note": note})

        return self._error("неизвестный запрос", 404)

    # ------------------------------------------------------------- POST
    def do_POST(self):
        if not self.path.startswith("/api/admin/"):
            load.note_request()
        try:
            self._post()
        except BrokenPipeError:
            pass
        except Exception as exc:
            try:
                self._fail(exc)
            except Exception:
                pass
            # Ответ мог оборваться на середине: соединение закрываем,
            # чтобы хвост не прочитался как начало следующего запроса.
            self.close_connection = True

    def _post(self):
        path = unquote(urlparse(self.path).path)

        # Вебхук платёжной системы. Приходит снаружи: без куки, без Origin
        # и со своим JSON, поэтому стоит до проверки same-origin — ЮKassa
        # этих заголовков не шлёт, и проверять ей нечего. Доверять телу
        # нельзя: по номеру платежа сервер сам переспрашивает ЮKassa и
        # только тогда выдаёт доступ.
        if path == "/api/payments/webhook":
            try:
                data = self._body()
            except _TooLarge:
                self.close_connection = True
                return self._error("тело запроса слишком большое", 413)
            except Exception:
                return self._error("плохой JSON", 400)
            return self._payment_webhook(data)

        if not self._same_origin():
            return self._error("запрос с чужого сайта отклонён", 403)

        try:
            data = self._body()
        except _TooLarge:
            # Тело не прочитано до конца: на keep-alive соединении остаток
            # принялся бы за начало следующего запроса. Закрываем канал.
            self.close_connection = True
            return self._error("тело запроса слишком большое", 413)
        except Exception:
            return self._error("плохой JSON", 400)

        if path.startswith("/api/admin/"):
            return self._admin_post(path, data)

        if path.startswith("/api/auth/"):
            return self._auth_routes(path, data)

        if path == "/api/preview":
            # Анкета без сохранения: человек вводит данные и видит результат
            # до регистрации. В базу ничего не пишется, поэтому и аккаунт не
            # нужен. Ограничение по частоте — потому что сборка профиля
            # геокодирует город и считает все слои: это дороже обычного GET.
            if DEMO:
                return self._error("в демонстрации предпросмотр не нужен", 400)
            key = "preview:" + _visitor_ip(self.headers, self.client_address[0])
            wait = accounts.hit(key)
            if wait:
                return self._json(
                    {"error": f"слишком часто. Подождите {wait // 60 + 1} мин"},
                    429)
            bad = validate(data)
            if bad:
                return self._error("; ".join(bad), 400)
            try:
                prof = build(data)
            except Exception as exc:
                return self._fail(exc, 400, "не удалось выполнить запрос")
            # id не даём: это ещё не сохранённая анкета.
            prof.pop("id", None)
            return self._json({"profile": prof, "saved": False})

        if path == "/api/track":
            # События с фронта: открыл вкладку, прошёл тест, нажал «купить»,
            # кликнул по кнопке. Владельца не считаем — та же причина, что и
            # у визитов: чистая статистика без админских и отладочных заходов.
            cid = _cookie(self.headers, "kl_cid")
            user = self._user()
            if cid and analytics.valid_cid(cid) and not accounts.is_owner(user):
                analytics.record(str(data.get("ev") or ""), cid,
                                 src=data.get("src"), tab=data.get("tab"),
                                 id=data.get("id"), el=data.get("el"),
                                 path=data.get("path"),
                                 utm=data.get("utm"), ref=data.get("ref"),
                                 ip=self._ip(),
                                 ua=self.headers.get("User-Agent") or "",
                                 uid=(user or {}).get("id") or "")
            return self._json({"ok": True})

        if DEMO:
            # В демонстрации ничего не сохраняем и не удаляем.
            return self._error("демонстрационный режим: изменения выключены", 403)

        if path == "/api/plan":
            # Выбор бесплатного школьного тарифа. Платные тарифы здесь не
            # выбирают: их выдаёт только оплата (или владелец из консоли).
            # Маршрут нужен, потому что человек мог застрять на экране
            # «Тариф не выбран»: у старых аккаунтов план «free», и без
            # выхода из этого экрана профиль не вернуть — анкета есть,
            # а доступа нет.
            need = self._auth_required()
            if need:
                return need
            user = self._user()
            # Маршрут один — для бесплатного школьного тарифа. Платный
            # запрос отклоняем, а не выдаём школьный молча: иначе человек,
            # который просит «adult», получил бы его бесплатно.
            want = str(data.get("plan") or "school")
            if want != "school":
                return self._json({
                    "ok": False,
                    "error": "платный тариф так не выбрать — нужна оплата",
                }, 400)
            if billing.price("school") > 0:
                return self._error("школьный тариф платный — это ошибка настроек")
            age = accounts.age_of(user.get("birth_date") or "")
            if age is None or age >= accounts.ADULT_AGE:
                return self._json({
                    "ok": False,
                    "error": "школьный тариф доступен школьникам до 18 лет. "
                             "Выберите взрослый или семейный тариф.",
                }, 403)
            if not accounts.email_confirmed(user):
                return self._json({
                    "ok": False, "need_email": True,
                    "error": "подтвердите почту кодом из письма — без этого "
                             "доступ не открыть",
                }, 403)
            accounts.grant_free_plan(user["id"], "school")
            audit.log("plan_school", who=self._who(), ip=self._ip(),
                      email=str(user.get("email") or ""))
            fresh = accounts.by_id(user["id"])
            return self._json({"ok": True, "plan": "school",
                               "access": accounts.access_state(fresh)})

        if path == "/api/family/invite":
            # Родитель с семейным тарифом приглашает аккаунт ребёнка:
            # приглашение появляется в аккаунте ребёнка (вкладка «Семья»),
            # он сам принимает или отклоняет его. Код из письма не нужен.
            need = self._auth_required()
            if need:
                return need
            user = self._user()
            if self._blocked(user):
                return True
            if user.get("plan") != "family" and not accounts.is_owner(user):
                return self._json({
                    "error": "приглашать аккаунты может семейный тариф",
                }, 403)
            res = accounts.family_invite(user, str(data.get("email") or ""))
            if isinstance(res, dict) and res.get("error"):
                return self._json({"error": res["error"]},
                                  int(res.get("status") or 403))
            if not res:
                return self._json({
                    "error": "нет аккаунта с такой почтой. Ребёнок должен "
                             "сначала зарегистрироваться на своей почте.",
                }, 404)
            sent = False
            try:
                # Письмо — только уведомление, без кода: ребёнку подсказать,
                # что его ждёт приглашение в аккаунте.
                sent = mailer.send_family_invite(
                    res["child_email"], user.get("name") or "")
            except Exception:
                sent = False
            audit.log("family_invite", who=self._who(), ip=self._ip(),
                      email=str(user.get("email") or ""))
            note = ("приглашение отправлено на " + res["child_email"]
                    + " — оно ждёт в профиле ребёнка: плашка с кнопкой "
                    "«Принять»")
            if not sent:
                note = ("приглашение отправлено — оно ждёт в профиле "
                        "ребёнка: плашка с кнопкой «Принять»")
            return self._json({
                "ok": True, "sent": sent,
                "again": res["again"],
                "note": note,
            })

        if path == "/api/family/accept":
            # Ребёнок принимает приглашение, которое ждёт в его аккаунте.
            need = self._auth_required()
            if need:
                return need
            user = self._user()
            res = accounts.family_accept(user)
            if not res:
                return self._json({
                    "error": "приглашения нет или оно уже принято",
                }, 400)
            audit.log("family_accept", who=self._who(), ip=self._ip(),
                      email=str(user.get("email") or ""))
            return self._json({"ok": True, "family": accounts.family_state(
                accounts.by_id(user["id"]))})

        if path == "/api/family/decline":
            # Ребёнок отклоняет приглашение: связь не создаётся.
            need = self._auth_required()
            if need:
                return need
            user = self._user()
            if not accounts.family_decline(user):
                return self._json({"error": "приглашения нет"}, 400)
            return self._json({"ok": True, "family": accounts.family_state(
                accounts.by_id(user["id"]))})

        if path == "/api/orders":
            # Создание заказа. Оплата требует входа: иначе деньги могут
            # быть приняты, а выдавать доступ некому — вебхук не найдёт
            # аккаунт анонимного заказа, и человек останется без тарифа,
            # за который заплатил.
            need = self._auth_required()
            if need:
                return need
            plan = str(data.get("plan") or "")
            if plan not in billing.PLANS:
                return self._error(f"неизвестный тариф: {plan}")
            cid = _cookie(self.headers, "kl_cid")
            user = self._user()
            # Младше 14 платные тарифы не оформляются: сделки за малолетних
            # совершает законный представитель (ст. 28 ГК РФ), и покупка
            # тарифа — не мелкая бытовая сделка. Родитель оформляет тариф
            # на свой аккаунт. Школьный тариф бесплатный и доступен всем —
            # его блокировка не нужна.
            if billing.price(plan) > 0 and accounts.needs_parent(user):
                return self._json({
                    "error": "платные тарифы недоступны пользователям младше "
                             "14 лет. Родитель может оформить тариф на свой "
                             "аккаунт. Школьный тариф бесплатный и уже открыт.",
                    "parent": True,
                }, 403)
            # Оплата только с подтверждённой почтой. Причина не в
            # формальности: неподтверждённый адрес — это аккаунт без пути
            # назад. Сброс пароля уйдёт в пустоту, чек по 54-ФЗ тоже, и
            # человек останется без доступа, за который заплатил.
            if user and not accounts.email_confirmed(user):
                return self._json({
                    "ok": False,
                    "need_email": True,
                    "error": "подтвердите почту — письмо с кодом отправлено на "
                             + (user.get("email") or "ваш адрес")
                             + ". Введите код, и оплата откроется.",
                }, 403)
            # Доплата за переход на семейный тариф. Год уже оплачен взрослым
            # тарифом, поэтому берём только разницу цен и не продлеваем срок
            # (см. accounts.upgrade_plan). Если взрослый тариф не оплачен или
            # истёк — это не доплата, а обычная покупка семейного целиком.
            upgrade = bool(data.get("upgrade"))
            amount = None
            if upgrade:
                if plan != "family":
                    return self._error("доплата возможна только на семейный тариф", 400)
                cur_plan = (user or {}).get("plan") or ""
                cur_until = ((user or {}).get("plan_until") or "").strip()
                if (cur_plan != "adult" or not cur_until
                        or cur_until < date.today().isoformat()):
                    return self._json({
                        "error": "доплата доступна, пока тариф «Взрослый» "
                                 "оплачен и действует. Если срок закончился, "
                                 "оформите семейный тариф целиком.",
                    }, 400)
                amount = billing.upgrade_price(plan, cur_plan)
            # Почта берётся только из аккаунта: почта из тела запроса не
            # проверена, и через неё к заказу и чеку можно привязать
            # чужой адрес.
            email = (user or {}).get("email", "")
            row = billing.create(plan, cid=cid if analytics.valid_cid(cid) else "",
                                 email=email, user_id=(user or {}).get("id"),
                                 amount=amount, upgrade=upgrade)
            # Шаг воронки «нажали купить»: без него конверсия в «Оплатили»
            # всегда 0 % — событие шло только с фронта, а фронт его не писал.
            if analytics.valid_cid(cid) and row["price"] > 0:
                analytics.record("buy_click", cid, src="",
                                 uid=(user or {}).get("id") or "",
                                 ip=self._ip(),
                                 ua=self.headers.get("User-Agent") or "")

            url = None
            # Пока ключей ЮKassa нет, честно говорим, что оплатить нечем, и
            # что делать дальше: иначе человек видит «заказ создан» и ждёт
            # ссылку, которой не будет.
            note = ("оплата картой ещё не подключена — напишите на "
                    "info@kariernayalab.ru, и мы откроем доступ вручную")
            if row["price"] <= 0:
                note = "тариф бесплатный — доступ уже есть"
            elif payments.configured():
                try:
                    desc = ("Career Lab · доплата до семейного тарифа"
                            if upgrade else
                            f"Career Lab · {billing.PLANS[plan]['name']} на год")
                    pay = payments.create_payment(
                        row["order"], row["price"], desc, email=email)
                    url = (pay.get("confirmation") or {}).get("confirmation_url")
                    note = "перейдите на страницу оплаты"
                    # Номер платежа пишем к заказу: если уведомление от
                    # ЮKassa не дойдёт, статус можно переспросить сами.
                    billing.attach_payment(row["order"], pay.get("id") or "")
                except Exception as exc:
                    # Заказ остаётся созданным: оплату можно повторить.
                    # Детали ошибки ЮKassa — в журнал, клиенту — нейтрально.
                    self.log_message("order: payment failed: %s: %s",
                                     type(exc).__name__, exc)
                    note = ("платёжная система временно недоступна — "
                            "попробуйте позже")
            return self._json({
                "order": row["order"], "plan": row["plan"],
                "amount": row["price"], "status": row["status"],
                "upgrade": upgrade,
                "payment_url": url, "note": note,
                "period_days": billing.PLANS[plan].get("period_days"),
            })

        if path == "/api/profiles":
            # Валидация на границе: раньше пустое имя/кривое время молча
            # подменялись дефолтами и профиль строился на чужих данных.
            bad = validate(data)
            if bad:
                return self._error("; ".join(bad), 400)
            # Keep the test answers when the same person is saved again:
            # editing the birth form must not wipe measured results.
            pid = storage.slugify(data.get("name") or "Без имени",
                                  data.get("date") or "1970-01-01")
            age = _age_from(data.get("date") or "")
            denied, uid = self._writable(pid, new_age=age)
            if denied:
                return denied

            # Данные ребёнка не сохраняются до подтверждения родителем:
            # младше 14 согласие даёт законный представитель (ч. 6 ст. 9
            # 152-ФЗ). Пока код подтверждения не введён, в базу не пишется
            # ничего — предпросмотр расчёта остаётся доступен.
            user = self._user()
            if (MULTIUSER and user and accounts.needs_parent(user)
                    and not accounts.parent_status(user)["confirmed"]):
                return self._json({
                    "error": "введите код от родителя — до этого данные "
                             "ребёнка не сохраняются. Предпросмотр расчёта "
                             "остаётся доступен.",
                    "parent": True,
                }, 403)

            # Анкета после сохранения не редактируется: повторная запись
            # того же имени и даты — это правка, а она закрыта. Данные нужны
            # стабильными: по ним живут кэш расчётов и счётчик анкет тарифа.
            # Проверка по самой базе: старая анкета без владельца иначе
            # перезаписывалась бы первым пришедшим. Ищем по паре имя+дата, а
            # не по точному id: у id случайный суффикс (находка Б1), и
            # load_profile(fresh_pid) не нашёл бы ранее сохранённую анкету —
            # блокировка молча перестала бы работать.
            if storage.find_profile_by_person(data.get("name"),
                                              data.get("date")):
                return self._json({
                    "error": "анкета уже сохранена и не редактируется. "
                             "Чтобы рассчитать другого человека, создайте "
                             "новую анкету.",
                    "locked": True,
                }, 403)

            # Дата рождения аккаунта задаётся один раз. Для школьного и
            # взрослого тарифа это дата единственного человека: поменять её —
            # значит получить другой набор тестов и другой расчёт. В семейном
            # тарифе у каждого своя дата, там проверки нет.
            if MULTIUSER and user:
                fixed = (user.get("birth_date") or "").strip()
                plan = user.get("plan") or "school"
                if not fixed:
                    if data.get("date"):
                        accounts.set_birth_date(user["id"], data["date"])
                elif plan != "family" and data.get("date") != fixed:
                    return self._json({
                        "error": "дата рождения аккаунта уже задана и не "
                                 "меняется. Если она неверная, напишите на "
                                 "info@kariernayalab.ru.",
                    }, 403)
            try:
                prof = build(data)
            except Exception as exc:
                return self._fail(exc, 400, "не удалось выполнить запрос")
            saved = storage.save_profile(prof, owner_id=uid)
            # Новая анкета для аккаунта — место в тарифе израсходовано.
            # Удаление место не возвращает (см. _limit_error): иначе
            # «создал, удалил, создал следующего» открывало бы любого
            # человека за одну оплату.
            if MULTIUSER and user and uid:
                accounts.use_slot(uid)
            return self._json(saved)

        if path == "/api/import":
            # Импорт из файла создаёт новую анкету: id придумывает сервер,
            # поэтому чужую запись так не перезаписать. Достаточно того,
            # что создавать анкеты может только вошедший.
            birth = data.get("birth") if isinstance(data, dict) else None
            age = _age_from((birth or {}).get("date") or "") if birth else None
            denied, uid = self._writable(new_age=age)
            if denied:
                return denied
            try:
                prof = storage.import_profile(data, owner_id=uid)
            except Exception as exc:
                return self._fail(exc, 400, "не удалось выполнить запрос")
            # Импорт принимает файл с другого компьютера, а в нём может не
            # быть выводов по слоям — досчитываем, как при чтении анкеты.
            prof["readings"] = readings.build(prof)
            prof["aspects"] = birth_aspects(prof.get("sky") or {})
            if MULTIUSER and uid:
                accounts.use_slot(uid)
            return self._json(prof)

        m = RE_TESTS.match(path)
        if m:
            pid = m.group(1)
            prof = self._profile(pid)
            if not prof:
                return self._error("профиль не найден", 404)

            stored = dict(prof.get("tests") or {})
            now = time.strftime("%Y-%m-%dT%H:%M:%S")
            saved_keys = []

            try:
                # Один проход для всех банков: взрослые bigfive / riasec /
                # anchors / learning и школьные riasec_k0 / k1 / k2 отличаются
                # только ключом, поэтому ветвления по имени больше нет.
                known = testbank.bank()
                # Набор по возрасту проверяем и здесь, а не только при выдаче
                # банка: иначе школьник мог бы сохранить взрослый тест прямым
                # POST в обход интерфейса (банк в браузере — не защита).
                allow = None
                user = self._user()
                if MULTIUSER and user and not accounts.is_owner(user):
                    age = _age_from(user.get("birth_date") or "")
                    allow = _kid_tests_for(age) if _is_kid(age) else ADULT_TESTS
                for key, payload in data.items():
                    if key not in known:
                        continue
                    if allow is not None and key not in allow:
                        return self._error("этот тест не входит в набор по возрасту", 403)
                    # null — сброс результата: тест убирается из анкеты, и
                    # черты пересчитываются заново, как будто его не проходили.
                    # Иначе сбросить старый снимок было нечем: POST только
                    # перезаписывал, а «пересдать» оставляло прежние ответы.
                    if payload is None:
                        stored.pop(key, None)
                        saved_keys.append(key)
                        continue
                    scores = testbank.score_bank(key, payload)
                    scores["answered_at"] = now
                    scores["decode"] = testbank.decode(key, scores)
                    stored[key] = scores
                    saved_keys.append(key)
            except Exception as exc:
                return self._fail(exc, 400, "не удалось выполнить запрос")

            if not saved_keys:
                return self._error("в запросе нет известных ключей тестов")

            # Rebuild so the traits engine picks the new tests up
            src = {**prof["birth"], "tests": stored}
            rebuilt = build(src)
            rebuilt["id"] = pid
            out = storage.save_profile(rebuilt)
            out["saved_tests"] = saved_keys
            return self._json(out)

        return self._send(404, b"not found")

    # ----------------------------------------------------------- DELETE
    def do_DELETE(self):
        try:
            self._delete()
        except Exception as exc:
            try:
                self._fail(exc)
            except Exception:
                pass
            # Ответ мог оборваться на середине: соединение закрываем,
            # чтобы хвост не прочитался как начало следующего запроса.
            self.close_connection = True

    def _delete(self):
        if DEMO:
            return self._error("демонстрационный режим: изменения выключены", 403)
        if not self._same_origin():
            return self._error("запрос с чужого сайта отклонён", 403)
        path = unquote(urlparse(self.path).path)
        if path == "/api/auth/account":
            return self._delete_account()
        # Родитель убирает связь с ребёнком: данные ребёнка остаются в его
        # аккаунте, просто родитель их больше не видит.
        m = re.match(r"^/api/family/(\d+)$", path)
        if m:
            need = self._auth_required()
            if need:
                return need
            user = self._user()
            kid_id = int(m.group(1))
            # Email ребёнка берём до удаления связи: после удаления узнать,
            # кому было отправлено приглашение, уже нельзя.
            kid = accounts.by_id(kid_id)
            ok = accounts.family_unlink(user, kid_id)
            if ok and kid:
                # Ребёнок узнаёт об отключении письмом: правило «отказаться
                # можно в любой момент» работает и в обе стороны.
                try:
                    mailer.send_family_unlink(
                        kid.get("email") or "", user.get("name") or "")
                except Exception:
                    pass
            return self._json({"ok": ok} if ok else
                              {"error": "связь не найдена"}, 200 if ok else 404)
        m = RE_PROFILE.match(path)
        if not m:
            return self._send(404, b"not found")
        pid = m.group(1)
        if MULTIUSER:
            user = self._user()
            if not user:
                return self._json({"error": "нужен вход", "auth": True}, 401)
            owner = storage.owner_of(pid)
            if owner is not None and owner != user["id"]:
                return self._json({"error": "анкета принадлежит другому"}, 403)
        if storage.delete_profile(pid):
            return self._json({"deleted": pid})
        return self._error("анкета не найдена", 404)

    def _delete_account(self):
        """Удалить аккаунт со всеми анкетами. Куку гасим, чтобы разлогинить."""
        if not MULTIUSER:
            return self._error("здесь нечего удалять", 400)
        user = self._user()
        if not user:
            return self._json({"error": "нужен вход", "auth": True}, 401)
        try:
            n = accounts.delete_account(user["id"])
        except ValueError as exc:
            return self._error(str(exc), 403)
        cookie = f"{accounts.COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        return self._json({"deleted": True, "profiles": n}, extra=[("Set-Cookie", cookie)])


class NoReuseHTTPServer(ThreadingHTTPServer):
    """HTTPServer without SO_REUSEADDR.

    On Windows SO_REUSEADDR lets a second process bind an already-listening
    port, so two instances silently split incoming connections and the app
    starts behaving randomly. Failing fast here makes a double launch an
    explicit error instead of a hidden corruption.

    request_queue_size = 512 — очередь на вход (по умолчанию 5). Без этого
    при 50+ одновременных клиентах Windows рвёт соединения с WinError 10054.

    max_workers = 64 — ограничение потоков. Без него каждый клиент = новый
    поток, и под нагрузкой процесс тонет в переключении контекста. Если все
    64 заняты, ответ 503 (Too Many Users) вместо зависания.
    """
    allow_reuse_address = False
    daemon_threads = True
    request_queue_size = 512
    max_workers = 64

    def __init__(self, *args, **kwargs):
        self._slots = threading.BoundedSemaphore(self.max_workers)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            # Все потоки заняты — вежливо отказать вместо зависания.
            try:
                request.sendall(
                    b"HTTP/1.1 503 Service Unavailable\r\n"
                    b"Content-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def _lan_addresses() -> list[str]:
    """Адреса этого компьютера в локальной сети — чтобы дать ссылку соседу."""
    found = []
    try:
        import socket
        host = socket.gethostname()
        for info in socket.getaddrinfo(host, None, socket.AF_INET):
            ip = info[4][0]
            if ip.startswith(("127.", "169.254.")) or ip in found:
                continue
            found.append(ip)
    except Exception:
        pass
    return found


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    storage._ensure()
    storage.migrate_legacy()
    # Анкеты, сохранённые до смены весов слоёв, хранят старые traits —
    # пересчитываем их, иначе портрет и черты показывают прежнюю сводку.
    migrated = storage.migrate_traits()
    if migrated:
        print(f"  пересчитаны черты {migrated} анкет(и) под текущую формулу весов")
    accounts.purge_expired()
    # Журнал событий старше 12 месяцев удаляется: политика обещает этот
    # срок, и обещание должно выполняться самим сервером, а не рукой.
    analytics.purge_old()

    # Копия раз в сутки. В демонстрации она не нужна: там вымышленный
    # профиль, восстанавливать нечего.
    if not DEMO:
        backup.start_scheduler()
        # Показания нагрузки собираются заранее, в своём потоке.
        load.start_sampler()
        # Внешние кабинеты (ЮKassa, провайдер сервера) снимаются фоновым
        # потоком: в обработчике запроса к чужому API не ходим — консоль
        # должна открываться сразу.
        if payments.configured() or beget.configured():
            if payments.configured():
                ext.register("yookassa", payments.snapshot, every=300)
            if beget.configured():
                ext.register("beget", beget.snapshot, every=900)
            ext.start_scheduler()

    # Заготовку «среднего человека» кладём только в однопользовательском
    # режиме: на сервере с аккаунтами чужая анкета в общей базе не нужна.
    if not MULTIUSER and not storage.list_profiles():
        seed = DEMO_PROFILE if DEMO else _default_profile()
        storage.save_profile(build(seed))

    url = f"http://127.0.0.1:{PORT}/"

    try:
        srv = NoReuseHTTPServer((HOST, PORT), Handler)
    except OSError as exc:
        print(f"Не удалось занять порт {PORT}: {exc}")
        print("Закройте прошлый запуск или смените PORT в app.py")
        return

    items = storage.list_profiles()
    print("=" * 64)
    print("  CAREER LAB" + ("   [ДЕМОНСТРАЦИЯ]" if DEMO else ""))
    print("=" * 64)
    print(f"  {url}")
    if HOST == "0.0.0.0":
        # Ссылки для другого устройства в той же Wi-Fi.
        for ip in _lan_addresses():
            print(f"  для другого устройства:  http://{ip}:{PORT}/")
        print("  (оба устройства должны быть в одной сети)")
        print("  если не открывается — разрешите Python в брандмауэре Windows:")
        print("  Панель управления → Брандмауэр → Разрешить приложение → python.exe")
        if not MULTIUSER:
            # Б8: без KL_MULTIUSER=1 любой в сети видит и может менять все
            # анкеты — должно быть видно при запуске, а не открыта тайна.
            print("  ВНИМАНИЕ: сервер открыт в локальную сеть, но режим с")
            print("  аккаунтами выключен (KL_MULTIUSER=1) — все анкеты и тесты")
            print("  видны любому устройству в сети. Для сервера ставьте")
            print("  KL_MULTIUSER=1, иначе закрывайте доступ файрволом.")
    if not DEMO:
        print(f"  консоль:   http://127.0.0.1:{PORT}/admin")
        fresh = adminauth.ensure_password()
        if fresh:
            # Пароль не печатаем: на сервере stdout уходит в systemd-journal
            # и пароль остаётся в логе навсегда. Кладём в файл с правами
            # 0600 и печатаем только путь.
            print("  пароль от консоли (первый запуск) записан в файл "
                  f"{adminauth.PLAIN_FILE} — смените его внутри консоли")
    print(f"  профилей в хранилище: {len(items)}")
    # Печатается только количество: имена и даты рождения — ПДн, а при
    # перезапуске на сервере stdout уходит в systemd-journal и остаётся
    # там навсегда (152-ФЗ). Список анкет виден в консоли владельца.
    if MULTIUSER:
        print(f"  режим: с аккаунтами (зарегистрировано: {accounts.count_users()})")
    if not DEMO:
        last = backup.last_backup()
        if last:
            print(f"  последняя копия базы: {last['when']} ({last['size_human']})")
        else:
            print("  копий базы пока нет — первая появится через полминуты")
    print("  Ctrl+C — остановить")
    print("=" * 64)

    if "--no-browser" not in sys.argv:
        webbrowser.open(url)

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nостановлено")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # run.bat launches us under pythonw.exe, which has no console at all.
        # Without this a startup failure would be completely invisible.
        import traceback
        try:
            with open(os.path.join(HERE, "careerlab.log"), "a",
                      encoding="utf-8") as fh:
                fh.write(traceback.format_exc())
        except OSError:
            pass
        raise
