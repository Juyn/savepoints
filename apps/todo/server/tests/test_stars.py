import unittest
from datetime import date, datetime

from savepoints_todo import store
from savepoints_todo.board import board
from savepoints_todo.db import Database
from savepoints_todo.seed import seed

MONDAY = datetime(2026, 12, 14, 17, 0)


class Stars(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)

    def bonus(self, effort):
        return self.db.one("SELECT id FROM tasks WHERE kind='bonus' AND effort=? LIMIT 1", (effort,))["id"]

    def test_a_bonus_brings_its_effort_in_stars(self):
        store.check(self.db, self.bonus(1), MONDAY)
        store.check(self.db, self.bonus(3), MONDAY)
        store.check(self.db, self.bonus(3), MONDAY)                     # twice the same day counts twice
        self.assertEqual(store.stars(self.db)["balance"], 7)
        self.assertEqual(board(self.db, MONDAY)["stars"], 7)

    def test_routine_tasks_bring_no_stars(self):
        rid = self.db.one("SELECT id FROM tasks WHERE kind='routine' LIMIT 1")["id"]
        store.check(self.db, rid, MONDAY)
        self.assertEqual(store.stars(self.db)["balance"], 0)

    def test_the_jar_keeps_stars_across_days(self):
        store.check(self.db, self.bonus(2), MONDAY)
        store.check(self.db, self.bonus(2), datetime(2026, 12, 15, 9, 0))
        self.assertEqual(board(self.db, datetime(2026, 12, 15, 9, 1))["stars"], 4)

    def test_undone_bonus_takes_its_stars_back(self):
        bid = self.bonus(3)
        store.check(self.db, bid, MONDAY)
        store.uncheck(self.db, bid, now=MONDAY)
        self.assertEqual(store.stars(self.db)["balance"], 0)

    def test_spend_some_then_empty(self):
        for e in (3, 3, 2):
            store.check(self.db, self.bonus(e), MONDAY)
        r = store.spend_stars(self.db, 5, "Glace", now=datetime(2026, 12, 14, 18, 0))
        self.assertEqual((r["balance"], r["earned"], r["spent"]), (3, 8, 5))
        self.assertEqual(r["history"][0]["stars"], -5)
        self.assertEqual(r["history"][0]["title"], "Glace")
        r = store.spend_stars(self.db, None, now=MONDAY)
        self.assertEqual(r["balance"], 0)
        store.check(self.db, self.bonus(1), MONDAY)                     # earning starts again from zero
        self.assertEqual(store.stars(self.db)["balance"], 1)

    def test_cannot_spend_more_than_the_jar(self):
        store.check(self.db, self.bonus(2), MONDAY)
        for amount in (3, 0, -1, "2", 1.5, True):
            with self.assertRaises(store.Invalid):
                store.spend_stars(self.db, amount)
        store.spend_stars(self.db, None)
        with self.assertRaises(store.Invalid):
            store.spend_stars(self.db, None)                           # already empty


if __name__ == "__main__":
    unittest.main()
