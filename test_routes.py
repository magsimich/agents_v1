"""Схема связей между этапами воронки: проверка данных, хранение и реальное влияние на цикл run.py."""
import json
import urllib.error

import pytest

import config
import fit
import routes
import run
from storage import Storage
from test_stages import make_runner, post, routed_ask, storage, verdict_d, verdicts_json, world  # noqa: F401 - фикстуры


def test_default_chain_and_validation():
    r = routes.Routes()
    assert r.has("collector", "analyst") and r.has("fit", "researcher") and not r.has("analyst", "courier")
    assert routes.validate([["collector", "analyst"], ("analyst", "courier"), ["collector", "analyst"]]) == (
        ("collector", "analyst"), ("analyst", "courier"))                     # дубликаты схлопываются
    assert routes.validate([{"from": "fit", "to": "courier"}]) == (("fit", "courier"),)
    assert routes.validate([]) == ()


@pytest.mark.parametrize("bad", [
    "analyst->fit", None, [["fit", "analyst"]], [["courier", "collector"]], [["analyst", "analyst"]], [["analyst", "boss"]],
    [["collector", "fit"]], [["analyst"]], [[1, 2]], [["analyst", "fit", "x"]], [["collector", "analyst"]] * 20,
])
def test_validation_rejects_nonsense(bad):
    with pytest.raises(ValueError):
        routes.validate(bad)


def test_save_load_reset_and_corrupted_meta(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    assert routes.load(db).custom is False
    saved = routes.save(db, [["collector", "analyst"], ["analyst", "courier"]])
    again = routes.load(db)
    assert again.edges == saved.edges and again.custom and not again.has("analyst", "fit")
    db.meta_set(routes.META_KEY, "{мусор")
    assert routes.load(db).edges == routes.Routes().edges                       # повреждённая запись = стандартная схема
    db.meta_set(routes.META_KEY, json.dumps([["courier", "collector"]]))
    assert routes.load(db).custom is False
    routes.save(db, [])
    assert routes.load(db).edges == frozenset() and routes.reset(db).custom is False and routes.load(db).custom is False
    db.close()


def test_bypass_verdict_is_marked_and_not_shown_as_a_score():
    v = fit.bypass_verdict()
    assert v["bypassed"] and v["decision"] == "deep" and "пропущена" in v["why"]
    import reports
    assert "пропущена" in reports._fit_line(v, {"credibility": 0.7}) and "0%" not in reports._fit_line(v, {"credibility": 0.7}).split("·")[0]


# --- влияние схемы на настоящий цикл ------------------------------------------------------------------------

def set_routes(storage, *links):
    routes.save(storage, [list(x) for x in links])


CHAIN = [("collector", "analyst"), ("analyst", "fit"), ("fit", "researcher"), ("researcher", "courier")]


def test_default_scheme_does_not_change_the_pipeline(world, storage):
    world.items = [post(1)]
    sent = []
    res = make_runner(storage, routed_ask(), sent).tick()
    assert res.reports == 1 and "глубокий анализ" in sent[0]


def test_removing_collector_link_stops_agent_one_and_materials_wait(world, storage):
    world.items = [post(1)]
    set_routes(storage, *CHAIN[1:])
    sent, calls = [], []
    res = make_runner(storage, lambda s, u: calls.append(s) or routed_ask()(s, u), sent).tick()
    assert calls == [] and res.analysed == 0 and sent == [] and len(storage.unsent()) == 1       # ждут, не потеряны
    set_routes(storage, *CHAIN)                                                                   # связь вернули
    assert make_runner(storage, routed_ask(), sent).tick().reports == 1


def test_without_agent_two_ideas_go_straight_to_deep_analysis(world, storage):
    world.items = [post(1)]
    set_routes(storage, ("collector", "analyst"), ("analyst", "researcher"), ("researcher", "courier"))
    sent, calls = [], []
    res = make_runner(storage, lambda s, u: calls.append(s) or routed_ask()(s, u), sent).tick()
    assert not any("personal business advisor" in c for c in calls)                              # агент 2 не вызывался
    assert res.reports == 1 and storage.idea_counts() == {"reported": 1}
    assert "пропущена" in sent[0] and "Подходит вам на" not in sent[0]                            # без выдуманных процентов
    row = storage.ideas_with_status("reported")[0]
    assert json.loads(row["verdict"])["bypassed"] is True


def test_without_agent_two_and_three_ideas_wait_until_a_link_appears(world, storage):
    world.items = [post(1)]
    set_routes(storage, ("collector", "analyst"))
    sent = []
    res = make_runner(storage, routed_ask(), sent).tick()
    assert res.queued == 1 and sent == [] and storage.idea_counts() == {"new": 1}
    set_routes(storage, *CHAIN)
    assert make_runner(storage, routed_ask(), sent).tick().reports == 1


def test_agent_one_to_courier_sends_the_raw_idea_immediately(world, storage):
    world.items = [post(1)]
    set_routes(storage, ("collector", "analyst"), ("analyst", "courier"))
    sent = []
    res = make_runner(storage, routed_ask(), sent).tick()
    assert res.sent == 1 and "Нишевый SaaS" in sent[0] and "глубокий анализ" not in sent[0]


def test_agent_two_to_courier_sends_the_fit_assessment_without_deep_analysis(world, storage):
    world.items = [post(1)]
    set_routes(storage, ("collector", "analyst"), ("analyst", "fit"), ("fit", "courier"))
    sent, calls = [], []
    res = make_runner(storage, lambda s, u: calls.append(s) or routed_ask()(s, u), sent).tick()
    assert res.fit_ok == 1 and res.reports == 0 and len(sent) == 1 and "Подходит вам" in sent[0]
    assert not any("deep-dive report" in c for c in calls)                                       # агент 3 не запускался
    assert storage.idea_counts() == {"fit_ok": 1}                                                # ждёт связи fit -> researcher


def test_fit_ok_ideas_are_not_deep_analysed_unless_fit_feeds_agent_three(world, storage):
    """analyst -> researcher включён, но fit -> researcher нет: идея, уже оценённая агентом 2, не уходит в глубокий анализ."""
    storage.add_new([post(1)])
    item = storage.unsent()[0]
    storage.add_idea(item.id, {"niche": "N", "method": "m", "income": "i", "credibility": 0.8, "takeaway": "t"},
                     status="fit_ok", verdict=json.dumps(verdict_d(), ensure_ascii=False))
    set_routes(storage, ("collector", "analyst"), ("analyst", "fit"), ("analyst", "researcher"), ("researcher", "courier"))
    r = make_runner(storage, routed_ask(), [])
    r.tick()
    assert storage.idea_counts() == {"fit_ok": 1}


def test_without_courier_link_the_report_stays_on_the_site_only(world, storage):
    world.items = [post(1)]
    set_routes(storage, *CHAIN[:3])
    sent = []
    res = make_runner(storage, routed_ask(), sent).tick()
    assert sent == [] and res.reports == 1 and storage.idea_counts() == {"reported": 1}           # карточка на сайте есть


def test_scheme_changes_apply_on_the_next_tick_without_restart(world, storage):
    world.items = [post(1)]
    runner = make_runner(storage, routed_ask(), [])
    set_routes(storage, ("collector", "analyst"))
    runner.tick()
    assert storage.idea_counts() == {"new": 1}
    set_routes(storage, *CHAIN)
    runner.tick()
    assert storage.idea_counts() == {"reported": 1} and runner.routes.custom


def test_corrupted_scheme_falls_back_to_the_standard_chain(world, storage):
    world.items = [post(1)]
    storage.meta_set(routes.META_KEY, "[[[ мусор")
    sent = []
    assert make_runner(storage, routed_ask(), sent).tick().reports == 1


def test_without_a_profile_the_scheme_only_gates_agent_one(world, storage):
    world.items = [post(1)]
    set_routes(storage, ("collector", "analyst"))
    sent = []
    res = make_runner(storage, routed_ask(), sent, profile=None).tick()
    assert res.sent == 1                                                                           # как раньше: идея сразу в Telegram


# --- API схемы связей ---------------------------------------------------------------------------------------------

def test_api_get_set_validate_and_reset(tmp_path):
    import api

    path = str(tmp_path / "api.db")
    Storage(path).close()
    srv = api.Api(path)
    code, data = srv.route("GET", "/api/pipeline", {}, None)
    assert code == 200 and data["custom"] is False and data["links"] == [list(e) for e in routes.DEFAULT]
    assert ["analyst", "courier"] in data["allowed"]

    code, data = srv.route("POST", "/api/pipeline", {}, {"links": [["collector", "analyst"], ["analyst", "courier"]]})
    assert code == 200 and data["custom"] is True and data["links"] == [["collector", "analyst"], ["analyst", "courier"]]
    assert srv.route("GET", "/api/pipeline", {}, None)[1]["links"] == data["links"]                  # сохранилось

    for bad in ({"links": [["courier", "collector"]]}, {"links": "x"}, {}, {"links": [["a", "b"]]}):
        code, err = srv.route("POST", "/api/pipeline", {}, bad)
        assert code == 400 and "error" in err
    assert srv.route("GET", "/api/pipeline", {}, None)[1]["links"] == data["links"]                  # неверное ничего не испортило

    code, data = srv.route("POST", "/api/pipeline", {}, {"reset": True})
    assert code == 200 and data["custom"] is False and data["links"] == [list(e) for e in routes.DEFAULT]


def test_api_pipeline_over_http_requires_same_origin_for_changes(tmp_path):
    import threading
    import urllib.request

    import api

    path = str(tmp_path / "http.db")
    Storage(path).close()
    from http.server import ThreadingHTTPServer
    server = ThreadingHTTPServer(("127.0.0.1", 0), api.make_handler(api.Api(path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        assert json.loads(urllib.request.urlopen(base + "/api/pipeline", timeout=5).read())["custom"] is False
        req = urllib.request.Request(base + "/api/pipeline", data=json.dumps({"links": []}).encode(),
                                     headers={"Content-Type": "application/json", "Origin": "http://evil.example"}, method="POST")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req, timeout=5)
        assert exc.value.code == 403                                                              # чужой сайт схему менять не может
    finally:
        server.shutdown()
        server.server_close()
