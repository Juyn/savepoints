import unittest
from datetime import datetime, timedelta

from savepoints_todo import store
from savepoints_todo.board import board
from savepoints_todo.db import Database
from savepoints_todo.seed import seed

MONDAY = datetime(2026, 12, 14, 17, 0)


class Colour(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)

    def test_hourly_hue_is_stable_within_the_hour_and_moves_each_hour(self):
        self.assertEqual(store.hourly_hue(MONDAY), store.hourly_hue(MONDAY + timedelta(minutes=59)))
        t = MONDAY
        for _ in range(200):
            a, b = store.hourly_hue(t), store.hourly_hue(t + timedelta(hours=1))
            self.assertTrue(0 <= b < 360)
            self.assertGreaterEqual(min((a - b) % 360, (b - a) % 360), 70)
            t += timedelta(hours=1)
        hues = {store.hourly_hue(MONDAY + timedelta(hours=h)) for h in range(24)}
        self.assertGreater(len(hues), 12)

    def test_auto_colour_is_on_by_default_and_can_be_turned_off(self):
        m = board(self.db, MONDAY)["mascot"]
        self.assertTrue(m["autoHue"])
        self.assertEqual(m["hue"], store.hourly_hue(MONDAY))
        store.set_mascot(self.db, {"hue": 30, "autoHue": False})
        m = board(self.db, MONDAY)["mascot"]
        self.assertFalse(m["autoHue"])
        self.assertEqual((m["hue"], m["baseHue"]), (30, 30))


if __name__ == "__main__":
    unittest.main()
