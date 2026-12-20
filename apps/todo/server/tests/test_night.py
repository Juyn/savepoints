import unittest
from datetime import date, datetime, timedelta

from savepoints_todo import store
from savepoints_todo.board import board
from savepoints_todo.db import Database
from savepoints_todo.seed import seed

MONDAY = date(2026, 12, 14)
TUESDAY = date(2026, 12, 15)


def at(day: date, hm: str) -> datetime:
    h, m = map(int, hm.split(":"))
    return datetime(day.year, day.month, day.day, h, m)


class Night(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)
        store.reset_night_failures()

    def test_defaults(self):
        s = store.night_settings(self.db)
        self.assertFalse(s["pinSet"])
        self.assertEqual(list(s["days"]), list(store.DAYS))
        for d in store.DAYS:
            self.assertEqual(s["days"][d], {"start": "22:00", "end": "07:30"})

    def test_round_trip_never_leaks_pin(self):
        days = {d: None for d in store.DAYS}
        days["mon"] = {"start": "21:00", "end": "06:45"}
        res = store.set_night_settings(self.db, {"days": days, "pin": "1234"})
        self.assertTrue(res["pinSet"])
        self.assertEqual(res, store.night_settings(self.db))
        self.assertEqual(res["days"]["mon"], {"start": "21:00", "end": "06:45"})
        self.assertIsNone(res["days"]["tue"])
        text = repr(res)
        self.assertNotIn("1234", text)
        self.assertNotIn("hash", text)
        self.assertNotIn("salt", text)

    def test_pin_alone_keeps_days(self):
        store.set_night_settings(self.db, {"pin": "1234"})
        self.assertEqual(store.night_settings(self.db)["days"]["mon"], {"start": "22:00", "end": "07:30"})

    def test_invalid_input(self):
        for pin in ("123", "12345", "abcd", 1234, ""):
            with self.assertRaisesRegex(store.Invalid, "pin must be 4 digits"):
                store.set_night_settings(self.db, {"pin": pin})
        with self.assertRaisesRegex(store.Invalid, "pin must be 4 digits"):
            store.set_night_settings(self.db, {"pin": "1234\n"})
        ok = {d: {"start": "22:00", "end": "07:30"} for d in store.DAYS}
        bad = [
            {**ok, "mon": {"start": "22:00\n", "end": "07:30"}},
            {**ok, "mon": {"start": "22:00", "end": "22:00"}},
            {**ok, "mon": {"start": "25:00", "end": "07:30"}},
            {**ok, "mon": {"start": "22:00"}},
            {**ok, "mon": "22:00"},
            {d: ok[d] for d in store.DAYS[:6]},
            {**ok, "xyz": None},
        ]
        for days in bad:
            with self.assertRaisesRegex(store.Invalid, "bad night schedule"):
                store.set_night_settings(self.db, {"days": days})
        self.assertFalse(store.night_settings(self.db)["pinSet"])

    def test_no_pin_never_locks(self):
        self.assertFalse(store.night_locked(self.db, at(MONDAY, "23:00")))

    def test_windows(self):
        store.set_night_settings(self.db, {"pin": "1234"})
        self.assertTrue(store.night_locked(self.db, at(MONDAY, "23:00")))
        self.assertTrue(store.night_locked(self.db, at(TUESDAY, "06:00")))
        self.assertFalse(store.night_locked(self.db, at(TUESDAY, "07:31")))
        self.assertFalse(store.night_locked(self.db, at(TUESDAY, "12:00")))

    def test_exact_boundaries(self):
        store.set_night_settings(self.db, {"pin": "1234"})
        self.assertTrue(store.night_locked(self.db, at(MONDAY, "22:00")))
        self.assertFalse(store.night_locked(self.db, at(MONDAY, "21:59")))
        self.assertTrue(store.night_locked(self.db, at(TUESDAY, "07:29")))
        self.assertFalse(store.night_locked(self.db, at(TUESDAY, "07:30")))

    def test_previous_day_window_survives_none_today(self):
        days = {d: {"start": "22:00", "end": "07:30"} for d in store.DAYS}
        days["tue"] = None
        store.set_night_settings(self.db, {"pin": "1234", "days": days})
        self.assertTrue(store.night_locked(self.db, at(TUESDAY, "06:00")))
        self.assertFalse(store.night_locked(self.db, at(TUESDAY, "23:00")))

    def test_same_day_window(self):
        days = {d: None for d in store.DAYS}
        days["mon"] = {"start": "13:00", "end": "14:00"}
        store.set_night_settings(self.db, {"pin": "1234", "days": days})
        self.assertTrue(store.night_locked(self.db, at(MONDAY, "13:30")))
        self.assertFalse(store.night_locked(self.db, at(MONDAY, "14:00")))
        self.assertFalse(store.night_locked(self.db, at(TUESDAY, "13:30")))

    def test_board_exposes_night_lock(self):
        self.assertFalse(board(self.db, at(MONDAY, "23:00"))["nightLock"])
        store.set_night_settings(self.db, {"pin": "1234"})
        self.assertTrue(board(self.db, at(MONDAY, "23:00"))["nightLock"])
        self.assertFalse(board(self.db, at(MONDAY, "12:00"))["nightLock"])

    def test_check_pin(self):
        store.set_night_settings(self.db, {"pin": "1234"})
        now = at(MONDAY, "23:00")
        self.assertTrue(store.check_night_pin(self.db, "1234", now))
        self.assertFalse(store.check_night_pin(self.db, "0000", now))
        self.assertFalse(store.check_night_pin(self.db, 1234, now))

    def test_lockout_after_five_failures(self):
        store.set_night_settings(self.db, {"pin": "1234"})
        now = at(MONDAY, "23:00")
        for _ in range(5):
            self.assertFalse(store.check_night_pin(self.db, "0000", now))
        with self.assertRaises(store.TooMany):
            store.check_night_pin(self.db, "1234", now + timedelta(seconds=30))
        self.assertTrue(store.check_night_pin(self.db, "1234", now + timedelta(seconds=61)))

    def test_success_resets_counter(self):
        store.set_night_settings(self.db, {"pin": "1234"})
        now = at(MONDAY, "23:00")
        for _ in range(4):
            store.check_night_pin(self.db, "0000", now)
        self.assertTrue(store.check_night_pin(self.db, "1234", now))
        for _ in range(4):
            self.assertFalse(store.check_night_pin(self.db, "0000", now))

    def test_too_many_is_invalid(self):
        self.assertTrue(issubclass(store.TooMany, store.Invalid))
