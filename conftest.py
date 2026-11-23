"""Общие настройки тестов: сеть запрещена, секреты из окружения не просачиваются."""
import socket

import pytest


@pytest.fixture(autouse=True)
def no_network_no_secrets(monkeypatch):
    def forbidden(*args, **kwargs):
        raise RuntimeError("сеть в тестах запрещена")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "LLM_MODEL", "LLM_PROVIDER",
                 "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)
