import unittest

from savepoints_todo import store
from savepoints_todo.board import board
from savepoints_todo.db import Database
from savepoints_todo.seed import seed
from datetime import datetime


class Order(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)

    def ids(self, kind, slot=None):
        return [t["id"] for t in store.list_tasks(self.db, kind) if slot is None or t["slot"] == slot]

    def test_reorder_a_routine(self):
        ids = self.ids("routine", "matin")
        store.reorder_tasks(self.db, list(reversed(ids)))
        self.assertEqual(self.ids("routine", "matin"), list(reversed(ids)))
        slot = next(s for s in board(self.db, datetime(2026, 12, 14, 7, 10))["slots"] if s["key"] == "matin")
        self.assertEqual([t["id"] for t in slot["tasks"]], list(reversed(ids)))

    def test_reorder_the_bonus_catalog_shows_on_the_tablet(self):
        ids = self.ids("bonus")
        new = ids[1:] + ids[:1]
        store.reorder_tasks(self.db, new)
        self.assertEqual([t["id"] for t in board(self.db)["bonusCatalog"]], new)

    def test_new_task_goes_last(self):
        t = store.create_task(self.db, {"kind": "routine", "slot": "matin", "title": "Nouvelle"})
        self.assertEqual(self.ids("routine", "matin")[-1], t["id"])

    def test_invalid(self):
        for bad in (None, [], [1, 1], ["1"], [999999]):
            with self.assertRaises(store.Invalid):
                store.reorder_tasks(self.db, bad)


if __name__ == "__main__":
    unittest.main()
