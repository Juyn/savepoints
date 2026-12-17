import json
import unittest
from pathlib import Path

from savepoints_todo import missions, store
from savepoints_todo.api import App, serve
from savepoints_todo.db import Database
from savepoints_todo.seed import seed

from .test_api import call

ROOT = Path(__file__).resolve().parents[2]


class FakeClaude(missions.Claude):
    """Answers like Claude would, and keeps what was sent."""

    def __init__(self, reading=None, mission=None, error=None):
        super().__init__()
        self.fake = False
        self.calls = []
        self.reading = reading or missions.fake_reading(None)
        self.mission = mission or missions.fake_mission()
        self.error = error

    def ask(self, system, content, schema, max_tokens):
        self.calls.append({"system": system, "content": content, "schema": schema})
        if self.error:
            raise missions.Unavailable(self.error)
        return json.loads(json.dumps(self.reading if schema is missions.READ_SCHEMA else self.mission))


class Missions(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)
        store.set_child(self.db, {"name": "Kylo", "nicknames": ["Ky"]})
        self.claude = FakeClaude()
        self.svc = missions.Missions(self.db, self.claude)

    def play(self):
        m = self.svc.create({"text": "Conjugue jouer au présent, Kylo."}, None, wait=True)
        self.assertEqual(m["status"], "read")
        m = self.svc.build(m["id"], {"world": "dinos", "energy": "ok"}, wait=True)
        self.assertEqual(m["status"], "ready")
        return m

    def test_full_flow_gives_a_treasure(self):
        m = self.play()
        self.assertEqual(len(m["mission"]["trials"]), 3)
        self.assertEqual(m["mission"]["trials"][0]["items"][0]["answerMode"], "choose")
        first = m["mission"]["trials"][0]
        self.assertIn("-ons", first["items"][0]["choices"])
        self.assertTrue(first["lesson"]["table"] and first["lesson"]["steps"] and first["takeaway"])
        self.assertTrue(first["items"][0]["explain"])
        self.svc.save_progress(m["id"], {"trial": 1, "items": {"1.1": {"hints": 2, "tries": 1, "done": True}}})
        done = self.svc.finish(m["id"], {"helped": ["les indices"]})
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["report"]["hints"], 2)
        self.assertEqual(done["report"]["hardest"], "Pistache a écrit « vous jouer ». Quelle est la bonne forme ?")
        t = missions.treasures(self.db)
        self.assertEqual(len(t["items"]), 1)
        self.assertEqual(t["items"][0]["name"], "Cristal des verbes")
        self.assertEqual(next(w for w in t["worlds"] if w["key"] == "dinos")["count"], 1)
        missions.revoke_treasure(self.db, t["items"][0]["id"])
        self.assertEqual(missions.treasures(self.db)["items"], [])

    def test_the_child_name_never_reaches_claude(self):
        missions.set_profile(self.db, {"difficulties": "Kylo fatigue à l'écrit, Ky se décourage vite."})
        self.play()
        sent = json.dumps([c["system"] for c in self.claude.calls] + [c["content"] for c in self.claude.calls], ensure_ascii=False)
        self.assertNotIn("Kylo", sent)
        self.assertNotIn("Ky ", sent)
        self.assertIn("l'enfant fatigue", sent)
        self.assertIn("{enfant}", self.claude.calls[1]["system"])

    def test_tired_child_gets_two_trials(self):
        m = self.svc.create({"text": "x"}, None, wait=True)
        self.svc.build(m["id"], {"world": "foot", "energy": "tired"}, wait=True)
        self.assertIn("2 épreuves", self.claude.calls[-1]["system"])
        self.assertIn("fatigué", self.claude.calls[-1]["system"])

    def test_photo_is_sent_and_not_stored(self):
        m = self.svc.create({"image": {"media_type": "image/jpeg", "data": "QUJD"}}, None, wait=True)
        self.assertEqual(self.claude.calls[0]["content"][0]["type"], "image")
        row = self.db.one("SELECT * FROM missions WHERE id = ?", (m["id"],))
        self.assertNotIn("QUJD", json.dumps(dict(row)))

    def test_bad_input(self):
        with self.assertRaises(store.Invalid):
            self.svc.create({}, None)
        with self.assertRaises(store.Invalid):
            self.svc.create({"image": {"media_type": "image/gif", "data": "x"}}, None)
        m = self.svc.create({"text": "x"}, None, wait=True)
        with self.assertRaises(store.Invalid):
            self.svc.build(m["id"], {"world": "pirates"})
        with self.assertRaises(store.Invalid):
            self.svc.build(m["id"], {"world": "autre"})          # another universe needs its name
        with self.assertRaises(store.Invalid):
            missions.set_profile(self.db, {"grade": "6e"})

    def test_unavailable_claude_fails_softly(self):
        self.claude.error = "pas de clé ANTHROPIC_API_KEY sur la tablette"
        m = self.svc.create({"text": "x"}, None, wait=True)
        self.assertEqual(m["status"], "failed")
        self.assertIn("ANTHROPIC_API_KEY", m["error"])

    def test_other_universe_keeps_its_name(self):
        m = self.svc.create({"text": "x"}, None, wait=True)
        m = self.svc.build(m["id"], {"world": "autre", "worldName": "  Les   pirates "}, wait=True)
        self.assertEqual(m["world"], "autre")
        self.assertEqual(m["mission"]["worldName"], "Les pirates")
        self.assertIn("Les pirates", missions.build_prompt(self.db, m["reading"], "autre", "ok", "Les pirates")[0])

    def test_unreadable_homework(self):
        self.claude.reading = {**missions.fake_reading(None), "ok": False, "problem": "Photo floue.", "tasks": []}
        m = self.svc.create({"text": "x"}, None, wait=True)
        self.assertFalse(m["reading"]["ok"])
        with self.assertRaises(store.Invalid):
            self.svc.build(m["id"], {"world": "dinos"})

    def test_clean_mission_repairs_what_it_can(self):
        raw = missions.fake_mission()
        raw["trials"][0]["items"][0]["hints"] = ["un seul"]
        raw["trials"][0]["items"][1]["answer_mode"] = "chanter"
        raw["trials"][0]["items"][0]["choices"] = ["-ez", "-ent"]   # QCM without its answer
        raw["trials"][0]["lesson"] = "pas un objet"
        raw["trials"][1]["items"] = []
        out = missions.clean_mission(raw, 3)
        self.assertEqual(len(out["trials"]), 2)
        self.assertEqual(len(out["trials"][0]["items"][0]["hints"]), 3)
        self.assertEqual(out["trials"][0]["items"][1]["answerMode"], "say")
        self.assertEqual(out["trials"][0]["items"][0]["answerMode"], "type")
        self.assertEqual(out["trials"][0]["lesson"], {"rule": "", "table": [], "steps": [], "tip": ""})
        with self.assertRaises(missions.Unavailable):
            missions.clean_mission({"trials": []}, 3)

    def test_profile_defaults_and_update(self):
        self.assertEqual(missions.get_profile(self.db)["grade"], "CE2")
        p = missions.set_profile(self.db, {"grade": "CM1", "visibleTimer": True, "maxMinutes": 300})
        self.assertEqual((p["grade"], p["visibleTimer"], p["maxMinutes"]), ("CM1", True, 60))


class MissionsApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = Database(":memory:")
        seed(cls.db)
        cls.app = App(cls.db, public_url="https://savepoints.example", static_pwa=ROOT / "pwa",
                      static_kiosk=ROOT / "kiosk", static_vendor=ROOT.parents[1] / "packages/web-vendor",
                      kiosk_origins=[], vapid=None, notifier=None,
                      missions=missions.Missions(cls.db, FakeClaude()), static_missions=ROOT / "missions")
        cls.httpd = serve(cls.app, "127.0.0.1", 0, local=False)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        token, _ = store.create_pairing(cls.db)
        cls.key = store.pair(cls.db, token, "Laptop")

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def test_needs_a_key(self):
        self.assertEqual(call(self.base, "GET", "/api/missions")[0], 401)

    def test_flow_over_http(self):
        st, m, _ = call(self.base, "POST", "/api/missions", {"text": "Conjugue jouer"}, key=self.key)
        self.assertEqual(st, 201)
        for _ in range(50):
            m = call(self.base, "GET", f"/api/missions/{m['id']}", key=self.key)[1]
            if m["status"] != "reading":
                break
            import time
            time.sleep(0.05)
        self.assertEqual(m["status"], "read")
        st, m, _ = call(self.base, "POST", f"/api/missions/{m['id']}/build", {"world": "espace"}, key=self.key)
        self.assertEqual(st, 200)
        drafts = call(self.base, "GET", "/api/missions/open", key=self.key)[1]
        self.assertTrue(any(d["id"] == m["id"] for d in drafts))
        self.assertEqual(call(self.base, "GET", "/api/missions/info", key=self.key)[1]["worlds"][0]["key"], "minecraft")

    def test_static_pages(self):
        import urllib.request
        for path in ("/missions/", "/missions/missions.js", "/missions/worlds.js", "/missions/pistache.js", "/missions/pistache.webp"):
            with urllib.request.urlopen(self.base + path, timeout=5) as r:
                self.assertEqual(r.status, 200, path)
