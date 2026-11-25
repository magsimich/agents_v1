"""Карточки на сайте: стопки, свайпы, очередь агента 4 и разбор плана. Сети и нейронки нет."""
import json
import sqlite3

import pytest

import launch
import run
from deep import DeepError, Source
from models import Item
from storage import Storage


@pytest.fixture
def st(tmp_path):
    s = Storage(str(tmp_path / "c.db"))
    yield s
    s.close()


def add(st, n=1, status="reported", report=True):
    item = Item(id=f"i{n}", source="hn", title=f"Post {n}", url=f"https://ex.com/{n}", text="body")
    st.add_new([item])
    st.add_idea(item.id, {"niche": f"Ниша {n}", "method": "Метод", "income": "$1k", "credibility": 0.8, "takeaway": "Вывод"})
    row = st.ideas_with_status("new", 50)[-1]
    fields = {"status": status, "fit": 0.7, "verdict": json.dumps({"fit": 0.7, "why": "подходит"})}
    if report:
        fields["report"] = json.dumps({"report": {"summary": "s", "budget": "b", "risks": "r", "local": "l", "verdict": "v"},
                                       "sources": [], "queries": ["saas idea", "micro saas"]})
    st.update_idea(row["id"], **fields)
    return row["id"]


PLAN = {"plan": {
    "headline": "Продаём подписку на отчёты небольшим магазинам",
    "validation": ["Опросить 10 владельцев магазинов", "Сделать страницу с предзаказом"],
    "mvp": "Один отчёт в неделю, собранный скриптом на Python.",
    "weeks": [{"title": "Неделя 1: спрос", "tasks": ["Написать 20 людям", "Собрать ответы"]},
              {"title": "Неделя 2: MVP", "tasks": ["Собрать первый отчёт"]}],
    "pricing": "От 10 долларов в месяц, нужно 20 клиентов для окупаемости.",
    "channels": ["Тематические чаты", "Холодные письма"],
    "competitors": [{"name": "Acme", "note": "Похожий сервис за 30 долларов", "source": 2},
                    {"name": "Выдуманный", "note": "Источника такого нет", "source": 99}],
    "metrics": "Если за месяц меньше пяти оплат, остановиться.",
    "risks": ["Мало клиентов: начать с предзаказа"],
    "budget": "До 100 долларов в первый месяц.",
}}


# --- стопки и свайпы ----------------------------------------------------------------------------

def test_only_reported_ideas_become_cards(st):
    add(st, 1, "reported")
    add(st, 2, "fit_skip")
    add(st, 3, "fit_ok")
    assert [c["niche"] for c in st.cards("inbox")] == ["Ниша 1"]
    assert st.card_counts()["inbox"] == 1


def test_swipe_left_queues_deep_and_right_archives(st):
    a, b = add(st, 1), add(st, 2)
    assert st.card_action(a, "deep") == "deep"
    assert st.card_action(b, "archive") == "archived"
    counts = st.card_counts()
    assert (counts["inbox"], counts["deep"], counts["archive"], counts["deep_queued"]) == (0, 1, 1, 1)
    assert [c["id"] for c in st.cards("archive")] == [b]


def test_restore_and_invalid_transitions(st):
    a = add(st, 1)
    st.card_action(a, "archive")
    assert st.card_action(a, "restore") == "inbox"
    with pytest.raises(LookupError):
        st.card_action(a, "restore")                   # из «Новых» вернуть некуда
    with pytest.raises(ValueError):
        st.card_action(a, "explode")
    with pytest.raises(ValueError):
        st.card_action(999, "deep")


def test_cannot_archive_while_agent_is_working(st):
    a = add(st, 1)
    st.card_action(a, "deep")
    st.claim_deep_job()
    with pytest.raises(LookupError):
        st.card_action(a, "archive")


def test_newest_card_first(st):
    a, b = add(st, 1), add(st, 2)
    assert [c["id"] for c in st.cards("inbox")] == [b, a]


def test_old_database_gets_new_columns(tmp_path):
    path = str(tmp_path / "old.db")
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE ideas (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT NOT NULL UNIQUE, niche TEXT, "
               "method TEXT, income TEXT, credibility REAL, takeaway TEXT, status TEXT NOT NULL DEFAULT 'new', "
               "fit REAL, verdict TEXT, report TEXT, attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT, updated_at TEXT)")
    db.commit()
    db.close()
    s = Storage(path)
    cols = {r["name"] for r in s.db.execute("PRAGMA table_info(ideas)")}
    assert {"swipe", "plan", "swiped_at"} <= cols
    s.close()


# --- очередь агента 4 ---------------------------------------------------------------------------

def test_claim_is_fifo_and_exclusive(st):
    a, b = add(st, 1), add(st, 2)
    st.card_action(a, "deep")
    st.card_action(b, "deep")
    first = st.claim_deep_job()
    assert first["id"] == a
    assert st.claim_deep_job()["id"] == b
    assert st.claim_deep_job() is None


def test_stale_jobs_return_to_queue(st):
    a = add(st, 1)
    st.card_action(a, "deep")
    st.claim_deep_job()
    assert st.requeue_stale_deep() == 1
    assert st.claim_deep_job()["id"] == a


# --- агент 4: разбор плана ----------------------------------------------------------------------

def test_parse_plan_drops_invented_competitors():
    plan = launch.parse_plan(json.dumps(PLAN), n_sources=3)
    assert [c.name for c in plan.competitors] == ["Acme"]
    assert len(plan.weeks) == 2


def test_parse_plan_rejects_links_and_garbage():
    bad = json.loads(json.dumps(PLAN))
    bad["plan"]["channels"] = ["Пишите на https://evil.example/x"]
    with pytest.raises(DeepError):
        launch.parse_plan(json.dumps(bad), 3)
    with pytest.raises(DeepError):
        launch.parse_plan("это не json", 3)


def test_queries_reuse_agent3_and_add_pricing_words():
    qs = launch.queries_for({"queries": ["saas idea", "micro saas"]}, None, None, None, {})
    assert qs[0] == "saas idea" and qs[1] == "micro saas"
    assert any("pricing" in q for q in qs) and len(qs) <= 5


# --- цикл: свайп влево -> план в стопке «Анализ» ------------------------------------------------

class FakeSession:
    def get(self, *a, **k):
        raise RuntimeError("сети нет")


def make_runner(st, ask):
    return run.Runner(FakeSession(), st, ask=ask, send=lambda *a, **k: True, sleep=lambda s: None, profile="Профиль")


def test_runner_builds_plan_for_swiped_card(st, monkeypatch):
    a = add(st, 1)
    st.card_action(a, "deep")
    monkeypatch.setattr(launch.deep, "gather_sources", lambda s, item, q: [
        Source(1, "origin", "Post 1", "https://ex.com/1", "t"), Source(2, "hn_story", "Acme", "https://ex.com/a", "t")])
    ask_log = []

    def ask(system, user):
        ask_log.append(user)
        return json.dumps(PLAN)

    assert make_runner(st, ask).process_swipes() == 1
    card = st.card(a)
    assert card["swipe"] == "deep_done"
    data = json.loads(card["plan"])
    assert [c["name"] for c in data["plan"]["competitors"]] == ["Acme"]
    assert "<earlier_report>" in ask_log[0]                  # план строится поверх отчёта агента 3
    assert st.card_counts()["deep_done"] == 1


def test_runner_marks_failure_and_allows_retry(st, monkeypatch):
    a = add(st, 1)
    st.card_action(a, "deep")
    monkeypatch.setattr(launch.deep, "gather_sources", lambda s, item, q: [Source(1, "origin", "t", "https://x", "t")])
    make_runner(st, lambda s, u: "мусор вместо json").process_swipes()
    card = st.card(a)
    assert card["swipe"] == "deep_failed" and "error" in json.loads(card["plan"])
    assert st.card_action(a, "retry") == "deep"              # на сайте кнопка «Повторить»


def test_no_jobs_no_llm_calls(st):
    add(st, 1)
    assert make_runner(st, lambda s, u: pytest.fail("нейронку звать не нужно")).process_swipes() == 0
