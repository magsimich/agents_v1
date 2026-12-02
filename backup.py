"""Резервные копии seen.db: в ней вся история идей, оценок, карточек и документов.

    python backup.py                # одна копия в backups/ (в Docker: /data/backups), хранится последних 7
    python backup.py --keep 14

Копия делается встроенным механизмом SQLite (можно, пока агент работает), проверяется на целостность и только после этого
остаётся в папке. run.py делает копию сам раз в сутки. Восстановление: остановите агент и сайт, замените seen.db нужной копией.
"""
import argparse
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import config

BASE_DIR = Path(__file__).resolve().parent
NAME_RE = re.compile(r"^seen-\d{8}-\d{6}\.db$")


def backup_dir() -> Path:
    p = Path(config.BACKUP_DIR)
    return p if p.is_absolute() else BASE_DIR / p


def backup_db(db_path, dest_dir=None, keep: int | None = None, now: datetime | None = None) -> Path:
    keep = config.BACKUP_KEEP if keep is None else keep
    dest = Path(dest_dir) if dest_dir else backup_dir()
    dest.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M%S")
    final = dest / f"seen-{stamp}.db"
    tmp = dest / f".{final.name}.tmp"
    if tmp.exists():
        tmp.unlink()
    src = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        dst = sqlite3.connect(tmp)
        try:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("копия не прошла проверку целостности")
        finally:
            dst.close()
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    finally:
        src.close()
    os.replace(tmp, final)
    try:
        os.chmod(final, 0o600)
    except OSError:
        pass
    old = sorted(p for p in dest.iterdir() if NAME_RE.match(p.name))
    for p in old[: max(0, len(old) - max(1, keep))]:
        p.unlink(missing_ok=True)
    return final


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Резервная копия seen.db")
    ap.add_argument("--db", default=None)
    ap.add_argument("--keep", type=int, default=None)
    args = ap.parse_args(argv)
    db = Path(args.db or config.DB_PATH)
    db = db if db.is_absolute() else BASE_DIR / db
    if not db.exists():
        print(f"базы нет: {db}", file=sys.stderr)
        return 1
    print(f"копия: {backup_db(db, keep=args.keep)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
