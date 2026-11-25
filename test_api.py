"""API карточек: маршруты без сети и настоящий HTTP-сервер на свободном порту."""
import json
import threading
import urllib.error
import urllib.request

import pytest

import api
from storage import Storage
from test_cards import PLAN, add


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "api.db")
    st = Storage(path)
    a = add(st, 1)
    add(st, 2)
    add(st, 3, "fit_skip")
    st.close()
    return path, a


def test_summary_and_cards(db_path):
    path, a = db_path
    srv = api.Api(path)
    assert srv.route("GET", "/api/summary", {}, None)[1]["inbox"] == 2
    code, data = srv.route("GET", "/api/cards", {"stack": ["inbox"]}, None)
    assert code == 200 and len(data["cards"]) == 2
    card = data["cards"][1]
    assert card["state"] == "inbox" and card["report"]["summary"] == "s"
    assert card["source"]["url"] == "https://ex.com/1"


def test_swipe_flow_over_routes(db_path):
    path, a = db_path
    srv = api.Api(path)
    assert srv.route("POST", f"/api/cards/{a}/action", {}, {"action": "deep"}) == (200, {"id": a, "state": "deep"})
    assert srv.route("POST", f"/api/cards/{a}/action", {}, {"action": "deep"})[0] == 409     # уже в работе
    assert srv.route("GET", "/api/cards", {"stack": ["deep"]}, None)[1]["cards"][0]["state"] == "deep"
    assert srv.route("GET", "/api/cards", {"stack": ["inbox"]}, None)[1]["cards"][0]["id"] != a


def test_bad_requests(db_path):
    path, a = db_path
    srv = api.Api(path)
    assert srv.route("GET", "/api/cards", {"stack": ["nope"]}, None)[0] == 400
    assert srv.route("POST", f"/api/cards/{a}/action", {}, {"action": "boom"})[0] == 400
    assert srv.route("POST", f"/api/cards/{a}/action", {}, {})[0] == 400
    assert srv.route("POST", "/api/cards/999/action", {}, {"action": "deep"})[0] == 404
    assert srv.route("GET", "/api/cards/3", {}, None)[0] == 404          # fit_skip - это не карточка
    assert srv.route("GET", "/api/zzz", {}, None)[0] == 404


def test_plan_and_links_are_sanitised(db_path):
    path, a = db_path
    st = Storage(path)
    st.card_action(a, "deep")
    st.claim_deep_job()
    plan = dict(PLAN)
    st.finish_deep_job(a, json.dumps({"plan": plan["plan"], "sources": [
        {"id": 2, "kind": "hn_story", "title": "Acme", "url": "javascript:alert(1)"},
        {"id": 3, "kind": "hn_story", "title": "Ok", "url": "https://ok.example/x"}]}), ok=True)
    st.db.execute("UPDATE items SET url = 'javascript:alert(2)' WHERE id = 'i1'")
    st.db.commit()
    st.close()
    card = api.Api(path).route("GET", f"/api/cards/{a}", {}, None)[1]
    assert card["state"] == "deep_done" and card["plan"]["headline"].startswith("Продаём")
    assert [s["url"] for s in card["plan"]["sources"]] == ["", "https://ok.example/x"]
    assert card["source"]["url"] == ""


def test_failed_plan_exposes_error(db_path):
    path, a = db_path
    st = Storage(path)
    st.card_action(a, "deep")
    st.claim_deep_job()
    st.finish_deep_job(a, json.dumps({"error": "нейронка не ответила"}), ok=False)
    st.close()
    card = api.Api(path).route("GET", f"/api/cards/{a}", {}, None)[1]
    assert card["state"] == "deep_failed" and card["error"] == "нейронка не ответила" and card["plan"] is None


# --- настоящий HTTP -----------------------------------------------------------------------------

@pytest.fixture
def server(db_path):
    path, a = db_path
    srv = api.ThreadingHTTPServer(("127.0.0.1", 0), api.make_handler(api.Api(path)))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", a
    srv.shutdown()
    srv.server_close()


def call(url, data=None, headers=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_http_roundtrip(server):
    base, a = server
    assert call(base + "/api/health") == (200, {"ok": True})
    code, data = call(base + f"/api/cards/{a}/action", {"action": "archive"}, {"Content-Type": "application/json"})
    assert (code, data["state"]) == (200, "archived")
    assert call(base + "/api/summary")[1]["archive"] == 1


def test_http_rejects_foreign_origin_and_wrong_type(server):
    base, a = server
    url = base + f"/api/cards/{a}/action"
    assert call(url, {"action": "deep"}, {"Content-Type": "application/json", "Origin": "https://evil.example"})[0] == 403
    assert call(url, {"action": "deep"}, {"Content-Type": "text/plain"})[0] == 415
    assert call(base + "/api/summary")[1]["inbox"] == 2                    # ничего не изменилось


def test_http_accepts_origin_matching_forwarded_host(server):
    """За прокси Host подменён на адрес API, а страница живёт на другом: смотрим X-Forwarded-Host."""
    base, a = server
    h = {"Content-Type": "application/json", "Origin": "http://localhost:5173", "X-Forwarded-Host": "localhost:5173"}
    assert call(base + f"/api/cards/{a}/action", {"action": "archive"}, h)[0] == 200
