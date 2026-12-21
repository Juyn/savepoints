import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from savepoints_todo import __main__ as main
from savepoints_todo import store
from savepoints_todo.api import App, serve
from savepoints_todo.board import board
from savepoints_todo.db import Database
from savepoints_todo.notifier import Notifier
from savepoints_todo.seed import seed
from tests.test_api import ROOT, call

MORNING = datetime(2026, 12, 14, 7, 20)


class Children(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)
        store.set_child(self.db, {"name": "Léa"})
        self.second = store.add_child(self.db, {"name": "Tom"})
        self.addCleanup(self.second.conn.close)

    def phone(self, notify=None):
        token, _ = store.create_pairing(self.db)
        key = store.pair(self.db, token, "Papa")
        dev = store.device_for_key(self.db, key)
        store.set_push(self.db, dev["id"], {"endpoint": "https://push.example/1", "keys": {"p256dh": "p", "auth": "a"}})
        return key, dev

    def test_tasks_and_stars_are_separate(self):
        bonus = self.second.one("SELECT id FROM tasks WHERE kind = 'bonus' ORDER BY id")["id"]
        store.check(self.second, bonus, MORNING)
        self.assertEqual(store.stars(self.second)["balance"], 1)
        self.assertEqual(store.stars(self.db)["balance"], 0)

    def test_holidays_and_night_pin_are_shared(self):
        store.set_holidays(self.second, {"periods": [{"from": "2026-12-14", "to": "2026-12-14"}]})
        store.set_night_settings(self.db, {"pin": "4321"})
        night = MORNING.replace(hour=23)
        for child in (self.db, self.second):
            self.assertTrue(board(child, MORNING)["holiday"])
            self.assertTrue(board(child, night)["nightLock"])

    def test_the_jar_names_the_phone_that_took_the_stars(self):
        _, dev = self.phone()
        bonus = self.second.one("SELECT id FROM tasks WHERE kind = 'bonus' ORDER BY id")["id"]
        store.check(self.second, bonus, MORNING)
        out = store.spend_stars(self.second, 1, "Glace", dev["id"], MORNING.replace(hour=9))
        self.assertEqual(out["history"][0]["by"], "Papa")

    def test_a_missed_slot_is_announced_for_each_child(self):
        self.phone()
        sent = []
        vapid = mock.Mock()
        Notifier(self.db, vapid, sender=lambda v, sub, msg: sent.append(msg)).tick(datetime(2026, 12, 14, 8, 16))
        self.assertEqual([m["title"] for m in sent], ["Léa · Matin terminé", "Tom · Matin terminé"])
        self.assertEqual(len({m["tag"] for m in sent}), 2)

    def test_a_name_is_required(self):
        with self.assertRaises(store.Invalid):
            store.add_child(self.db, {"name": "  "})
        self.assertEqual(len(self.db.children), 2)

    def test_the_children_come_back_after_a_restart(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"SAVEPOINTS_DATA": d}):
            first = main.open_db()
            store.add_child(first, {"name": "Tom"})
            for c in first.children.values():
                c.conn.close()
            (Path(d) / "child-2-copie.sqlite3").write_bytes(b"")
            again = main.open_db()
            self.assertEqual(store.list_children(again), [{"id": 1, "name": "Enfant 1"}, {"id": 2, "name": "Tom"}])
            for c in again.children.values():
                c.conn.close()

    def test_the_api_serves_the_child_asked_for(self):
        app = App(self.db, public_url="https://savepoints.example", static_pwa=ROOT / "pwa",
                  static_kiosk=ROOT / "kiosk", static_vendor=ROOT.parents[1] / "packages/web-vendor",
                  kiosk_origins=[], vapid=None, notifier=None)
        local, public = serve(app, "127.0.0.1", 0, local=True), serve(app, "127.0.0.1", 0, local=False)
        for s in (local, public):
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)
        L, P = (f"http://127.0.0.1:{s.server_address[1]}" for s in (local, public))
        key, _ = self.phone()

        task = self.second.one("SELECT id FROM tasks WHERE kind = 'routine' ORDER BY id")["id"]
        self.assertEqual(call(L, "POST", f"/api/tasks/{task}/check?child=2")[0], 200)
        done = [len(c.query("SELECT id FROM completions")) for c in (self.db, self.second)]
        self.assertEqual(done, [0, 1])

        self.assertEqual(call(L, "GET", "/api/board?child=3")[0], 404)
        self.assertEqual(call(L, "GET", "/api/board?child=x")[0], 404)
        self.assertEqual(call(P, "POST", "/api/children", {"name": "Zoé"})[0], 401)
        self.assertEqual(call(L, "POST", "/api/children", {"name": "Zoé"})[0], 404)
        status, zoe, _ = call(P, "POST", "/api/children", {"name": "Zoé"}, key=key)
        self.addCleanup(self.db.children[3].conn.close)
        self.assertEqual((status, zoe), (201, {"id": 3, "name": "Zoé"}))
        self.assertEqual([c["name"] for c in call(L, "GET", "/api/children")[1]], ["Léa", "Tom", "Zoé"])


if __name__ == "__main__":
    unittest.main()
