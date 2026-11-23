"""dev.to: публичный API статей (без ключа). Берём теги про стартапы и сайд-проекты."""
import logging
from datetime import datetime, timedelta, timezone

from models import Item
from util import clean_html

log = logging.getLogger(__name__)

API = "https://dev.to/api/articles"


def _published(value) -> datetime:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)


def collect(session, tags, hours, per_tag=30):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    top_days = max(1, -(-hours // 24))          # API принимает период в днях, округляем вверх
    found = {}
    for tag in tags:
        try:
            r = session.get(API, params={"tag": tag, "per_page": per_tag, "top": top_days}, timeout=20)
            r.raise_for_status()
            articles = r.json()
        except Exception as e:  # один сбойный тег не должен ронять остальные
            log.warning("dev.to: тег %r не удался: %s", tag, e)
            continue

        for a in articles:
            url = a.get("url") or a.get("canonical_url") or ""
            title = clean_html(a.get("title") or "")
            if not url or not title or url in found:
                continue
            published = _published(a.get("published_at") or a.get("created_at"))
            if published < cutoff:
                continue
            found[url] = Item(
                source=f"devto:{tag}",
                title=title,
                url=url,
                text=clean_html(a.get("description") or ""),
                score=int(a.get("public_reactions_count") or 0),
                comments=int(a.get("comments_count") or 0),
                author=(a.get("user") or {}).get("username", ""),
                published=published.isoformat(),
            )
    return list(found.values())
