import json
import unittest
from datetime import datetime

from savepoints_todo import store
from savepoints_todo.db import Database
from savepoints_todo.notifier import Notifier
from savepoints_todo.seed import seed


class FakeVapid:
    public_key = "x"


class NotifierTest(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)
        self.sent = []
        self.n = Notifier(self.db, FakeVapid(), sender=lambda v, sub, msg: self.sent.append((sub["endpoint"], msg)))
        token, _ = store.create_pairing(self.db)
        key = store.pair(self.db, token, "A")
        self.dev = store.device_for_key(self.db, key)
        store.set_push(self.db, self.dev["id"], {"endpoint": "https://push.example/1",
                                                 "keys": {"p256dh": "p", "auth": "a"}})

    def test_reminder_then_missed_once(self):
        self.n.tick(datetime(2026, 12, 14, 8, 5))
        self.assertEqual(self.sent[-1][1]["tag"], "mandatory_reminder")
        self.n.tick(datetime(2026, 12, 14, 8, 6))
        self.assertEqual(len(self.sent), 1)                       # not twice
        self.n.tick(datetime(2026, 12, 14, 8, 16))
        self.assertEqual(self.sent[-1][1]["tag"], "slot_missed")
        self.assertIn("5 tâches oubliées", self.sent[-1][1]["body"])
        self.n.tick(datetime(2026, 12, 14, 8, 20))
        self.assertEqual(len(self.sent), 2)

    def test_slot_done(self):
        for r in self.db.query("SELECT id FROM tasks WHERE kind='routine' AND slot_key='matin'"):
            store.check(self.db, r["id"], datetime(2026, 12, 14, 7, 30))
        self.n.tick(datetime(2026, 12, 14, 8, 16))
        self.assertEqual(self.sent[-1][1]["tag"], "slot_done")

    def test_respects_device_choices(self):
        store.set_notify(self.db, self.dev["id"], ["bonus_done"])
        self.n.tick(datetime(2026, 12, 14, 8, 16))
        self.assertEqual(self.sent, [])

    def test_no_late_announcements(self):
        self.n.tick(datetime(2026, 12, 14, 12, 0))   # e.g. after a restart at noon
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
