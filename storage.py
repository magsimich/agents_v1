import sqlite3
from datetime import datetime, timedelta, timezone

from models import Item

_FIELDS = ["id", "source", "title", "url", "discussion", "text",
           "score", "comments", "author", "published"]


class Storage:
    """SQLite-хранилище: помнит, что уже видели и что уже отправили."""

    def __init__(self, path: str = "seen.db"):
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
    _IDEA_FIELDS = {"status", "fit", "verdict", "report", "attempts"}

    def add_idea(self, item_id: str, idea: dict) -> bool:
        """Сохраняет идею этапа 1. Повторно ту же (по материалу) не добавляет."""
        now = datetime.now(timezone.utc).isoformat()
        cur = self.db.execute(
            "INSERT OR IGNORE INTO ideas (item_id, niche, method, income, credibility, takeaway, "
            "status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'new', ?, ?)",
            (item_id, idea["niche"], idea["method"], idea["income"], idea["credibility"],
             idea["takeaway"], now, now),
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
