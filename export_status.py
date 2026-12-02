"""Выгружает живое состояние агентов в status.json — его читает интерфейс на Unity.

Базу открываем только на чтение, поэтому работающий `python run.py` не мешает и не блокируется.

    python export_status.py              # один раз
    python export_status.py --watch 3    # каждые 3 секунды
"""
import argparse
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.getenv("DB_PATH") or os.path.join(HERE, "seen.db")
DEFAULT_OUT = os.getenv("STATUS_OUT") or os.path.join(HERE, "dashboard", "public", "status.json")  # его раздаёт Vite

# Агент считается «в работе», если его последнее действие было не раньше этого (секунд).
ACTIVE_WINDOW = {"collector": 360, "analyst": 240, "fit": 240, "researcher": 600, "courier": 240}


def _age(iso):
    """Сколько секунд назад было событие; None, если событий не было."""
    if not iso:
        return None
    try:
        t = datetime.fromisoformat(iso)
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return max(0.0, (datetime.now(timezone.utc) - t).total_seconds())


def _one(db, sql, args=()):
    r = db.execute(sql, args).fetchone()
    return r[0] if r else None


def build_status(db_path: str = DEFAULT_DB) -> dict:
    """Собирает снимок состояния. Если базы нет, возвращает пустой снимок (интерфейс покажет демо)."""
    now = datetime.now(timezone.utc).isoformat()
    if not os.path.exists(db_path):
        return {"version": 1, "generated_at": now, "live": False, "agents": [], "counts": {},
                "feedback": {}, "recent": [], "sources": []}

    uri = "file:" + db_path.replace("\\", "/") + "?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    try:
        counts = {r["status"]: r["n"] for r in db.execute(
            "SELECT status, COUNT(*) AS n FROM ideas GROUP BY status")}
        items_total = _one(db, "SELECT COUNT(*) FROM items") or 0
        last_fetch = _one(db, "SELECT MAX(fetched_at) FROM items")
        last_idea = _one(db, "SELECT MAX(created_at) FROM ideas")
        last_fit = _one(db, "SELECT MAX(updated_at) FROM ideas WHERE status IN ('fit_ok','fit_skip')")
        last_report = _one(db, "SELECT MAX(updated_at) FROM ideas WHERE status IN ('report_ready','reported')")
        last_sent = _one(db, "SELECT MAX(updated_at) FROM ideas WHERE status = 'reported'")
        queued = _one(db, "SELECT COUNT(*) FROM items WHERE sent = 0") or 0

        fb = {r["value"]: r["n"] for r in db.execute(
            "SELECT value, COUNT(*) AS n FROM feedback WHERE id IN "
            "(SELECT MAX(id) FROM feedback GROUP BY idea_id) GROUP BY value")}

        hb_age = _age(_one(db, "SELECT value FROM meta WHERE key = 'heartbeat'"))
        agent_alive = hb_age is not None and hb_age < 900
        skills_out = []
        try:
            import skills as skills_mod
            stats = {r["skill"]: r for r in db.execute(
                "SELECT skill, COUNT(*) AS runs, SUM(status = 'running') AS running, SUM(status = 'queued') AS queued, "
                "MAX(finished_at) AS last_finished FROM skill_runs GROUP BY skill")}
            docs = {r["skill"]: r["n"] for r in db.execute("SELECT skill, COUNT(*) AS n FROM documents GROUP BY skill")}
            flags = {r["key"][len("skill_enabled:"):]: r["value"] for r in db.execute(
                "SELECT key, value FROM meta WHERE key LIKE 'skill_enabled:%'")}
            for s in skills_mod.load_all().values():
                st = stats.get(s.name)
                enabled = (flags[s.name] == "1") if s.name in flags else s.enabled
                skills_out.append({"name": s.name, "title": s.title, "enabled": enabled, "trigger": s.trigger, "after": s.after,
                                   "running": bool(st and st["running"]), "queued": int(st["queued"] or 0) if st else 0,
                                   "runs": int(st["runs"]) if st else 0, "docs": docs.get(s.name, 0),
                                   "last_age_sec": _age(st["last_finished"]) if st else None})
        except Exception:  # noqa: BLE001 - старая база без таблиц скиллов или нет папки: панель просто не покажет скиллы
            skills_out = []

        recent = [{
            "id": r["id"], "niche": r["niche"] or "", "status": r["status"],
            "credibility": r["credibility"], "fit": r["fit"], "source": r["source"] or "",
        } for r in db.execute(
            "SELECT i.id, i.niche, i.status, i.credibility, i.fit, it.source AS source "
            "FROM ideas i LEFT JOIN items it ON it.id = i.item_id ORDER BY i.updated_at DESC LIMIT 12")]

        sources = [{"source": r["source"] or "?", "items": r["items"], "ideas": r["ideas"]} for r in db.execute(
            "SELECT it.source AS source, COUNT(DISTINCT it.id) AS items, COUNT(i.id) AS ideas "
            "FROM items it LEFT JOIN ideas i ON i.item_id = it.id GROUP BY it.source "
            "ORDER BY items DESC LIMIT 8")]
    finally:
        db.close()

    def agent(key, name, role, last, backlog, done):
        age = _age(last)
        return {"key": key, "name": name, "role": role,
                "last_age_sec": age, "active": age is not None and age <= ACTIVE_WINDOW[key],
                "backlog": backlog, "done": done}

    agents = [
        agent("collector", "Сборщик", "Собирает материалы из HN, RSS, Dev.to, StackExchange",
              last_fetch, queued, items_total),
        agent("analyst", "Агент 1", "Ищет прибыльные идеи в материалах",
              last_idea, queued, sum(counts.values())),
        agent("fit", "Агент 2", "Проверяет, подходит ли идея вам (профиль, деньги, регион)",
              last_fit, counts.get("new", 0),
              counts.get("fit_ok", 0) + counts.get("fit_skip", 0) + counts.get("report_ready", 0)
              + counts.get("reported", 0)),
        agent("researcher", "Агент 3", "Глубокий разбор: реализация, реальные кейсы",
              last_report, counts.get("fit_ok", 0), counts.get("report_ready", 0) + counts.get("reported", 0)),
        agent("courier", "Курьер", "Отправляет отчёты в Telegram и ловит оценки",
              last_sent, counts.get("report_ready", 0), counts.get("reported", 0)),
    ]
    return {"version": 1, "generated_at": now, "live": True, "agents": agents, "counts": counts,
            "skills": skills_out, "agent_alive": agent_alive, "heartbeat_age_sec": hb_age, "items_total": items_total, "feedback": fb, "recent": recent, "sources": sources}


def write_status(db_path: str = DEFAULT_DB, out_path: str = DEFAULT_OUT) -> dict:
    """Пишет JSON атомарно, чтобы Unity никогда не прочитал половину файла."""
    status = build_status(db_path)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
    os.replace(tmp, out_path)
    return status


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Выгрузка состояния агентов для интерфейса Unity")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--watch", type=float, default=0, help="повторять каждые N секунд (0 = один раз)")
    args = ap.parse_args(argv)
    while True:
        try:
            s = write_status(args.db, args.out)
            print(f"{datetime.now():%H:%M:%S} status.json: идей {sum(s['counts'].values())}, "
                  f"в работе {sum(1 for a in s['agents'] if a['active'])}", flush=True)
        except sqlite3.Error as e:
            print(f"база занята или повреждена: {e}", file=sys.stderr)
        if args.watch <= 0:
            return 0
        time.sleep(args.watch)


if __name__ == "__main__":
    raise SystemExit(main())
