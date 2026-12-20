import json
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from savepoints_todo import store
from savepoints_todo.api import App, serve
from savepoints_todo.db import Database
from savepoints_todo.seed import seed

ROOT = Path(__file__).resolve().parents[2]


def call(base, method, path, body=None, key=None, origin=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    if origin:
        headers["Origin"] = origin
    req = urllib.request.Request(base + path, method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read() or b"null"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null"), dict(e.headers)


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = Database(":memory:")
        seed(cls.db)
        cls.app = App(cls.db, public_url="https://savepoints.example", static_pwa=ROOT / "pwa",
                      static_kiosk=ROOT / "kiosk", static_vendor=ROOT.parents[1] / "packages/web-vendor",
                      kiosk_origins=["http://127.0.0.1:8080"], vapid=None, notifier=None)
        cls.local = serve(cls.app, "127.0.0.1", 0, local=True)
        cls.public = serve(cls.app, "127.0.0.1", 0, local=False)
        cls.L = f"http://127.0.0.1:{cls.local.server_address[1]}"
        cls.P = f"http://127.0.0.1:{cls.public.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.local.shutdown()
        cls.public.shutdown()
        cls.local.server_close()
        cls.public.server_close()
        cls.db.conn.close()

    def pair(self):
        _, p, _ = call(self.L, "POST", "/local/pairing")
        token = p["url"].split("#pair=")[1]
        status, res, _ = call(self.P, "POST", "/api/pair", {"token": token, "name": "Test"})
        self.assertEqual(status, 200)
        return res["key"]

    def test_kiosk_reads_board_with_cors(self):
        status, b, headers = call(self.L, "GET", "/api/board", origin="http://127.0.0.1:8080")
        self.assertEqual(status, 200)
        self.assertIn("mood", b)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:8080")

    def test_kiosk_cannot_edit_tasks(self):
        status, _, _ = call(self.L, "POST", "/api/tasks", {"title": "x"})
        self.assertEqual(status, 404)

    def test_public_needs_a_key(self):
        status, _, _ = call(self.P, "GET", "/api/board")
        self.assertEqual(status, 401)
        status, _, _ = call(self.P, "GET", "/api/board", key="nope")
        self.assertEqual(status, 401)

    def test_night_lock_settings_and_unlock(self):
        store.reset_night_failures()
        key = self.pair()
        status, s, _ = call(self.P, "GET", "/api/night-lock", key=key)
        self.assertEqual(status, 200)
        self.assertEqual(set(s), {"pinSet", "days"})
        status, _, _ = call(self.P, "PUT", "/api/night-lock", {"pin": "12"}, key=key)
        self.assertEqual(status, 400)
        status, s, _ = call(self.P, "PUT", "/api/night-lock", {"pin": "4321"}, key=key)
        self.assertEqual(status, 200)
        self.assertTrue(s["pinSet"])
        self.assertNotIn("4321", json.dumps(s))
        status, _, _ = call(self.P, "PUT", "/api/night-lock", {"pin": "4321"})
        self.assertEqual(status, 401)
        status, _, _ = call(self.L, "POST", "/api/night-unlock", {"pin": "4321"})
        self.assertEqual(status, 200)
        status, body, _ = call(self.L, "POST", "/api/night-unlock", {"pin": "0000"})
        self.assertEqual((status, body), (400, {"error": "wrong pin"}))
        status, _, _ = call(self.P, "POST", "/api/night-unlock", {"pin": "4321"}, key=key)
        self.assertEqual(status, 404)
        store.reset_night_failures()

    def test_holidays_settings(self):
        key = self.pair()
        status, h, _ = call(self.P, "GET", "/api/holidays", key=key)
        self.assertEqual((status, h), (200, {"periods": []}))
        period = {"from": "2026-12-19", "to": "2027-01-03"}
        status, h, _ = call(self.P, "PUT", "/api/holidays", {"periods": [period]}, key=key)
        self.assertEqual((status, h), (200, {"periods": [period]}))
        status, _, _ = call(self.P, "PUT", "/api/holidays", {"periods": [{"from": "2027-01-03", "to": "2026-12-19"}]}, key=key)
        self.assertEqual(status, 400)
        status, _, _ = call(self.P, "PUT", "/api/holidays", {"periods": []})
        self.assertEqual(status, 401)
        status, _, _ = call(self.P, "GET", "/api/holidays")
        self.assertEqual(status, 401)
        call(self.P, "PUT", "/api/holidays", {"periods": []}, key=key)

    def test_night_unlock_lockout(self):
        store.reset_night_failures()
        key = self.pair()
        call(self.P, "PUT", "/api/night-lock", {"pin": "4321"}, key=key)
        t0 = datetime(2026, 12, 14, 23, 0)
        with mock.patch("savepoints_todo.clock.now", return_value=t0):
            for _ in range(5):
                status, _, _ = call(self.L, "POST", "/api/night-unlock", {"pin": "0000"})
                self.assertEqual(status, 400)
            status, _, _ = call(self.L, "POST", "/api/night-unlock", {"pin": "4321"})
            self.assertEqual(status, 429)
        with mock.patch("savepoints_todo.clock.now", return_value=t0 + timedelta(seconds=61)):
            status, _, _ = call(self.L, "POST", "/api/night-unlock", {"pin": "4321"})
            self.assertEqual(status, 200)
        store.reset_night_failures()

    def test_kiosk_pairing_shown_until_used(self):
        _, p, _ = call(self.L, "POST", "/local/pairing")
        _, shown, _ = call(self.L, "GET", "/api/pairing/kiosk")
        self.assertEqual(shown["url"], p["url"])
        call(self.P, "POST", "/api/pair", {"token": p["url"].split("#pair=")[1], "name": "x"})
        _, shown, _ = call(self.L, "GET", "/api/pairing/kiosk")
        self.assertIsNone(shown)

    def test_adult_flow(self):
        key = self.pair()
        status, t, _ = call(self.P, "POST", "/api/tasks",
                            {"kind": "oneoff", "title": "Signer le carnet", "slot": "soir"}, key=key)
        self.assertEqual(status, 201)
        status, _, _ = call(self.P, "PATCH", f"/api/tasks/{t['id']}", {"repeat": [0, 1]}, key=key)
        self.assertEqual(status, 200)
        status, b, _ = call(self.L, "POST", f"/api/tasks/{t['id']}/check")
        self.assertEqual(status, 200)
        status, _, _ = call(self.P, "POST", f"/api/tasks/{t['id']}/uncheck", key=key)
        self.assertEqual(status, 200)
        status, err, _ = call(self.P, "POST", "/api/tasks", {"kind": "oneoff", "title": ""}, key=key)
        self.assertEqual((status, "title" in err["error"]), (400, True))
        status, devices, _ = call(self.P, "GET", "/api/devices", key=key)
        self.assertTrue(any(d["name"] == "Test" for d in devices))

    # a Monday morning inside the seeded `matin` slot, whose routine is not done
    MORNING = datetime(2026, 12, 14, 7, 20)

    def bonus_id(self):
        return self.db.one("SELECT id FROM tasks WHERE kind = 'bonus' AND active = 1 ORDER BY id")["id"]

    def test_check_locked_bonus_refused(self):
        before = store.stars(self.db)["balance"]
        with mock.patch("savepoints_todo.clock.now", return_value=self.MORNING):
            status, err, _ = call(self.L, "POST", f"/api/tasks/{self.bonus_id()}/check")
        self.assertEqual(status, 400)
        self.assertIn("bonus locked", err["error"])
        self.assertEqual(store.stars(self.db)["balance"], before)

    def test_check_bonus_when_free(self):
        key = self.pair()
        try:
            status, res, _ = call(self.P, "PUT", "/api/bonus-access", {"access": "free"}, key=key)
            self.assertEqual((status, res), (200, {"access": "free"}))
            with mock.patch("savepoints_todo.clock.now", return_value=self.MORNING):
                status, _, _ = call(self.L, "POST", f"/api/tasks/{self.bonus_id()}/check")
            self.assertEqual(status, 200)
        finally:
            call(self.P, "PUT", "/api/bonus-access", {"access": "after_routine"}, key=key)

    def test_bonus_access_invalid(self):
        key = self.pair()
        status, _, _ = call(self.P, "PUT", "/api/bonus-access", {"access": "never"}, key=key)
        self.assertEqual(status, 400)

    def test_bonus_access_requires_device(self):
        status, _, _ = call(self.P, "PUT", "/api/bonus-access", {"access": "free"})
        self.assertEqual(status, 401)

    def test_static_files(self):
        req = urllib.request.urlopen(self.L + "/vendor/qrcode.js", timeout=5)
        self.assertEqual(req.status, 200)
        status, _, _ = call(self.L, "GET", "/../../etc/passwd")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
