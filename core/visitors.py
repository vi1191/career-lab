"""Сводная таблица посетителей для консоли владельца.

Объединяет три источника:
  * аккаунты (таблица users) — почта, тариф, оплата, дата рождения;
  * события аналитики (data/analytics/*.jsonl) — визиты по дням, клики,
    вкладки, источники, устройства, IP и User-Agent;
  * заказы (data/orders/*.jsonl) — сколько и когда заплатил.

Один ряд — один посетитель. Зарегистрированный человек собирается по
аккаунту (события его cookie связываются через uid из события), гость —
по номеру в cookie (cid). Боты и ИИ-краулеры помечаются по User-Agent:
человеком считается только браузер, а не сканер.

Персональные данные (IP, почта) отдаются только этому модулю и только
в консоль владельца — в открытом API их нет.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime

from core import accounts, analytics, billing

# Кого считать «настоящей статистикой»: зарегистрированные люди разных
# возрастов и гости-люди. Боты, ИИ и скрипты (проверки деплоя, мониторинг)
# в неё не входят — они видны по отдельным фильтрам и в счётчики людей
# не попадают.
HUMAN_KINDS = ("child", "teen", "adult", "unknown_age", "human")

# Подписи для колонки «тип». Ключи короткие — их понимает и интерфейс.
KIND_LABELS = {
    "child": "ребёнок (до 14)",
    "teen": "подросток (14–18)",
    "adult": "взрослый",
    "unknown_age": "человек (возраст не указан)",
    "human": "человек (гость)",
    "bot": "бот",
    "ai": "ИИ-бот",
    "scanner": "сканер",
    "other": "неизвестно",
}

# Сканер, который ходит под разными User-Agent, — всё равно не человек.
# Признаки собраны на живых данных консоли: Censys, мониторинг хостинга
# Beget, один сканер с одной /24 под шестью разными Android-версиями,
# «iPhone OS 13_2_3» из 2019 года у трёх разных адресов.
_RE_SCANNER = re.compile(
    r"(censys|zgrab|nmap|nikto|masscan|sqlmap|nessus|acunetix|shodan|"
    r"binaryedge|onyphe|leakix|c99|morado|deckris|research-scanner|"
    r"internet-scanner|uptimecheck|beget-status|scrapy|python-requests|"
    r"go-http-client|curl|wget|httpie|postman|insomnia|node-fetch|"
    r"powershell|winhttp|axios|undici|reqwest|aiohttp|httpx/|libwww|"
    r"httpclient|java/|okhttp|phantomjs|selenium|headlesschrome)", re.I)

# Версии iOS и Android, которых в 2026 году не бывает у живого человека:
# сканеры берут готовые старые строки из справочника.
_RE_OLD_OS = re.compile(
    r"(iphone os (?:[0-9]|1[0-5])[_ ]|ipad;?[) ]*os (?:[0-9]|1[0-5])[_ ]|"
    r"android (?:[1-6][.;)]|7\.[01]))", re.I)

# Битый User-Agent — сканер, который не стал притворяться браузером.
# «Mozilla/5.0 (compatible)» без названия браузера, «Mozilla / 5.0» с
# пробелом в токене, «Windows NT 7_1_2» — такой версии Windows не бывает.
# Настоящий браузер так не выглядит никогда.
_RE_BAD_UA = re.compile(
    r"(mozilla\s+/\s*5|windows nt [0-9]+_[0-9]|"
    r"^mozilla/5\.0 \(compatible\)$)", re.I)

# Сколько разных User-Agent с одного IP выдаёт «человека» — это сканер.
# Живой человек с одного адреса ходит под одним браузером; сканер крутит
# список UA, и каждый заход получает новый cid — строки дублируются.
_UA_PER_IP_MAX = 1

# Сколько разных User-Agent с одной /24 — запасной признак сканера:
# когда IP за период менялся, а браузеры крутились те же.
_UA_PER_NET_MAX = 3

# Облачные сети, откуда чаще ходят боты и сканеры, а не люди: Amazon, Google,
# Microsoft, DigitalOcean, Hetzner, OVH, Oracle, Cloudflare, Alibaba, Selectel,
# Yandex Cloud, Timeweb. Список не полный, но покрывает то, что реально видно
# в консоли (35.x, 34.x, 45.x, 69.5.169.x, 167.172.x, 66.102.9.x и т.п.).
# Живой человек тоже может зайти через VPN из такой сети, поэтому сам по себе
# адрес — не приговор: шумом считаем гостя без регистрации, без единого клика
# и без захода на страницы с текстом (см. _kind_guest).
_RE_CLOUD = re.compile(
    r"^(?:"
    # Amazon AWS
    r"3\.|13\.(?:3[2-9]|[4-9]\d|1\d\d|2[0-5]\d)\.|18\.(?:1[6-9]\d|2\d\d)\.|"
    r"44\.(?:19[2-9]|[2-5]\d\d)\.|52\.|54\.|"
    # Google Cloud и сервисы Google
    r"34\.(?:6[4-9]|[7-9]\d|1[0-2]\d)\.|35\.|64\.233\.|66\.102\.|72\.14\.|"
    r"74\.125\.|108\.177\.|130\.211\.|142\.250\.|146\.148\.|162\.21[68]\.|"
    r"172\.217\.|173\.194\.|199\.223\.|209\.85\.|216\.(?:58|239)\.|"
    # Microsoft Azure
    r"13\.(?:6[4-9]|[7-9]\d|10[0-7])\.|20\.|23\.(?:9[6-9]|10[0-3])\.|40\.|"
    r"104\.4[0-7]\.|168\.6[1-3]\.|"
    # DigitalOcean
    r"64\.227\.|104\.131\.|107\.170\.|128\.199\.|134\.209\.|137\.184\.|"
    r"138\.68\.|142\.93\.|143\.198\.|144\.126\.|146\.190\.|157\.230\.|"
    r"159\.89\.|159\.203\.|161\.35\.|164\.90\.|165\.227\.|167\.99\.|"
    r"167\.172\.|174\.138\.|178\.62\.|178\.128\.|188\.166\.|192\.241\.|"
    r"198\.199\.|206\.189\.|"
    # Hetzner
    r"5\.9\.|23\.88\.|65\.10[89]\.|78\.4[67]\.|88\.99\.|91\.99\.|94\.130\.|"
    r"95\.216\.|116\.20[23]\.|135\.181\.|138\.201\.|144\.76\.|148\.251\.|"
    r"157\.90\.|159\.69\.|162\.55\.|167\.235\.|168\.119\.|176\.9\.|178\.63\.|"
    r"188\.40\.|195\.201\.|213\.239\.|"
    # OVH
    r"51\.(?:38|68|75|77|79|83|89|91|161|178|195|210|222|254|255)\.|"
    r"57\.1(?:2[89]|3[0-5])\.|91\.121\.|137\.74\.|139\.99\.|141\.94\.|"
    r"144\.217\.|145\.239\.|147\.135\.|149\.56\.|151\.80\.|158\.69\.|"
    r"167\.114\.|176\.31\.|178\.32\.|192\.95\.|193\.70\.|198\.27\.|"
    r"198\.100\.|"
    # Oracle Cloud
    r"129\.146\.|129\.151\.|129\.213\.|130\.35\.|130\.61\.|130\.162\.|"
    r"132\.145\.|134\.65\.|134\.70\.|137\.131\.|138\.[123]\.|140\.238\.|"
    r"140\.245\.|141\.14[4-8]\.|143\.47\.|144\.24\.|146\.56\.|147\.154\.|"
    r"150\.136\.|150\.230\.|152\.67\.|152\.69\.|155\.248\.|158\.101\.|"
    r"158\.178\.|158\.179\.|168\.75\.|168\.129\.|168\.138\.|169\.144\.|"
    r"192\.18\.|192\.29\.|193\.122\.|193\.123\.|204\.216\.|207\.211\.|"
    r"209\.17\.|213\.35\.|217\.142\.|"
    # Cloudflare
    r"104\.(?:1[6-9]|2\d|3[01])\.|108\.162\.|141\.101\.|162\.158\.|"
    r"172\.(?:6[4-9]|7[01])\.|173\.245\.|"
    # Alibaba Cloud
    r"8\.2(?:09|10|11|12|13|14|15|16|17|18|19)\.|"
    r"47\.(?:7[4-9]|8\d|9\d|10\d|11[0-7]|23[5-9]|24\d|25[0-4])\.|"
    # Selectel, Yandex Cloud, Timeweb
    r"95\.213\.|188\.120\.|84\.201\.|89\.169\.|51\.250\.|62\.84\.|"
    r"130\.193\.|158\.160\.|178\.154\.|193\.32\.|217\.28\.|"
    r"217\.71\.|188\.225\.|194\.58\.|"
           # прочий хостинг, замеченный в логах (69.5.169.x)
           r"69\.5\.169\."
    r")"
)

# Страницы, которые не считаются «содержательными»: главная и служебный трек.
_NOT_CONTENT = ("/", "/index.html", "/index.htm", "/api/track")


def _is_cloud(ip: str) -> bool:
    """Адрес из облачной сети, где чаще ходят боты, а не живые люди."""
    return bool(_RE_CLOUD.match((ip or "").strip()))


def _has_content(pages: Counter) -> bool:
    """Был ли гость на странице с текстом (статья, тарифы, лендинг)."""
    return any(p and p not in _NOT_CONTENT for p in pages)


def _empty_stats() -> dict:
    """Накопитель событий одного cid."""
    return {
        "visits": 0, "visits_today": 0, "clicks": 0,
        "events": Counter(), "dates": set(), "daily": Counter(),
        "sources": Counter(), "devices": Counter(), "tabs": Counter(),
        "click_targets": Counter(), "paths": Counter(),
        "camps": Counter(), "refs": Counter(), "visit_pages": Counter(),
        "ips": [], "ua": "", "uid": "", "first": "", "last": "",
        "last_cid": "",
    }


def _collect(events: list[dict], today_iso: str) -> dict[str, dict]:
    """Собрать события по cid. Журнал читается хронологически."""
    stats: dict[str, dict] = {}
    for row in events:
        cid = row.get("cid") or ""
        if not cid:
            continue
        s = stats.setdefault(cid, _empty_stats())
        t = row.get("t") or ""
        ev = row.get("ev") or ""
        s["events"][ev] += 1
        if t:
            if not s["first"] or t < s["first"]:
                s["first"] = t
            if t > s["last"]:
                s["last"] = t
                s["last_cid"] = cid
        day = t[:10]
        if ev == "visit":
            s["visits"] += 1
            if day:
                s["dates"].add(day)
                s["daily"][day] += 1
                if day == today_iso:
                    s["visits_today"] += 1
            if row.get("src"):
                s["sources"][row["src"]] += 1
            if row.get("dev"):
                s["devices"][row["dev"]] += 1
            if row.get("utm"):
                s["camps"][row["utm"]] += 1
            if row.get("ref"):
                s["refs"][row["ref"]] += 1
            if row.get("path"):
                s["visit_pages"][row["path"]] += 1
        ip = row.get("ip")
        if ip and (not s["ips"] or s["ips"][-1] != ip):
            s["ips"].append(ip)
        if row.get("ua"):
            s["ua"] = row["ua"]
        if row.get("uid"):
            s["uid"] = str(row["uid"])
        if ev == "tab" and row.get("tab"):
            s["tabs"][row["tab"]] += 1
        if ev == "click":
            s["clicks"] += 1
            el = row.get("el") or ""
            if el:
                s["click_targets"][(el, row.get("tab") or "")] += 1
            if row.get("path"):
                s["paths"][row["path"]] += 1
    return stats


def _merge(stats: dict[str, dict], cids: set[str]) -> dict:
    """Слить события нескольких cid одного аккаунта в один набор."""
    out = _empty_stats()
    main_last = ""
    seen_ips: set[str] = set()
    for cid in sorted(cids):
        s = stats.get(cid)
        if not s:
            continue
        out["visits"] += s["visits"]
        out["visits_today"] += s["visits_today"]
        out["clicks"] += s["clicks"]
        out["events"].update(s["events"])
        out["dates"] |= s["dates"]
        out["daily"].update(s["daily"])
        out["sources"].update(s["sources"])
        out["devices"].update(s["devices"])
        out["tabs"].update(s["tabs"])
        out["click_targets"].update(s["click_targets"])
        out["paths"].update(s["paths"])
        out["camps"].update(s["camps"])
        out["refs"].update(s["refs"])
        out["visit_pages"].update(s["visit_pages"])
        for ip in s["ips"]:
            if ip not in seen_ips:
                seen_ips.add(ip)
                out["ips"].append(ip)
        if s["first"] and (not out["first"] or s["first"] < out["first"]):
            out["first"] = s["first"]
        if s["last"] and s["last"] >= main_last:
            main_last = s["last"]
            out["last"] = s["last"]
            out["last_cid"] = cid
            if s["ua"]:
                out["ua"] = s["ua"]
        if s["uid"]:
            out["uid"] = s["uid"]
    return out


def _list(counter: Counter, key: str, limit: int = 40) -> list[dict]:
    return [{key: k, "n": v}
            for k, v in counter.most_common(limit) if k]


def _kind_account(account: dict) -> tuple[str, str, str]:
    """Возрастная группа зарегистрированного человека, почему и коротко.

    Возвращает тройку (ключ типа, объяснение для консоли, короткая приписка
    для таблицы): «аккаунт: 17 лет» / «17 л.». Тип берётся из даты рождения,
    а не из поведения: у зарегистрированного человека мы знаем, кто он.
    """
    age = account.get("age")
    if age is None:
        return ("unknown_age", "аккаунт: возраст не указан", "возраст?")
    if age < 14:
        return "child", f"аккаунт: {age} лет", f"{age} л."
    if age < 18:
        return "teen", f"аккаунт: {age} лет", f"{age} л."
    return "adult", f"аккаунт: {age} лет", f"{age} л."


def _net(ip: str) -> str:
    """Первые три octета IPv4 — «подсеть» для группировки сканеров.

    Сканер ходит с одного адреса и подставляет разные User-Agent. Живой
    человек меняет сеть редко, поэтому много разных UA с одной /24 —
    признак сканера, а не толпы людей. Для IPv6 (/24 не работает) берём
    первые 4 символа — грубо, но достаточно, чтобы не смешать сети.
    """
    s = (ip or "").strip()
    if ":" in s:
        return s[:4]
    parts = s.split(".")
    return ".".join(parts[:3]) if len(parts) == 4 else s


def _scan_sign(u: str) -> tuple[str, str]:
    """Признак сканера в одной строке User-Agent: текст и короткая приписка.

    Возвращает пару (текст для консоли, короткая приписка для таблицы);
    пустой текст — признак не найден. Порядок проверок тот же, что в
    `_kind_guest`, чтобы тип и объяснение никогда не расходились.
    """
    m = _RE_SCANNER.search(u)
    if m:
        return (f"название сканера в строке браузера: {m.group(0)}",
                m.group(0).split("/")[0])
    if _RE_OLD_OS.search(u):
        return ("версия системы из прошлого — сканер берёт готовые строки",
                "старая ОС")
    if _RE_BAD_UA.search(u):
        return ("битая строка User-Agent — не притворяется браузером",
                "битая строка")
    return "", ""


def _kind_guest(uas: list[str], ua_per_net: dict | None = None,
                ip: str = "", clicks: int = 0, visits: int = 0,
                content: bool = False) -> tuple[str, str, str]:
    """Кто гость: человек, бот, ИИ, сканер или неизвестно — и почему.

    Возвращает тройку (ключ типа, объяснение для консоли, короткая приписка
    для таблицы: «GPTBot», «0 кликов», «12 кликов»). У одного IP может
    быть несколько User-Agent (сканер крутит список, каждый заход — новый
    cid). Пустой UA — старые события без User-Agent: в люди не засчитываем,
    но и не выбрасываем — фильтр «Прочие» их покажет. Отдельно отсеиваем
    сканеры: те, что присылают «настоящий» браузерный UA (Censys,
    мониторинг, поддельные iPhone/Android), но узнаются по названию, по
    битой строке («Mozilla/5.0 (compatible)», «Windows NT 7_1_2»), по
    нереалистично старой ОС, по тому, что с одного IP ходит больше одного
    браузера, или по поведению: сканер зашёл и ушёл — ни одного клика.
    Живой человек тыкает. Облачный адрес без кликов и без захода на
    страницы с текстом — тоже шум (боты и сканеры из AWS, Google Cloud,
    DigitalOcean и т.п.).
    """
    # Ни одной записанной строки браузера — это не человек, сколько бы
    # раз он ни заходил. В build() пустые UA отбрасываются, поэтому
    # `uas` пустой у мониторинга и сканеров, которые не представляются;
    # раньше такой гость с 2+ заходами доходил до правила «вернулся —
    # значит человек» и попадал в люди.
    if not uas:
        return ("other", "нет строки браузера — заход без представления",
                "нет UA")
    kinds = {analytics.ua_kind(u) for u in uas}
    # Известный бот или ИИ важнее всего остального: строка узнаётся.
    if "bot" in kinds:
        token = next((analytics.ua_sign(u) for u in uas
                      if analytics.ua_kind(u) == "bot"), "")
        return ("bot", f"бот в строке браузера: {token}" if token
                else "бот в строке браузера", token or "бот")
    if "ai" in kinds:
        token = next((analytics.ua_sign(u) for u in uas
                      if analytics.ua_kind(u) == "ai"), "")
        return ("ai", f"ИИ-краулер в строке браузера: {token}" if token
                else "ИИ-краулер в строке браузера", token or "ИИ")
    # «Прочие»: ни одного распознанного браузера (пустой UA, обрывки).
    if kinds == {"other"}:
        return "other", "строка не распознана как браузер", "строка?"
    # Остальное — браузерные строки. Проверяем каждую на сканер.
    for u in uas:
        sign, note = _scan_sign(u)
        if sign:
            return "scanner", sign, note
    # Один IP — один браузер. Больше одного «человеческого» UA с одного
    # адреса — сканер, который крутит список строк.
    if len(set(uas)) > _UA_PER_IP_MAX:
        return ("scanner", f"{len(set(uas))} разных браузера с одного адреса",
                f"{len(set(uas))} брауз.")
    if ua_per_net:
        net = _net(ip)
        if net and ua_per_net.get(net, 0) > _UA_PER_NET_MAX:
            return ("scanner",
                    f"{ua_per_net[net]} разных браузера с одной подсети",
                    f"{ua_per_net[net]} брауз.")
    # Зашёл и не нажал ничего — не человек. Настоящий посетитель хоть раз
    # нажимает: заполняет форму, открывает вкладку, проходит тест. Сканер
    # открывает страницу и уходит. Заходы повторные (2+) не считаем: живой
    # человек мог вернуться и просто почитать, а не тыкать.
    if clicks == 0 and visits <= 1:
        return "scanner", "зашёл и ушёл — ни одного клика", "0 кликов"
    # Облачный адрес, ни одного клика и только главная — это бот или сканер,
    # даже если заходов несколько. Живой человек за VPN хотя бы раз нажмёт
    # кнопку или откроет статью (тогда content=True и он остаётся человеком).
    if clicks == 0 and not content and _is_cloud(ip):
        return ("scanner", "облачный адрес, ни одного клика, только главная",
                "облачный адрес")
    return "human", f"обычный браузер, кликов: {clicks}", f"{clicks} кликов"

def _order_view(o: dict) -> dict:
    plan = o.get("plan") or ""
    return {
        "t": o.get("t") or "",
        "order": o.get("order") or "",
        "plan": plan,
        "plan_name": billing.PLANS.get(plan, {}).get("name", plan),
        "price": int(o.get("price") or 0),
        "status": o.get("status") or "",
        "test": bool(o.get("test")),
        "upgrade": bool(o.get("upgrade")),
    }


def _order_money(orders: list[dict]) -> dict:
    """Суммы по заказам одного посетителя.

    Тестовые оплаты (1–2 ₽) считаются отдельно: в кассе они настоящие, но
    «сколько заплатил человек» ими искажать нельзя.
    """
    paid = [o for o in orders if o["status"] == "paid" and not o["test"]]
    test = [o for o in orders if o["status"] == "paid" and o["test"]]
    paid_sum = sum(o["price"] for o in paid)
    return {
        "paid_sum": paid_sum,
        "paid_count": len(paid),
        "test_sum": sum(o["price"] for o in test),
        "last_payment_at": max((o["t"] for o in paid), default=""),
    }


def _match_who(kind: str, registered: bool, who: str) -> bool:
    if not who:
        # «Все» — только люди: боты, ИИ и скрипты в настоящую статистику
        # не входят, но остаются по фильтрам «Боты», «ИИ», «Прочие».
        return kind in HUMAN_KINDS
    if who == "adult":
        return kind in ("adult", "unknown_age")
    if who == "child":
        return kind in ("child", "teen")
    if who == "under14":
        return kind == "child"
    if who == "teen":
        return kind == "teen"
    if who == "bot":
        return kind == "bot"
    if who == "ai":
        return kind == "ai"
    if who == "scanner":
        return kind == "scanner"
    if who == "other":
        return kind == "other"
    if who == "guest":
        return not registered and kind in HUMAN_KINDS
    if who == "human":
        return kind in HUMAN_KINDS
    return True


def build(since: str = "", until: str = "", who: str = "") -> dict:
    """Таблица всех посетителей: аккаунты и гости, с полной аналитикой.

    since/until — границы периода активности или регистрации («ГГГГ-ММ-ДД»,
    включительно). who — фильтр по типу: adult | child | under14 | teen |
    bot | ai | scanner | other | guest | human. Пустое значение — только
    люди: боты, ИИ, сканеры и скрипты в «настоящую статистику» не входят,
    но видны по фильтрам. Входы владельца не учитываются никогда: его
    cookie связываются с аккаунтом по uid, и такие cid не появляются гостями.
    """
    frm = (since or "").strip()[:10]
    till = (until or "").strip()[:10]
    who = (who or "").strip().lower()
    today_iso = datetime.now().strftime("%Y-%m-%d")

    events = analytics.read_all()
    stats = _collect(events, today_iso)
    state = billing.latest_state(billing.read_all())

    accts = [a for a in accounts.visitors()
             if (a.get("role") or "user") != "owner"]
    by_id = {int(a["id"]): a for a in accts if a.get("id") is not None}
    by_email = {(a.get("email") or "").lower(): a for a in accts
                if a.get("email")}

    # Связь cid → аккаунт: из событий (uid) и из заказов (user_id/email/cid).
    uid_cids: dict[str, set[str]] = defaultdict(set)
    for cid, s in stats.items():
        if s["uid"]:
            uid_cids[s["uid"]].add(cid)

    # Входы владельца — не статистика: его cid не должны появляться гостями,
    # а его заказы — строками посетителей.
    owner_ids = {int(o["id"]) for o in accounts.owners()
                 if o.get("id") is not None}
    owner_cids: set[str] = set()
    for uid, cids in uid_cids.items():
        if uid.isdigit() and int(uid) in owner_ids:
            owner_cids |= cids

    orders_by_key: dict[str, list[dict]] = defaultdict(list)
    for o in state.values():
        acct = None
        if o.get("user_id"):
            try:
                uid_o = int(o["user_id"])
            except (TypeError, ValueError):
                uid_o = None
            if uid_o is not None and uid_o in owner_ids:
                continue
            acct = by_id.get(uid_o) if uid_o is not None else None
        if not acct and o.get("email"):
            acct = by_email.get(str(o["email"]).lower())
        cid = str(o.get("cid") or "")
        if acct is not None:
            aid = int(acct["id"])
            if cid:
                uid_cids[str(aid)].add(cid)
            orders_by_key[f"u{aid}"].append(_order_view(o))
        elif cid and cid in stats:
            orders_by_key[f"c{cid}"].append(_order_view(o))

    rows: list[dict] = []
    used_cids: set[str] = set()
    cid_key: dict[str, str] = {}

    for a in accts:
        aid = int(a["id"])
        key = f"u{aid}"
        cids = uid_cids.get(str(aid), set()) & set(stats)
        used_cids |= cids
        agg = _merge(stats, cids)
        created = a.get("created_at") or ""
        dates = set(agg["dates"])
        if created:
            dates.add(created[:10])
        if frm and (not dates or max(dates) < frm):
            continue
        if till and (not dates or min(dates) > till):
            continue

        kind, kind_reason, kind_note = _kind_account(a)
        if not _match_who(kind, True, who):
            continue

        order_list = sorted(orders_by_key.get(key, []),
                            key=lambda o: o["t"], reverse=True)
        money = _order_money(order_list)
        last_seen = max([x for x in (agg["last"], a.get("last_seen") or "",
                                     created) if x], default="")
        first_visit = agg["first"] or created
        last_visit = agg["last"] or a.get("last_seen") or created
        days = len(agg["dates"])
        row = {
            "key": key,
            "id": aid,
            "cid": agg["last_cid"],
            "cids": len(cids),
            "name": a.get("name") or "",
            "email": a.get("email") or "",
            "registered": True,
            "role": a.get("role") or "user",
            "ip": agg["ips"][-1] if agg["ips"] else "",
            "ips": agg["ips"][:10],
            "ua": agg["ua"],
            "kind": kind,
            "kind_label": KIND_LABELS[kind],
            "kind_reason": kind_reason,
            "kind_note": kind_note,
            "age": a.get("age"),
            "birth_date": a.get("birth_date") or "",
            "email_confirmed": bool(a.get("email_confirmed")),
            "plan": a.get("plan") or "free",
            "plan_name": a.get("plan_name") or "",
            "plan_until": a.get("plan_until") or "",
            "paid": bool(a.get("paid")) or money["paid_sum"] > 0,
            "active": bool(a.get("active")),
            "price": a.get("price") or 0,
            "created_at": created,
            "first_visit": first_visit,
            "last_visit": last_visit,
            "last_seen": last_seen,
            "visits": agg["visits"],
            "visits_today": agg["visits_today"],
            "days": days,
            "per_day": round(agg["visits"] / days, 1) if days else 0,
            "daily": dict(sorted(agg["daily"].items())),
            "clicks": agg["clicks"],
            "click_targets": [
                {"el": el, "tab": tab, "n": n}
                for (el, tab), n in agg["click_targets"].most_common(40)],
            "tabs": _list(agg["tabs"], "tab"),
            "sources": _list(agg["sources"], "src"),
            "campaigns": _list(agg["camps"], "utm", 10),
            "refs": _list(agg["refs"], "ref", 10),
            "visit_pages": _list(agg["visit_pages"], "path", 10),
            "devices": _list(agg["devices"], "dev"),
            "paths": _list(agg["paths"], "path", 10),
            "events": dict(agg["events"]),
            "orders": order_list[:20],
            "child": bool(a.get("child")),
            **money,
        }
        row["paid"] = row["paid"] or money["paid_sum"] > 0
        rows.append(row)
        for cid in cids:
            cid_key[cid] = key

    # Сканер ходит с одной подсети и подставляет разные User-Agent:
    # считаем, сколько «браузерных» UA пришло с каждой /24. Дальше строка
    # с подсети, где их больше трёх, помечается сканером — даже если UA
    # выглядит как настоящий Chrome.
    ua_by_net: dict[str, set[str]] = defaultdict(set)
    for s in stats.values():
        if analytics.ua_kind(s["ua"]) == "human":
            for ip in s["ips"]:
                net = _net(ip)
                if net and s["ua"]:
                    ua_by_net[net].add(s["ua"])
    ua_per_net = {net: len(uas) for net, uas in ua_by_net.items()}

    # Гости без аккаунта. Один IP — один посетитель, а не один cid:
    # сканер не хранит cookie, и каждый его заход — новый cid с тем же
    # адресом. По cid такие строки дублировались (один IP — три строки),
    # поэтому группируем по последнему IP и сливаем все cid группы.
    guest_cids = sorted(set(stats) - used_cids - owner_cids)
    by_ip: dict[str, list[str]] = defaultdict(list)
    for cid in guest_cids:
        agg = stats[cid]
        ip = agg["ips"][-1] if agg["ips"] else ""
        by_ip[ip or f"cid:{cid}"].append(cid)

    guest_all: list[dict] = []
    for gkey in sorted(by_ip):
        cids = by_ip[gkey]
        agg = _merge(stats, set(cids))
        # Все UA группы: сканер крутит список строк, и «человеческий»
        # вывод делается по ним всем, а не по последнему.
        uas = sorted({stats[c]["ua"] for c in cids if stats[c]["ua"]})
        last_ip = agg["ips"][-1] if agg["ips"] else ""
        content = _has_content(agg["visit_pages"])
        kind, kind_reason, kind_note = _kind_guest(
            uas, ua_per_net, last_ip,
            clicks=agg["clicks"], visits=agg["visits"],
            content=content)
        dates = set(agg["dates"])
        if frm and (not dates or max(dates) < frm):
            continue
        if till and (not dates or min(dates) > till):
            continue
        key = f"c{agg['last_cid'] or cids[0]}"
        order_list = sorted(
            [o for cid in cids for o in orders_by_key.get(f"c{cid}", [])],
            key=lambda o: o["t"], reverse=True)
        money = _order_money(order_list)
        days = len(agg["dates"])
        row = {
            "key": key,
            "id": None,
            "cid": agg["last_cid"] or cids[0],
            "cids": len(cids),
            "name": "",
            "email": "",
            "registered": False,
            "role": "",
            "ip": last_ip,
            "ips": agg["ips"][:10],
            "ua": agg["ua"],
            "kind": kind,
            "kind_label": KIND_LABELS[kind],
            "kind_reason": kind_reason,
            "kind_note": kind_note,
            "age": None,
            "birth_date": "",
            "email_confirmed": False,
            "plan": "",
            "plan_name": "",
            "plan_until": "",
            "paid": money["paid_sum"] > 0,
            "active": money["paid_sum"] > 0,
            "price": 0,
            "created_at": "",
            "first_visit": agg["first"],
            "last_visit": agg["last"],
            "last_seen": agg["last"],
            "visits": agg["visits"],
            "visits_today": agg["visits_today"],
            "days": days,
            "per_day": round(agg["visits"] / days, 1) if days else 0,
            "daily": dict(sorted(agg["daily"].items())),
            "clicks": agg["clicks"],
            "click_targets": [
                {"el": el, "tab": tab, "n": n}
                for (el, tab), n in agg["click_targets"].most_common(40)],
            "tabs": _list(agg["tabs"], "tab"),
            "sources": _list(agg["sources"], "src"),
            "campaigns": _list(agg["camps"], "utm", 10),
            "refs": _list(agg["refs"], "ref", 10),
            "visit_pages": _list(agg["visit_pages"], "path", 10),
            "devices": _list(agg["devices"], "dev"),
            "paths": _list(agg["paths"], "path", 10),
            "events": dict(agg["events"]),
            "orders": order_list[:20],
            "child": False,
            "content": content,
            **money,
        }
        guest_all.append(row)
        if _match_who(kind, False, who):
            rows.append(row)
            for cid in cids:
                cid_key[cid] = key

    rows.sort(key=lambda r: (r.get("last_seen") or "",
                             r.get("created_at") or ""), reverse=True)

    accounts_n = sum(1 for r in rows if r["registered"])
    paid_n = sum(1 for r in rows if r["paid"])
    return {
        "items": rows,
        "total": len(rows),
        "paid": paid_n,
        "free": len(rows) - paid_n,
        "accounts": accounts_n,
        "guests": len(rows) - accounts_n,
        "bots": sum(1 for r in guest_all if r["kind"] == "bot"),
        "ai": sum(1 for r in guest_all if r["kind"] == "ai"),
        "scanners": sum(1 for r in guest_all if r["kind"] == "scanner"),
        "other": sum(1 for r in guest_all if r["kind"] == "other"),
        "visits": sum(r["visits"] for r in rows),
        "visits_today": sum(r["visits_today"] for r in rows),
        "clicks": sum(r["clicks"] for r in rows),
        "money": sum(r["paid_sum"] for r in rows),
        "who": who,
        "from": frm,
        "to": till,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
