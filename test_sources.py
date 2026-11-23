"""Офлайн-тесты источников: Hacker News по тегам, dev.to, подключение в gather."""
import time

import collect
import config
import src_devto
import src_hn
from test_collect import FakeSession, Resp


def hit(oid, title, points=10, url="https://blog.example/post", **kw):
    return {"objectID": str(oid), "title": title, "url": url, "points": points, "num_comments": 3,
            "author": "bob", "created_at_i": int(time.time()), **kw}


class ParamSession:
    """Отвечает по тегу запроса и запоминает параметры."""

    def __init__(self, by_tag, failing_tags=()):
        self.by_tag, self.failing_tags, self.calls = by_tag, set(failing_tags), []

    def get(self, url, params=None, **kw):
        self.calls.append(params)
        tag = params["tags"]
        if tag in self.failing_tags:
            raise RuntimeError("network down")
        return Resp(json_data={"hits": self.by_tag.get(tag, [])})


# --- Hacker News по тегам --------------------------------------------------------------------------


def test_hn_extra_tags_are_fetched_with_their_own_threshold():
    s = ParamSession({
        "story": [hit(1, "I hit $10k MRR")],
        "show_hn": [hit(2, "Show HN: invoice tool for freelancers", url=None, story_text="<p>pricing $9</p>")],
        "ask_hn": [hit(3, "Ask HN: Stripe closed us after one invoice", url=None)],
    })
    items = src_hn.collect(s, ["MRR"], hours=48, min_points=3, extra_tags=("show_hn", "ask_hn"), tag_min_points=5)
    assert {i.title for i in items} == {"I hit $10k MRR", "Show HN: invoice tool for freelancers",
                                         "Ask HN: Stripe closed us after one invoice"}
    by_tag = {c["tags"]: c for c in s.calls}
    assert "points>=3" in by_tag["story"]["numericFilters"] and by_tag["story"]["query"] == "MRR"
    assert "points>=5" in by_tag["show_hn"]["numericFilters"] and "query" not in by_tag["show_hn"]
    assert "points>=5" in by_tag["ask_hn"]["numericFilters"]
    show = next(i for i in items if i.title.startswith("Show HN"))
    assert show.url == "https://news.ycombinator.com/item?id=2" and show.text == "pricing $9"


def test_hn_same_post_from_query_and_tag_is_counted_once():
    s = ParamSession({"story": [hit(1, "Show HN: X")], "show_hn": [hit(1, "Show HN: X")]})
    assert len(src_hn.collect(s, ["MRR"], 48, 3, extra_tags=("show_hn",))) == 1


def test_hn_without_extra_tags_behaves_as_before():
    s = ParamSession({"story": [hit(1, "A")]})
    src_hn.collect(s, ["MRR", "revenue"], 48, 15)
    assert len(s.calls) == 2


def test_hn_failed_tag_does_not_break_the_rest():
    s = ParamSession({"story": [hit(1, "Query result")], "ask_hn": [hit(3, "Ask HN: ok", url=None)]},
                     failing_tags={"show_hn"})
    items = src_hn.collect(s, ["MRR"], 48, 3, extra_tags=("show_hn", "ask_hn"))
    assert {i.title for i in items} == {"Query result", "Ask HN: ok"}


# --- dev.to ---------------------------------------------------------------------------------------------


def article(n, title="I built a SaaS", hours_ago=3, reactions=7, **kw):
    published = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - hours_ago * 3600))
    return {"url": f"https://dev.to/u/post-{n}", "title": title, "description": "<p>Details &amp; pricing</p>",
            "published_at": published, "public_reactions_count": reactions, "comments_count": 2,
            "user": {"username": "alice"}, **kw}


class DevtoSession:
    def __init__(self, by_tag, failing=()):
        self.by_tag, self.failing, self.calls = by_tag, set(failing), []

    def get(self, url, params=None, **kw):
        self.calls.append((url, params))
        if params["tag"] in self.failing:
            raise RuntimeError("503")
        return Resp(json_data=self.by_tag.get(params["tag"], []))


def test_devto_maps_articles_to_items():
    s = DevtoSession({"saas": [article(1, "I built a SaaS", reactions=7)]})
    [item] = src_devto.collect(s, ["saas"], hours=48, per_tag=30)
    assert item.source == "devto:saas" and item.url == "https://dev.to/u/post-1"
    assert item.score == 7 and item.comments == 2 and item.author == "alice"
    assert item.text == "Details & pricing"
    url, params = s.calls[0]
    assert url == "https://dev.to/api/articles" and params == {"tag": "saas", "per_page": 30, "top": 2}


def test_devto_skips_old_articles_and_dedupes_across_tags():
    same = article(1)
    s = DevtoSession({"saas": [same, article(2, hours_ago=100)], "startup": [same, article(3, "Another")]})
    items = src_devto.collect(s, ["saas", "startup"], hours=48)
    assert sorted(i.url for i in items) == ["https://dev.to/u/post-1", "https://dev.to/u/post-3"]


def test_devto_failed_tag_is_skipped():
    s = DevtoSession({"startup": [article(3)]}, failing={"saas"})
    assert [i.url for i in src_devto.collect(s, ["saas", "startup"], 48)] == ["https://dev.to/u/post-3"]


def test_devto_ignores_broken_entries():
    s = DevtoSession({"saas": [{"title": "no url"}, {"url": "https://dev.to/x", "title": ""}, article(1)]})
    assert len(src_devto.collect(s, ["saas"], 48)) == 1


def test_devto_period_is_rounded_up_to_days():
    s = DevtoSession({})
    src_devto.collect(s, ["saas"], hours=30)
    assert s.calls[0][1]["top"] == 2


# --- подключение в gather --------------------------------------------------------------------------------


def test_gather_polls_slow_sources_only_when_asked(monkeypatch):
    calls = []
    monkeypatch.setattr(src_hn, "collect", lambda *a, **k: calls.append(("hn", k)) or [])
    monkeypatch.setattr(src_devto, "collect", lambda *a, **k: calls.append(("devto", a)) or [])
    monkeypatch.setattr(collect.src_rss, "collect", lambda *a, **k: calls.append(("rss", a)) or [])

    collect.gather(object(), 48, use_rss=False)
    assert [c[0] for c in calls] == ["hn"]
    assert calls[0][1] == {"extra_tags": config.HN_EXTRA_TAGS, "tag_min_points": config.HN_TAG_MIN_POINTS,
                           "tag_per_query": config.HN_TAG_PER_QUERY}

    calls.clear()
    collect.gather(object(), 48, use_rss=True)
    assert [c[0] for c in calls] == ["hn", "devto", "rss"]
    assert calls[1][1][1:] == (config.DEVTO_TAGS, 48, config.DEVTO_PER_TAG)   # (session, теги, часы, на тег)


def test_gather_merges_duplicates_from_all_sources(monkeypatch):
    from models import Item

    same = lambda src, score: Item(source=src, title="T", url="https://ex.com/a", score=score)
    monkeypatch.setattr(src_hn, "collect", lambda *a, **k: [same("hn", 5)])
    monkeypatch.setattr(src_devto, "collect", lambda *a, **k: [same("devto:saas", 50)])
    monkeypatch.setattr(collect.src_rss, "collect", lambda *a, **k: [])
    [item] = collect.gather(object(), 48, use_rss=True)
    assert item.score == 50                      # из дублей остаётся материал с большим score


# --- Stack Exchange ----------------------------------------------------------------------------------


import src_se  # noqa: E402
import src_rss  # noqa: E402


def question(n, title="How do I price my freelance work?", score=12, **kw):
    return {"link": f"https://money.stackexchange.com/q/{n}", "title": title, "score": score, "answer_count": 3,
            "body": "<p>I earn &amp; save <b>money</b></p>", "creation_date": int(time.time()) - 3600,
            "owner": {"display_name": "Bob"}, **kw}


class SESession:
    def __init__(self, by_site, failing=()):
        self.by_site, self.failing, self.calls = by_site, set(failing), []

    def get(self, url, params=None, **kw):
        self.calls.append((url, params))
        if params["site"] in self.failing:
            raise RuntimeError("quota")
        return Resp(json_data={"items": self.by_site.get(params["site"], [])})


def test_stack_exchange_maps_questions_to_items():
    s = SESession({"money": [question(1)]})
    [item] = src_se.collect(s, ["money"], hours=48, per_site=15)
    assert item.source == "se:money" and item.score == 12 and item.comments == 3 and item.author == "Bob"
    assert item.text == "I earn & save money" and item.url == "https://money.stackexchange.com/q/1"
    url, params = s.calls[0]
    assert url == "https://api.stackexchange.com/2.3/questions"
    assert params["site"] == "money" and params["filter"] == "withbody" and params["pagesize"] == 15
    assert params["fromdate"] <= int(time.time()) - 48 * 3600 + 5


def test_stack_exchange_failed_site_and_broken_items_are_skipped():
    s = SESession({"freelancing": [question(2), {"title": "no link"}, question(3, title="")]}, failing={"money"})
    items = src_se.collect(s, ["money", "freelancing"], 48)
    assert [i.url for i in items] == ["https://money.stackexchange.com/q/2"]


# --- RSS: ленты без заголовков и паузы только на один сервер -------------------------------------------------


def test_feed_without_titles_uses_the_start_of_the_text(monkeypatch):
    from test_collect import _rss
    now = time.time()
    xml = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title><item>'
           b"<link>https://mastodon.example/1</link><description>&lt;p&gt;Why this $8 guide outsold everything&lt;/p&gt;</description>"
           + f"<pubDate>{__import__('email.utils', fromlist=['formatdate']).formatdate(now - 60)}</pubDate>".encode()
           + b"</item></channel></rss>")
    s = FakeSession({"feed.test": Resp(content=xml)})
    items = src_rss.collect(s, [{"name": "M", "url": "https://feed.test/rss", "filter": False}], 48, [])
    assert [i.title for i in items] == ["Why this $8 guide outsold everything"]


def test_delay_applies_only_between_feeds_of_the_same_host(monkeypatch):
    from test_collect import _rss
    sleeps = []
    monkeypatch.setattr(src_rss.time, "sleep", sleeps.append)
    xml = _rss([("Cute cats", "https://a.com/2", "meow", time.time() - 60)])
    s = FakeSession({"a.test": Resp(content=xml), "b.test": Resp(content=xml)})
    feeds = [{"name": "A1", "url": "https://a.test/1", "filter": False},
             {"name": "B1", "url": "https://b.test/1", "filter": False},
             {"name": "B2", "url": "https://b.test/2", "filter": False},
             {"name": "A2", "url": "https://a.test/2", "filter": False}]
    src_rss.collect(s, feeds, 48, [], delay=6)
    assert sleeps == [6]                          # только между B1 и B2: разным серверам пауза не нужна


# --- конфиг источников и подключение --------------------------------------------------------------------------


def test_gather_polls_stack_exchange_with_the_slow_sources(monkeypatch):
    calls = []
    monkeypatch.setattr(src_hn, "collect", lambda *a, **k: [])
    monkeypatch.setattr(src_devto, "collect", lambda *a, **k: [])
    monkeypatch.setattr(collect.src_rss, "collect", lambda *a, **k: [])
    monkeypatch.setattr(src_se, "collect", lambda *a, **k: calls.append(a[1:]) or [])
    collect.gather(object(), 48, use_rss=False)
    assert calls == []
    collect.gather(object(), 48, use_rss=True)
    assert calls == [(config.SE_SITES, 48, config.SE_PER_SITE)]


def test_configured_feeds_are_well_formed_and_reddit_is_gone():
    names = [f["name"] for f in config.RSS_FEEDS]
    assert len(names) == len(set(names)) and names
    for feed in config.RSS_FEEDS:
        assert set(feed) == {"name", "url", "filter"} and feed["url"].startswith("https://")
        assert isinstance(feed["filter"], bool)
        assert "reddit.com" not in feed["url"]                # без авторизации Reddit отвечает 429/404
    assert any("habr.com" in f["url"] for f in config.RSS_FEEDS) and any("vc.ru" in f["url"] for f in config.RSS_FEEDS)


def test_keyword_filter_understands_russian_money_words():
    from util import compile_patterns, matches_any
    pats = compile_patterns(config.KEYWORD_PATTERNS)
    for text in ("Как я заработал первые 100 тысяч на подписке", "Монетизация телеграм-бота", "Пассивный доход с шаблонов"):
        assert matches_any(pats, text), text
    assert not matches_any(pats, "Обзор нового процессора и видеокарты")
