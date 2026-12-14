import sqlite3
import tempfile
import unittest
from pathlib import Path

from savepoints_todo.db import SCHEMA_VERSION, Database


class MascotDefault(unittest.TestCase):
    """The mascot became Pistache in schema 2: databases made before follow, unless customised."""

    def open(self, path):
        db = Database(path)
        self.addCleanup(db.conn.close)
        return db

    def old_database(self, name, hue):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "todo.sqlite3"
        conn = sqlite3.connect(path)
        conn.executescript(
            "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
            "INSERT INTO meta VALUES ('schema_version', '1');"
            "CREATE TABLE mascot (id INTEGER PRIMARY KEY CHECK (id = 1),"
            " name TEXT NOT NULL DEFAULT 'Pompon', hue INTEGER NOT NULL DEFAULT 270);")
        conn.execute("INSERT INTO mascot (id, name, hue) VALUES (1, ?, ?)", (name, hue))
        conn.commit()
        conn.close()
        return path

    def mascot(self, db):
        row = db.one("SELECT name, hue FROM mascot WHERE id = 1")
        return row["name"], row["hue"]

    def test_new_database_starts_with_pistache(self):
        self.assertEqual(self.mascot(self.open(":memory:")), ("Pistache", 174))

    def test_untouched_old_default_follows(self):
        db = self.open(self.old_database("Pompon", 270))
        self.assertEqual(self.mascot(db), ("Pistache", 174))
        self.assertEqual(db.one("SELECT value FROM meta WHERE key = 'schema_version'")["value"], str(SCHEMA_VERSION))

    def test_chosen_name_or_colour_is_kept(self):
        self.assertEqual(self.mascot(self.open(self.old_database("Biscotte", 270))), ("Biscotte", 270))
        self.assertEqual(self.mascot(self.open(self.old_database("Pompon", 30))), ("Pompon", 30))

    def test_migration_runs_once(self):
        path = self.old_database("Pompon", 270)
        db = self.open(path)
        db.execute("UPDATE mascot SET name = 'Pompon', hue = 270 WHERE id = 1")     # chosen again on purpose
        db.conn.close()
        self.assertEqual(self.mascot(self.open(path)), ("Pompon", 270))


if __name__ == "__main__":
    unittest.main()
