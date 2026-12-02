"""Проверка «агент жив» для Docker (healthcheck): код 0, если агент подавал сигнал не позже 15 минут назад.

    python healthcheck.py
"""
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import config

MAX_AGE_SECONDS = 900
BASE_DIR = Path(__file__).resolve().parent


def heartbeat_age(db_path) -> float | None:
    """Сколько секунд назад агент подавал сигнал; None - сигнала нет."""
    try:
        db = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True, timeout=3)
        try:
            row = db.execute("SELECT value FROM meta WHERE key = 'heartbeat'").fetchone()
        finally:
            db.close()
        if not row:
            return None
        return max(0.0, (datetime.now(timezone.utc) - datetime.fromisoformat(row[0])).total_seconds())
    except (sqlite3.Error, ValueError, OSError):
        return None


def main() -> int:
    db = Path(config.DB_PATH)
    db = db if db.is_absolute() else BASE_DIR / db
    age = heartbeat_age(db)
    if age is None or age > MAX_AGE_SECONDS:
        print("агент не подаёт сигнала" if age is None else f"последний сигнал {int(age)} с назад")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
