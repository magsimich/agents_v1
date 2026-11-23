"""Hacker News через Algolia Search API (бесплатно, без ключа)."""
import logging
import time
from datetime import datetime, timezone

from models import Item
from util import clean_html

log = logging.getLogger(__name__)

API = "https://hn.algolia.com/api/v1/search_by_date"
HN_ITEM = "https://news.ycombinator.com/item?id={}"


def _search(session, params):
    r = session.get(API, params=params, timeout=20)
    r.raise_for_status()
    return r.json().get("hits", [])


def _to_item(h):
    discussion = HN_ITEM.format(h["objectID"])
    return Item(
        source="hn",
        title=h["title"],
        url=h.get("url") or discussion,   # Ask HN / Show HN без ссылки
        text=clean_html(h.get("story_text") or ""),
        score=h.get("points") or 0,
        comments=h.get("num_comments") or 0,
        author=h.get("author") or "",
        published=datetime.fromtimestamp(
            h.get("created_at_i") or time.time(), timezone.utc
        ).isoformat(),
        discussion=discussion,
    )


def collect(session, queries, hours, min_points, per_query=40,
            extra_tags=(), tag_min_points=5, tag_per_query=50):
    """Поиск по словам (queries) плюс выборка по тегам (extra_tags, например show_hn и ask_hn)."""
    since = int(time.time()) - hours * 3600
    jobs = [
        (repr(q), {
            "query": q,
            "tags": "story",
            "numericFilters": f"created_at_i>{since},points>={min_points}",
            "hitsPerPage": per_query,
        })
        for q in queries
    ]
    jobs += [
        (f"тег {tag}", {
            "tags": tag,
            "numericFilters": f"created_at_i>{since},points>={tag_min_points}",
            "hitsPerPage": tag_per_query,
        })
        for tag in extra_tags
    ]

    found = {}
    for label, params in jobs:
        try:
            hits = _search(session, params)
        except Exception as e:  # один сбойный запрос не должен ронять остальные
            log.warning("HN: запрос %s не удался: %s", label, e)
            continue

        for h in hits:
            oid = h.get("objectID")
            if not oid or oid in found or not h.get("title"):
                continue
            found[oid] = _to_item(h)
    return list(found.values())
