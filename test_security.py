"""Безопасность: вход по паролю, защита от подбора, токены, резервные копии, сигнал «агент жив». Сети нет (только localhost)."""
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest

import api
import auth
import backup
import config
import healthcheck
import run
from storage import Storage


# --- Auth: токены и пароль --------------------------------------------------------------------------

class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def make_auth(password="s3cret", clock=None, secret_path=None, monkeypatch=None):
    return auth.Auth(password, secret_path=secret_path, now=clock or Clock())


def test_no_password_means_no_login_required():
    a = make_auth("")
    assert not a.required and a.is_authed(None) and not a.check_password("")


def test_password_check_and_token_roundtrip():
    a = make_auth()
    assert a.check_password("s3cret") and not a.check_password("s3cret ") and not a.check_password("")
    token = a.make_token()
    assert a.is_authed(f"{auth.COOKIE}={token}") and a.is_authed(f"x=1; {auth.COOKIE}={token}; y=2")
    assert not a.is_authed(None) and not a.is_authed("") and not a.is_authed(f"{auth.COOKIE}=")


def test_tampered_or_foreign_tokens_are_rejected():
    a, other = make_auth(), make_auth()
    token = a.make_token()
    ver, exp, sig = token.split(".")
    assert not a.verify(f"{ver}.{int(exp) + 9999}.{sig}")            # подменили срок
    assert not a.verify(f"{ver}.{exp}.{'0' * len(sig)}")             # подменили подпись
    assert not a.verify("v1.1.2.3") and not a.verify("мусор") and not a.verify(None)
    # другой секрет сервера (другой запуск без общего файла) - чужой токен не подходит
    assert not other.verify(token)


def test_token_expires():
    clock = Clock()
    a = make_auth(clock=clock)
    token = a.make_token()
    clock.t += auth.TTL_SECONDS - 5
    assert a.verify(token)
    clock.t += 10
    assert not a.verify(token)


def test_changing_the_password_revokes_sessions(tmp_path):
    path = tmp_path / ".secret"
    old = make_auth("one", secret_path=path)
    token = old.make_token()
    assert make_auth("one", secret_path=path).verify(token)           # тот же секрет и пароль: сессия жива после перезапуска
    assert not make_auth("two", secret_path=path).verify(token)       # пароль сменили: сессия отозвана


def test_secret_file_is_created_once_and_reused(tmp_path):
    path = tmp_path / "sub" / ".secret"
    make_auth(secret_path=path)
    first = path.read_text(encoding="utf-8")
    assert len(first) >= 32
    make_auth(secret_path=path)
    assert path.read_text(encoding="utf-8") == first


def test_session_secret_env_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("SESSION_SECRET", "x" * 40)
    a = make_auth(secret_path=tmp_path / ".s")
    assert not (tmp_path / ".s").exists() and a.verify(a.make_token())


def test_brute_force_lockout_and_recovery():
    clock = Clock()
    a = make_auth(clock=clock)
    for _ in range(auth.MAX_FAILS):
        assert a.retry_after("1.2.3.4") == 0
        a.record_failure("1.2.3.4")
    wait = a.retry_after("1.2.3.4")
    assert 0 < wait <= auth.WINDOW_SECONDS + 1
    assert a.retry_after("5.6.7.8") == 0                              # другой адрес пока можно
    clock.t += auth.WINDOW_SECONDS + 1
    assert a.retry_after("1.2.3.4") == 0                              # окно прошло


def test_global_lockout_stops_distributed_guessing():
    a = make_auth()
    for n in range(auth.MAX_FAILS_GLOBAL):
        a.record_failure(f"10.0.0.{n}")
    assert a.retry_after("99.99.99.99") > 0


def test_cookie_flags():
    a = make_auth()
    c = a.set_cookie("tok", secure=False)
    assert "HttpOnly" in c and "SameSite=Strict" in c and "Secure" not in c
    assert "Secure" in a.set_cookie("tok", secure=True)
    assert "Max-Age=0" in a.clear_cookie(False)


# --- настоящий HTTP с паролем -----------------------------------------------------------------------

@pytest.fixture
def server(tmp_path):
    path = str(tmp_path / "sec.db")
    Storage(path).close()
    authn = auth.Auth("s3cret", secret_path=tmp_path / ".s")
    srv = api.ThreadingHTTPServer(("127.0.0.1", 0), api.make_handler(api.Api(path), authn))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def call(url, data=None, headers=None):
    h = dict(headers or {})
    if data is not None:
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read()), r.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read()), e.headers


def login(base, password="s3cret"):
    code, data, headers = call(base + "/api/auth/login", {"password": password})
    cookie = (headers.get("Set-Cookie") or "").split(";")[0]
    return code, cookie, headers


def test_everything_except_health_and_auth_needs_login(server):
    assert call(server + "/api/health")[0] == 200
    assert call(server + "/api/auth/status")[1] == {"required": True, "authed": False}
    for path in ("/api/summary", "/api/cards?stack=inbox", "/api/skills", "/api/documents", "/api/analytics", "/api/auth/check"):
        code, data, _ = call(server + path)
        assert code == 401, path
    assert call(server + "/api/summary")[1].get("login") is True


def test_login_unlocks_and_sets_a_safe_cookie(server):
    code, cookie, headers = login(server)
    assert code == 200 and cookie.startswith("nexus_session=")
    flags = headers["Set-Cookie"]
    assert "HttpOnly" in flags and "SameSite=Strict" in flags
    assert call(server + "/api/summary", headers={"Cookie": cookie})[0] == 200
    assert call(server + "/api/auth/status", headers={"Cookie": cookie})[1]["authed"] is True
    assert call(server + "/api/auth/check", headers={"Cookie": cookie})[0] == 200
    assert call(server + "/api/summary", headers={"Cookie": "nexus_session=v1.9999999999.deadbeef"})[0] == 401


def test_wrong_password_and_lockout(server):
    for _ in range(auth.MAX_FAILS):
        assert login(server, "wrong")[0] == 401
    code, _, headers = login(server, "wrong")
    assert code == 429 and int(headers["Retry-After"]) > 0
    assert login(server)[0] == 429                                    # даже верный пароль во время блокировки не принимается


def test_logout_clears_cookie(server):
    code, data, headers = call(server + "/api/auth/logout", {})
    assert code == 200 and "Max-Age=0" in headers["Set-Cookie"]


def test_login_is_protected_from_foreign_origins(server):
    code, _, _ = call(server + "/api/auth/login", {"password": "s3cret"},
                      {"Origin": "https://evil.example"})
    assert code == 403


def test_writes_need_both_login_and_same_origin(server):
    _, cookie, _ = login(server)
    h = {"Cookie": cookie}
    assert call(server + "/api/skills/x/action", {"action": "run"}, {**h, "Origin": "https://evil.example"})[0] == 403
    assert call(server + "/api/skills/xx/action", {"action": "run"}, h)[0] == 404      # вошли: дошли до обычной логики
    assert call(server + "/api/skills/xx/action", {"action": "run"})[0] == 401


def test_api_sends_security_headers(server):
    _, _, headers = call(server + "/api/health")
    assert headers["X-Frame-Options"] == "DENY" and "default-src 'none'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store" and headers["Referrer-Policy"] == "no-referrer"


def test_server_refuses_to_listen_on_network_without_password(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setenv("API_HOST", "0.0.0.0")
    monkeypatch.delenv("ACCESS_PASSWORD", raising=False)
    assert api.main() == 2


def test_server_refuses_short_password(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setenv("ACCESS_PASSWORD", "short")
    monkeypatch.delenv("API_HOST", raising=False)
    assert api.main() == 2


def test_analytics_route_validates_days(tmp_path):
    path = str(tmp_path / "an.db")
    Storage(path).close()
    srv = api.Api(path)
    code, data = srv.route("GET", "/api/analytics", {"days": ["7"]}, None)
    assert code == 200 and data["days"] == 7 and len(data["timeline"]) == 7
    assert srv.route("GET", "/api/analytics", {"days": ["x"]}, None)[0] == 400


# --- резервные копии --------------------------------------------------------------------------------

def make_db(tmp_path, name="seen.db"):
    p = tmp_path / name
    st = Storage(str(p))
    st.meta_set("hello", "world")
    st.close()
    return p


def test_backup_is_a_consistent_copy(tmp_path):
    src = make_db(tmp_path)
    out = backup.backup_db(src, tmp_path / "b")
    assert out.name.startswith("seen-") and out.suffix == ".db"
    db = sqlite3.connect(out)
    assert db.execute("SELECT value FROM meta WHERE key = 'hello'").fetchone()[0] == "world"
    db.close()
    assert not list((tmp_path / "b").glob(".*tmp"))                  # временного файла не осталось


def test_backup_keeps_only_the_latest(tmp_path):
    src = make_db(tmp_path)
    base = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for n in range(5):
        backup.backup_db(src, tmp_path / "b", keep=3, now=base + timedelta(minutes=n))
    names = sorted(p.name for p in (tmp_path / "b").iterdir())
    assert names == ["seen-20261201-000200.db", "seen-20261201-000300.db", "seen-20261201-000400.db"]   # старые удалены


def test_backup_never_touches_other_files_and_source(tmp_path):
    src = make_db(tmp_path)
    dest = tmp_path / "b"
    dest.mkdir()
    (dest / "notes.txt").write_text("мои заметки", encoding="utf-8")
    before = src.read_bytes()
    backup.backup_db(src, dest, keep=1)
    assert (dest / "notes.txt").read_text(encoding="utf-8") == "мои заметки" and src.read_bytes() == before


def test_backup_of_missing_db_fails_cleanly(tmp_path):
    with pytest.raises(sqlite3.Error):
        backup.backup_db(tmp_path / "nope.db", tmp_path / "b")
    assert not list((tmp_path / "b").glob("*"))


def test_runner_makes_a_daily_backup_and_not_more(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BACKUP_EVERY_HOURS", 24)
    monkeypatch.setattr(config, "BACKUP_DIR", str(tmp_path / "bk"))
    st = Storage(str(tmp_path / "r.db"))
    clock = [datetime(2026, 12, 1, 12, tzinfo=timezone.utc)]
    r = run.Runner(object(), st, ask=lambda s, u: "", send=lambda *a, **k: True, sleep=lambda s: None, profile=None, now=lambda: clock[0])
    r.maybe_backup()
    r.maybe_backup()
    assert len(list((tmp_path / "bk").glob("seen-*.db"))) == 1
    clock[0] += timedelta(hours=25)
    r.maybe_backup()
    assert len(list((tmp_path / "bk").glob("seen-*.db"))) == 2
    st.close()


def test_runner_backup_failure_does_not_crash_or_spam(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BACKUP_EVERY_HOURS", 24)
    calls = []
    monkeypatch.setattr(backup, "backup_db", lambda *a, **k: calls.append(1) or (_ for _ in ()).throw(OSError("диск полон")))
    st = Storage(str(tmp_path / "r2.db"))
    r = run.Runner(object(), st, ask=lambda s, u: "", send=lambda *a, **k: True, sleep=lambda s: None, profile=None)
    r.maybe_backup()
    r.maybe_backup()
    assert len(calls) == 1                                            # после сбоя повтор не раньше чем через час
    st.close()


# --- сигнал «агент жив» ----------------------------------------------------------------------------

def test_heartbeat_is_written_and_throttled(tmp_path):
    st = Storage(str(tmp_path / "h.db"))
    clock = [datetime(2026, 12, 1, 12, tzinfo=timezone.utc)]
    r = run.Runner(object(), st, ask=lambda s, u: "", send=lambda *a, **k: True, sleep=lambda s: None, profile=None, now=lambda: clock[0])
    r._beat()
    first = st.meta_get("heartbeat")
    clock[0] += timedelta(seconds=5)
    r._beat()                                                         # слишком рано: не перезаписываем
    assert st.meta_get("heartbeat") == first == "2026-12-01T12:00:00+00:00"
    st.close()


def test_healthcheck_reads_heartbeat_age(tmp_path, monkeypatch):
    p = tmp_path / "hc.db"
    st = Storage(str(p))
    assert healthcheck.heartbeat_age(p) is None
    st.meta_set("heartbeat", datetime.now(timezone.utc).isoformat())
    assert healthcheck.heartbeat_age(p) < 5
    st.meta_set("heartbeat", (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat())
    assert healthcheck.heartbeat_age(p) > 3000
    st.close()
    monkeypatch.setattr(config, "DB_PATH", str(p))
    assert healthcheck.main() == 1                                    # час тишины: нездоров


def test_export_status_reports_agent_alive(tmp_path):
    import export_status
    p = tmp_path / "e.db"
    st = Storage(str(p))
    assert export_status.build_status(str(p))["agent_alive"] is False
    st.meta_set("heartbeat", datetime.now(timezone.utc).isoformat())
    assert export_status.build_status(str(p))["agent_alive"] is True
    st.close()
