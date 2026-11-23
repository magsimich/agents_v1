"""Агент 2 «до ума»: облегчённая версия идеи под вас, решение по лучшей оценке, сводка, повторный анализ."""
import json
from datetime import datetime, timedelta, timezone

import pytest

import analyze
import collect
import config
import deep
import enrich
import fit
import reports
import run
from fit import has_adaptation
from models import Item
# фикстуры и помощники из test_stages
from test_stages import (  # noqa: F401
    PROFILE, HNSession, hn_story, idea_dict, idea_row, make_entries, make_runner, origin_item, post,
    report_json, routed_ask, storage, verdict_d, verdicts_json, world,
)

ADAPTED = "Сделать за выходные платный скрипт-шаблон для Django и продавать на тематических форумах"


# =========================================================================================
# Вердикт с облегчённой версией
# =========================================================================================


@pytest.mark.parametrize("text,expected", [
    (ADAPTED, True), ("нет", False), ("Нет.", False), ("  НЕТ  ", False), ("", False), (None, False),
    ("-", False), ("no", False), ("нет смысла, но можно попробовать", True),
])
def test_has_adaptation(text, expected):
    assert has_adaptation(text) is expected


def parse_one(**kw):
    parsed = fit.parse_verdicts(verdicts_json(verdict_d(**kw)), 1)
    return parsed[1] if 1 in parsed else None


def test_old_style_verdict_without_adaptation_still_parses():
    v = parse_one(fit_value=0.7)
    assert v.adapted == "" and v.adapted_fit is None and v.best_fit == 0.7


def test_best_fit_takes_the_better_of_idea_and_adaptation():
    assert parse_one(fit_value=0.3, adapted=ADAPTED, adapted_fit=0.7).best_fit == 0.7
    assert parse_one(fit_value=0.8, adapted=ADAPTED, adapted_fit=0.4).best_fit == 0.8


@pytest.mark.parametrize("adapted", ["нет", "Нет.", ""])
def test_adapted_fit_is_ignored_when_there_is_no_adaptation(adapted):
    """Нейронка не может «надуть» оценку, написав adapted_fit без самой облегчённой версии."""
    assert parse_one(fit_value=0.3, adapted=adapted, adapted_fit=0.9).best_fit == 0.3


def test_adaptation_text_without_a_score_does_not_change_the_fit():
    assert parse_one(fit_value=0.3, adapted=ADAPTED).best_fit == 0.3
    assert parse_one(fit_value=0.3, adapted=ADAPTED, adapted_fit=None).best_fit == 0.3


@pytest.mark.parametrize("patch", [
    {"adapted_fit": 1.5}, {"adapted_fit": -0.1}, {"adapted_fit": "высокая"},
    {"adapted": "Продавать через https://scam.example прямо сейчас"}, {"adapted": "Писать @scammer за схемой"},
    {"adapted": "<b>жирный</b> текст внутри версии"},
])
def test_invalid_adaptation_rejects_the_verdict(patch):
    assert parse_one(**({"adapted": ADAPTED, "adapted_fit": 0.6} | patch)) is None


def test_overlong_adaptation_is_trimmed():
    v = parse_one(adapted="слово " * 200, adapted_fit=0.6)
    assert len(v.adapted) <= 300 and v.adapted.endswith("…")


# =========================================================================================
# Решение «идти в глубокий анализ» по лучшей оценке
# =========================================================================================


def stage2_status(world, storage, **verdict):
    """Один проход этапов 1-2 (без глубокого анализа): итоговый статус идеи и сохранённая оценка."""
    world.items = [post(1)]

    def ask(system, user):
        if "personal business advisor" in system:
            return verdicts_json(verdict_d(**verdict))
        return routed_ask()(system, user)

    runner = make_runner(storage, ask, [])
    runner._stage3 = lambda res: None                       # глубокий анализ здесь не нужен
    runner.tick()
    row = storage.ideas_with_status("fit_ok", 5) + storage.ideas_with_status("fit_skip", 5)
    return row[0]["status"], row[0]["fit"]


def test_adapted_version_can_open_the_door_to_deep_analysis(world, storage):
    status, stored_fit = stage2_status(world, storage, fit_value=0.3, decision="deep", adapted=ADAPTED, adapted_fit=0.7)
    assert (status, stored_fit) == ("fit_ok", 0.7)


def test_skip_decision_still_wins_over_a_good_adaptation(world, storage):
    status, _ = stage2_status(world, storage, fit_value=0.3, decision="skip", adapted=ADAPTED, adapted_fit=0.9)
    assert status == "fit_skip"


def test_good_adapted_score_without_an_adaptation_does_not_pass(world, storage):
    status, stored_fit = stage2_status(world, storage, fit_value=0.3, decision="deep", adapted="нет", adapted_fit=0.9)
    assert (status, stored_fit) == ("fit_skip", 0.3)


def test_a_good_original_passes_even_if_the_adaptation_is_worse(world, storage):
    status, stored_fit = stage2_status(world, storage, fit_value=0.8, decision="deep", adapted=ADAPTED, adapted_fit=0.4)
    assert (status, stored_fit) == ("fit_ok", 0.8)


def test_weak_adaptation_below_the_threshold_does_not_pass(world, storage):
    status, _ = stage2_status(world, storage, fit_value=0.3, decision="deep", adapted=ADAPTED, adapted_fit=0.40)
    assert status == "fit_skip"


# =========================================================================================
# Промпты и агент 3 работают с облегчённой версией
# =========================================================================================


def test_fit_prompt_asks_for_a_concrete_adaptation_and_forbids_inflating_it():
    from agent.prompts_stages import FIT_FORMAT, FIT_SYSTEM
    lowered = FIT_SYSTEM.lower()
    assert "scaled-down" in lowered and "adapted_fit" in lowered and "do not inflate" in lowered
    assert "payouts matter" in lowered and "never claim" in lowered and "at most 0.1" in lowered   # сомнение в выплатах не приговор
    assert "(уверен)" in FIT_SYSTEM and "(проверьте)" in FIT_SYSTEM
    assert "hardware" in lowered and "mac" in lowered                           # нужное железо, аккаунты, лицензии
    assert '"adapted"' in FIT_FORMAT and '"adapted_fit"' in FIT_FORMAT
    assert "adapted 250" in FIT_SYSTEM and 250 <= 300                           # лимит в промпте не больше лимита схемы


def test_plan_and_report_prompts_know_about_the_adapted_version():
    from agent.prompts_stages import DEEP_SYSTEM, PLAN_SYSTEM
    assert "<adapted>" in PLAN_SYSTEM and "ADAPTED version" in DEEP_SYSTEM


def test_adapted_version_reaches_the_search_plan_and_the_report(monkeypatch):
    monkeypatch.setattr(enrich, "fetch_fulltext", lambda s, url, n: "")
    calls = []
    verdict = verdict_d(fit_value=0.3, adapted=ADAPTED, adapted_fit=0.7)
    deep.research(HNSession(stories=[hn_story(11)]), origin_item(), idea_row(), verdict, PROFILE, ask=routed_ask(calls))
    plan_user = next(u for s, u in calls if "plan web research" in s)
    synth_user = next(u for s, u in calls if "deep-dive report" in s)
    assert f"<adapted>{ADAPTED}</adapted>" in plan_user
    assert f'<adapted fit="0.70">{ADAPTED}</adapted>' in synth_user


def test_old_verdict_without_adaptation_adds_no_adapted_tags(monkeypatch):
    monkeypatch.setattr(enrich, "fetch_fulltext", lambda s, url, n: "")
    calls = []
    deep.research(HNSession(), origin_item(), idea_row(), verdict_d(), PROFILE, ask=routed_ask(calls))
    assert all("<adapted" not in user for _, user in calls)


def test_stored_verdict_with_no_adaptation_answer_adds_no_adapted_tags(monkeypatch):
    monkeypatch.setattr(enrich, "fetch_fulltext", lambda s, url, n: "")
    calls = []
    deep.research(HNSession(), origin_item(), idea_row(), verdict_d(adapted="нет", adapted_fit=0.0), PROFILE,
                  ask=routed_ask(calls))
    assert all("<adapted" not in user for _, user in calls)


# =========================================================================================
# Сообщения
# =========================================================================================


def stored_report():
    return {"report": json.loads(report_json())["report"],
            "sources": [{"id": 1, "kind": "origin", "title": "T", "url": "https://origin.example/post"}]}


def test_report_header_shows_both_scores_and_what_to_do():
    v = verdict_d(fit_value=0.25, adapted=ADAPTED, adapted_fit=0.7)
    text = reports.format_report(origin_item(), idea_row(), v, stored_report())
    assert "идея как есть 25%, облегчённая версия 70%" in text
    assert f"<b>Что делать вам:</b> {ADAPTED}" in text


def test_report_without_adaptation_keeps_the_old_header():
    text = reports.format_report(origin_item(), idea_row(), verdict_d(fit_value=0.82), stored_report())
    assert "Подходит вам на 82%" in text and "Что делать вам" not in text


def test_fit_only_message_shows_the_adaptation():
    v = verdict_d(fit_value=0.5, adapted=ADAPTED, adapted_fit=0.62)
    text = reports.format_fit_only(origin_item(), idea_row(), v, note="Глубокий анализ не удался")
    assert "облегчённая версия 62%" in text and ADAPTED in text


def test_adaptation_text_is_escaped_in_messages():
    v = verdict_d(adapted="<script>alert(1)</script> x" + "y" * 20, adapted_fit=0.7)   # в обход схемы, из базы
    text = reports.format_report(origin_item(), idea_row(), v, stored_report())
    assert "<script>" not in text and "&lt;script&gt;" in text


def skipped_row(n, fit_value, why="Не хватает времени", adapted=None):
    v = verdict_d(fit_value=fit_value, decision="skip", why=why, **({"adapted": adapted, "adapted_fit": 0.4} if adapted else {}))
    return {"niche": f"Ниша {n}", "fit": fit_value, "verdict": json.dumps(v)}


def test_digest_lists_the_best_skipped_ideas_and_how_to_get_more():
    text = reports.format_digest(7, [skipped_row(1, 0.55, adapted=ADAPTED), skipped_row(2, 0.4)])
    assert "оценено идей 7, ни одна не прошла" in text
    assert "<b>Ниша 1</b>: 55%" in text and f"Облегчённая версия: {ADAPTED}" in text and "<b>Ниша 2</b>: 40%" in text
    assert f"MIN_FIT в config.py (сейчас {config.MIN_FIT})" in text and "profile.md" in text


def test_digest_is_escaped_and_fits_telegram():
    rows = [skipped_row(n, 0.5, why="почему " * 50, adapted=ADAPTED * 2) for n in range(30)]
    rows[0]["niche"] = "<b>Опасная</b> ниша"
    text = reports.format_digest(30, rows)
    assert len(text) <= 4000 and "&lt;b&gt;Опасная" in text
    assert text.count("<b>") == text.count("</b>")


def test_digest_survives_rows_without_a_saved_verdict():
    assert "Ниша" in reports.format_digest(1, [{"niche": "Ниша", "fit": None, "verdict": None}])


# =========================================================================================
# Сводка в цикле
# =========================================================================================


def evaluated_idea(storage, n, status, fit_value, adapted=None):
    storage.add_new([post(100 + n, f"Post {n}")])
    item = storage.unsent()[-1]
    storage.mark_sent([item.id])
    storage.add_idea(item.id, idea_dict(niche=f"Ниша {n}"))
    row = [r for r in storage.ideas_with_status("new", 50) if r["item_id"] == item.id][0]
    v = verdict_d(fit_value=fit_value, decision="skip", **({"adapted": adapted, "adapted_fit": 0.4} if adapted else {}))
    storage.update_idea(row["id"], status=status, fit=fit_value, verdict=json.dumps(v))


def digest_runner(storage, sent, ok=True):
    def send(text):
        sent.append(text)
        return ok

    return run.Runner(object(), storage, ask=None, send=send, sleep=lambda s: None, profile=PROFILE)


def overdue(storage, hours=25):
    storage.meta_set("last_digest", (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat())


def test_first_run_only_starts_the_digest_clock(storage):
    sent = []
    evaluated_idea(storage, 1, "fit_skip", 0.4)
    digest_runner(storage, sent)._digest(run.TickResult())
    assert sent == [] and storage.meta_get("last_digest") is not None


def test_nothing_is_sent_before_the_period_is_over(storage):
    sent = []
    evaluated_idea(storage, 1, "fit_skip", 0.4)
    overdue(storage, hours=3)
    digest_runner(storage, sent)._digest(run.TickResult())
    assert sent == []


def test_digest_is_sent_when_ideas_were_evaluated_but_none_passed(storage):
    sent = []
    for n, f in enumerate((0.2, 0.55, 0.4, 0.35, 0.1)):
        evaluated_idea(storage, n, "fit_skip", f, adapted=ADAPTED if n == 1 else None)
    overdue(storage)
    runner = digest_runner(storage, sent)
    runner._digest(run.TickResult())
    assert len(sent) == 1 and "оценено идей 5" in sent[0]
    assert sent[0].index("Ниша 1") < sent[0].index("Ниша 2") < sent[0].index("Ниша 3")     # лучшие по оценке, не больше 3
    assert "Ниша 0" not in sent[0] and "Ниша 4" not in sent[0]
    runner._digest(run.TickResult())
    assert len(sent) == 1                                                                 # повторно в тот же период не шлём


def test_no_digest_when_a_report_already_came(storage):
    sent = []
    evaluated_idea(storage, 1, "fit_skip", 0.4)
    evaluated_idea(storage, 2, "reported", 0.8)
    overdue(storage)
    digest_runner(storage, sent)._digest(run.TickResult())
    assert sent == []
    last = datetime.fromisoformat(storage.meta_get("last_digest"))
    assert datetime.now(timezone.utc) - last < timedelta(minutes=1)                       # период начался заново


def test_no_digest_when_nothing_was_evaluated(storage):
    sent = []
    overdue(storage)
    digest_runner(storage, sent)._digest(run.TickResult())
    assert sent == []


def test_failed_digest_send_is_retried_next_cycle(storage):
    sent = []
    evaluated_idea(storage, 1, "fit_skip", 0.4)
    overdue(storage)
    runner = digest_runner(storage, sent, ok=False)
    before = storage.meta_get("last_digest")
    runner._digest(run.TickResult())
    assert storage.meta_get("last_digest") == before                 # не сдвинули: повторим
    runner.send = lambda text: sent.append(text) or True
    runner._digest(run.TickResult())
    assert len(sent) == 2 and storage.meta_get("last_digest") != before


def test_digest_can_be_turned_off(storage, monkeypatch):
    monkeypatch.setattr(config, "DIGEST_HOURS", 0)
    sent = []
    evaluated_idea(storage, 1, "fit_skip", 0.4)
    digest_runner(storage, sent)._digest(run.TickResult())
    assert sent == [] and storage.meta_get("last_digest") is None


def test_digest_runs_inside_the_cycle_only_with_a_profile(world, storage):
    world.items = []
    evaluated_idea(storage, 1, "fit_skip", 0.4)
    overdue(storage)
    sent = []
    run.Runner(object(), storage, ask=routed_ask(), send=lambda t: sent.append(t) or True,
               sleep=lambda s: None, profile=None).tick()
    assert sent == []                                              # без профиля этапов 2-3 нет и сводки тоже
    run.Runner(object(), storage, ask=routed_ask(), send=lambda t: sent.append(t) or True,
               sleep=lambda s: None, profile=PROFILE).tick()
    assert len(sent) == 1 and "Итоги за сутки" in sent[0]


# =========================================================================================
# Хранилище: сводка и повторный анализ
# =========================================================================================


def test_meta_roundtrip_and_persistence(tmp_path):
    from storage import Storage
    path = str(tmp_path / "m.db")
    st = Storage(path)
    assert st.meta_get("k") is None
    st.meta_set("k", "v1")
    st.meta_set("k", "v2")
    st.close()
    assert Storage(path).meta_get("k") == "v2"


def test_ideas_created_since_are_sorted_by_fit(storage):
    evaluated_idea(storage, 1, "fit_skip", 0.3)
    evaluated_idea(storage, 2, "fit_skip", 0.6)
    since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    assert [r["niche"] for r in storage.ideas_created_since(since)] == ["Ниша 2", "Ниша 1"]
    assert storage.ideas_created_since((datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()) == []


def test_requeue_recent_returns_only_recent_items_without_ideas(storage):
    storage.add_new([post(1, "fresh"), post(2, "has idea"), post(3, "old")])
    for item in storage.unsent():
        storage.mark_sent([item.id])
    items = {i.title: i for i in [storage.get_item(x["id"]) for x in
                                  storage.db.execute("SELECT id FROM items").fetchall()]}
    storage.add_idea(items["has idea"].id, idea_dict())
    storage.db.execute("UPDATE items SET fetched_at = ? WHERE title = 'old'",
                       ((datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),))
    storage.db.commit()
    assert storage.requeue_recent(72) == 1
    assert [i.title for i in storage.unsent()] == ["fresh"]


def test_reanalyze_flag_requeues_items_before_the_first_cycle(tmp_path, monkeypatch):
    from storage import Storage
    db_path = str(tmp_path / "main.db")
    st = Storage(db_path)
    st.add_new([post(1, "already seen")])
    st.mark_sent([st.unsent()[0].id])
    st.close()

    monkeypatch.setattr(config, "DB_PATH", db_path)
    monkeypatch.setattr(config, "LOG_FILE", "")
    monkeypatch.setattr(run, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(collect, "make_session", lambda: object())
    monkeypatch.setattr(collect, "gather", lambda *a, **k: [])
    seen = []
    monkeypatch.setattr(run.analyze, "analyze",
                        lambda items, ask=None, **kw: seen.append([i.title for i in items]) or analyze.Analysis(processed=list(items)))
    assert run.main(["--once", "--reanalyze", "72"]) == 0
    assert seen == [["already seen"]]
    seen.clear()
    assert run.main(["--once"]) == 0 and seen == []                   # без флага старое заново не анализируется


# =========================================================================================
# Выплаты: как человек получит деньги в своей стране
# =========================================================================================

PAYOUT = "Самозанятость и выплаты через зарубежную платформу (проверьте)"


def test_payout_field_is_optional_and_defaults_to_empty():
    assert parse_one().payout == ""


def test_payout_is_parsed_trimmed_and_checked():
    assert parse_one(payout=PAYOUT).payout == PAYOUT
    assert len(parse_one(payout="слово " * 200).payout) <= 250
    for bad in ("Платить на https://scam.example", "Писать @scammer", "<b>жирный</b> текст"):
        assert parse_one(payout=bad) is None


def test_prompt_states_the_payout_limit_and_the_format_asks_for_it():
    from agent.prompts_stages import DEEP_SYSTEM, FIT_FORMAT, FIT_SYSTEM
    assert '"payout"' in FIT_FORMAT and "payout 200" in FIT_SYSTEM and 200 <= 250
    assert "must be verified" in DEEP_SYSTEM


def test_payout_goes_to_the_report_and_to_the_fit_summary():
    v = verdict_d(payout=PAYOUT)
    assert f"<b>Выплаты:</b> {PAYOUT}" in reports.format_report(origin_item(), idea_row(), v, stored_report())
    assert f"<b>Выплаты:</b> {PAYOUT}" in reports.format_fit_only(origin_item(), idea_row(), v)
    assert "Выплаты" not in reports.format_report(origin_item(), idea_row(), verdict_d(), stored_report())


def test_payout_text_is_escaped_in_messages():
    v = verdict_d(payout="<script>x</script> плати сюда")
    assert "<script>" not in reports.format_fit_only(origin_item(), idea_row(), v)


def test_payout_reaches_the_report_prompt(monkeypatch):
    monkeypatch.setattr(enrich, "fetch_fulltext", lambda s, url, n: "")
    calls = []
    deep.research(HNSession(), origin_item(), idea_row(), verdict_d(payout=PAYOUT), PROFILE, ask=routed_ask(calls))
    assert f"<payout>{PAYOUT}</payout>" in next(u for s, u in calls if "deep-dive report" in s)
    calls.clear()
    deep.research(HNSession(), origin_item(), idea_row(), verdict_d(), PROFILE, ask=routed_ask(calls))
    assert all("<payout>" not in u for _, u in calls)


# =========================================================================================
# Калибровка: воронка не должна резать слишком строго
# =========================================================================================


def test_thresholds_are_permissive_enough_for_a_screening_step():
    """Ложный отсев необратим и невиден, лишний глубокий анализ стоит одного отчёта: порог мягкий."""
    assert config.MIN_FIT <= 0.5 and config.FUNNEL_MIN_CREDIBILITY <= 0.4
    assert config.FUNNEL_MIN_CREDIBILITY < config.MIN_CREDIBILITY      # в воронке порог ниже, чем при рассылке сразу


def test_fit_prompt_is_calibrated_to_the_code_threshold():
    from agent.prompts_stages import FIT_SYSTEM
    lowered = FIT_SYSTEM.lower()
    assert f"at least {config.MIN_FIT}" in FIT_SYSTEM                      # промпт и код говорят об одном пороге
    assert "be strict" not in lowered                                      # прежнее «будь строг» убрано
    assert "clear blockers" in lowered and "worth verifying" in lowered
    assert "no workable way to get paid" in lowered                        # жёстко только если выплат нет совсем
    assert "12 weeks" in FIT_SYSTEM and "4 months" in FIT_SYSTEM
    assert "below 0.45" in FIT_SYSTEM and 0.45 == config.MIN_FIT


def test_exactly_the_threshold_passes(world, storage):
    status, _ = stage2_status(world, storage, fit_value=config.MIN_FIT, decision="deep")
    assert status == "fit_ok"


def test_plausible_adapted_version_just_above_the_threshold_goes_deep(world, storage):
    """Реальный случай: облегчённая версия получила 0.55 при пороге 0.6 и была отсеяна; теперь идёт дальше."""
    status, stored = stage2_status(world, storage, fit_value=0.2, decision="deep", adapted=ADAPTED, adapted_fit=0.55)
    assert (status, stored) == ("fit_ok", 0.55)


def idea_json(post, cred):
    return {"post": post, "niche": "Нишевый SaaS", "method": "Продают подписку на сервис аналитики",
            "income": "$5k MRR", "credibility": cred, "takeaway": "Выбрать узкую нишу и продавать подписку"}


def stage1_ask(cred, seen=None):
    def ask(system, user):
        if seen is not None:
            seen.append((system, user))
        if "personal business advisor" in system:
            return verdicts_json(verdict_d(fit_value=0.3, decision="skip"))
        return json.dumps({"ideas": [idea_json(1, cred)]})
    return ask


def test_funnel_queues_ideas_that_the_old_threshold_would_have_dropped(world, storage):
    world.items = [post(1)]
    res = make_runner(storage, stage1_ask(0.42), []).tick()                # 0.4 <= 0.42 < 0.5
    assert res.ideas == 1 and res.queued == 1 and storage.idea_counts() == {"fit_skip": 1}


def test_without_a_profile_the_old_stricter_threshold_still_applies(world, storage):
    world.items = [post(1)]
    sent = []
    res = make_runner(storage, stage1_ask(0.42), sent, profile=None).tick()
    assert res.ideas == 1 and res.sent == 0 and sent == []                 # 0.42 < MIN_CREDIBILITY: не рассылаем


def test_ideas_below_the_funnel_threshold_are_still_dropped(world, storage):
    world.items = [post(1)]
    res = make_runner(storage, stage1_ask(0.3), []).tick()
    assert res.queued == 0 and storage.idea_counts() == {}


def test_solo_hint_is_sent_to_agent_1_only_in_the_funnel(world, storage, monkeypatch):
    from agent.prompts import SOLO_HINT
    world.items = [post(1)]
    seen = []
    make_runner(storage, stage1_ask(0.8, seen), [], profile=PROFILE).tick()
    stage1_users = [u for s, u in seen if "personal business advisor" not in s and "plan web research" not in s
                    and "deep-dive report" not in s]
    assert stage1_users and all(SOLO_HINT in u for u in stage1_users)
    assert PROFILE not in "".join(stage1_users)                            # профиль агенту 1 не раскрывается

    seen.clear()
    storage2 = type(storage)(":memory:")
    world.items = [post(2)]
    make_runner(storage2, stage1_ask(0.8, seen), [], profile=None).tick()
    assert all(SOLO_HINT not in u for _, u in seen)                         # без воронки подсказки нет
    storage2.close()


def test_solo_hint_can_be_turned_off(world, storage, monkeypatch):
    from agent.prompts import SOLO_HINT
    monkeypatch.setattr(config, "FUNNEL_PREFER_SOLO", False)
    world.items = [post(1)]
    seen = []
    make_runner(storage, stage1_ask(0.8, seen), [], profile=PROFILE).tick()
    assert all(SOLO_HINT not in u for _, u in seen)


def test_analyze_adds_the_hint_only_when_asked():
    from agent.prompts import SOLO_HINT
    calls = []
    analyze.analyze([post(1)], ask=lambda s, u: calls.append(u) or '{"ideas": []}')
    analyze.analyze([post(1)], ask=lambda s, u: calls.append(u) or '{"ideas": []}', solo=True)
    assert SOLO_HINT not in calls[0] and SOLO_HINT in calls[1]
