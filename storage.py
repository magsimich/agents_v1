import json
import sqlite3
from datetime import datetime, timedelta, timezone

from models import Item

_FIELDS = ["id", "source", "title", "url", "discussion", "text",
           "score", "comments", "author", "published"]


class Storage:
    """SQLite-хранилище: помнит, что уже видели и что уже отправили."""

    def __init__(self, path: str = "seen.db"):
        self.path = path
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY,
                source TEXT, title TEXT, url TEXT, discussion TEXT, text TEXT,
                score INTEGER, comments INTEGER, author TEXT, published TEXT,
                fetched_at TEXT,
                sent INTEGER DEFAULT 0
            )"""
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS ideas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id TEXT NOT NULL UNIQUE,      -- по одной идее на материал
                niche TEXT, method TEXT, income TEXT, credibility REAL, takeaway TEXT,
                status TEXT NOT NULL DEFAULT 'new',
                    -- new -> fit_ok | fit_skip -> report_ready -> reported (или failed)
                fit REAL, verdict TEXT,            -- JSON этапа 2 (подходит ли мне)
                report TEXT,                       -- JSON этапа 3 (глубокий анализ и источники)
                attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT, updated_at TEXT
            )"""
        )
        self.db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                idea_id INTEGER NOT NULL,
                value TEXT NOT NULL,               -- up | down | work | miss
                created_at TEXT NOT NULL
            )"""
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS skill_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                skill TEXT NOT NULL, trigger TEXT NOT NULL, input TEXT,
                status TEXT NOT NULL DEFAULT 'queued',   -- queued | running | done | failed
                summary TEXT, error TEXT, log TEXT,
                created_at TEXT, started_at TEXT, finished_at TEXT
            )"""
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                skill TEXT NOT NULL, run_id INTEGER, title TEXT NOT NULL, markdown TEXT NOT NULL,
                path TEXT, created_at TEXT NOT NULL
            )"""
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS llm_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL, provider TEXT, model TEXT, label TEXT,
                input_tokens INTEGER, output_tokens INTEGER, cached_tokens INTEGER, est INTEGER DEFAULT 0
            )"""
        )
        # Колонки стопки карточек на сайте (в старых базах их нет: добавляем на лету)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(ideas)")}
        for name in ("swipe", "plan", "swiped_at"):
            if name not in cols:
                self.db.execute(f"ALTER TABLE ideas ADD COLUMN {name} TEXT")
        self.db.commit()

    def add_new(self, items):
        """Сохраняет только новые материалы и возвращает именно их."""
        new = []
        now = datetime.now(timezone.utc).isoformat()
        for it in items:
            cur = self.db.execute(
                f"INSERT OR IGNORE INTO items ({', '.join(_FIELDS)}, fetched_at) "
                f"VALUES ({', '.join('?' * len(_FIELDS))}, ?)",
                [getattr(it, f) for f in _FIELDS] + [now],
            )
            if cur.rowcount:
                new.append(it)
        self.db.commit()
        return new

    def update_text(self, item_id: str, text: str):
        self.db.execute("UPDATE items SET text=? WHERE id=?", (text, item_id))
        self.db.commit()

    def unsent(self, limit: int = 100):
        """Материалы, которые ещё не ушли в Телеграм (для следующего этапа)."""
        rows = self.db.execute(
            "SELECT * FROM items WHERE sent=0 ORDER BY score DESC, published DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [Item(**{f: r[f] for f in _FIELDS}) for r in rows]

    def mark_sent(self, ids):
        self.db.executemany("UPDATE items SET sent=1 WHERE id=?", [(i,) for i in ids])
        self.db.commit()

    def close(self):
        self.db.close()

    # --- Идеи и этапы 2-3 (подходит ли мне, глубокий анализ) -----------------------------------
    _IDEA_FIELDS = {"status", "fit", "verdict", "report", "attempts", "plan"}

    def add_idea(self, item_id: str, idea: dict, status: str = "new", verdict: str | None = None) -> bool:
        """Сохраняет идею этапа 1. Повторно ту же (по материалу) не добавляет.

        status/verdict нужны схеме связей: если агента 2 в схеме нет, идея сразу встаёт в очередь на глубокий анализ."""
        now = datetime.now(timezone.utc).isoformat()
        cur = self.db.execute(
            "INSERT OR IGNORE INTO ideas (item_id, niche, method, income, credibility, takeaway, "
            "status, verdict, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (item_id, idea["niche"], idea["method"], idea["income"], idea["credibility"],
             idea["takeaway"], status, verdict, now, now),
        )
        self.db.commit()
        return bool(cur.rowcount)

    def ideas_with_status(self, status: str, limit: int = 20, best_first: bool = False):
        order = "COALESCE(fit, credibility) DESC, id" if best_first else "id"
        rows = self.db.execute(
            f"SELECT * FROM ideas WHERE status = ? ORDER BY {order} LIMIT ?", (status, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    def update_idea(self, idea_id: int, **fields):
        unknown = set(fields) - self._IDEA_FIELDS
        if unknown:
            raise ValueError(f"нельзя менять поля идеи: {sorted(unknown)}")
        fields["updated_at"] = datetime.now(timezone.utc).isoformat()
        assignments = ", ".join(f"{name} = ?" for name in fields)
        self.db.execute(f"UPDATE ideas SET {assignments} WHERE id = ?", [*fields.values(), idea_id])
        self.db.commit()

    def bump_idea_attempts(self, idea_id: int) -> int:
        self.db.execute("UPDATE ideas SET attempts = attempts + 1 WHERE id = ?", (idea_id,))
        self.db.commit()
        return self.db.execute("SELECT attempts FROM ideas WHERE id = ?", (idea_id,)).fetchone()[0]

    def get_item(self, item_id: str):
        r = self.db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return Item(**{f: r[f] for f in _FIELDS}) if r else None

    def idea_counts(self) -> dict:
        rows = self.db.execute("SELECT status, COUNT(*) AS n FROM ideas GROUP BY status").fetchall()
        return {r["status"]: r["n"] for r in rows}

    def ideas_created_since(self, since_iso: str) -> list:
        rows = self.db.execute(
            "SELECT * FROM ideas WHERE created_at >= ? ORDER BY COALESCE(fit, credibility) DESC, id", (since_iso,)
        ).fetchall()
        return [dict(r) for r in rows]

    def meta_get(self, key: str):
        r = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return r["value"] if r else None

    def meta_set(self, key: str, value: str):
        self.db.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        self.db.commit()

    def requeue_recent(self, hours: float) -> int:
        """Снова отдаёт на анализ материалы, загруженные за последние `hours` часов (кроме тех, по которым
        уже есть идея в воронке). Нужно, когда включили этапы 2-3, а новых материалов пока мало."""
        since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        cur = self.db.execute(
            "UPDATE items SET sent = 0 WHERE sent = 1 AND fetched_at >= ? "
            "AND id NOT IN (SELECT item_id FROM ideas)", (since,),
        )
        self.db.commit()
        return cur.rowcount

    # --- Обратная связь из Telegram и метрики качества --------------------------------------------

    def get_idea(self, idea_id: int):
        r = self.db.execute("SELECT * FROM ideas WHERE id = ?", (idea_id,)).fetchone()
        return dict(r) if r else None

    def add_feedback(self, idea_id: int, value: str):
        self.db.execute(
            "INSERT INTO feedback (idea_id, value, created_at) VALUES (?, ?, ?)",
            (idea_id, value, datetime.now(timezone.utc).isoformat()),
        )
        self.db.commit()

    def latest_feedback(self) -> dict:
        """Последний ответ по каждой идее: можно передумать, считается последнее нажатие."""
        rows = self.db.execute(
            "SELECT idea_id, value FROM feedback WHERE id IN (SELECT MAX(id) FROM feedback GROUP BY idea_id)"
        ).fetchall()
        return {r["idea_id"]: r["value"] for r in rows}

    def ideas_with_source(self) -> list:
        rows = self.db.execute(
            "SELECT i.*, it.source AS source FROM ideas i LEFT JOIN items it ON it.id = i.item_id ORDER BY i.id"
        ).fetchall()
        return [dict(r) for r in rows]

    def source_funnel(self) -> list:
        """По каждому источнику: материалов, идей, прошло дальше, дошло до отчёта."""
        rows = self.db.execute(
            "SELECT it.source AS source, COUNT(DISTINCT it.id) AS items, COUNT(i.id) AS ideas, "
            "SUM(CASE WHEN i.status IN ('fit_ok','report_ready','reported') THEN 1 ELSE 0 END) AS passed, "
            "SUM(CASE WHEN i.status = 'reported' THEN 1 ELSE 0 END) AS reported "
            "FROM items it LEFT JOIN ideas i ON i.item_id = it.id GROUP BY it.source ORDER BY items DESC"
        ).fetchall()
        return [{k: (r[k] or 0) if k != "source" else r[k] for k in r.keys()} for r in rows]

    # --- Карточки на сайте: стопки «Новые» / «Анализ» / «Архив» --------------------------------------
    # Идея попадает в «Новые», когда агент 3 отправил по ней отчёт (status = reported). Дальше состояние
    # хранится в колонке swipe: NULL (новая) | deep (ждёт агента 4) | deep_running | deep_done | deep_failed | archived.

    DEEP_STATES = ("deep", "deep_running", "deep_done", "deep_failed")
    _STACKS = {
        "inbox": "status = 'reported' AND swipe IS NULL",
        "deep": "swipe IN ('deep', 'deep_running', 'deep_done', 'deep_failed')",
        "archive": "swipe = 'archived'",
    }
    # из какого состояния (None = новая) в какое можно перейти
    _TRANSITIONS = {
        "deep": ({None, "archived", "deep_failed"}, "deep"),
        "archive": ({None, "deep_done", "deep_failed"}, "archived"),
        "restore": ({"archived"}, None),
        "retry": ({"deep_failed"}, "deep"),
    }

    def cards(self, stack: str, limit: int = 50) -> list:
        """Идеи стопки вместе с исходным материалом, самые свежие сверху."""
        if stack not in self._STACKS:
            raise ValueError(f"неизвестная стопка: {stack!r}")
        order = "i.id DESC" if stack == "inbox" else "COALESCE(i.swiped_at, i.updated_at) DESC"
        rows = self.db.execute(
            "SELECT i.*, it.title AS item_title, it.url AS item_url, it.discussion AS item_discussion, "
            "it.source AS item_source FROM ideas i LEFT JOIN items it ON it.id = i.item_id "
            f"WHERE {self._STACKS[stack].replace('status', 'i.status').replace('swipe', 'i.swipe')} "
            f"ORDER BY {order} LIMIT ?", (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def card(self, idea_id: int):
        r = self.db.execute(
            "SELECT i.*, it.title AS item_title, it.url AS item_url, it.discussion AS item_discussion, "
            "it.source AS item_source FROM ideas i LEFT JOIN items it ON it.id = i.item_id WHERE i.id = ?",
            (idea_id,),
        ).fetchone()
        return dict(r) if r else None

    def card_counts(self) -> dict:
        n = {"inbox": 0, "deep": 0, "archive": 0, "deep_running": 0, "deep_done": 0, "deep_failed": 0}
        for stack, cond in self._STACKS.items():
            n[stack] = self.db.execute(f"SELECT COUNT(*) FROM ideas WHERE {cond}").fetchone()[0]
        for state in ("deep", "deep_running", "deep_done", "deep_failed"):
            n[state if state != "deep" else "deep_queued"] = self.db.execute(
                "SELECT COUNT(*) FROM ideas WHERE swipe = ?", (state,)).fetchone()[0]
        return n

    def card_action(self, idea_id: int, action: str) -> str:
        """Свайп или кнопка: deep | archive | restore | retry. Возвращает новое состояние ('inbox' для NULL).

        ValueError - неизвестное действие или идеи нет, LookupError - из текущего состояния так нельзя.
        """
        if action not in self._TRANSITIONS:
            raise ValueError(f"неизвестное действие: {action!r}")
        row = self.get_idea(idea_id)
        if row is None or row["status"] != "reported":
            raise ValueError("такой карточки нет")
        allowed, target = self._TRANSITIONS[action]
        if row["swipe"] not in allowed:
            raise LookupError(f"из состояния {row['swipe'] or 'inbox'} действие {action} недоступно")
        self.db.execute("UPDATE ideas SET swipe = ?, swiped_at = ? WHERE id = ?",
                        (target, datetime.now(timezone.utc).isoformat(), idea_id))
        self.db.commit()
        return target or "inbox"

    def claim_deep_job(self):
        """Берёт самую раннюю идею, которую смахнули влево, и помечает её «в работе». Нет работы - None."""
        row = self.db.execute(
            "SELECT * FROM ideas WHERE swipe = 'deep' AND status = 'reported' ORDER BY swiped_at, id LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        cur = self.db.execute("UPDATE ideas SET swipe = 'deep_running' WHERE id = ? AND swipe = 'deep'", (row["id"],))
        self.db.commit()
        return dict(row) if cur.rowcount else None

    def finish_deep_job(self, idea_id: int, plan_json: str, ok: bool):
        self.db.execute("UPDATE ideas SET swipe = ?, plan = ?, swiped_at = ? WHERE id = ?",
                        ("deep_done" if ok else "deep_failed", plan_json,
                         datetime.now(timezone.utc).isoformat(), idea_id))
        self.db.commit()

    def requeue_stale_deep(self) -> int:
        """После падения агента задачи «в работе» вернуть в очередь."""
        cur = self.db.execute("UPDATE ideas SET swipe = 'deep' WHERE swipe = 'deep_running'")
        self.db.commit()
        return cur.rowcount

    # --- Скиллы: очередь запусков и созданные документы -------------------------------------------------

    def enqueue_skill_run(self, skill: str, trigger: str, task: str = "") -> int:
        cur = self.db.execute(
            "INSERT INTO skill_runs (skill, trigger, input, status, created_at) VALUES (?, ?, ?, 'queued', ?)",
            (skill, trigger, task, datetime.now(timezone.utc).isoformat()))
        self.db.commit()
        return cur.lastrowid

    def has_open_skill_run(self, skill: str) -> bool:
        return self.db.execute(
            "SELECT 1 FROM skill_runs WHERE skill = ? AND status IN ('queued', 'running') LIMIT 1", (skill,)).fetchone() is not None

    def last_skill_run_at(self, skill: str):
        r = self.db.execute("SELECT MAX(created_at) FROM skill_runs WHERE skill = ?", (skill,)).fetchone()
        return r[0] if r else None

    def claim_skill_run(self):
        row = self.db.execute("SELECT * FROM skill_runs WHERE status = 'queued' ORDER BY id LIMIT 1").fetchone()
        if row is None:
            return None
        cur = self.db.execute("UPDATE skill_runs SET status = 'running', started_at = ? WHERE id = ? AND status = 'queued'",
                              (datetime.now(timezone.utc).isoformat(), row["id"]))
        self.db.commit()
        return dict(row) if cur.rowcount else None

    def finish_skill_run(self, run_id: int, status: str, summary: str, error: str, log: list):
        self.db.execute("UPDATE skill_runs SET status = ?, summary = ?, error = ?, log = ?, finished_at = ? WHERE id = ?",
                        (status, summary, error, json.dumps(log, ensure_ascii=False), datetime.now(timezone.utc).isoformat(), run_id))
        self.db.commit()

    def requeue_stale_skill_runs(self) -> int:
        """После падения агента запуски «в работе» возвращаются в очередь."""
        cur = self.db.execute("UPDATE skill_runs SET status = 'queued' WHERE status = 'running'")
        self.db.commit()
        return cur.rowcount

    def skill_runs(self, skill: str | None = None, limit: int = 20) -> list:
        sql, args = "SELECT * FROM skill_runs", []
        if skill:
            sql, args = sql + " WHERE skill = ?", [skill]
        rows = self.db.execute(sql + " ORDER BY id DESC LIMIT ?", [*args, limit]).fetchall()
        return [dict(r) for r in rows]

    def skill_stats(self) -> dict:
        """По каждому скиллу: сколько запусков, идёт ли сейчас, когда был последний, сколько документов."""
        out = {}
        for r in self.db.execute(
            "SELECT skill, COUNT(*) AS runs, SUM(status = 'done') AS done, SUM(status = 'failed') AS failed, "
            "SUM(status IN ('queued', 'running')) AS open, SUM(status = 'running') AS running, MAX(finished_at) AS last_finished "
            "FROM skill_runs GROUP BY skill"):
            out[r["skill"]] = {k: (r[k] or 0) if k not in ("skill", "last_finished") else r[k] for k in r.keys()}
        for r in self.db.execute("SELECT skill, COUNT(*) AS n FROM documents GROUP BY skill"):
            out.setdefault(r["skill"], {"runs": 0, "done": 0, "failed": 0, "open": 0, "running": 0, "last_finished": None})["docs"] = r["n"]
        return out

    def add_document(self, skill: str, run_id: int, title: str, markdown: str, path: str) -> int:
        cur = self.db.execute(
            "INSERT INTO documents (skill, run_id, title, markdown, path, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (skill, run_id, title, markdown, path, datetime.now(timezone.utc).isoformat()))
        self.db.commit()
        return cur.lastrowid

    def documents(self, skill: str | None = None, limit: int = 50) -> list:
        sql, args = "SELECT id, skill, run_id, title, path, created_at, substr(markdown, 1, 240) AS preview FROM documents", []
        if skill:
            sql, args = sql + " WHERE skill = ?", [skill]
        return [dict(r) for r in self.db.execute(sql + " ORDER BY id DESC LIMIT ?", [*args, limit]).fetchall()]

    def document(self, doc_id: int):
        r = self.db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return dict(r) if r else None

    def delete_document(self, doc_id: int):
        """Возвращает путь удалённого документа (чтобы убрать и файл) или None, если такого нет."""
        r = self.db.execute("SELECT path FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if r is None:
            return None
        self.db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        self.db.commit()
        return r["path"] or ""

    # --- Учёт расходов нейронки ---------------------------------------------------------------------

    def add_usage(self, rec: dict):
        self.db.execute(
            "INSERT INTO llm_usage (ts, provider, model, label, input_tokens, output_tokens, cached_tokens, est) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(), rec.get("provider"), rec.get("model"), rec.get("label") or "",
             rec.get("input", 0), rec.get("output", 0), rec.get("cached", 0), rec.get("est", 0)))
        self.db.commit()

