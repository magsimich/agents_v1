import hashlib
import html
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PARAMS = {"fbclid", "gclid", "ref", "ref_src"}
_TAG = re.compile(r"<[^>]+>")


def normalize_url(url: str) -> str:
    """Приводит ссылку к каноничному виду, чтобы одна статья из разных
    источников получала один и тот же id."""
    if not url:
        return ""
    p = urlsplit(url.strip())
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    query = [
        (k, v)
        for k, v in parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    path = p.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, urlencode(query), ""))


def make_id(key: str) -> str:
    return hashlib.sha1(normalize_url(key).encode("utf-8")).hexdigest()[:16]


def clean_html(s: str) -> str:
    s = _TAG.sub(" ", s or "")
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def compile_patterns(patterns):
    return [re.compile(p, re.IGNORECASE) for p in patterns]


def matches_any(compiled, text: str) -> bool:
    return any(p.search(text) for p in compiled)


# --- Секреты в логах ----------------------------------------------------------
import logging  # noqa: E402
import os  # noqa: E402

_SECRET_ENV = ("TELEGRAM_BOT_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
_TG_TOKEN = re.compile(r"(?<!\d)\d{6,}:[A-Za-z0-9_\-]{30,}")  # в URL он идёт сразу после "bot"
_API_KEY = re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}")


def redact(text: str) -> str:
    """Маскирует токены и ключи в строке (в том числе значения из окружения)."""
    for name in _SECRET_ENV:
        value = os.environ.get(name)
        if value and len(value) >= 8:
            text = text.replace(value, "***")
    return _API_KEY.sub("sk-***", _TG_TOKEN.sub("***", text))


class RedactingFormatter(logging.Formatter):
    """Редактирует уже отформатированную запись лога, включая traceback."""

    def format(self, record):
        return redact(super().format(record))


# --- Безопасная загрузка чужих ссылок ------------------------------------------------
import ipaddress  # noqa: E402
import socket  # noqa: E402
from urllib.parse import urljoin, urlsplit  # noqa: E402


def is_public_http_url(url: str) -> bool:
    """True только для http(s)-ссылок на публичные адреса: не localhost и не локальная сеть.

    Ссылки приходят из интернета (посты, результаты поиска), и по ним нельзя ходить к роутеру
    или службам на этом компьютере.
    """
    try:
        parts = urlsplit(url)
        host = parts.hostname
        if parts.scheme not in ("http", "https") or not host:
            return False
        try:
            addresses = [ipaddress.ip_address(host)]
        except ValueError:                      # имя сайта: проверяем все адреса, в которые оно ведёт
            infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80),
                                       proto=socket.IPPROTO_TCP)
            addresses = [ipaddress.ip_address(i[4][0]) for i in infos]
    except (ValueError, OSError):
        return False
    return bool(addresses) and all(a.is_global or _is_fake_ip(a) for a in addresses)


# VPN/прокси-клиенты (Clash, Surge и подобные) в режиме «fake-IP» отдают на любое имя адрес из 198.18.0.0/15, а настоящий
# запрос уходит через прокси. Для таких компьютеров есть опция ALLOW_FAKE_IP=1 в .env; по умолчанию выключена.
_FAKE_IP_NET = ipaddress.ip_network("198.18.0.0/15")


def _is_fake_ip(addr) -> bool:
    return os.environ.get("ALLOW_FAKE_IP", "").strip().lower() in ("1", "true", "yes") and addr in _FAKE_IP_NET


def safe_get(session, url: str, timeout: float = 20, max_redirects: int = 3):
    """GET, который проверяет адрес на каждом переходе. Небезопасная ссылка - ValueError."""
    for _ in range(max_redirects + 1):
        if not is_public_http_url(url):
            raise ValueError(f"небезопасная ссылка: {url[:80]}")
        r = session.get(url, timeout=timeout, allow_redirects=False)
        location = r.headers.get("Location") if hasattr(r, "headers") else None
        if r.status_code in (301, 302, 303, 307, 308) and location:
            url = urljoin(url, location)
            continue
        return r
    raise ValueError("слишком много перенаправлений")
