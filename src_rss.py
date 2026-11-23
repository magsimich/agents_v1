"""RSS/Atom-ленты (в том числе Reddit: .../top/.rss?t=day)."""
import calendar
import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import feedparser

from models import Item
from util import clean_html, matches_any

log = logging.getLogger(__name__)


def _entry_text(entry) -> str:
    if entry.get("content"):
        return clean_html(entry["content"][0].get("value", ""))
    return clean_html(entry.get("summary", ""))


def _retry_after(resp, default=10, cap=30) -> int:
    try:
        return min(int(resp.headers.get("Retry-After", default)), cap)
    except (TypeError, ValueError):
        return default


def _fetch(session, url):
    """GET с одним вежливым повтором после 429 (ждём Retry-After)."""
    r = session.get(url, timeout=20)
    if r.status_code == 429:
        wait = _retry_after(r)
        log.info("429 от сервера, жду %d с и пробую ещё раз: %s", wait, url)
        time.sleep(wait)
        r = session.get(url, timeout=20)
    r.raise_for_status()
    return r


def collect(session, feeds, hours, keyword_patterns, delay=0):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    items = []
    last_host = None
    for feed in feeds:
        name = feed["name"]
        host = urlsplit(feed["url"]).netloc
        if delay and host == last_host:
            time.sleep(delay)       # не долбим один и тот же сервер подряд (разным серверам пауза не нужна)
        last_host = host
        try:
            r = _fetch(session, feed["url"])
            parsed = feedparser.parse(r.content)
        except Exception as e:
            log.warning("RSS %s: не удалось загрузить (%s)", name, e)
            continue
        if not parsed.entries:
            log.warning("RSS %s: лента пустая или не распозналась", name)
            continue

        for e in parsed.entries:
            ts = e.get("published_parsed") or e.get("updated_parsed")
            published = (
                datetime.fromtimestamp(calendar.timegm(ts), timezone.utc)
                if ts else datetime.now(timezone.utc)
            )
            if published < cutoff:
                continue

            text = _entry_text(e)
            # у части лент (например, Mastodon) нет заголовков: берём начало текста
            title = clean_html(e.get("title", "")) or text[:100]
            link = e.get("link", "")
            if not title or not link:
                continue
            if feed.get("filter") and not matches_any(keyword_patterns, f"{title} {text}"):
                continue

            items.append(
                Item(
                    source=f"rss:{name}",
                    title=title,
                    url=link,
                    text=text,
                    author=e.get("author", ""),
                    published=published.isoformat(),
                )
            )
    return items
