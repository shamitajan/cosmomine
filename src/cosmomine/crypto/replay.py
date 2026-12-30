"""Local record of messages already opened on this installation. Stores digests only."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path


class ReplayStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS seen (message_id TEXT PRIMARY KEY, first_opened TEXT NOT NULL)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=10)

    def register(self, message_id: str) -> str | None:
        """Atomically record an authenticated message. Returns the earlier opening time if it was seen before."""
        now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        with closing(self._connect()) as db, db:
            added = db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?)", (message_id, now)).rowcount
            if added:
                return None
            return str(db.execute("SELECT first_opened FROM seen WHERE message_id = ?", (message_id,)).fetchone()[0])

    def count(self) -> int:
        with closing(self._connect()) as db:
            return int(db.execute("SELECT COUNT(*) FROM seen").fetchone()[0])
