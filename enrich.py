"""Достаёт полный текст статей по ссылкам (для более точного анализа)."""
import logging
from urllib.parse import urlsplit

import trafilatura

from util import safe_get

log = logging.getLogger(__name__)


def _skip(url: str, skip_hosts) -> bool:
    host = urlsplit(url).netloc.lower()
    return any(host == h or host.endswith("." + h) for h in skip_hosts)


def fetch_fulltext(session, url: str, max_chars: int) -> str:
    try:
        r = safe_get(session, url, timeout=20)   # ссылка из интернета не должна вести в локальную сеть
        r.raise_for_status()
        if "html" not in r.headers.get("content-type", "").lower():
            return ""
        return (trafilatura.extract(r.text) or "")[:max_chars]
    except Exception as e:
        log.debug("fulltext %s: %s", url, e)
        return ""


def enrich(session, items, *, max_pages, max_chars, min_existing, skip_hosts):
    """Дополняет text у самых популярных материалов. Возвращает изменённые."""
    candidates = [
        it for it in items
        if len(it.text) < min_existing and not _skip(it.url, skip_hosts)
    ]
    candidates.sort(key=lambda it: it.score, reverse=True)
    changed = []
    for it in candidates[:max_pages]:
        text = fetch_fulltext(session, it.url, max_chars)
        if text:
            it.text = text
            changed.append(it)
    return changed
