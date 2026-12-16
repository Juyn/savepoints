import unittest
from datetime import date, datetime, timedelta

from savepoints_todo import store
from savepoints_todo.board import board, build_day, compute_mood, occurs_on
from savepoints_todo.db import Database
from savepoints_todo.seed import seed

MONDAY = date(2026, 12, 14)
WEDNESDAY = date(2026, 12, 16)
SATURDAY = date(2026, 12, 19)


def at(day: date, hm: str) -> datetime:
    h, m = map(int, hm.split(":"))
    return datetime(day.year, day.month, day.day, h, m)


class Base(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)

    def routine_ids(self, slot):
        return [r["id"] for r in self.db.query(
            "SELECT id FROM tasks WHERE kind='routine' AND slot_key=? ORDER BY position", (slot,))]

    def bonus_id(self, effort):
        return self.db.one("SELECT id FROM tasks WHERE kind='bonus' AND effort=? LIMIT 1", (effort,))["id"]


class Slots(Base):
    def test_weekday_slots(self):
        slots, _ = build_day(self.db, MONDAY)
        self.assertEqual([s.key for s in slots], ["matin", "ecole", "soir"])
        self.assertEqual(slots[0].end.strftime("%H:%M"), "08:15")

    def test_wednesday_slots(self):
        slots, _ = build_day(self.db, WEDNESDAY)
        self.assertEqual([s.key for s in slots], ["matin", "activite", "sport", "soir"])

    def test_weekend_slots(self):
        slots, _ = build_day(self.db, SATURDAY)
        self.assertEqual([(s.key, s.start.strftime("%H:%M"), s.end.strftime("%H:%M")) for s in slots],
                         [("matin", "07:00", "11:00"), ("soir", "19:30", "21:00")])


class Mood(Base):
    def mood(self, now):
        return board(self.db, now)["mood"]

    def test_encourage_during_slot(self):
        m = self.mood(at(MONDAY, "07:10"))
        self.assertEqual(m["mood"], "encourage")
        self.assertEqual(m["energy"], 0)
        self.assertIn("Encore 5 tâches", m["reason"])

    def test_energy_grows_with_checks(self):
        for tid in self.routine_ids("matin")[:2]:
            store.check(self.db, tid, at(MONDAY, "07:20"))
        m = self.mood(at(MONDAY, "07:30"))
        self.assertEqual((m["mood"], m["energy"]), ("encourage", 0.4))

    def test_joy_when_all_done(self):
        for tid in self.routine_ids("matin"):
            store.check(self.db, tid, at(MONDAY, "07:20"))
        self.assertEqual(self.mood(at(MONDAY, "07:40"))["mood"], "joy")
        self.assertEqual(self.mood(at(MONDAY, "08:30"))["mood"], "joy")      # just after the slot
        self.assertEqual(self.mood(at(MONDAY, "09:00"))["mood"], "content")  # then calmer
        self.assertEqual(self.mood(at(MONDAY, "10:00"))["mood"], "neutral")  # then back to neutral

    def test_tasks_done_ahead_of_the_slot_count(self):
        """The tablet lets the next routine be done early: it counts as soon as it is checked."""
        early = at(MONDAY, "16:00")                       # "ecole" starts at 16:30
        for tid in self.routine_ids("ecole"):
            store.check(self.db, tid, early)
        b = board(self.db, early)
        slot = next(s for s in b["slots"] if s["key"] == "ecole")
        self.assertEqual((slot["status"], slot["done"], slot["total"]), ("upcoming", slot["total"], slot["total"]))
        self.assertEqual(self.mood(at(MONDAY, "16:35"))["mood"], "joy")          # nothing left when it starts
        self.assertEqual(self.mood(at(MONDAY, "18:10"))["mood"], "joy")          # and nothing forgotten after

    def test_routine_started_ahead_matters_more_than_a_missed_slot(self):
        """"ecole" was skipped; the child starts "soir" early: the mascot follows what is being done."""
        soir = self.routine_ids("soir")
        self.assertEqual(self.mood(at(MONDAY, "18:05"))["mood"], "sad")
        store.check(self.db, soir[0], at(MONDAY, "18:06"))
        m = self.mood(at(MONDAY, "18:07"))
        self.assertEqual((m["mood"], m["slot"], m["energy"]), ("encourage", "soir", round(1 / len(soir), 2)))
        self.assertIn(f"Encore {len(soir) - 1} tâches pour : Soir", m["reason"])
        for tid in soir[1:]:
            store.check(self.db, tid, at(MONDAY, "18:08"))
        m = self.mood(at(MONDAY, "18:09"))
        self.assertEqual((m["mood"], m["energy"]), ("joy", 1))
        self.assertIn("Déjà prêt pour : Soir", m["reason"])
        self.assertEqual(self.mood(at(MONDAY, "19:00"))["mood"], "content")      # calmer while waiting
        self.assertEqual(self.mood(at(MONDAY, "19:35"))["mood"], "joy")          # the slot opens all done

    def test_unchecking_the_early_task_brings_the_missed_slot_back(self):
        tid = self.routine_ids("soir")[0]
        store.check(self.db, tid, at(MONDAY, "18:06"))
        store.uncheck(self.db, tid, now=at(MONDAY, "18:07"))
        self.assertEqual(self.mood(at(MONDAY, "18:08"))["mood"], "sad")

    def test_nothing_done_ahead_changes_nothing(self):
        self.assertEqual(self.mood(at(MONDAY, "12:00"))["mood"], "neutral")
        store.check(self.db, self.routine_ids("ecole")[0], at(MONDAY, "12:00"))
        self.assertEqual(self.mood(at(MONDAY, "12:01"))["mood"], "encourage")

    def test_pensive_with_few_forgotten(self):
        for tid in self.routine_ids("matin")[:3]:
            store.check(self.db, tid, at(MONDAY, "07:20"))
        m = self.mood(at(MONDAY, "08:20"))
        self.assertEqual(m["mood"], "pensive")
        self.assertIn("2 oublis", m["reason"])

    def test_sad_with_most_forgotten(self):
        store.check(self.db, self.routine_ids("matin")[0], at(MONDAY, "07:20"))
        self.assertEqual(self.mood(at(MONDAY, "08:20"))["mood"], "sad")

    def test_bonus_lifts_mood(self):
        store.check(self.db, self.routine_ids("matin")[0], at(MONDAY, "07:20"))
        store.check(self.db, self.bonus_id(2), at(MONDAY, "08:16"))          # 2 points = one step
        self.assertEqual(self.mood(at(MONDAY, "08:20"))["mood"], "pensive")
        store.check(self.db, self.bonus_id(3), at(MONDAY, "08:18"))          # 5 points = two steps
        self.assertEqual(self.mood(at(MONDAY, "08:20"))["mood"], "neutral")

    def test_bonus_can_be_done_twice(self):
        bid = self.bonus_id(1)
        store.check(self.db, bid, at(MONDAY, "10:00"))
        store.check(self.db, bid, at(MONDAY, "10:05"))
        self.assertEqual(len(board(self.db, at(MONDAY, "10:06"))["bonusDone"]), 2)

    def test_uncheck(self):
        tid = self.routine_ids("matin")[0]
        store.check(self.db, tid, at(MONDAY, "07:20"))
        store.uncheck(self.db, tid, now=at(MONDAY, "07:21"))
        self.assertEqual(self.mood(at(MONDAY, "07:22"))["energy"], 0)
        store.check(self.db, tid, at(MONDAY, "07:23"))
        self.assertEqual(self.mood(at(MONDAY, "07:24"))["energy"], 0.2)

    def test_celebrate_right_after_a_check(self):
        store.check(self.db, self.routine_ids("matin")[0], at(MONDAY, "07:20"))
        self.assertTrue(self.mood(at(MONDAY, "07:20") + timedelta(seconds=30))["celebrate"])
        self.assertFalse(self.mood(at(MONDAY, "07:25"))["celebrate"])


class OneOff(Base):
    def test_once(self):
        t = store.create_task(self.db, {"kind": "oneoff", "title": "Signer le cahier", "date": "2026-12-14",
                                        "slot": "soir"})
        row = self.db.one("SELECT * FROM tasks WHERE id=?", (t["id"],))
        self.assertTrue(occurs_on(row, MONDAY))
        self.assertFalse(occurs_on(row, MONDAY + timedelta(days=7)))
        slots, _ = build_day(self.db, MONDAY)
        self.assertIn("Signer le cahier", [x.title for x in slots[-1].tasks])

    def test_repeat_weekly(self):
        t = store.create_task(self.db, {"kind": "oneoff", "title": "Sortir les poubelles", "date": "2026-12-14",
                                        "repeat": [0, 3]})
        row = self.db.one("SELECT * FROM tasks WHERE id=?", (t["id"],))
        self.assertTrue(occurs_on(row, MONDAY + timedelta(days=7)))
        self.assertTrue(occurs_on(row, MONDAY + timedelta(days=3)))
        self.assertFalse(occurs_on(row, MONDAY + timedelta(days=1)))
        self.assertFalse(occurs_on(row, MONDAY - timedelta(days=7)))

    def test_without_slot_goes_to_the_day(self):
        store.create_task(self.db, {"kind": "oneoff", "title": "Appeler mamie", "date": "2026-12-14"})
        _, day_tasks = build_day(self.db, MONDAY)
        self.assertEqual([t.title for t in day_tasks], ["Appeler mamie"])

    def test_slot_missing_that_day_goes_to_the_day(self):
        store.create_task(self.db, {"kind": "oneoff", "title": "Sac de piscine", "date": "2026-12-14",
                                    "slot": "sport"})   # 'sport' only exists on Wednesday
        _, day_tasks = build_day(self.db, MONDAY)
        self.assertEqual([t.title for t in day_tasks], ["Sac de piscine"])

    def test_require_bonus(self):
        t = store.require_bonus(self.db, self.bonus_id(3), "2026-12-14", "soir", None)
        self.assertTrue(t["mandatory"])
        self.assertEqual((t["kind"], t["slot"]), ("oneoff", "soir"))

    def test_invalid_input(self):
        with self.assertRaises(store.Invalid):
            store.create_task(self.db, {"kind": "oneoff", "title": ""})
        with self.assertRaises(store.Invalid):
            store.create_task(self.db, {"kind": "oneoff", "title": "x", "repeat": [9]})


class Pairing(Base):
    def test_pair_once(self):
        token, _ = store.create_pairing(self.db)
        key = store.pair(self.db, token, "Téléphone de test")
        self.assertIsNotNone(store.device_for_key(self.db, key))
        with self.assertRaises(store.Invalid):
            store.pair(self.db, token, "Encore")

    def test_expired(self):
        token, _ = store.create_pairing(self.db, now=datetime.now() - timedelta(hours=1))
        with self.assertRaises(store.Invalid):
            store.pair(self.db, token, "x")

    def test_revoke(self):
        token, _ = store.create_pairing(self.db)
        key = store.pair(self.db, token, "x")
        dev = store.device_for_key(self.db, key)
        store.revoke_device(self.db, dev["id"])
        self.assertIsNone(store.device_for_key(self.db, key))


if __name__ == "__main__":
    unittest.main()


class BonusLock(Base):
    def lock(self, hm, day=MONDAY):
        return board(self.db, at(day, hm))["bonusLock"]

    def check_all(self, slot, hm):
        for i in self.routine_ids(slot):
            store.check(self.db, i, now=at(MONDAY, hm))

    def mandatory_count(self, slot):
        return self.db.one("SELECT COUNT(*) AS n FROM tasks WHERE kind='routine' AND slot_key=? AND mandatory=1",
                           (slot,))["n"]

    def test_before_first_slot_open(self):
        self.assertIsNone(self.lock("06:30"))

    def test_active_slot_unfinished_locks(self):
        b = board(self.db, at(MONDAY, "07:20"))
        label = self.db.one("SELECT label FROM slots WHERE key='matin' LIMIT 1")["label"]
        self.assertEqual(b["bonusLock"], {"slot": "matin", "label": label,
                                          "remaining": self.mandatory_count("matin")})
        self.assertEqual(b["bonusAccess"], "after_routine")

    def test_active_slot_done_opens(self):
        self.check_all("matin", "07:10")
        self.assertIsNone(self.lock("07:20"))

    def test_between_slots_uses_last_ended(self):
        # 08:30 is inside the gap between "matin" (ends 08:15) and "ecole" (starts 16:30)
        self.assertEqual(self.lock("08:30")["slot"], "matin")
        self.check_all("matin", "07:10")
        self.assertIsNone(self.lock("08:30"))

    def test_uncheck_relocks(self):
        self.check_all("matin", "07:10")
        store.uncheck(self.db, self.routine_ids("matin")[0], now=at(MONDAY, "07:15"))
        self.assertEqual(self.lock("07:20")["remaining"], 1)

    def test_next_slot_relocks(self):
        self.check_all("matin", "07:10")
        self.assertIsNone(self.lock("16:00"))
        self.assertEqual(self.lock("16:30")["slot"], "ecole")

    def test_slot_without_mandatory_is_done(self):
        self.db.execute("UPDATE tasks SET mandatory=0 WHERE kind='routine' AND slot_key='matin'")
        self.assertIsNone(self.lock("07:20"))

    def test_free_never_locks(self):
        store.set_setting(self.db, "bonus_access", "free")
        b = board(self.db, at(MONDAY, "07:20"))
        self.assertIsNone(b["bonusLock"])
        self.assertEqual(b["bonusAccess"], "free")
