"""What the child sees: the day's slots, their tasks, and the mascot's mood.

The mood rules (validated with the family):
- during a slot the mascot encourages, and brightens with each task done;
- everything done: joy;
- a slot ended with a few tasks forgotten: pensive; most of them forgotten: sad;
- between two slots, a next routine started ahead of its time counts like a running one (encourage,
  then happy once it is all done), whatever happened in the slot before;
- the mood drifts back to neutral after a while, so a missed morning doesn't spoil the evening;
- bonus tasks lift the mood one or more steps.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from . import clock, store, voice
from .db import Database

AFTERMATH = timedelta(minutes=90)     # how long the outcome of a slot is shown
JOY_AFTER_SLOT = timedelta(minutes=30)
BONUS_WINDOW = timedelta(hours=3)     # how long a bonus keeps lifting the mood
CELEBRATE = timedelta(seconds=90)     # animation after a check
EFFORT_POINTS = {1: 1, 2: 2, 3: 3}
POINTS_PER_STEP = 2
LADDER = ["sad", "pensive", "neutral", "content", "joy"]


def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def _days(csv: str | None) -> set[int]:
    return {int(x) for x in csv.split(",") if x.strip() != ""} if csv else set()


@dataclass
class Task:
    id: int
    kind: str
    title: str
    icon: str
    slot_key: str | None
    mandatory: bool
    effort: int
    steps: list[str] | None
    done: bool = False
    done_at: str | None = None

    def as_dict(self) -> dict:
        return {
            "id": self.id, "kind": self.kind, "title": self.title, "icon": self.icon,
            "slot": self.slot_key, "mandatory": self.mandatory, "effort": self.effort,
            "steps": self.steps, "done": self.done, "doneAt": self.done_at,
        }


@dataclass
class Slot:
    key: str
    label: str
    start: datetime
    end: datetime
    tasks: list[Task] = field(default_factory=list)

    def status(self, now: datetime) -> str:
        if now < self.start:
            return "upcoming"
        if now < self.end:
            return "active"
        return "ended"

    @property
    def required(self) -> list[Task]:
        return [t for t in self.tasks if t.mandatory]

    @property
    def missed(self) -> int:
        return sum(1 for t in self.required if not t.done)

    def as_dict(self, now: datetime) -> dict:
        req = self.required
        return {
            "key": self.key, "label": self.label,
            "start": self.start.strftime("%H:%M"), "end": self.end.strftime("%H:%M"),
            "status": self.status(now),
            "done": sum(1 for t in req if t.done), "total": len(req),
            "tasks": [t.as_dict() for t in self.tasks],
        }


def slots_for(db: Database, day: date) -> list[Slot]:
    wd = day.weekday()
    out = []
    for r in db.query("SELECT * FROM slots ORDER BY start, position"):
        if wd in _days(r["weekdays"]):
            out.append(Slot(
                key=r["key"], label=r["label"],
                start=datetime.combine(day, _hm(r["start"])),
                end=datetime.combine(day, _hm(r["end"])),
            ))
    return out


def _task(r, done_rows: dict) -> Task:
    c = done_rows.get(r["id"])
    return Task(
        id=r["id"], kind=r["kind"], title=r["title"], icon=r["icon"], slot_key=r["slot_key"],
        mandatory=bool(r["mandatory"]), effort=r["effort"],
        steps=json.loads(r["steps"]) if r["steps"] else None,
        done=c is not None, done_at=c,
    )


def occurs_on(row, day: date) -> bool:
    """Whether a one-off (possibly repeating) task is due on `day`."""
    if not row["date"]:
        return False
    first = date.fromisoformat(row["date"])
    if day < first:
        return False
    repeat = _days(row["repeat_days"])
    if not repeat:
        return day == first
    return day.weekday() in repeat


def build_day(db: Database, day: date) -> tuple[list[Slot], list[Task]]:
    """The day's slots with their tasks, and the tasks 'dans la journée'."""
    slots = slots_for(db, day)
    by_key = {}
    for s in slots:
        by_key.setdefault(s.key, s)  # one slot per key per day
    done = {
        r["task_id"]: r["done_at"]
        for r in db.query(
            "SELECT task_id, MIN(done_at) AS done_at FROM completions "
            "WHERE day = ? AND undone_at IS NULL GROUP BY task_id",
            (day.isoformat(),),
        )
    }
    day_tasks: list[Task] = []
    holiday = store.is_holiday(db, day)
    for r in db.query("SELECT * FROM tasks WHERE active = 1 AND kind != 'bonus' ORDER BY position, id"):
        if holiday and r["school"]:
            continue
        if r["kind"] == "routine":
            if r["slot_key"] in by_key:
                by_key[r["slot_key"]].tasks.append(_task(r, done))
        elif occurs_on(r, day):
            t = _task(r, done)
            if r["slot_key"] in by_key:
                by_key[r["slot_key"]].tasks.append(t)
            else:
                day_tasks.append(t)
    if holiday:
        slots = [s for s in slots if s.tasks]
    return slots, day_tasks


def bonus_done(db: Database, day: date) -> list[dict]:
    return [
        {"id": r["id"], "taskId": r["task_id"], "title": r["title"], "icon": r["icon"],
         "effort": r["effort"], "doneAt": r["done_at"]}
        for r in db.query(
            "SELECT c.id, c.task_id, c.done_at, t.title, t.icon, t.effort FROM completions c "
            "JOIN tasks t ON t.id = c.task_id "
            "WHERE c.day = ? AND c.undone_at IS NULL AND t.kind = 'bonus' ORDER BY c.done_at",
            (day.isoformat(),),
        )
    ]


def compute_mood(now: datetime, slots: list[Slot], day_tasks: list[Task], bonuses: list[dict],
                 last_check: datetime | None = None) -> dict:
    """Pure function: the mascot's mood at `now`."""
    active = next((s for s in slots if s.status(now) == "active"), None)
    ended = [s for s in slots if s.status(now) == "ended"]
    upcoming = next((s for s in slots if s.status(now) == "upcoming"), None)
    ahead = [t for t in upcoming.required if t.done] if upcoming and not active else []
    mood, energy, reason, slot_key = "neutral", 0.5, "", None
    say = {"key": "idle"}      # what the voice talks about (voice.SITUATIONS); `reason` is the plain fallback

    if active:
        slot_key = active.key
        req = active.required
        done = sum(1 for t in req if t.done)
        left = len(req) - done
        energy = done / len(req) if req else 1.0
        if left == 0:
            mood, reason = "joy", f"Bravo, tout est fait pour : {active.label} !"
            say = {"key": "all_done", "routine": active.label}
        else:
            mood = "encourage"
            reason = f"Encore {left} tâche{'s' if left > 1 else ''} pour : {active.label}"
            say = {"key": "encourage", "n": left, "routine": active.label}
    elif ahead:
        # The next routine is started before its time: what is being done now matters more than
        # what the slot before left behind.
        slot_key = upcoming.key
        left = len(upcoming.required) - len(ahead)
        energy = len(ahead) / len(upcoming.required)
        if left == 0:
            finished = max(datetime.fromisoformat(t.done_at) for t in ahead)
            mood = "joy" if now - finished < JOY_AFTER_SLOT else "content"
            reason = f"Déjà prêt pour : {upcoming.label} !"
            say = {"key": "ready_ahead", "routine": upcoming.label}
        else:
            mood = "encourage"
            reason = f"Encore {left} tâche{'s' if left > 1 else ''} pour : {upcoming.label}"
            say = {"key": "ahead", "n": left, "routine": upcoming.label}
    elif ended and now - ended[-1].end < AFTERMATH:
        last = ended[-1]
        slot_key = last.key
        req = last.required
        missed = last.missed
        if not req or missed == 0:
            mood = "joy" if now - last.end < JOY_AFTER_SLOT else "content"
            energy = 1.0
            reason = f"{last.label} : mission réussie !"
            say = {"key": "success", "routine": last.label}
        elif missed / len(req) <= 0.5:
            mood, energy = "pensive", 0.35
            reason = f"Hmm… {missed} oubli{'s' if missed > 1 else ''} pour : {last.label}"
            say = {"key": "pensive", "n": missed, "routine": last.label}
        else:
            mood, energy = "sad", 0.1
            reason = f"Oh… {last.label} est passé sans nous."
            say = {"key": "sad", "routine": last.label}
    else:
        reason = "Coucou !"

    # Bonus tasks lift the mood
    points = 0
    for b in bonuses:
        at = datetime.fromisoformat(b["doneAt"])
        if timedelta(0) <= now - at < BONUS_WINDOW:
            points += EFFORT_POINTS.get(b["effort"], 1)
    steps = points // POINTS_PER_STEP
    if steps and mood in LADDER:
        lifted = LADDER[min(len(LADDER) - 1, LADDER.index(mood) + steps)]
        if lifted != mood:
            mood = lifted
            if mood in ("content", "joy"):
                reason, say = "Merci pour le coup de main !", {"key": "thanks_bonus"}
    if mood == "encourage" and points:
        energy = min(1.0, energy + 0.1 * points)

    celebrate = last_check is not None and timedelta(0) <= now - last_check < CELEBRATE
    return {"mood": mood, "energy": round(energy, 2), "reason": reason, "say": say,
            "slot": slot_key, "celebrate": celebrate, "bonusPoints": points}


def bonus_lock(slots: list[Slot], now: datetime, access: str) -> dict | None:
    """None when bonus tasks are open, else the routine to finish first. The routine that counts is the
    running slot, otherwise the last one that ended; only its mandatory tasks matter."""
    if access != "after_routine":
        return None
    active = [s for s in slots if s.status(now) == "active"]
    ended = [s for s in slots if s.status(now) == "ended"]
    current = active[0] if active else max(ended, key=lambda s: s.end) if ended else None
    if current is None or current.missed == 0:
        return None
    return {"slot": current.key, "label": current.label, "remaining": current.missed}


def board(db: Database, now: datetime | None = None) -> dict:
    now = now or clock.now()
    day = now.date()
    slots, day_tasks = build_day(db, day)
    bonuses = bonus_done(db, day)
    last = db.one(
        "SELECT MAX(done_at) AS at FROM completions WHERE day = ? AND undone_at IS NULL", (day.isoformat(),)
    )
    last_check = datetime.fromisoformat(last["at"]) if last and last["at"] else None
    mascot = db.one("SELECT name, hue FROM mascot WHERE id = 1")
    auto = store.auto_hue(db)
    mood = compute_mood(now, slots, day_tasks, bonuses, last_check)
    mood["line"] = voice.line_for(db, mood["say"], now) or mood["reason"]
    catalog = [
        {"id": r["id"], "title": r["title"], "icon": r["icon"], "effort": r["effort"],
         "steps": json.loads(r["steps"]) if r["steps"] else None}
        for r in db.query("SELECT * FROM tasks WHERE kind = 'bonus' AND active = 1 ORDER BY position, id")
    ]
    access = store.bonus_access(db)
    return {
        "now": now.isoformat(timespec="seconds"),
        "day": day.isoformat(),
        "slots": [s.as_dict(now) for s in slots],
        "dayTasks": [t.as_dict() for t in day_tasks],
        "bonusDone": bonuses,
        "bonusCatalog": catalog,
        "bonusAccess": access,
        "bonusLock": bonus_lock(slots, now, access),
        "nightLock": store.night_locked(db, now),
        "holiday": store.is_holiday(db, day),
        "mood": mood,
        "moment": voice.moment_of(now),
        "cheers": voice.cheers(db),
        "mascot": {"name": mascot["name"], "baseHue": mascot["hue"], "autoHue": auto,
                   "hue": store.hourly_hue(now) if auto else mascot["hue"]},
        "stars": store.stars(db)["balance"],
    }
