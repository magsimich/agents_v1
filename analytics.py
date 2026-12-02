"""Аналитика по настоящим данным из seen.db: воронка, источники, качество идей по вашим оценкам, расходы нейронки, скиллы.

Только чтение. Считается на лету: данных немного, а свежая картина важнее кэша.

Что значит «качество»: в Telegram под отчётом есть кнопки оценки. 👍 (up) и «взял в работу» (work) считаются удачей,
👎 (down) и «мимо» (miss) считаются промахом; берётся последнее нажатие по идее. Доля удач среди оценённых идей и есть
качество источника или уровня оценки агента 2.
"""
from datetime import datetime, timedelta, timezone

POSITIVE = ("up", "work")
NEGATIVE = ("down", "miss")
FIT_EDGES = ((0.0, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01))
MIN_RATED = 3          # меньше оценок - процентам верить нельзя
LABEL_NAMES = {"agent1": "Агент 1 · идеи", "agent2": "Агент 2 · подходит ли мне", "agent3": "Агент 3 · исследователь",
               "agent4": "Агент 4 · план запуска", "": "без метки"}


def _day(ts: str) -> str:
    return (ts or "")[:10]


def _rate(pos: int, rated: int):
    return round(pos / rated, 3) if rated >= MIN_RATED else None


def compute(storage, days: int = 30, now: datetime | None = None) -> dict:
    days = max(1, min(365, int(days)))
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).isoformat()
    db = storage.db
    fb = storage.latest_feedback()                       # idea_id -> up | down | work | miss

    def one(sql, *args):
        r = db.execute(sql, args).fetchone()
        return (r[0] or 0) if r else 0

    # ---------- идеи периода с источником и оценкой
    ideas = [dict(r) for r in db.execute(
        "SELECT i.id, i.status, i.fit, i.credibility, i.created_at, i.updated_at, i.swipe, it.source AS source "
        "FROM ideas i LEFT JOIN items it ON it.id = i.item_id WHERE i.created_at >= ?", (since,))]
    for i in ideas:
        i["fb"] = fb.get(i["id"])
    passed = [i for i in ideas if i["status"] in ("fit_ok", "report_ready", "reported")]
    reported = [i for i in ideas if i["status"] == "reported"]
    rated = [i for i in reported if i["fb"]]
    pos = [i for i in rated if i["fb"] in POSITIVE]
    neg = [i for i in rated if i["fb"] in NEGATIVE]

    funnel = [
        {"key": "items", "label": "Материалов собрано", "value": one("SELECT COUNT(*) FROM items WHERE fetched_at >= ?", since)},
        {"key": "ideas", "label": "Идей найдено (агент 1)", "value": len(ideas)},
        {"key": "fit", "label": "Подошли вам (агент 2)", "value": len(passed)},
        {"key": "reported", "label": "Дошли до отчёта (агент 3)", "value": len(reported)},
        {"key": "rated", "label": "Оценены вами", "value": len(rated)},
        {"key": "positive", "label": "Полезные (👍 или взял в работу)", "value": len(pos)},
    ]

    # ---------- по дням
    start = (now - timedelta(days=days - 1)).date()
    keys = [(start + timedelta(days=n)).isoformat() for n in range(days)]
    tl = {k: {"day": k, "items": 0, "ideas": 0, "reports": 0, "positive": 0, "negative": 0, "tokens": 0, "runs": 0} for k in keys}
    for r in db.execute("SELECT substr(fetched_at, 1, 10) AS d, COUNT(*) AS n FROM items WHERE fetched_at >= ? GROUP BY d", (since,)):
        if r["d"] in tl:
            tl[r["d"]]["items"] = r["n"]
    for i in ideas:
        if _day(i["created_at"]) in tl:
            tl[_day(i["created_at"])]["ideas"] += 1
        if i["status"] == "reported" and _day(i["updated_at"]) in tl:
            tl[_day(i["updated_at"])]["reports"] += 1
    for r in db.execute("SELECT idea_id, value, created_at FROM feedback WHERE id IN (SELECT MAX(id) FROM feedback GROUP BY idea_id) AND created_at >= ?", (since,)):
        d = _day(r["created_at"])
        if d in tl:
            tl[d]["positive" if r["value"] in POSITIVE else "negative"] += 1
    for r in db.execute("SELECT substr(ts, 1, 10) AS d, SUM(input_tokens + output_tokens) AS n FROM llm_usage WHERE ts >= ? GROUP BY d", (since,)):
        if r["d"] in tl:
            tl[r["d"]]["tokens"] = r["n"] or 0
    for r in db.execute("SELECT substr(created_at, 1, 10) AS d, COUNT(*) AS n FROM skill_runs WHERE created_at >= ? GROUP BY d", (since,)):
        if r["d"] in tl:
            tl[r["d"]]["runs"] = r["n"]

    # ---------- источники
    src_items = {r["source"]: r["n"] for r in db.execute(
        "SELECT source, COUNT(*) AS n FROM items WHERE fetched_at >= ? GROUP BY source", (since,))}
    by_src = {}
    for i in ideas:
        s = by_src.setdefault(i["source"] or "?", {"ideas": 0, "passed": 0, "reported": 0, "up": 0, "work": 0, "down": 0, "miss": 0})
        s["ideas"] += 1
        s["passed"] += i in passed
        s["reported"] += i["status"] == "reported"
        if i["fb"] and i["status"] == "reported":
            s[i["fb"]] += 1
    sources = []
    for name in sorted(set(by_src) | set(src_items)):
        s = by_src.get(name, {"ideas": 0, "passed": 0, "reported": 0, "up": 0, "work": 0, "down": 0, "miss": 0})
        n_pos, n_neg = s["up"] + s["work"], s["down"] + s["miss"]
        sources.append({"source": name, "items": src_items.get(name, 0), **s, "rated": n_pos + n_neg, "positive": n_pos,
                        "quality": _rate(n_pos, n_pos + n_neg)})
    sources.sort(key=lambda s: (-s["reported"], -s["ideas"], -s["items"]))

    # ---------- оценка агента 2 против ваших оценок
    buckets = []
    for lo, hi in FIT_EDGES:
        inb = [i for i in reported if i["fit"] is not None and lo <= i["fit"] < hi]
        r = [i for i in inb if i["fb"]]
        p = sum(1 for i in r if i["fb"] in POSITIVE)
        buckets.append({"label": f"{int(lo * 100)}–{min(100, int(hi * 100))}%", "reports": len(inb), "rated": len(r),
                        "positive": p, "negative": len(r) - p, "quality": _rate(p, len(r))})

    # ---------- расходы нейронки
    usage_rows = db.execute(
        "SELECT label, COUNT(*) AS calls, SUM(input_tokens) AS tin, SUM(output_tokens) AS tout, SUM(cached_tokens) AS tcached, "
        "SUM(est) AS est FROM llm_usage WHERE ts >= ? GROUP BY label ORDER BY tin + tout DESC", (since,)).fetchall()
    usage = [{"label": r["label"] or "", "name": LABEL_NAMES.get(r["label"] or "", (r["label"] or "").replace("skill:", "Скилл · ")),
              "calls": r["calls"], "input": r["tin"] or 0, "output": r["tout"] or 0, "cached": r["tcached"] or 0,
              "estimated": bool(r["est"])} for r in usage_rows]

    # ---------- скиллы
    skills = [{"skill": r["skill"], "runs": r["runs"], "done": r["done"] or 0, "failed": r["failed"] or 0,
               "docs": one("SELECT COUNT(*) FROM documents WHERE skill = ? AND created_at >= ?", r["skill"], since)}
              for r in db.execute("SELECT skill, COUNT(*) AS runs, SUM(status = 'done') AS done, SUM(status = 'failed') AS failed "
                                  "FROM skill_runs WHERE created_at >= ? GROUP BY skill ORDER BY runs DESC", (since,))]

    # ---------- карточки на сайте
    cards = storage.card_counts()
    swiped_left = sum(1 for i in reported if i["swipe"] in ("deep", "deep_running", "deep_done", "deep_failed"))
    swiped_right = sum(1 for i in reported if i["swipe"] == "archived")

    out = {
        "days": days, "generated_at": now.isoformat(),
        "totals": {"ideas": len(ideas), "reported": len(reported), "rated": len(rated), "positive": len(pos), "negative": len(neg),
                   "quality": _rate(len(pos), len(rated)), "tokens": sum(u["input"] + u["output"] for u in usage),
                   "unrated": len(reported) - len(rated)},
        "funnel": funnel, "timeline": list(tl.values()), "sources": sources, "fit_buckets": buckets, "usage": usage,
        "skills": skills, "cards": {**cards, "swiped_left": swiped_left, "swiped_right": swiped_right},
    }
    out["insights"] = insights(out, ideas, now)
    return out


def insights(a: dict, ideas: list, now: datetime) -> list:
    """Выводы простыми правилами: что работает, что нет и чего не хватает для точных цифр."""
    out = []
    t = a["totals"]
    skill_warnings = [{"level": "warn", "text": f"Скилл «{s['skill']}» чаще падает, чем работает ({s['failed']} из {s['runs']} запусков): проверьте его инструкцию и hosts."}
                      for s in a["skills"] if s["runs"] >= 3 and s["failed"] / s["runs"] > 0.5]
    if t["reported"] == 0:
        out.append({"level": "info", "text": f"За {a['days']} дн. отчётов не было: аналитика появится, когда агент 3 пришлёт первые отчёты."})
        return out + skill_warnings
    if t["rated"] < 10:
        out.append({"level": "info", "text": f"Оценено только {t['rated']} из {t['reported']} отчётов. Нажимайте 👍/👎 под отчётами в Telegram: "
                                             "после 10 оценок цифры качества станут надёжными."})
    elif t["quality"] is not None:
        lvl = "good" if t["quality"] >= 0.5 else "warn"
        out.append({"level": lvl, "text": f"Полезными вы назвали {t['positive']} из {t['rated']} оценённых отчётов ({round(t['quality'] * 100)}%)."})
    for s in a["sources"]:
        if s["quality"] is not None and s["rated"] >= 5 and s["quality"] < 0.2:
            out.append({"level": "warn", "text": f"Источник «{s['source']}»: полезных {s['positive']} из {s['rated']}. Его можно убрать из config.py или понизить."})
        elif s["quality"] is not None and s["quality"] >= 0.6:
            out.append({"level": "good", "text": f"Источник «{s['source']}» работает хорошо: полезных {s['positive']} из {s['rated']}."})
    pf = [i["fit"] for i in ideas if i["fb"] in POSITIVE and i["fit"] is not None]
    nf = [i["fit"] for i in ideas if i["fb"] in NEGATIVE and i["fit"] is not None]
    if len(pf) >= MIN_RATED and len(nf) >= MIN_RATED:
        mp, mn = sum(pf) / len(pf), sum(nf) / len(nf)
        if mp - mn >= 0.08:
            out.append({"level": "good", "text": f"Оценка агента 2 совпадает с вашей: у полезных идей она в среднем {round(mp * 100)}%, у отвергнутых {round(mn * 100)}%."})
        else:
            out.append({"level": "warn", "text": "Оценка агента 2 слабо связана с вашими оценками: уточните profile.md (регион, бюджет, навыки), чтобы он точнее подбирал идеи."})
    out.extend(skill_warnings)
    heavy = a["usage"][0] if a["usage"] else None
    total = a["totals"]["tokens"]
    if heavy and total and (heavy["input"] + heavy["output"]) / total > 0.6 and len(a["usage"]) > 1:
        out.append({"level": "info", "text": f"Больше всего токенов уходит на «{heavy['name']}»: {round((heavy['input'] + heavy['output']) / total * 100)}% расходов."})
    last = max((i["updated_at"] for i in ideas if i["status"] == "reported"), default=None)
    if last and (now - datetime.fromisoformat(last)).days >= 3:
        out.append({"level": "warn", "text": f"Последний отчёт был {(now - datetime.fromisoformat(last)).days} дн. назад: проверьте, что агент работает."})
    return out
