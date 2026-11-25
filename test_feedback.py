"""Измерение качества через Telegram: кнопки, приём нажатий и команд, метрики, долгий опрос. Сети нет."""
import json
import logging

import pytest
import requests

import config
import feedback
import metrics
import notify
import reports
import run
import tgapi
from models import Item
from test_stages import (  # noqa: F401
    PROFILE, HNSession, idea_dict, origin_item, routed_ask, storage, verdict_d, verdicts_json, world, post,
)

OWNER = "777"
TOKEN = "123456789:AAExampleTokenFromBotFatherXXXXXXXXXXXX"


class FakeTelegram:
    """Подставной Telegram: очередь событий и журнал того, что бот ответил."""

    def __init__(self, owner=OWNER, updates=(), configured=True):
        self._owner, self._configured = owner, configured
        self.updates, self.fail = list(updates), False
        self.calls, self.answers, self.edits, self.replies = [], [], [], []

    def configured(self):
        return self._configured

    def owner_chat(self):
        return self._owner

    def get_updates(self, offset=0, timeout=0):
        self.calls.append((offset, timeout))
        if self.fail:
            return None
        return [u for u in self.updates if u["update_id"] >= offset]

    def answer_callback(self, callback_id, text=""):
        self.answers.append((callback_id, text))

    def edit_keyboard(self, chat_id, message_id, keyboard):
        self.edits.append((chat_id, message_id, keyboard))

    def reply(self, chat_id, text):
        self.replies.append((chat_id, text))


def keyboard_for(idea_id):
    return [[{"text": t, "callback_data": d} for t, d in row] for row in feedback.report_buttons(idea_id)]


def click(update_id, idea_id, value, chat=OWNER, message_id=10):
    return {"update_id": update_id, "callback_query": {
        "id": f"cb{update_id}", "data": f"fb:{idea_id}:{value}",
        "message": {"message_id": message_id, "chat": {"id": int(chat)},
                    "reply_markup": {"inline_keyboard": keyboard_for(idea_id)}}}}


def text_msg(update_id, text, chat=OWNER):
    return {"update_id": update_id, "message": {"chat": {"id": int(chat)}, "text": text}}


def make_idea(storage, n, status="reported", fit_value=0.7, source="hn"):
    item = Item(source=source, title=f"Post {n}", url=f"https://ex.com/{n}", text="body", score=10)
    storage.add_new([item])
    storage.add_idea(item.id, idea_dict(niche=f"Ниша {n}"))
    row = [r for r in storage.ideas_with_status("new", 100) if r["item_id"] == item.id][0]
    storage.update_idea(row["id"], status=status, fit=fit_value, verdict=json.dumps(verdict_d(fit_value=fit_value)))
    return row["id"]


# =========================================================================================
# Кнопки и разбор нажатий
# =========================================================================================


def test_buttons_are_sent_as_an_inline_keyboard(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", OWNER)
    sent = []

    class Ok:
        status_code = 200

    monkeypatch.setattr(requests, "post", lambda url, **kw: sent.append(kw["json"]) or Ok())
    assert notify.send("hello", buttons=feedback.report_buttons(5)) is True
    assert notify.send("plain") is True
    kb = sent[0]["reply_markup"]["inline_keyboard"]
    assert [b["callback_data"] for b in kb[0]] == ["fb:5:up", "fb:5:down", "fb:5:work"]
    assert [b["text"] for b in kb[0]] == [feedback.VALUES["up"], feedback.VALUES["down"], feedback.VALUES["work"]]
    assert "reply_markup" not in sent[1]                                     # без кнопок запрос прежний


def test_button_builders():
    assert feedback.skipped_buttons(3) == [[(feedback.VALUES["miss"], "fb:3:miss")]]
    rows = [{"id": 10}, {"id": 11}]
    assert feedback.digest_buttons(rows) == [[("✅ №1: стоило разобрать", "fb:10:miss")],
                                             [("✅ №2: стоило разобрать", "fb:11:miss")]]
    for _, data in feedback.report_buttons(999_999_999)[0]:
        assert len(data.encode()) <= 64                                      # лимит Telegram на callback_data


@pytest.mark.parametrize("data,expected", [
    ("fb:12:up", (12, "up")), ("fb:1:work", (1, "work")), ("fb:3:miss", (3, "miss")),
    ("fb:12:other", None), ("fb:x:up", None), ("fb:1234567890:up", None), ("fb:1:up;DROP TABLE ideas", None),
    ("xx:1:up", None), ("", None), (None, None), ("fb:-1:up", None),
])
def test_callback_data_is_parsed_strictly(data, expected):
    assert feedback.parse_callback(data) == expected


def test_mark_choice_marks_one_button_and_removes_the_old_mark():
    kb = keyboard_for(5)
    marked = feedback.mark_choice(kb, "fb:5:up")
    assert marked[0][0]["text"].startswith(feedback.CHECK) and not marked[0][1]["text"].startswith(feedback.CHECK)
    changed = feedback.mark_choice(marked, "fb:5:down")                      # передумали
    assert [b["text"].startswith(feedback.CHECK) for b in changed[0]] == [False, True, False]
    assert [b["callback_data"] for b in changed[0]] == ["fb:5:up", "fb:5:down", "fb:5:work"]


# =========================================================================================
# Приём нажатий и команд
# =========================================================================================


def test_owner_click_is_saved_answered_and_marked(storage):
    idea_id = make_idea(storage, 1)
    tg = FakeTelegram()
    assert feedback.process_updates([click(1, idea_id, "up", message_id=42)], storage, tg) == 1
    assert storage.latest_feedback() == {idea_id: "up"}
    assert tg.answers == [("cb1", feedback.THANKS["up"])]
    chat, message_id, kb = tg.edits[0]
    assert (chat, message_id) == (OWNER, 42) and kb[0][0]["text"].startswith(feedback.CHECK)


def test_clicks_from_other_chats_are_ignored(storage):
    idea_id = make_idea(storage, 1)
    tg = FakeTelegram()
    assert feedback.process_updates([click(1, idea_id, "down", chat="555")], storage, tg) == 0
    assert storage.latest_feedback() == {} and tg.edits == [] and tg.answers == []


def test_nothing_is_accepted_when_the_owner_chat_is_unknown(storage):
    idea_id = make_idea(storage, 1)
    assert feedback.process_updates([click(1, idea_id, "up")], storage, FakeTelegram(owner="")) == 0
    assert storage.latest_feedback() == {}


def test_unknown_idea_and_garbage_callbacks_are_not_saved(storage):
    tg = FakeTelegram()
    bad = click(1, 12345, "up")
    garbage = click(2, 1, "up")
    garbage["callback_query"]["data"] = "evil"
    assert feedback.process_updates([bad, garbage], storage, tg) == 0
    assert storage.latest_feedback() == {} and len(tg.answers) == 2          # кнопка не «зависает» у пользователя


def test_last_click_wins_when_you_change_your_mind(storage):
    idea_id = make_idea(storage, 1)
    feedback.process_updates([click(1, idea_id, "down"), click(2, idea_id, "work")], storage, FakeTelegram())
    assert storage.latest_feedback() == {idea_id: "work"}


def test_stats_command_replies_to_the_owner_only(storage):
    make_idea(storage, 1)
    tg = FakeTelegram()
    assert feedback.process_updates([text_msg(1, "/stats"), text_msg(2, "/STATS@my_bot"),
                                     text_msg(3, "/stats", chat="555")], storage, tg) == 2
    assert [chat for chat, _ in tg.replies] == [OWNER, OWNER] and "Качество воронки" in tg.replies[0][1]


def test_help_start_and_other_texts(storage):
    tg = FakeTelegram()
    assert feedback.process_updates([text_msg(1, "/help"), text_msg(2, "/start"), text_msg(3, "привет")], storage, tg) == 2
    assert all("/stats" in text for _, text in tg.replies) and len(tg.replies) == 2


def test_a_broken_update_does_not_stop_the_rest(storage, caplog):
    idea_id = make_idea(storage, 1)
    tg = FakeTelegram()
    broken = {"update_id": 1, "callback_query": {"id": "x", "data": "fb:1:up", "message": "не словарь"}}
    with caplog.at_level(logging.WARNING):
        assert feedback.process_updates([broken, click(2, idea_id, "up")], storage, tg) == 1
    assert storage.latest_feedback() == {idea_id: "up"}


# =========================================================================================
# Метрики
# =========================================================================================


def test_storage_feedback_and_source_funnel(storage):
    a = make_idea(storage, 1, "reported", 0.8, source="hn")
    make_idea(storage, 2, "fit_skip", 0.3, source="hn")
    make_idea(storage, 3, "reported", 0.6, source="devto:saas")
    storage.add_new([post(99, "no idea here")])
    storage.add_feedback(a, "down")
    storage.add_feedback(a, "up")
    assert storage.latest_feedback() == {a: "up"}
    assert [r["source"] for r in storage.ideas_with_source()] == ["hn", "hn", "devto:saas"]
    funnel = {r["source"]: r for r in storage.source_funnel()}
    assert (funnel["hn"]["ideas"], funnel["hn"]["passed"], funnel["hn"]["reported"]) == (2, 1, 1)
    assert (funnel["devto:saas"]["ideas"], funnel["devto:saas"]["reported"]) == (1, 1)


def test_metrics_with_no_data(storage):
    stats = metrics.compute(storage)
    assert stats["ideas"] == 0 and stats["precision"] is None and stats["rated"] == 0
    text = metrics.format_stats(stats)
    assert "Оценок отчётов пока нет" in text and "Пока мало оценок" in text


def test_precision_misses_and_calibration(storage):
    ids = [make_idea(storage, n, "reported", f) for n, f in enumerate((0.9, 0.8, 0.5, 0.4, 0.3), start=1)]
    for idea_id, value in zip(ids, ("up", "work", "down", "down", "up")):
        storage.add_feedback(idea_id, value)
    skipped = make_idea(storage, 6, "fit_skip", 0.4)
    storage.add_feedback(skipped, "miss")
    s = metrics.compute(storage)
    assert (s["rated"], s["liked"], s["worked"], s["disliked"], s["misses"]) == (5, 3, 1, 2, 1)
    assert s["precision"] == pytest.approx(0.6)
    assert s["fit_liked"] == pytest.approx((0.9 + 0.8 + 0.3) / 3) and s["fit_disliked"] == pytest.approx(0.45)
    assert s["fit_missed"] == pytest.approx(0.4)


def stats_with(**kw):
    base = {"ideas": 10, "evaluated": 10, "passed": 5, "skipped": 5, "reported": 5, "rated": 6, "liked": 3, "worked": 0,
            "disliked": 3, "precision": 0.5, "misses": 0, "fit_liked": 0.7, "fit_disliked": 0.5, "fit_missed": None,
            "per_source": {}, "funnel": [], "min_fit": 0.45}
    return base | kw


def test_advice_low_precision_suggests_a_stricter_threshold():
    tips = metrics.advice(stats_with(precision=0.2, liked=1, disliked=5))
    assert any("поднимите MIN_FIT" in t for t in tips)


def test_advice_misses_suggest_a_softer_threshold():
    tips = metrics.advice(stats_with(precision=0.9, misses=3, fit_missed=0.4))
    assert any("слишком строг" in t or "снизьте" in t.lower() for t in tips)
    assert any("снизить" in t for t in metrics.advice(stats_with(misses=2, fit_missed=0.40)))


def test_advice_flags_a_useless_source_only_with_enough_ratings():
    assert not any("Источник" in t for t in metrics.advice(stats_with(per_source={"se:money": {"up": 0, "down": 2}})))
    tips = metrics.advice(stats_with(per_source={"se:money": {"up": 0, "down": 3}, "hn": {"up": 3, "down": 1}}))
    assert any("se:money" in t and "отключение" in t for t in tips) and not any("hn" in t for t in tips)


def test_advice_notices_when_the_score_does_not_separate_good_from_bad():
    tips = metrics.advice(stats_with(fit_liked=0.5, fit_disliked=0.7))
    assert any("не отличает" in t for t in tips)


def test_no_conclusions_from_too_few_ratings():
    tips = metrics.advice(stats_with(rated=2, precision=0.0, liked=0, disliked=2))
    assert tips and all("поднимите" not in t for t in tips)


def test_stats_message_lists_sources_and_is_escaped_and_short(storage):
    for n in range(40):
        make_idea(storage, n, "reported", 0.6, source=f"rss:<b>Источник {n}</b>")
    text = metrics.format_stats(metrics.compute(storage))
    assert len(text) <= 4000 and "<b>Источник" not in text.replace("<b>Источники</b>", "")
    assert "&lt;b&gt;" in text and text.count("<b>") == text.count("</b>")


# =========================================================================================
# Telegram API: безопасность и формат запросов
# =========================================================================================


def test_api_calls_use_the_right_shapes(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    calls = []

    class Resp:
        status_code = 200

        def json(self):
            return {"ok": True, "result": [{"update_id": 1}]}

    monkeypatch.setattr(requests, "post", lambda url, **kw: calls.append((url, kw)) or Resp())
    assert tgapi.get_updates(offset=5, timeout=25) == [{"update_id": 1}]
    url, kw = calls[0]
    assert url == f"https://api.telegram.org/bot{TOKEN}/getUpdates"
    assert kw["json"] == {"offset": 5, "timeout": 25, "allowed_updates": ["callback_query", "message"]}
    assert kw["timeout"] == 35                                              # HTTP-таймаут больше долгого опроса
    tgapi.answer_callback("cb1", "x" * 500)
    assert calls[1][1]["json"]["callback_query_id"] == "cb1" and len(calls[1][1]["json"]["text"]) <= 180
    tgapi.edit_keyboard(OWNER, 9, [[{"text": "a", "callback_data": "b"}]])
    assert calls[2][0].endswith("/editMessageReplyMarkup") and calls[2][1]["json"]["message_id"] == 9
    tgapi.reply(OWNER, "z" * 5000)
    assert len(calls[3][1]["json"]["text"]) == 4000


def test_api_errors_never_leak_the_token(monkeypatch, caplog):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)

    def boom(url, **kw):
        raise requests.ConnectionError(f"cannot reach {url}")

    monkeypatch.setattr(requests, "post", boom)
    with caplog.at_level(logging.INFO):
        assert tgapi.get_updates(0, 0) is None
    assert "ConnectionError" in caplog.text and TOKEN not in caplog.text and "AAExample" not in caplog.text


def test_api_refusal_is_logged_without_secrets_and_returns_none(monkeypatch, caplog):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)

    class Refused:
        status_code = 409

        def json(self):
            return {"ok": False, "description": f"Conflict: terminated by other getUpdates request {TOKEN}"}

    monkeypatch.setattr(requests, "post", lambda *a, **k: Refused())
    with caplog.at_level(logging.INFO):
        assert tgapi.get_updates(0, 0) is None
    assert "409" in caplog.text and TOKEN not in caplog.text


def test_without_a_token_nothing_is_sent(monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("нельзя"))
    assert tgapi.get_updates(0, 0) is None and tgapi.configured() is False


# =========================================================================================
# Цикл: кнопки под сообщениями, приём ответов, долгий опрос
# =========================================================================================


def make_runner(storage, ask, telegram, sent, profile=PROFILE, session=None, with_buttons=True):
    if with_buttons:
        def send(text, buttons=None):
            sent.append((text, buttons))
            return True
    else:
        def send(text):
            sent.append((text, None))
            return True

    return run.Runner(session or HNSession(stories=[{"objectID": "11", "title": "T", "url": "https://b.example/c",
                                                     "points": 5, "story_text": None}]),
                      storage, ask=ask, send=send, sleep=lambda s: None, profile=profile, telegram=telegram)


def test_report_goes_out_with_feedback_buttons(world, storage, monkeypatch):
    import enrich
    monkeypatch.setattr(enrich, "fetch_fulltext", lambda s, url, n: "page")
    world.items = [post(1)]
    sent = []
    make_runner(storage, routed_ask(), FakeTelegram(configured=False), sent).tick()
    text, buttons = sent[-1]
    assert "глубокий анализ" in text
    idea_id = storage.ideas_with_status("reported", 5)[0]["id"]
    assert buttons == feedback.report_buttons(idea_id)


def test_a_sender_without_button_support_still_works(world, storage, monkeypatch):
    import enrich
    monkeypatch.setattr(enrich, "fetch_fulltext", lambda s, url, n: "page")
    world.items = [post(1)]
    sent = []
    make_runner(storage, routed_ask(), FakeTelegram(configured=False), sent, with_buttons=False).tick()
    assert len(sent) == 1 and sent[0][1] is None and storage.idea_counts() == {"reported": 1}


def test_digest_comes_with_a_miss_button_per_idea(storage):
    from datetime import datetime, timedelta, timezone
    ids = [make_idea(storage, n, "fit_skip", 0.4 - n / 100) for n in range(3)]
    storage.meta_set("last_digest", (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat())
    sent = []
    make_runner(storage, routed_ask(), FakeTelegram(configured=False), sent)._digest(run.TickResult())
    text, buttons = sent[0]
    assert "Итоги за сутки" in text and [row[0][1] for row in buttons] == [f"fb:{i}:miss" for i in ids]


def test_skipped_ideas_sent_on_request_have_a_miss_button(world, storage, monkeypatch):
    monkeypatch.setattr(config, "NOTIFY_SKIPPED", True)
    world.items = [post(1)]
    sent = []

    def ask(system, user):
        if "personal business advisor" in system:
            return verdicts_json(verdict_d(fit_value=0.2, decision="skip"))
        return routed_ask()(system, user)

    make_runner(storage, ask, FakeTelegram(configured=False), sent).tick()
    idea_id = storage.ideas_with_status("fit_skip", 5)[0]["id"]
    assert sent[-1][1] == feedback.skipped_buttons(idea_id)


def test_poll_requires_telegram_and_saves_the_offset(storage):
    idea_id = make_idea(storage, 1)
    assert make_runner(storage, None, FakeTelegram(configured=False), [])._poll(0) is False
    tg = FakeTelegram(updates=[click(10, idea_id, "up"), text_msg(11, "/stats")])
    runner = make_runner(storage, None, tg, [])
    assert runner._poll(0) is True
    assert storage.meta_get("tg_offset") == "12" and storage.latest_feedback() == {idea_id: "up"}
    assert len(tg.replies) == 1
    runner._poll(0)
    assert tg.calls == [(0, 0), (12, 0)] and len(tg.replies) == 1             # события не обрабатываются дважды


def test_poll_failure_is_reported_and_keeps_the_offset(storage):
    tg = FakeTelegram()
    tg.fail = True
    storage.meta_set("tg_offset", "5")
    assert make_runner(storage, None, tg, [])._poll(0) is False
    assert storage.meta_get("tg_offset") == "5"


def test_tick_picks_up_clicks_made_between_cycles(world, storage):
    idea_id = make_idea(storage, 1)
    world.items = []
    tg = FakeTelegram(updates=[click(1, idea_id, "work")])
    make_runner(storage, routed_ask(), tg, [], profile=None).tick()
    assert storage.latest_feedback() == {idea_id: "work"}


class Clock:
    def __init__(self):
        self.now, self.sleeps = 1000.0, []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def test_wait_without_telegram_sleeps_in_short_slices(storage, monkeypatch):
    """Без Telegram просто спим, но короткими кусками: между ними проверяется очередь «смахнутых» идей."""
    clock = Clock()
    monkeypatch.setattr(run.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(run.time, "sleep", clock.sleep)
    make_runner(storage, None, FakeTelegram(configured=False), []).wait(300)
    assert clock.sleeps == [config.SWIPE_CHECK_SECONDS] * 30


def test_wait_long_polls_telegram_until_the_next_cycle(storage, monkeypatch):
    clock = Clock()
    monkeypatch.setattr(run.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(run.time, "sleep", clock.sleep)

    class Polling(FakeTelegram):
        def get_updates(self, offset=0, timeout=0):
            self.calls.append((offset, timeout))
            clock.now += timeout                                              # Telegram держит запрос до timeout
            return []

    tg = Polling()
    make_runner(storage, None, tg, []).wait(60)
    assert [t for _, t in tg.calls] == [25, 25, 10] and clock.sleeps == []


def test_wait_does_not_spin_when_telegram_fails(storage, monkeypatch):
    clock = Clock()
    monkeypatch.setattr(run.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(run.time, "sleep", clock.sleep)
    tg = FakeTelegram()
    tg.fail = True
    make_runner(storage, None, tg, []).wait(35)
    assert clock.sleeps and all(0 < s <= 10 for s in clock.sleeps) and len(tg.calls) <= 4


def test_whole_loop_a_click_then_stats(world, storage, monkeypatch):
    """Сквозной сценарий: отчёт с кнопками, нажатие 👍, команда /stats показывает точность 100%."""
    import enrich
    monkeypatch.setattr(enrich, "fetch_fulltext", lambda s, url, n: "page")
    world.items = [post(1)]
    tg = FakeTelegram()
    sent = []
    runner = make_runner(storage, routed_ask(), tg, sent)
    runner.tick()
    idea_id = storage.ideas_with_status("reported", 5)[0]["id"]
    assert sent[-1][1] == feedback.report_buttons(idea_id)
    tg.updates = [click(1, idea_id, "up"), text_msg(2, "/stats")]
    runner._poll(0)
    assert storage.latest_feedback() == {idea_id: "up"}
    stats_text = tg.replies[-1][1]
    assert "Точность: 100%" in stats_text and "Качество воронки" in stats_text
