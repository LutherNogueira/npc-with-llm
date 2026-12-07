"""Long-term memory in SQLite: facts the Player told the Keeper (e.g. their name).

Short-term memory (the recent conversation) lives in the service, in RAM.
"""
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
    player_id  TEXT NOT NULL,
    key        TEXT NOT NULL,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (player_id, key)
);
"""


@dataclass
class PlayerState:
    """What the Keeper remembers about one Player across runs of the game."""

    player_id: str
    facts: dict[str, str] = field(default_factory=dict)


class Memory:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def load(self, player_id: str) -> PlayerState:
        with closing(self._connect()) as db:
            facts = dict(db.execute("SELECT key, value FROM facts WHERE player_id = ?", (player_id,)).fetchall())
        return PlayerState(player_id, facts)

    def save(self, state: PlayerState) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as db, db:
            db.executemany(
                "INSERT INTO facts (player_id, key, value, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(player_id, key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                [(state.player_id, k, v, now) for k, v in state.facts.items()])

    def forget(self, player_id: str) -> None:
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM facts WHERE player_id = ?", (player_id,))
