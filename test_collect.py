"""Офлайн-тесты: сеть не нужна, ответы источников подменяются."""
import time
from email.utils import formatdate

import src_hn
import src_rss
from models import Item
from storage import Storage
from util import clean_html, compile_patterns, normalize_url


class Resp:
    def __init__(self, json_data=None, content=b"", text="", headers=None, status_code=200):
        self._json, self.content, self.text = json_data, content, text
        self.headers = headers or {}
        self.status_code = status_code

    def json(self):
        return self._json

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self, responses):
        self.responses = responses  # {подстрока url: Resp}
        self.calls = []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        for key, resp in self.responses.items():
            if key in url:
                return resp
        raise RuntimeError(f"нет подмены для {url}")


# --- util -------------------------------------------------------------------
def test_normalize_url_collapses_variants():
    a = normalize_url("http://www.Example.com/post/?utm_source=x&id=5#top")
    b = normalize_url("https://example.com/post?id=5")
    assert a == b


def test_clean_html():
    assert clean_html("<p>Hello&nbsp;<b>world</b></p>\n") == "Hello world"


# --- storage ----------------------------------------------------------------
def test_storage_dedup_and_sent(tmp_path):
    st = Storage(str(tmp_path / "t.db"))
    a = Item(source="hn", title="A", url="https://a.com/x", score=10)
    b = Item(source="hn", title="B", url="https://b.com/y", score=50)
    assert len(st.add_new([a, b])) == 2
    assert st.add_new([a]) == []                      # повтор не считается новым
    same_article = Item(source="rss:X", title="A!", url="http://www.a.com/x/?utm_x=1")
    assert st.add_new([same_article]) == []           # та же статья из другого источника
    assert [i.title for i in st.unsent()] == ["B", "A"]  # по убыванию score
    st.mark_sent([b.id])
    assert [i.title for i in st.unsent()] == ["A"]


# --- HN ---------------------------------------------------------------------
def test_hn_collect_dedup_and_fallback_url():
    now = int(time.time())
    hits = {"hits": [
        {"objectID": "1", "title": "I hit $10k MRR", "url": "https://blog.com/mrr",
         "points": 120, "num_comments": 40, "author": "bob", "created_at_i": now},
        {"objectID": "2", "title": "Ask HN: how do you earn?", "url": None,
         "story_text": "<p>Tell me</p>", "points": 30, "num_comments": 5,
         "author": "amy", "created_at_i": now},
    ]}
    s = FakeSession({"hn.algolia.com": Resp(json_data=hits)})
    items = src_hn.collect(s, ["MRR", "revenue"], hours=48, min_points=15)
    assert len(items) == 2                              # второй запрос вернул те же посты
    ask = next(i for i in items if i.title.startswith("Ask HN"))
    assert ask.url == "https://news.ycombinator.com/item?id=2"
    assert ask.text == "Tell me"
    assert items[0].score == 120 or items[1].score == 120


def test_hn_survives_failed_query():
    class Boom:
        def get(self, *a, **k):
            raise RuntimeError("network down")
    assert src_hn.collect(Boom(), ["MRR"], 48, 15) == []


# --- RSS --------------------------------------------------------------------
def _rss(entries):
    body = "".join(
        f"<item><title>{t}</title><link>{l}</link>"
        f"<description>{d}</description><pubDate>{formatdate(ts)}</pubDate></item>"
        for t, l, d, ts in entries
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()


def test_rss_filter_and_age():
    now = time.time()
    xml = _rss([
        ("My SaaS hit $5k MRR", "https://a.com/1", "details", now - 3600),
        ("Cute cat photos", "https://a.com/2", "meow", now - 3600),
        ("Old revenue post", "https://a.com/3", "revenue", now - 10 * 86400),
    ])
    s = FakeSession({"feed.test": Resp(content=xml)})
    feeds = [{"name": "T", "url": "https://feed.test/rss", "filter": True}]
    items = src_rss.collect(s, feeds, 48, compile_patterns([r"\bmrr\b", r"revenue"]))
    assert [i.title for i in items] == ["My SaaS hit $5k MRR"]
    assert items[0].source == "rss:T"


def test_rss_without_filter_keeps_all_fresh():
    now = time.time()
    xml = _rss([("Cute cats", "https://a.com/2", "meow", now - 60)])
    s = FakeSession({"feed.test": Resp(content=xml)})
    feeds = [{"name": "T", "url": "https://feed.test/rss", "filter": False}]
    assert len(src_rss.collect(s, feeds, 48, [])) == 1


def test_rss_bad_feed_is_skipped():
    class Boom:
        def get(self, *a, **k):
            raise RuntimeError("403")
    feeds = [{"name": "T", "url": "https://feed.test/rss", "filter": False}]
    assert src_rss.collect(Boom(), feeds, 48, []) == []


def test_rss_429_waits_retry_after_then_succeeds(monkeypatch):
    sleeps = []
    monkeypatch.setattr(src_rss.time, "sleep", sleeps.append)
    xml = _rss([("Cute cats", "https://a.com/2", "meow", time.time() - 60)])
    answers = [Resp(status_code=429, headers={"Retry-After": "7"}), Resp(content=xml)]

    class Flaky:
        def get(self, url, **kw):
            return answers.pop(0)

    feeds = [{"name": "T", "url": "https://feed.test/rss", "filter": False}]
    assert len(src_rss.collect(Flaky(), feeds, 48, [])) == 1
    assert sleeps == [7]


def test_rss_429_twice_skips_feed(monkeypatch):
    monkeypatch.setattr(src_rss.time, "sleep", lambda s: None)

    class Always429:
        def get(self, url, **kw):
            r = Resp(status_code=429)
            r.raise_for_status = lambda: (_ for _ in ()).throw(RuntimeError("429"))
            return r

    feeds = [{"name": "T", "url": "https://feed.test/rss", "filter": False}]
    assert src_rss.collect(Always429(), feeds, 48, []) == []


def test_rss_delay_between_feeds(monkeypatch):
    sleeps = []
    monkeypatch.setattr(src_rss.time, "sleep", sleeps.append)
    xml = _rss([("Cute cats", "https://a.com/2", "meow", time.time() - 60)])
    s = FakeSession({"feed.test": Resp(content=xml)})
    feeds = [{"name": f"T{i}", "url": f"https://feed.test/{i}", "filter": False} for i in range(3)]
    src_rss.collect(s, feeds, 48, [], delay=3)
    assert sleeps == [3, 3]          # между тремя лентами две паузы, перед первой нет
