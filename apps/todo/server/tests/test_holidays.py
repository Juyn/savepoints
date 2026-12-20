import sqlite3
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from savepoints_todo import store
from savepoints_todo.board import board, bonus_lock, build_day
from savepoints_todo.db import Database
from savepoints_todo.seed import seed

MONDAY = date(2026, 12, 14)


class Base(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)

    def holiday(self, a="2026-12-14", b="2026-12-18"):
        store.set_holidays(self.db, {"periods": [{"from": a, "to": b}]})

    def titles(self, slots, key):
        return [t.title for s in slots if s.key == key for t in s.tasks]


class Migration(unittest.TestCase):
    def test_old_database_gets_school_column_defaulting_to_false(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "todo.sqlite3"
        conn = sqlite3.connect(path)
        conn.executescript(
            "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
            "INSERT INTO meta VALUES ('schema_version', '5');"
            "CREATE TABLE tasks (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,"
            " icon TEXT NOT NULL DEFAULT 'star', slot_key TEXT, date TEXT, repeat_days TEXT,"
            " mandatory INTEGER NOT NULL DEFAULT 1, effort INTEGER NOT NULL DEFAULT 1, steps TEXT,"
            " position INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, created_by INTEGER,"
            " created_at TEXT NOT NULL DEFAULT (datetime('now')));"
            "INSERT INTO tasks (kind, title) VALUES ('routine', 'old');")
        conn.commit()
        conn.close()
        db = Database(path)
        self.addCleanup(db.conn.close)
        self.assertEqual(db.one("SELECT school FROM tasks")["school"], 0)
        self.assertEqual(db.one("SELECT value FROM meta WHERE key = 'schema_version'")["value"], "6")

    def test_new_database_has_school_column(self):
        db = Database(":memory:")
        self.addCleanup(db.conn.close)
        self.assertIn("school", [r["name"] for r in db.query("PRAGMA table_info(tasks)")])


class SchoolFlag(Base):
    def test_create_update_list(self):
        t = store.create_task(self.db, {"kind": "routine", "title": "x", "slot": "matin", "school": True})
        self.assertIs(t["school"], True)
        self.assertIs(store.create_task(self.db, {"kind": "routine", "title": "y", "slot": "matin"})["school"], False)
        t = store.update_task(self.db, t["id"], {"school": False})
        self.assertIs(t["school"], False)
        t = store.update_task(self.db, t["id"], {"school": True})
        self.assertIs([x for x in store.list_tasks(self.db) if x["id"] == t["id"]][0]["school"], True)


class Periods(Base):
    def test_empty_by_default(self):
        self.assertEqual(store.holidays(self.db), [])
        self.assertFalse(store.is_holiday(self.db, MONDAY))

    def test_sorted_and_bounds_inclusive(self):
        r = store.set_holidays(self.db, {"periods": [{"from": "2027-02-01", "to": "2027-02-07"},
                                                      {"from": "2026-12-19", "to": "2026-12-31"}]})
        self.assertEqual([p["from"] for p in r], ["2026-12-19", "2027-02-01"])
        self.assertEqual(store.holidays(self.db), r)
        self.assertFalse(store.is_holiday(self.db, date(2026, 12, 18)))
        self.assertTrue(store.is_holiday(self.db, date(2026, 12, 19)))
        self.assertTrue(store.is_holiday(self.db, date(2026, 12, 31)))
        self.assertFalse(store.is_holiday(self.db, date(2027, 1, 1)))

    def test_single_day_period_and_clear(self):
        store.set_holidays(self.db, {"periods": [{"from": "2026-12-14", "to": "2026-12-14"}]})
        self.assertTrue(store.is_holiday(self.db, MONDAY))
        store.set_holidays(self.db, {"periods": []})
        self.assertFalse(store.is_holiday(self.db, MONDAY))

    def test_validation(self):
        for bad in ({}, {"periods": "x"}, {"periods": [1]}, {"periods": [{"from": "2026-12-14"}]},
                    {"periods": [{"from": "nope", "to": "2026-12-14"}]},
                    {"periods": [{"from": "2026-12-15", "to": "2026-12-14"}]},
                    {"periods": [{"from": "2026-12-14", "to": 5}]}):
            with self.assertRaises(store.Invalid, msg=bad):
                store.set_holidays(self.db, bad)


class DayFiltering(Base):
    def test_outside_holidays_nothing_changes(self):
        slots, _ = build_day(self.db, MONDAY)
        self.assertEqual([s.key for s in slots], ["matin", "ecole", "soir"])
        self.assertEqual(len(self.titles(slots, "ecole")), 3)

    def test_school_tasks_and_all_school_slot_hidden(self):
        self.db.execute("UPDATE tasks SET school = 1 WHERE slot_key = 'ecole'")
        self.holiday()
        slots, _ = build_day(self.db, MONDAY)
        self.assertEqual([s.key for s in slots], ["matin", "soir"])

    def test_mixed_slot_keeps_other_tasks(self):
        self.db.execute("UPDATE tasks SET school = 1 WHERE slot_key = 'ecole' AND title = 'Faire ses devoirs'")
        self.holiday()
        slots, _ = build_day(self.db, MONDAY)
        self.assertEqual(self.titles(slots, "ecole"), ["Prendre son goûter", "Ranger son cartable"])

    def test_school_oneoff_day_task_hidden(self):
        store.create_task(self.db, {"kind": "oneoff", "title": "sortie", "date": "2026-12-14", "school": True})
        store.create_task(self.db, {"kind": "oneoff", "title": "dentiste", "date": "2026-12-14"})
        self.holiday()
        _, day_tasks = build_day(self.db, MONDAY)
        self.assertEqual([t.title for t in day_tasks], ["dentiste"])

    def test_bonus_lock_ignores_school_tasks_on_holiday(self):
        self.db.execute("UPDATE tasks SET school = 1 WHERE slot_key = 'ecole'")
        now = datetime(2026, 12, 14, 18, 30)
        slots, _ = build_day(self.db, MONDAY)
        self.assertEqual(bonus_lock(slots, now, "after_routine")["slot"], "ecole")
        self.holiday()
        slots, _ = build_day(self.db, MONDAY)
        lock = bonus_lock(slots, now, "after_routine")
        self.assertEqual(lock, {"slot": "matin", "label": "Matin", "remaining": 5})

    def test_notifier_sends_nothing_for_hidden_school_slot(self):
        from savepoints_todo.notifier import Notifier

        class FakeVapid:
            public_key = "x"

        self.db.execute("UPDATE tasks SET school = 1 WHERE slot_key = 'ecole'")
        sent = []
        n = Notifier(self.db, FakeVapid(), sender=lambda v, sub, msg: sent.append(msg))
        token, _ = store.create_pairing(self.db)
        key = store.pair(self.db, token, "A")
        dev = store.device_for_key(self.db, key)
        store.set_push(self.db, dev["id"], {"endpoint": "https://push.example/1", "keys": {"p256dh": "p", "auth": "a"}})
        self.holiday()
        for hm in ((17, 50), (18, 5), (18, 20)):
            n.tick(datetime(2026, 12, 14, *hm))
        self.assertEqual([m["body"] for m in sent], [])

    def test_voice_context_skips_hidden_school_slot(self):
        from savepoints_todo.__main__ import voice_context
        self.db.execute("UPDATE tasks SET school = 1 WHERE slot_key = 'ecole'")
        now = datetime(2026, 12, 14, 10, 0)
        self.assertIn("Retour d'école", voice_context(self.db, now)["routines"])
        self.holiday()
        self.assertNotIn("Retour d'école", voice_context(self.db, now)["routines"])

    def test_board_holiday_flag(self):
        self.assertIs(board(self.db, datetime(2026, 12, 14, 10, 0))["holiday"], False)
        self.holiday()
        self.assertIs(board(self.db, datetime(2026, 12, 14, 10, 0))["holiday"], True)
        self.assertIs(board(self.db, datetime(2026, 12, 19, 10, 0))["holiday"], False)


if __name__ == "__main__":
    unittest.main()
