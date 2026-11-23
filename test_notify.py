"""Офлайн-тесты Telegram: форматирование, отправка, повторы, токен не попадает в логи."""
import logging

import pytest
import requests

import notify
from analyze import Idea
from models import Item
from util import RedactingFormatter, redact

TOKEN = "123456789:AAExampleTokenFromBotFatherXXXXXXXXXXXX"


def idea(**kw):
    base = dict(post=1, niche="Нишевый SaaS", method="Продают подписку на сервис аналитики",
                income="$5k MRR", credibility=0.82, takeaway="Выбрать узкую нишу и продавать подписку")
    base.update(kw)
    return Idea.model_validate(base)


def item(**kw):
    base = dict(source="hn", title="I made $5k MRR", url="https://ex.com/a?x=1&y=2", score=120,
                discussion="https://news.ycombinator.com/item?id=1")
    base.update(kw)
    return Item(**base)


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data or {}

    def json(self):
        return self._data


@pytest.fixture
def tg(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "777")


# --- форматирование -----------------------------------------------------------------------


def test_message_contains_idea_and_links():
    text = notify.format_idea(item(), idea())
    assert "Нишевый SaaS" in text and "82%" in text and "$5k MRR" in text
    assert '<a href="https://ex.com/a?x=1&amp;y=2">I made $5k MRR</a>' in text
    assert "обсуждение" in text and "не финансовый совет" in text


def test_message_escapes_html_from_the_post():
    text = notify.format_idea(item(title='Evil <script>alert(1)</script> & "q"'), idea())
    assert "<script>" not in text and "&lt;script&gt;" in text


def test_non_http_links_are_dropped():
    text = notify.format_idea(item(url="javascript:alert(1)", discussion="javascript:alert(2)"), idea())
    assert "javascript" not in text and "href" not in text


def test_message_is_capped():
    assert len(notify.format_idea(item(title="t" * 5000), idea())) <= notify.MAX_LEN


# --- отправка --------------------------------------------------------------------------------


def test_not_configured_prints_instead_of_sending(monkeypatch, capsys):
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("отправлять нельзя"))
    assert notify.configured() is False
    assert notify.send("hello") is True
    assert "Telegram не настроен" in capsys.readouterr().out


def test_send_posts_to_the_bot_api(tg, monkeypatch):
    calls = []
    monkeypatch.setattr(requests, "post", lambda url, **kw: calls.append((url, kw)) or Resp(200))
    assert notify.configured() and notify.send("hello") is True
    url, kw = calls[0]
    assert url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert kw["json"] == {"chat_id": "777", "text": "hello", "parse_mode": "HTML",
                          "disable_web_page_preview": True}
    assert kw["timeout"] == 15


def test_429_waits_retry_after_then_succeeds(tg, monkeypatch):
    answers = [Resp(429, {"parameters": {"retry_after": 3}}), Resp(200)]
    monkeypatch.setattr(requests, "post", lambda *a, **k: answers.pop(0))
    sleeps = []
    assert notify.send("hello", sleep=sleeps.append) is True
    assert sleeps == [3]


def test_server_error_is_retried(tg, monkeypatch):
    answers = [Resp(502), Resp(200)]
    monkeypatch.setattr(requests, "post", lambda *a, **k: answers.pop(0))
    sleeps = []
    assert notify.send("hello", sleep=sleeps.append) is True and sleeps == [2]


def test_client_error_is_not_retried_and_explains_why(tg, monkeypatch, caplog):
    calls = []
    monkeypatch.setattr(
        requests, "post",
        lambda *a, **k: calls.append(1) or Resp(403, {"description": "Forbidden: bot can't initiate conversation"}),
    )
    with caplog.at_level(logging.INFO):
        assert notify.send("hello", sleep=lambda s: None) is False
    assert len(calls) == 1
    assert "Forbidden" in caplog.text and TOKEN not in caplog.text


def test_network_error_retries_then_fails_without_leaking_the_token(tg, monkeypatch, caplog):
    def boom(url, **kw):
        raise requests.ConnectionError(f"cannot reach {url}")  # настоящий requests кладёт URL с токеном в текст

    monkeypatch.setattr(requests, "post", boom)
    sleeps = []
    with caplog.at_level(logging.INFO):
        assert notify.send("hello", sleep=sleeps.append) is False
    assert sleeps == [2, 4, 6]
    assert "ConnectionError" in caplog.text and TOKEN not in caplog.text and "AAExample" not in caplog.text


# --- секреты в логах -----------------------------------------------------------------------------


def test_redact_hides_tokens_and_keys(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "my-very-secret-value")
    out = redact(f"url bot{TOKEN}/send, key sk-ant-api03-ABCDEFGH123, env my-very-secret-value")
    assert "AAExample" not in out and "ABCDEFGH" not in out and "my-very-secret" not in out


def test_log_formatter_redacts_tracebacks_too():
    import sys

    try:
        raise RuntimeError(f"bad {TOKEN}")
    except RuntimeError:
        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
    assert "AAExample" not in RedactingFormatter("%(message)s").format(record)
