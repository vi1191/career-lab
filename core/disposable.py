"""Одноразовые почтовые домены.

Зачем: код подтверждения — единственное, что отделяет «человек владеет этим
ящиком» от «человек ввёл что угодно». На одноразовом ящике это утверждение
ничего не стоит: адрес создаётся за секунду, кода никто не читает, а через
минуту ящик недоступен — то есть подтверждение невозвратно.

Почему список статический: живого источника таких доменов нет, а сторонние
сервисы в приложении запрещены (только stdlib). Список устареет — это принято
осознанно: он отсекает самые ходовые сервисы, а не закрывает тему.

Проверяется только домен, включая поддомены: `mail.temporary-mail.org` — тот
же одноразовый сервис, что и `temporary-mail.org`.
"""

DOMAINS = frozenset({
    # Одноразовые ящики «в один клик»
    "10minutemail.com", "10minutemail.net", "10minutesmail.com",
    "20minutemail.com", "30minutemail.com", "420blaze.it",
    "discard.email", "discardmail.com", "dropmail.me",
    "email-fake.com", "emailondeck.com", "emailsensei.com",
    "fakeinbox.com", "fakemail-generator.com", "getairmail.com",
    "getnada.com", "guerrillamail.com", "guerrillamail.info",
    "guerrillamail.net", "guerrillamail.org", "inboxbear.com",
    "incognitomail.org", "jetable.org", "maildrop.cc",
    "mailinator.com", "mailnesia.com", "mailscrap.com",
    "mailtemp.info", "mintemail.com", "mohmal.com",
    "mytemp.email", "nada.email", "sharklasers.com",
    "shortmail.net", "simplyemail.email", "spamgourmet.com",
    "spam4.me", "temp-mail.org", "temp-mail.ru", "temp-mail.io",
    "temp-mail.com", "tempinbox.com", "tempmailo.com",
    "tempmail.plus", "tempmail.dev", "tempmail.free",
    "tempm.com", "tempomail.fr", "tempsmtp.com",
    "temporaryemail.net", "temporaryforwarding.com",
    "temporaryinbox.com", "temporarymail.com", "tempmailaddress.com",
    "throwawaymail.com", "throwawayemail.com", "trashmail.com",
    "trashmail.at", "trashmail.io", "trashmail.me", "trashmail.net",
    "trashmail.de", "yopmail.com", "yopmail.fr",
    # Сервисы, где ящик живёт недолго и почта не для переписки
    "dispostable.com", "mailcatch.com", "mail-temporaire.fr",
    "mytemp.email", "spamfree24.org", "tempail.com",
    "tmpeml.com", "tmpmail.net", "tmpmail.org",
    "emailbox.red", "emlhub.com", "tempmail.ninja",
})


def domain_of(email: str) -> str:
    """Домен из адреса: всё после последней «@», нижним регистром."""
    return (email or "").strip().lower().rsplit("@", 1)[-1]


def is_disposable(email: str) -> bool:
    """Одноразовый ли ящик. Поддомен того же сервиса считается тем же."""
    domain = domain_of(email)
    if not domain or "@" not in (email or ""):
        return False
    if domain in DOMAINS:
        return True
    # Поддомен: `ru.mailinator.com`, `a.b.guerrillamail.net` и т.п.
    parts = domain.split(".")
    return any(".".join(parts[i:]) in DOMAINS for i in range(1, len(parts) - 1))