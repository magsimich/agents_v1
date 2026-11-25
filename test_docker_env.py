"""Настройки через окружение (для Docker): профиль, пути к базе и логу, выгрузка статуса."""
import importlib

import config
import export_status
import userprofile


def test_profile_from_env_text(monkeypatch):
    monkeypatch.setenv("PROFILE_TEXT", "- Регион: Россия\\n- Бюджет: 300 долларов")
    text = userprofile.load()
    assert text == "- Регион: Россия\n- Бюджет: 300 долларов"


def test_profile_env_with_placeholder_is_ignored(monkeypatch):
    monkeypatch.setenv("PROFILE_TEXT", "ЗАПОЛНИТЕ: регион")
    assert userprofile.load() is None


def test_profile_from_env_path(monkeypatch, tmp_path):
    f = tmp_path / "me.md"
    f.write_text("Живу в Казани", encoding="utf-8")
    monkeypatch.delenv("PROFILE_TEXT", raising=False)
    monkeypatch.setenv("PROFILE_PATH", str(f))
    assert userprofile.load() == "Живу в Казани"


def test_profile_missing_file_is_none(monkeypatch, tmp_path):
    monkeypatch.delenv("PROFILE_TEXT", raising=False)
    monkeypatch.setenv("PROFILE_PATH", str(tmp_path / "nope.md"))
    assert userprofile.load() is None


def test_explicit_path_wins_over_env(monkeypatch, tmp_path):
    f = tmp_path / "p.md"
    f.write_text("из файла", encoding="utf-8")
    monkeypatch.setenv("PROFILE_TEXT", "из окружения")
    assert userprofile.load(f) == "из файла"


def test_paths_come_from_env(monkeypatch):
    monkeypatch.setenv("DB_PATH", "/data/seen.db")
    monkeypatch.setenv("LOG_FILE", "")
    monkeypatch.setenv("STATUS_OUT", "/data/status.json")
    try:
        importlib.reload(config)
        importlib.reload(export_status)
        assert config.DB_PATH == "/data/seen.db"
        assert config.LOG_FILE == ""          # пусто = лог только в консоль
        assert export_status.DEFAULT_DB == "/data/seen.db"
        assert export_status.DEFAULT_OUT == "/data/status.json"
    finally:
        monkeypatch.undo()
        importlib.reload(config)
        importlib.reload(export_status)
