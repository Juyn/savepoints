"""SQLite storage. One file, created and migrated on start."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

SCHEMA_VERSION = 6

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

-- A time slot on given weekdays (0 = Monday). The same key can have
-- different hours on different days (e.g. 'matin' on weekdays vs weekend).
CREATE TABLE IF NOT EXISTS slots (
  id INTEGER PRIMARY KEY,
  key TEXT NOT NULL,
  label TEXT NOT NULL,
  weekdays TEXT NOT NULL,          -- e.g. '0,1,3,4'
  start TEXT NOT NULL,             -- 'HH:MM'
  end TEXT NOT NULL,               -- 'HH:MM'
  position INTEGER NOT NULL DEFAULT 0
);

-- kind: 'routine' (every day the slot exists), 'oneoff' (a date, optional repeat),
-- 'bonus' (catalog entry the child can pick).
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('routine','oneoff','bonus')),
  title TEXT NOT NULL,
  icon TEXT NOT NULL DEFAULT 'star',
  slot_key TEXT,                   -- NULL = 'dans la journée'
  date TEXT,                       -- oneoff: first day 'YYYY-MM-DD'
  repeat_days TEXT,                -- oneoff: NULL = once, else '0,2' weekdays
  mandatory INTEGER NOT NULL DEFAULT 1,
  effort INTEGER NOT NULL DEFAULT 1 CHECK (effort BETWEEN 1 AND 3),
  steps TEXT,                      -- optional JSON list of sub-steps
  position INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1,
  created_by INTEGER,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- One row per (task, day). Bonus tasks may be done several times a day: occurrence.
CREATE TABLE IF NOT EXISTS completions (
  id INTEGER PRIMARY KEY,
  task_id INTEGER NOT NULL REFERENCES tasks(id),
  day TEXT NOT NULL,
  occurrence INTEGER NOT NULL DEFAULT 0,
  done_at TEXT NOT NULL,
  undone_at TEXT,
  undone_by INTEGER,
  UNIQUE (task_id, day, occurrence)
);

CREATE TABLE IF NOT EXISTS devices (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  key_hash TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  last_seen TEXT,
  revoked_at TEXT,
  push_subscription TEXT,          -- JSON from PushManager.subscribe()
  notify TEXT NOT NULL DEFAULT '["slot_missed","bonus_done","slot_done","mandatory_reminder"]'
);

CREATE TABLE IF NOT EXISTS pairing_tokens (
  token_hash TEXT PRIMARY KEY,
  expires_at TEXT NOT NULL,
  used_at TEXT
);

-- Dedupe of notifications already sent ('slot_missed:2026-12-14:matin').
CREATE TABLE IF NOT EXISTS events (
  key TEXT PRIMARY KEY,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- The star jar: a bonus task brings its effort in stars (1 to 3); the parents take stars out
-- when the child trades them for a reward. Earned stars are not stored: they are the active
-- bonus completions, so an undone bonus takes its stars back by itself.
CREATE TABLE IF NOT EXISTS star_spends (
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  amount INTEGER NOT NULL CHECK (amount > 0),
  note TEXT,
  by_device INTEGER
);

-- Small family settings (the child's first name and nicknames, the voice's line pool), JSON values.
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

-- Homework missions (missions.py). The homework photo is never stored: only what Claude read.
CREATE TABLE IF NOT EXISTS missions (
  id INTEGER PRIMARY KEY,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  status TEXT NOT NULL,            -- reading, read, building, ready, active, done, failed
  source TEXT NOT NULL,            -- photo, text
  world TEXT,
  reading TEXT,                    -- JSON: what Claude understood, checked by an adult
  mission TEXT,                    -- JSON: the trials
  progress TEXT,                   -- JSON: saved by the browser while the child plays
  report TEXT,                     -- JSON: for the parents
  error TEXT,
  created_by INTEGER
);

-- The child's vault: one treasure per finished mission. Parents can take one back (revoked_at).
CREATE TABLE IF NOT EXISTS treasures (
  id INTEGER PRIMARY KEY,
  mission_id INTEGER,
  world TEXT NOT NULL,
  name TEXT NOT NULL,
  emoji TEXT NOT NULL,
  reason TEXT,
  earned_at TEXT NOT NULL,
  revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS mascot (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  name TEXT NOT NULL DEFAULT 'Pistache',
  hue INTEGER NOT NULL DEFAULT 174     -- degrees; 174 is her own turquoise
);
"""


class Database:
    """A single connection guarded by a lock: the load is one family."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.lock = threading.RLock()
        self._migrate()

    def _migrate(self) -> None:
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.execute("INSERT OR IGNORE INTO mascot (id) VALUES (1)")
            row = self.conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
            version = int(row["value"]) if row else SCHEMA_VERSION      # no row: created just now
            if version < 2:
                # The mascot became Pistache. A row still on the old defaults follows; a name or a
                # colour somebody chose is kept.
                self.conn.execute(
                    "UPDATE mascot SET name = 'Pistache', hue = 174 WHERE name = 'Pompon' AND hue = 270")
            if version < 4:
                # The bonus catalog follows its own order (set by the parents) instead of effort:
                # number it as it was shown until now.
                rows = self.conn.execute(
                    "SELECT id FROM tasks WHERE kind = 'bonus' ORDER BY effort, position, id").fetchall()
                for i, r in enumerate(rows):
                    self.conn.execute("UPDATE tasks SET position = ? WHERE id = ?", (i, r["id"]))
            self.conn.execute(
                "INSERT INTO meta (key, value) VALUES ('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(SCHEMA_VERSION),),
            )

    def query(self, sql: str, params: tuple | dict = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple | dict = ()) -> sqlite3.Row | None:
        with self.lock:
            return self.conn.execute(sql, params).fetchone()

    def execute(self, sql: str, params: tuple | dict = ()) -> int:
        """Runs a write and returns lastrowid."""
        with self.lock:
            cur = self.conn.execute(sql, params)
            return cur.lastrowid

    def transaction(self):
        return _Tx(self)

    def is_empty(self) -> bool:
        return self.one("SELECT COUNT(*) AS n FROM slots")["n"] == 0


class _Tx:
    def __init__(self, db: Database):
        self.db = db

    def __enter__(self):
        self.db.lock.acquire()
        self.db.conn.execute("BEGIN")
        return self.db

    def __exit__(self, exc_type, exc, tb):
        try:
            self.db.conn.execute("ROLLBACK" if exc_type else "COMMIT")
        finally:
            self.db.lock.release()
        return False
