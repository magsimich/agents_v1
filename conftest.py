"""Общие настройки тестов: сеть запрещена, секреты из окружения не просачиваются."""
import socket

import pytest


LOOPBACK = {"127.0.0.1", "::1", "localhost"}   # свой тестовый сервер на этом же компьютере (test_api.py) разрешён


def _only_loopback(real, host_of):
    def guarded(*args, **kwargs):
        if host_of(*args, **kwargs) not in LOOPBACK:
            raise RuntimeError("сеть в тестах запрещена")
        return real(*args, **kwargs)
    return guarded


@pytest.fixture(autouse=True)
def no_backups_by_default(monkeypatch):
    """Тесты цикла не должны класть резервные копии рядом с кодом; нужные тесты включают их сами."""
    import config
    monkeypatch.setattr(config, "BACKUP_EVERY_HOURS", 0)


@pytest.fixture(autouse=True)
def no_network_no_secrets(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect",
                        _only_loopback(socket.socket.connect, lambda self, addr, *a, **k: addr[0] if isinstance(addr, tuple) else None))
    monkeypatch.setattr(socket, "create_connection",
                        _only_loopback(socket.create_connection, lambda address, *a, **k: address[0]))
    monkeypatch.setattr(socket, "getaddrinfo", _only_loopback(socket.getaddrinfo, lambda host, *a, **k: host))
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "LLM_MODEL", "LLM_PROVIDER",
                 "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)
