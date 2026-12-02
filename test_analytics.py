"""Аналитика: цифры считаются по данным базы, а выводы следуют из них. Сети нет."""
from datetime import datetime, timedelta, timezone

import pytest

import analytics
import llm
from models import Item
from storage import Storage

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def st(tmp_path):
    s = Storage(str(tmp_path / "a.db"))
    yield s
    s.close()


def at(days_ago, hour=10):
    return (NOW - timedelta(days=days_ago)).replace(hour=hour).isoformat()


def idea(st, n, source="hn", status="reported", fit=0.7, fb=None, created=1, swipe=None):
    item = Item(id=f"i{n}", source=source, title=f"T{n}", url=f"https://ex.com/{n}")
    st.add_new([item])
    st.db.execute("UPDATE items SET fetched_at = ? WHERE id = ?", (at(created), item.id))
    st.add_idea(item.id, {"niche": f"Н{n}", "method": "м", "income": "$", "credibility": 0.8, "takeaway": "в"})
    row = st.ideas_with_status("new", 100)[-1]
    st.update_idea(row["id"], status=status, fit=fit)
    st.db.execute("UPDATE ideas SET created_at = ?, updated_at = ?, swipe = ? WHERE id = ?", (at(created), at(created), swipe, row["id"]))
    if fb:
        st.add_feedback(row["id"], fb)
        st.db.execute("UPDATE feedback SET created_at = ? WHERE idea_id = ?", (at(created), row["id"]))
    st.db.commit()
    return row["id"]


def test_empty_database_gives_zeros_and_a_hint(st):
    a = analytics.compute(st, 7, NOW)
    assert a["totals"]["reported"] == 0 and len(a["timeline"]) == 7
    assert a["insights"][0]["level"] == "info" and "отчётов не было" in a["insights"][0]["text"]


def test_funnel_counts_each_stage(st):
    idea(st, 1, status="new")
    idea(st, 2, status="fit_skip")
    idea(st, 3, status="fit_ok")
    idea(st, 4, fb="up")
    idea(st, 5, fb="down")
    idea(st, 6)
    f = {x["key"]: x["value"] for x in analytics.compute(st, 30, NOW)["funnel"]}
    assert f == {"items": 6, "ideas": 6, "fit": 4, "reported": 3, "rated": 2, "positive": 1}


def test_period_filter_excludes_old_data(st):
    idea(st, 1, created=2)
    idea(st, 2, created=40)
    assert analytics.compute(st, 7, NOW)["totals"]["ideas"] == 1
    assert analytics.compute(st, 60, NOW)["totals"]["ideas"] == 2


def test_last_feedback_wins_and_quality_needs_enough_ratings(st):
    a_id = idea(st, 1, fb="down")
    st.add_feedback(a_id, "work")                       # передумали: считается последнее
    idea(st, 2, fb="up")
    t = analytics.compute(st, 30, NOW)["totals"]
    assert (t["rated"], t["positive"], t["quality"]) == (2, 2, None)      # меньше трёх оценок - процент не показываем
    idea(st, 3, fb="miss")
    assert analytics.compute(st, 30, NOW)["totals"]["quality"] == round(2 / 3, 3)


def test_sources_quality_and_sorting(st):
    for n in range(1, 6):
        idea(st, n, source="hn", fb="up" if n <= 4 else "down")
    for n in range(6, 11):
        idea(st, n, source="rss:Habr", fb="down")
    idea(st, 11, source="devto", status="fit_skip")
    src = {s["source"]: s for s in analytics.compute(st, 30, NOW)["sources"]}
    assert (src["hn"]["rated"], src["hn"]["positive"], src["hn"]["quality"]) == (5, 4, 0.8)
    assert src["rss:Habr"]["quality"] == 0.0 and src["devto"]["reported"] == 0 and src["devto"]["quality"] is None


def test_fit_buckets_show_agent2_vs_your_ratings(st):
    for n, (fit, fb) in enumerate([(0.9, "up"), (0.85, "up"), (0.95, "work"), (0.3, "down"), (0.35, "down"), (0.32, "miss")], 1):
        idea(st, n, fit=fit, fb=fb)
    b = {x["label"]: x for x in analytics.compute(st, 30, NOW)["fit_buckets"]}
    assert (b["80–100%"]["positive"], b["80–100%"]["negative"], b["0–40%"]["negative"]) == (3, 0, 3)


def test_timeline_has_one_row_per_day_with_events(st):
    idea(st, 1, created=0, fb="up")
    idea(st, 2, created=2)
    tl = {r["day"]: r for r in analytics.compute(st, 7, NOW)["timeline"]}
    assert len(tl) == 7
    today, two = tl[NOW.date().isoformat()], tl[(NOW - timedelta(days=2)).date().isoformat()]
    assert (today["ideas"], today["reports"], today["positive"], two["ideas"]) == (1, 1, 1, 1)


def test_llm_usage_is_recorded_by_label_and_aggregated(st):
    llm.usage_sink = st.add_usage
    try:
        with llm.labelled("agent2"):
            llm._emit_usage("anthropic", "claude", 1000, 200, cached=800)
            llm._emit_usage("anthropic", "claude", 500, 100)
        with llm.labelled("skill:polymarket"):
            llm._emit_usage("g4f", "x", 300, 50, est=True)
        llm._emit_usage("anthropic", "claude", 10, 1)
    finally:
        llm.usage_sink = None
    u = {x["label"]: x for x in analytics.compute(st, 30, NOW if False else datetime.now(timezone.utc))["usage"]}
    assert (u["agent2"]["calls"], u["agent2"]["input"], u["agent2"]["output"], u["agent2"]["cached"]) == (2, 1500, 300, 800)
    assert u["skill:polymarket"]["estimated"] is True and u["skill:polymarket"]["name"].startswith("Скилл")
    assert u[""]["name"] == "без метки"


def test_usage_sink_failure_never_breaks_a_request():
    llm.usage_sink = lambda rec: (_ for _ in ()).throw(RuntimeError("база занята"))
    try:
        llm._emit_usage("anthropic", "m", 1, 1)          # не бросает
    finally:
        llm.usage_sink = None


def test_skills_stats(st):
    for status in ("done", "failed", "failed", "failed"):
        rid = st.enqueue_skill_run("sk", "manual", "")
        st.claim_skill_run()
        st.finish_skill_run(rid, status, "", "", [])
    st.db.execute("UPDATE skill_runs SET created_at = ?", (at(1),))
    st.db.commit()
    a = analytics.compute(st, 30, NOW)
    assert a["skills"][0]["runs"] == 4 and a["skills"][0]["failed"] == 3
    assert any("чаще падает" in i["text"] for i in a["insights"])


def test_insights_flag_bad_source_and_good_fit_signal(st):
    for n in range(1, 7):
        idea(st, n, source="rss:Bad", fb="down", fit=0.4)
    for n in range(7, 13):
        idea(st, n, source="hn", fb="up", fit=0.85)
    texts = " | ".join(i["text"] for i in analytics.compute(st, 30, NOW)["insights"])
    assert "rss:Bad" in texts and "убрать" in texts            # плохой источник
    assert "совпадает с вашей" in texts                        # оценка агента 2 согласуется с вашими
    assert "hn" in texts and "работает хорошо" in texts


def test_insight_to_rate_more_and_stale_agent(st):
    idea(st, 1, created=10)
    texts = " | ".join(i["text"] for i in analytics.compute(st, 30, NOW)["insights"])
    assert "Оценено только 0 из 1" in texts and "10 дн. назад" in texts


def test_cards_swipes_counted(st):
    idea(st, 1, swipe="deep_done")
    idea(st, 2, swipe="archived")
    idea(st, 3, swipe="archived")
    c = analytics.compute(st, 30, NOW)["cards"]
    assert (c["swiped_left"], c["swiped_right"]) == (1, 2)
