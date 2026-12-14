import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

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

    def test_static_files(self):
        req = urllib.request.urlopen(self.L + "/vendor/qrcode.js", timeout=5)
        self.assertEqual(req.status, 200)
        status, _, _ = call(self.L, "GET", "/../../etc/passwd")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
