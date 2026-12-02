"""Вызов нейронки: Claude (если задан ANTHROPIC_API_KEY) или бесплатный g4f.

Ответ любой нейронки считается недоверенным: его разбирает и проверяет analyze.py.
"""
import logging
import os
import threading
import time
from contextlib import contextmanager

import config
from util import redact

log = logging.getLogger(__name__)

MAX_RESPONSE_CHARS = 50_000

# Учёт расходов: кто и сколько токенов потратил. usage_sink ставит run.py (запись в базу), метку агента - labelled().
usage_sink = None
_label = ""


@contextmanager
def labelled(name: str):
    """Все запросы внутри блока записываются на этого агента: with llm.labelled("agent2"): ..."""
    global _label
    prev, _label = _label, name
    try:
        yield
    finally:
        _label = prev


def _emit_usage(provider: str, model: str, tokens_in: int, tokens_out: int, cached: int = 0, est: bool = False) -> None:
    """Передаёт запись об использовании получателю. Учёт никогда не должен ронять запрос."""
    sink = usage_sink
    if sink is None:
        return
    try:
        sink({"provider": provider, "model": model or "", "label": _label, "input": int(tokens_in), "output": int(tokens_out),
              "cached": int(cached), "est": 1 if est else 0})
    except Exception:  # noqa: BLE001
        pass


class LLMError(Exception):
    """Вызов нейронки не удался (сеть, лимиты, таймаут, отказ модели)."""


def configured_mode() -> str:
    """Режим из LLM_PROVIDER (или config.py): auto | g4f | anthropic."""
    mode = (os.getenv("LLM_PROVIDER") or config.LLM_PROVIDER).strip().lower()
    if mode not in ("auto", "g4f", "anthropic"):
        raise LLMError(f"неизвестный LLM_PROVIDER: {mode!r} (нужно auto, g4f или anthropic)")
    return mode


def has_claude_credentials() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


def resolve_provider() -> str:
    """Какая нейронка зовётся первой: anthropic или g4f."""
    mode = configured_mode()
    if mode == "auto":
        return "anthropic" if has_claude_credentials() else "g4f"
    return mode


def describe() -> str:
    """Короткое описание для лога (без секретов)."""
    mode, provider = configured_mode(), resolve_provider()
    if provider == "g4f":
        return "g4f (бесплатно)"
    model = os.getenv("LLM_MODEL") or config.LLM_MODEL_CLAUDE
    base = os.getenv("ANTHROPIC_BASE_URL") or "api.anthropic.com"
    base = base.split("://", 1)[-1].split("/", 1)[0]
    return f"Claude {model} через {base}" + (", при сбое - g4f" if mode == "auto" else "")


def run_with_timeout(fn, timeout):
    """Выполняет fn в демон-потоке и ждёт не дольше timeout секунд.

    Зависший поток убить нельзя, но он демон: на завершение программы не влияет.
    """
    box = {}

    def target():
        try:
            box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001 - пробрасываем вызывающему
            box["error"] = exc

    thread = threading.Thread(target=target, daemon=True, name="llm-call")
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise TimeoutError(f"таймаут {timeout} с")
    if "error" in box:
        raise box["error"]
    return box["value"]


def _g4f_client():
    from g4f.client import Client  # тяжёлый импорт, нужен только для g4f

    return Client()


def _claude_client():
    import anthropic

    # Ключ SDK берёт сам из ANTHROPIC_API_KEY (или ANTHROPIC_AUTH_TOKEN). ANTHROPIC_BASE_URL - адрес
    # прокси/совместимого сервиса; пусто - официальный api.anthropic.com.
    return anthropic.Anthropic(
        base_url=os.getenv("ANTHROPIC_BASE_URL") or None,
        timeout=config.LLM_TIMEOUT_SECONDS,
        max_retries=config.LLM_RETRIES,
    )


def _ask_claude(system: str, user: str) -> str:
    model = os.getenv("LLM_MODEL") or config.LLM_MODEL_CLAUDE
    r = _claude_client().messages.create(
        model=model, max_tokens=4096, system=system,
        messages=[{"role": "user", "content": user}],
    )
    _log_usage(r)
    if r.stop_reason == "refusal":
        raise LLMError("модель отказалась отвечать")
    if r.stop_reason == "max_tokens":
        # JSON обрезан на полуслове: разбирать такой ответ нельзя, пакет лучше повторить
        raise LLMError("ответ Claude обрезан по max_tokens, JSON неполный")
    return "".join(b.text for b in r.content if b.type == "text")


def _log_usage(r) -> None:
    """Сколько токенов ушло на запрос. Прокси кэширует вход, поэтому считаем и кэш: иначе число обманчиво мало."""
    try:
        u = r.usage
        cached = getattr(u, "cache_read_input_tokens", 0) or 0
        created = getattr(u, "cache_creation_input_tokens", 0) or 0
        total_in = (getattr(u, "input_tokens", 0) or 0) + cached + created
        out = getattr(u, "output_tokens", 0) or 0
        log.info("Claude: вход %d токенов (из кэша %d), выход %d", total_in, cached, out)
        _emit_usage("anthropic", getattr(r, "model", "") or "", total_in, out, cached)
    except Exception:  # noqa: BLE001 - учёт токенов не должен ронять запрос
        pass


def _ask_g4f_once(system: str, user: str) -> str:
    r = _g4f_client().chat.completions.create(
        model="", web_search=False,  # model="" - g4f сам перебирает работающих провайдеров
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    text = r.choices[0].message.content
    if not isinstance(text, str) or not text.strip():
        raise ValueError("пустой ответ")
    log.info("g4f ответил через %s", getattr(r, "provider", None) or "неизвестного провайдера")
    # g4f не сообщает токены: считаем приблизительно (~4 символа на токен) и помечаем запись как оценку
    _emit_usage("g4f", str(getattr(r, "provider", "") or ""), (len(system) + len(user)) // 4, len(text) // 4, est=True)
    return text


def _ask_g4f(system: str, user: str, sleep=time.sleep) -> str:
    attempts = max(1, config.LLM_RETRIES)
    last = None
    for attempt in range(1, attempts + 1):
        try:
            return run_with_timeout(lambda: _ask_g4f_once(system, user), config.LLM_TIMEOUT_SECONDS)
        except Exception as exc:  # noqa: BLE001
            last = exc
            log.warning("g4f, попытка %d/%d не удалась: %s", attempt, attempts, redact(f"{type(exc).__name__}: {exc}")[:200])
            if attempt < attempts:
                sleep(config.LLM_RETRY_DELAY_SECONDS * attempt)
    raise LLMError(redact(f"{type(last).__name__}: {last}")[:300])


def _guarded(fn, system: str, user: str) -> str:
    try:
        return fn(system, user)
    except LLMError:
        raise
    except Exception as exc:  # noqa: BLE001 - наружу выходит только LLMError без секретов
        raise LLMError(redact(f"{type(exc).__name__}: {exc}")[:300]) from exc


def ask(system: str, user: str) -> str:
    """Отправляет запрос нейронке и возвращает текст ответа (или LLMError).

    g4f - только g4f. anthropic - только Claude, без запасного варианта.
    auto - Claude, а если он недоступен (неверный ключ, лимиты, сеть), то g4f.
    """
    mode = configured_mode()
    if resolve_provider() == "anthropic":
        try:
            return _guarded(_ask_claude, system, user)[:MAX_RESPONSE_CHARS]
        except LLMError as exc:
            if mode != "auto":
                raise
            log.warning("Claude недоступен (%s), перехожу на g4f", exc)
    return _guarded(_ask_g4f, system, user)[:MAX_RESPONSE_CHARS]
