"""Push notifications to the adults' phones, each filtered by the device's own choices."""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timedelta

from . import webpush
from . import clock
from .board import build_day
from .db import Database

log = logging.getLogger("savepoints.notify")

REMINDER_BEFORE_END = timedelta(minutes=15)
LATE_LIMIT = timedelta(minutes=30)   # after a restart, don't announce old events


class Notifier:
    def __init__(self, db: Database, vapid: webpush.Vapid | None, sender=webpush.send):
        self.db = db
        self.vapid = vapid
        self.sender = sender
        self._stop = threading.Event()

    # ------------------------------------------------------------ sending

    def _once(self, key: str) -> bool:
        """True the first time a key is seen: a notification is sent once."""
        with self.db.lock:
            cur = self.db.conn.execute("INSERT OR IGNORE INTO events (key) VALUES (?)", (key,))
            return cur.rowcount == 1

    def notify(self, kind: str, title: str, body: str, url: str = "/") -> int:
        if not self.vapid:
            return 0
        sent = 0
        for d in self.db.query("SELECT id, push_subscription, notify FROM devices "
                               "WHERE revoked_at IS NULL AND push_subscription IS NOT NULL"):
            if kind not in json.loads(d["notify"]):
                continue
            try:
                self.sender(self.vapid, json.loads(d["push_subscription"]),
                            {"title": title, "body": body, "url": url, "tag": kind})
                sent += 1
            except webpush.PushGone:
                self.db.execute("UPDATE devices SET push_subscription = NULL WHERE id = ?", (d["id"],))
            except Exception:  # a push service being down must not stop the loop
                log.exception("push to device %s failed", d["id"])
        return sent

    def notify_device(self, device_id: int) -> int:
        """A test notification to one phone, from the notification center."""
        d = self.db.one("SELECT push_subscription FROM devices WHERE id = ? AND push_subscription IS NOT NULL",
                        (device_id,))
        if not d or not self.vapid:
            return 0
        self.sender(self.vapid, json.loads(d["push_subscription"]),
                    {"title": "Savepoints", "body": "Les notifications fonctionnent 👍", "url": "/", "tag": "test"})
        return 1

    def bonus_done(self, title: str) -> None:
        threading.Thread(target=self.notify, daemon=True,
                         args=("bonus_done", "Tâche bonus ✨", f"{title} : c'est fait !")).start()

    # ------------------------------------------------------------ scheduled checks

    def tick(self, now: datetime | None = None) -> list[str]:
        now = now or clock.now()
        day = now.date().isoformat()
        slots, _ = build_day(self.db, now.date())
        fired = []
        for s in slots:
            req = s.required
            if not req:
                continue
            # 15 minutes before the end: mandatory tasks still to do
            if s.end - REMINDER_BEFORE_END <= now < s.end:
                left = [t for t in req if not t.done]
                if left and self._once(f"mandatory_reminder:{day}:{s.key}"):
                    names = ", ".join(t.title for t in left[:3]) + ("…" if len(left) > 3 else "")
                    self.notify("mandatory_reminder", f"{s.label} : plus que 15 min",
                                f"Encore à faire : {names}")
                    fired.append(f"reminder:{s.key}")
            # the slot just ended
            if s.end <= now < s.end + LATE_LIMIT:
                missed = s.missed
                kind = "slot_missed" if missed else "slot_done"
                if self._once(f"slot_end:{day}:{s.key}"):
                    if missed:
                        self.notify(kind, f"{s.label} terminé",
                                    f"{missed} tâche{'s' if missed > 1 else ''} oubliée{'s' if missed > 1 else ''}")
                    else:
                        self.notify(kind, f"{s.label} réussi 🎉", "Toutes les tâches ont été faites.")
                    fired.append(f"{kind}:{s.key}")
        return fired

    def run(self, every: float = 30) -> None:
        while not self._stop.wait(every):
            try:
                self.tick()
            except Exception:
                log.exception("notifier tick failed")

    def start(self) -> None:
        threading.Thread(target=self.run, daemon=True, name="notifier").start()

    def stop(self) -> None:
        self._stop.set()
