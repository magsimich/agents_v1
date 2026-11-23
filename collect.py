"""Точка входа: собирает материалы из всех источников и сохраняет новые.

Запуск:  python collect.py
"""
import argparse
import json
import logging
from collections import Counter

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config
import enrich
import src_devto
import src_hn
import src_rss
import src_se
from storage import Storage
from util import compile_patterns

log = logging.getLogger("collect")


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = config.USER_AGENT
    # 429 здесь не повторяем: быстрые повторы только злят Reddit,
    # ожидание по Retry-After делает src_rss
    retry = Retry(total=2, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    return s


def gather(session, hours, use_rss=True):
    items = []
    items += src_hn.collect(
        session, config.HN_QUERIES, hours, config.HN_MIN_POINTS, config.HN_PER_QUERY,
        extra_tags=config.HN_EXTRA_TAGS, tag_min_points=config.HN_TAG_MIN_POINTS,
        tag_per_query=config.HN_TAG_PER_QUERY,
    )
    if use_rss:  # в цикле run.py медленные источники (dev.to, RSS/Reddit) опрашиваем реже, чем Hacker News
        items += src_devto.collect(session, config.DEVTO_TAGS, hours, config.DEVTO_PER_TAG)
        items += src_se.collect(session, config.SE_SITES, hours, config.SE_PER_SITE)
        items += src_rss.collect(
            session, config.RSS_FEEDS, hours, compile_patterns(config.KEYWORD_PATTERNS),
            delay=config.REQUEST_DELAY_SECONDS,
        )
    # дубли внутри одного запуска (одна статья из HN и из ленты): оставляем с большим score
    best = {}
    for it in items:
        if it.id not in best or it.score > best[it.id].score:
            best[it.id] = it
    return list(best.values())


def collect_new(session, storage, hours, *, use_rss=True, fulltext=True):
    """Один проход сбора для цикла run.py. Возвращает (всего собрано, новые материалы).

    Новые сохраняются в базу; для самых популярных докачивается полный текст.
    """
    collected = gather(session, hours, use_rss=use_rss)
    new = storage.add_new(collected)
    if new and fulltext:
        changed = enrich.enrich(
            session, new,
            max_pages=config.FULLTEXT_MAX,
            max_chars=config.FULLTEXT_CHARS,
            min_existing=config.FULLTEXT_MIN_EXISTING,
            skip_hosts=config.FULLTEXT_SKIP_HOSTS,
        )
        for it in changed:
            storage.update_text(it.id, it.text)
    return collected, new


def main(argv=None):
    ap = argparse.ArgumentParser(description="Сбор материалов про заработок")
    ap.add_argument("--hours", type=int, default=config.LOOKBACK_HOURS)
    ap.add_argument("--no-fulltext", action="store_true", help="не скачивать полные тексты")
    ap.add_argument("--dry-run", action="store_true", help="не писать в базу")
    ap.add_argument("--json-out", default="new_items.json", help="куда сохранить новые материалы")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    session = make_session()

    collected = gather(session, args.hours)
    log.info("Собрано (после дедупликации в запуске): %d", len(collected))

    if args.dry_run:
        new = collected
    else:
        storage = Storage(config.DB_PATH)
        new = storage.add_new(collected)

    if new and not args.no_fulltext:
        changed = enrich.enrich(
            session, new,
            max_pages=config.FULLTEXT_MAX,
            max_chars=config.FULLTEXT_CHARS,
            min_existing=config.FULLTEXT_MIN_EXISTING,
            skip_hosts=config.FULLTEXT_SKIP_HOSTS,
        )
        if not args.dry_run:
            for it in changed:
                storage.update_text(it.id, it.text)
        log.info("Полный текст получен для %d материалов", len(changed))

    by_source = Counter(it.source for it in collected)
    new_by_source = Counter(it.source for it in new)
    log.info("\n%-28s %8s %6s", "Источник", "собрано", "новых")
    for src in sorted(by_source):
        log.info("%-28s %8d %6d", src, by_source[src], new_by_source[src])
    log.info("Новых всего: %d", len(new))

    with open(args.json_out, "w", encoding="utf-8") as f:
        json.dump([it.to_dict() for it in new], f, ensure_ascii=False, indent=2)
    log.info("Сохранено в %s", args.json_out)


if __name__ == "__main__":
    main()
