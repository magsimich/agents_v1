"""Stack Exchange: публичный API вопросов (без ключа, квота 300 запросов в сутки на адрес).

Вопросы на сайтах про деньги и фриланс показывают живые боли и спрос.
"""
import logging
import time
from datetime import datetime, timezone

from models import Item
from util import clean_html

log = logging.getLogger(__name__)

API = "https://api.stackexchange.com/2.3/questions"


def collect(session, sites, hours, per_site=15):
    since = int(time.time()) - hours * 3600
    found = {}
    for site in sites:
        try:
            r = session.get(
                API,
                params={"site": site, "order": "desc", "sort": "votes", "fromdate": since,
                        "pagesize": per_site, "filter": "withbody"},
                timeout=20,
            )
            r.raise_for_status()
            questions = r.json().get("items", [])
        except Exception as e:  # один сбойный сайт не должен ронять остальные
            log.warning("Stack Exchange: сайт %r не удался: %s", site, e)
            continue

        for q in questions:
            link, title = q.get("link"), clean_html(q.get("title") or "")
            if not link or not title or link in found:
                continue
            found[link] = Item(
                source=f"se:{site}",
                title=title,
                url=link,
                text=clean_html(q.get("body") or "")[:2000],
                score=int(q.get("score") or 0),
                comments=int(q.get("answer_count") or 0),
                author=(q.get("owner") or {}).get("display_name", ""),
                published=datetime.fromtimestamp(q.get("creation_date") or time.time(), timezone.utc).isoformat(),
            )
    return list(found.values())
