"""Сканер секретов находит настоящие утечки и не ругается на безобидное."""
import secret_scan as ss


def kinds(text):
    return [k for _, _, k in ss.scan_text(text)]


def test_finds_llm_key_and_telegram_token_without_printing_them():
    assert "ключ нейронки" in kinds('headers = {"Authorization": "Bearer sk-abcdefghijklmnopqrstuvwxyz0123"}')[0]
    assert "токен Telegram" in kinds("TOKEN=1234567890:AAEhBP0av28qkd3JHFGhY3tZ8dkqfk9Lq1Q")[0]
    found = ss.scan_text("x = 'sk-abcdefghijklmnopqrstuvwxyz0123'", "f.py")
    assert found == [("f.py", 1, "ключ нейронки (sk-...)")]                  # значения в отчёте нет


def test_finds_private_keys_cloud_tokens_and_hardcoded_passwords():
    assert kinds("-----BEGIN OPENSSH PRIVATE KEY-----")
    assert kinds("aws = AKIAABCDEFGHIJKLMNOP")
    assert kinds("t = ghp_" + "a" * 36)
    assert kinds('password = "correct-horse-battery"')
    assert kinds("API_KEY: 'abcdefghijklmnop1234'")


def test_ignores_harmless_text():
    assert not kinds("password = os.environ['X']")
    assert not kinds('password = ""')
    assert not kinds("# ключ sk-... маскируется в логах")
    assert not kinds("TELEGRAM_BOT_TOKEN=")
    assert not kinds('value: "sk-star-••••••••••••a91f"')                    # маска в демо-данных
    assert not kinds("sk-short")
    assert not kinds('example = "sk-abcdefghijklmnopqrstuvwxyz0123"  # nosecret')


def test_forbidden_file_names(tmp_path):
    for name in (".env", ".env.production", "seen.db", "data/x.sqlite", "profile.md", "key.pem", ".session_secret", "agent/id_rsa"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x", encoding="utf-8")
    found = ss.scan_paths([".env", ".env.production", "seen.db", "data/x.sqlite", "profile.md", "key.pem", ".session_secret", "agent/id_rsa"], tmp_path)
    assert len(found) == 8
    assert ss.scan_paths([".env.example"], tmp_path) == []                   # шаблон без значений разрешён


def test_tests_and_lockfiles_are_not_scanned_for_keys(tmp_path):
    (tmp_path / "test_x.py").write_text('K = "sk-abcdefghijklmnopqrstuvwxyz0123"', encoding="utf-8")
    (tmp_path / "app.py").write_text('K = "sk-abcdefghijklmnopqrstuvwxyz0123"', encoding="utf-8")
    assert ss.scan_paths(["test_x.py"], tmp_path) == []
    assert [k for _, _, k in ss.scan_paths(["app.py"], tmp_path)] == ["ключ нейронки (sk-...)"]


def test_this_repository_is_clean():
    """Главная проверка: в отслеживаемых файлах проекта нет секретов."""
    assert ss.scan_paths(ss.git_files(staged=False)) == []
