import json
import types
import unittest
from datetime import datetime
from unittest import mock

from savepoints_todo import store, voice
from savepoints_todo.board import board
from savepoints_todo.db import Database
from savepoints_todo.seed import seed

MORNING = datetime(2026, 12, 14, 7, 20)      # Monday, during "Matin"


class FakeErrors:
    """The exception classes Voice catches, as in the anthropic package."""

    class APIError(Exception):
        def __init__(self, message="", status_code=400):
            super().__init__(message)
            self.message, self.status_code = message, status_code

    class APIStatusError(APIError): pass
    class AuthenticationError(APIStatusError): pass
    class PermissionDeniedError(APIStatusError): pass
    class PaymentRequiredError(APIStatusError): pass
    class BadRequestError(APIStatusError): pass
    class RateLimitError(APIStatusError): pass
    class APIConnectionError(APIError): pass


def fake_voice(db, reply=None, error=None):
    v = voice.Voice.__new__(voice.Voice)
    v.db, v.day_context, v.status, v.retry_at = db, (lambda now: {"routines": ["Matin"]}), "on", None
    v.anthropic = FakeErrors
    calls = []

    def create(**kw):
        calls.append(kw)
        if error:
            raise error
        return types.SimpleNamespace(stop_reason="end_turn",
                                     content=[types.SimpleNamespace(type="text", text=json.dumps(reply))])

    v.client = types.SimpleNamespace(beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
    return v, calls


def full_reply(**over):
    data = {k: [f"{k} !"] for k in list(voice.SITUATIONS) + list(voice.EVENTS)}
    data.update(over)
    return data


class Voice(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.conn.close)
        seed(self.db)

    def test_without_a_pool_the_bubble_keeps_the_built_in_sentence(self):
        b = board(self.db, MORNING)
        self.assertEqual(b["mood"]["line"], b["mood"]["reason"])
        self.assertEqual(b["mood"]["say"]["key"], "encourage")
        self.assertEqual(b["cheers"], {})

    def test_a_generated_pool_feeds_the_bubble_and_the_events(self):
        v, calls = fake_voice(self.db, full_reply(encourage=["Plus que {n} pour {routine}, {n} !"],
                                                  check=["Et hop !"]))
        self.assertTrue(v.refresh(MORNING, v._wanted_key(MORNING)))
        b = board(self.db, MORNING)
        left = b["mood"]["say"]["n"]
        self.assertEqual(b["mood"]["line"], f"Plus que {left} pour Matin, {left} !")
        self.assertEqual(b["cheers"]["check"], ["Et hop !"])
        self.assertEqual(calls[0]["model"], "claude-sonnet-5-5")

    def test_the_prompt_carries_the_first_name_and_nicknames(self):
        store.set_child(self.db, {"name": "Léo", "nicknames": "Loulou, Petit dragon, Loulou"})
        self.assertEqual(store.get_child(self.db)["nicknames"], ["Loulou", "Petit dragon"])
        v, calls = fake_voice(self.db, full_reply())
        v.refresh(MORNING, v._wanted_key(MORNING))
        prompt = calls[0]["messages"][0]["content"]
        self.assertIn("Léo", prompt)
        self.assertIn("Loulou, Petit dragon", prompt)

    def test_situations_and_events_have_distinct_names(self):
        required = voice._schema()["required"]
        self.assertEqual(len(required), len(set(required)))

    def test_a_rejected_request_retries_soon(self):
        v, _ = fake_voice(self.db, error=FakeErrors.BadRequestError("Invalid JSON Schema"))
        v.refresh(MORNING, v._wanted_key(MORNING))
        self.assertLessEqual((v.retry_at - MORNING).total_seconds(), 3600)

    def test_lines_too_long_or_with_unknown_braces_are_dropped(self):
        kept = voice._clean("encourage", ["Go {n} !", "x" * 200, "Salut {prenom}", 42, "  Bravo   toi  "])
        self.assertEqual(kept, ["Go {n} !", "Bravo toi"])
        self.assertEqual(voice._clean("idle", ["Il reste {n}"]), [])      # idle has no number

    def test_the_line_stays_put_between_two_polls(self):
        v, _ = fake_voice(self.db, full_reply(encourage=[f"Ligne {i}" for i in range(6)]))
        v.refresh(MORNING, v._wanted_key(MORNING))
        first = board(self.db, MORNING)["mood"]["line"]
        self.assertEqual(board(self.db, MORNING.replace(second=5))["mood"]["line"], first)

    def test_yesterdays_pool_is_not_used(self):
        v, _ = fake_voice(self.db, full_reply(encourage=["Hier"]))
        v.refresh(MORNING, v._wanted_key(MORNING))
        tomorrow = MORNING.replace(day=15)
        b = board(self.db, tomorrow)
        self.assertEqual(b["mood"]["line"], b["mood"]["reason"])

    def test_no_credit_falls_back_and_waits_before_trying_again(self):
        v, _ = fake_voice(self.db, error=FakeErrors.BadRequestError("Your credit balance is too low"))
        self.assertFalse(v.refresh(MORNING, v._wanted_key(MORNING)))
        self.assertIn("crédit", v.status)
        self.assertGreaterEqual((v.retry_at - MORNING).total_seconds(), 5 * 3600)
        b = board(self.db, MORNING)
        self.assertEqual(b["mood"]["line"], b["mood"]["reason"])

    def test_network_errors_retry_sooner(self):
        v, _ = fake_voice(self.db, error=FakeErrors.APIConnectionError("down"))
        v.refresh(MORNING, v._wanted_key(MORNING))
        self.assertLessEqual((v.retry_at - MORNING).total_seconds(), 3600)

    def test_a_refusal_falls_back(self):
        v, _ = fake_voice(self.db, full_reply())
        v.client.beta.messages.create = lambda **kw: types.SimpleNamespace(stop_reason="refusal", content=[])
        self.assertFalse(v.refresh(MORNING, v._wanted_key(MORNING)))
        self.assertIsNone(voice.pool(self.db))

    def test_changing_the_child_drops_the_old_pool(self):
        v, _ = fake_voice(self.db, full_reply())
        v.refresh(MORNING, v._wanted_key(MORNING))
        v.wake = mock.Mock()
        v.profile_changed()
        self.assertIsNone(voice.pool(self.db))

    def test_without_the_package_or_a_key_the_voice_is_off(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            v = voice.Voice(self.db, lambda now: {})
        self.assertIsNone(v.client)
        self.assertTrue(v.status.startswith("off"))


if __name__ == "__main__":
    unittest.main()
