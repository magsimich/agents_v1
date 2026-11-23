"""Офлайн-тесты слоя нейронки: выбор g4f/Claude, таймаут, повторы, ошибки без секретов."""
import threading
from types import SimpleNamespace

import pytest

import config
import llm


def g4f_reply(text, provider="FakeProvider"):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))], provider=provider)


class FakeG4F:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        out = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(out, Exception):
            raise out
        if callable(out):
            return out()
        return g4f_reply(out)


# --- выбор бэкенда -----------------------------------------------------------------------------


def test_auto_uses_free_g4f_without_key():
    assert llm.resolve_provider() == "g4f"


def test_auto_prefers_claude_when_key_is_set(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-0000000000")
    assert llm.resolve_provider() == "anthropic"


def test_env_overrides_config(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-0000000000")
    monkeypatch.setenv("LLM_PROVIDER", "G4F")
    assert llm.resolve_provider() == "g4f"


def test_unknown_provider_is_an_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "chatgpt")
    with pytest.raises(llm.LLMError):
        llm.resolve_provider()


# --- g4f --------------------------------------------------------------------------------------------


def test_g4f_request_shape(monkeypatch):
    client = FakeG4F('{"ideas": []}')
    monkeypatch.setattr(llm, "_g4f_client", lambda: client)
    assert llm.ask("SYS", "USER") == '{"ideas": []}'
    call = client.calls[0]
    assert call["model"] == "" and call["web_search"] is False
    assert call["messages"] == [{"role": "system", "content": "SYS"}, {"role": "user", "content": "USER"}]
    assert "tools" not in call


def test_g4f_retries_with_growing_pause(monkeypatch):
    client = FakeG4F(RuntimeError("provider down"), "", '{"ideas": []}')  # ошибка, пустой ответ, успех
    monkeypatch.setattr(llm, "_g4f_client", lambda: client)
    monkeypatch.setattr(config, "LLM_RETRIES", 3)
    pauses = []
    assert llm._ask_g4f("s", "u", sleep=pauses.append) == '{"ideas": []}'
    assert len(client.calls) == 3 and pauses == [config.LLM_RETRY_DELAY_SECONDS, config.LLM_RETRY_DELAY_SECONDS * 2]


def test_g4f_gives_up_after_retries(monkeypatch):
    client = FakeG4F(RuntimeError("provider down"))
    monkeypatch.setattr(llm, "_g4f_client", lambda: client)
    monkeypatch.setattr(config, "LLM_RETRIES", 2)
    with pytest.raises(llm.LLMError):
        llm._ask_g4f("s", "u", sleep=lambda s: None)
    assert len(client.calls) == 2


def test_hanging_provider_hits_the_timeout(monkeypatch):
    release = threading.Event()
    client = FakeG4F(lambda: release.wait(10))
    monkeypatch.setattr(llm, "_g4f_client", lambda: client)
    monkeypatch.setattr(config, "LLM_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(config, "LLM_RETRIES", 1)
    try:
        with pytest.raises(llm.LLMError, match="таймаут"):
            llm.ask("s", "u")
    finally:
        release.set()


def test_errors_never_contain_secrets(monkeypatch):
    client = FakeG4F(RuntimeError("bad key sk-ant-api03-ABCDEFGH123456 rejected"))
    monkeypatch.setattr(llm, "_g4f_client", lambda: client)
    monkeypatch.setattr(config, "LLM_RETRIES", 1)
    with pytest.raises(llm.LLMError) as err:
        llm.ask("s", "u")
    assert "ABCDEFGH" not in str(err.value)


def test_response_is_capped(monkeypatch):
    monkeypatch.setattr(llm, "_g4f_client", lambda: FakeG4F("x" * (llm.MAX_RESPONSE_CHARS + 1000)))
    assert len(llm.ask("s", "u")) == llm.MAX_RESPONSE_CHARS


# --- Claude -------------------------------------------------------------------------------------------


class FakeClaude:
    def __init__(self, text="ok", stop_reason="end_turn"):
        self.calls = []
        self.text, self.stop_reason = text, stop_reason
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)], stop_reason=self.stop_reason)


def test_claude_request_has_no_tools_and_uses_configured_model(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-0000000000")
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")
    client = FakeClaude('{"ideas": []}')
    monkeypatch.setattr(llm, "_claude_client", lambda: client)
    assert llm.ask("SYS", "USER") == '{"ideas": []}'
    call = client.calls[0]
    assert call["model"] == "claude-haiku-5-5" and call["system"] == "SYS"
    assert call["messages"] == [{"role": "user", "content": "USER"}]
    assert "tools" not in call and "tool_choice" not in call and "temperature" not in call


def test_claude_default_model(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-0000000000")
    client = FakeClaude()
    monkeypatch.setattr(llm, "_claude_client", lambda: client)
    llm.ask("s", "u")
    assert client.calls[0]["model"] == config.LLM_MODEL_CLAUDE == "claude-sonnet-5-5"


def test_claude_refusal_is_an_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")  # явный режим: запасного g4f нет
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-0000000000")
    monkeypatch.setattr(llm, "_claude_client", lambda: FakeClaude(stop_reason="refusal"))
    with pytest.raises(llm.LLMError):
        llm.ask("s", "u")


def test_claude_errors_are_wrapped(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-0000000000")

    class Boom:
        messages = SimpleNamespace(create=lambda **kw: (_ for _ in ()).throw(RuntimeError("401 sk-ant-test-0000000000")))

    monkeypatch.setattr(llm, "_claude_client", lambda: Boom())
    with pytest.raises(llm.LLMError) as err:
        llm.ask("s", "u")
    assert "sk-ant-test" not in str(err.value)


# --- переключение g4f / anthropic ------------------------------------------------------------------------


def _claude_fails(system, user):
    raise llm.LLMError("Error code: 401 - invalid x-api-key")


def test_auth_token_counts_as_claude_credentials(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token-0000000000")
    assert llm.resolve_provider() == "anthropic"


def test_claude_client_uses_base_url_from_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-0000000000")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://proxy.example.test")
    assert "proxy.example.test" in str(llm._claude_client().base_url)


def test_claude_client_defaults_to_the_official_api(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-0000000000")
    assert "api.anthropic.com" in str(llm._claude_client().base_url)


def test_auto_falls_back_to_g4f_when_claude_fails(monkeypatch, caplog):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-0000000000")  # режим auto: Claude, при сбое g4f
    monkeypatch.setattr(llm, "_ask_claude", _claude_fails)
    monkeypatch.setattr(llm, "_g4f_client", lambda: FakeG4F('{"ideas": []}'))
    assert llm.ask("s", "u") == '{"ideas": []}'
    assert "перехожу на g4f" in caplog.text


def test_auto_falls_back_on_unexpected_claude_errors_without_leaking_secrets(monkeypatch, caplog):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-SECRETSECRET1234")

    def boom(system, user):
        raise RuntimeError("401 for key sk-ant-api03-SECRETSECRET1234")

    monkeypatch.setattr(llm, "_ask_claude", boom)
    monkeypatch.setattr(llm, "_g4f_client", lambda: FakeG4F("ok"))
    assert llm.ask("s", "u") == "ok"
    assert "SECRETSECRET" not in caplog.text


def test_explicit_anthropic_never_falls_back(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-0000000000")
    monkeypatch.setattr(llm, "_ask_claude", _claude_fails)
    monkeypatch.setattr(llm, "_g4f_client", lambda: pytest.fail("g4f звать нельзя"))
    with pytest.raises(llm.LLMError, match="invalid x-api-key"):
        llm.ask("s", "u")


def test_explicit_g4f_never_calls_claude(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "g4f")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-0000000000")
    monkeypatch.setattr(llm, "_ask_claude", lambda s, u: pytest.fail("Claude звать нельзя"))
    monkeypatch.setattr(llm, "_g4f_client", lambda: FakeG4F("free answer"))
    assert llm.ask("s", "u") == "free answer"


def test_auto_without_credentials_uses_g4f_only(monkeypatch):
    monkeypatch.setattr(llm, "_ask_claude", lambda s, u: pytest.fail("Claude звать нельзя"))
    monkeypatch.setattr(llm, "_g4f_client", lambda: FakeG4F("free answer"))
    assert llm.ask("s", "u") == "free answer"


def test_describe_never_shows_the_key(monkeypatch):
    assert llm.describe().startswith("g4f")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-SECRET0000000000")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://ai.proxy.test/v1")
    auto = llm.describe()
    assert "ai.proxy.test" in auto and "claude-sonnet-5-5" in auto and "при сбое - g4f" in auto
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    assert "при сбое" not in llm.describe() and "SECRET" not in llm.describe()
    monkeypatch.setenv("LLM_PROVIDER", "g4f")
    assert llm.describe().startswith("g4f")


# --- обрезанный ответ и учёт токенов ---------------------------------------------------------------------


def test_truncated_claude_answer_is_an_error_not_parsed_json(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-0000000000")
    monkeypatch.setattr(llm, "_claude_client", lambda: FakeClaude('{"ideas": [{"post": 1, "ni', stop_reason="max_tokens"))
    with pytest.raises(llm.LLMError, match="max_tokens"):
        llm.ask("s", "u")


def test_auto_mode_falls_back_to_g4f_on_a_truncated_answer(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-0000000000")
    monkeypatch.setattr(llm, "_claude_client", lambda: FakeClaude('{"ideas": [', stop_reason="max_tokens"))
    monkeypatch.setattr(llm, "_g4f_client", lambda: FakeG4F('{"ideas": []}'))
    assert llm.ask("s", "u") == '{"ideas": []}'


def test_token_usage_includes_cached_tokens(monkeypatch, caplog):
    """Прокси кэширует вход: input_tokens=77 при реальных ~3870 токенах, поэтому в лог идёт сумма."""
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-0000000000")
    client = FakeClaude('{"ideas": []}')
    original = client._create

    def with_usage(**kw):
        r = original(**kw)
        r.usage = SimpleNamespace(input_tokens=77, cache_creation_input_tokens=697,
                                  cache_read_input_tokens=3096, output_tokens=27)
        return r

    client.messages = SimpleNamespace(create=with_usage)
    monkeypatch.setattr(llm, "_claude_client", lambda: client)
    with caplog.at_level("INFO", logger="llm"):
        llm.ask("s", "u")
    assert "вход 3870 токенов (из кэша 3096), выход 27" in caplog.text


def test_missing_usage_does_not_break_the_request(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-0000000000")
    monkeypatch.setattr(llm, "_claude_client", lambda: FakeClaude("ok"))  # у FakeClaude нет поля usage
    assert llm.ask("s", "u") == "ok"
