"""Write operations: checking tasks, editing tasks and slots, pairing and devices."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
from datetime import date, datetime, timedelta

from . import clock
from .db import Database
from .seed import seed

PAIRING_TTL = timedelta(minutes=10)
HM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
NOTIFY_KINDS = {"slot_missed", "slot_done", "bonus_done", "mandatory_reminder"}


class Invalid(ValueError):
    """Bad input from a client: answered with 400."""


class TooMany(Invalid):
    """Too many wrong PINs: answered with 429."""


def _now() -> datetime:
    return clock.now()


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


# ------------------------------------------------------------------ completions

def check(db: Database, task_id: int, now: datetime | None = None) -> dict:
    now = now or _now()
    t = db.one("SELECT * FROM tasks WHERE id = ? AND active = 1", (task_id,))
    if not t:
        raise Invalid("unknown task")
    day = now.date().isoformat()
    with db.transaction():
        if t["kind"] == "bonus":
            occ = db.one("SELECT COALESCE(MAX(occurrence), -1) + 1 AS n FROM completions WHERE task_id = ? AND day = ?",
                         (task_id, day))["n"]
        else:
            existing = db.one("SELECT id, undone_at FROM completions WHERE task_id = ? AND day = ? AND occurrence = 0",
                              (task_id, day))
            if existing and existing["undone_at"] is None:
                return {"id": existing["id"], "already": True}
            if existing:
                db.execute("UPDATE completions SET undone_at = NULL, undone_by = NULL, done_at = ? WHERE id = ?",
                           (now.isoformat(), existing["id"]))
                return {"id": existing["id"], "kind": t["kind"]}
            occ = 0
        cid = db.execute("INSERT INTO completions (task_id, day, occurrence, done_at) VALUES (?,?,?,?)",
                         (task_id, day, occ, now.isoformat()))
    return {"id": cid, "kind": t["kind"], "title": t["title"], "effort": t["effort"]}


def uncheck(db: Database, task_id: int, by_device: int | None = None, now: datetime | None = None) -> None:
    """Undo today's latest completion of a task (child's mistake, or an adult's correction)."""
    now = now or _now()
    row = db.one("SELECT id FROM completions WHERE task_id = ? AND day = ? AND undone_at IS NULL "
                 "ORDER BY occurrence DESC LIMIT 1", (task_id, now.date().isoformat()))
    if row:
        db.execute("UPDATE completions SET undone_at = ?, undone_by = ? WHERE id = ?",
                   (now.isoformat(), by_device, row["id"]))


# ------------------------------------------------------------------ star jar

def stars(db: Database, history: int = 0) -> dict:
    """The jar: stars earned with bonus tasks, minus the ones traded for rewards."""
    earned = db.one("SELECT COALESCE(SUM(t.effort), 0) AS n FROM completions c JOIN tasks t ON t.id = c.task_id "
                    "WHERE t.kind = 'bonus' AND c.undone_at IS NULL")["n"]
    spent = db.one("SELECT COALESCE(SUM(amount), 0) AS n FROM star_spends")["n"]
    out = {"balance": max(0, earned - spent), "earned": earned, "spent": spent}
    if history:
        phones = {r["id"]: r["name"] for r in db.family.query("SELECT id, name FROM devices")}
        moves = [
            {"at": r["done_at"], "stars": r["effort"], "title": r["title"], "icon": r["icon"]}
            for r in db.query("SELECT c.done_at, t.effort, t.title, t.icon FROM completions c JOIN tasks t ON t.id = c.task_id "
                              "WHERE t.kind = 'bonus' AND c.undone_at IS NULL ORDER BY c.done_at DESC LIMIT ?", (history,))
        ] + [
            {"at": r["at"], "stars": -r["amount"], "title": r["note"] or "Récompense", "icon": "🎁",
             "by": phones.get(r["by_device"])}
            for r in db.query("SELECT at, amount, note, by_device FROM star_spends ORDER BY at DESC LIMIT ?", (history,))
        ]
        out["history"] = sorted(moves, key=lambda m: m["at"], reverse=True)[:history]
    return out


def spend_stars(db: Database, amount: int | None, note: str = "", by_device: int | None = None,
                now: datetime | None = None) -> dict:
    """Takes stars out of the jar; amount None empties it."""
    now = now or _now()
    with db.transaction():
        balance = stars(db)["balance"]
        if amount is None:
            amount = balance
        if not isinstance(amount, int) or isinstance(amount, bool) or amount < 1:
            raise Invalid("amount must be a whole number of stars, 1 or more")
        if balance == 0:
            raise Invalid("the jar is empty")
        if amount > balance:
            raise Invalid(f"only {balance} stars in the jar")
        db.execute("INSERT INTO star_spends (at, amount, note, by_device) VALUES (?,?,?,?)",
                   (now.isoformat(), amount, str(note or "").strip()[:80] or None, by_device))
    return stars(db, history=20)


# ------------------------------------------------------------------ tasks

def _clean_task(data: dict, partial: bool = False) -> dict:
    out: dict = {}
    if "title" in data or not partial:
        title = str(data.get("title", "")).strip()
        if not title or len(title) > 120:
            raise Invalid("title is required (120 characters at most)")
        out["title"] = title
    if "icon" in data:
        icon = str(data["icon"]).strip()[:8]
        out["icon"] = icon or "⭐"
    if "slot" in data:
        out["slot_key"] = (str(data["slot"]).strip() or None) if data["slot"] else None
    if "date" in data:
        try:
            out["date"] = date.fromisoformat(data["date"]).isoformat() if data["date"] else None
        except ValueError as e:
            raise Invalid("date must be YYYY-MM-DD") from e
    if "repeat" in data:
        days = data["repeat"] or []
        if any(not isinstance(d, int) or d < 0 or d > 6 for d in days):
            raise Invalid("repeat must be a list of weekdays 0-6")
        out["repeat_days"] = ",".join(str(d) for d in sorted(set(days))) or None
    if "mandatory" in data:
        out["mandatory"] = 1 if data["mandatory"] else 0
    if "effort" in data:
        e = int(data["effort"])
        if e not in (1, 2, 3):
            raise Invalid("effort must be 1, 2 or 3")
        out["effort"] = e
    if "steps" in data:
        steps = [str(s).strip() for s in (data["steps"] or []) if str(s).strip()]
        out["steps"] = json.dumps(steps, ensure_ascii=False) if steps else None
    if "position" in data:
        out["position"] = int(data["position"])
    if "school" in data:
        out["school"] = 1 if data["school"] else 0
    return out


def task_dict(r) -> dict:
    return {
        "id": r["id"], "kind": r["kind"], "title": r["title"], "icon": r["icon"], "slot": r["slot_key"],
        "date": r["date"], "repeat": [int(x) for x in r["repeat_days"].split(",")] if r["repeat_days"] else [],
        "mandatory": bool(r["mandatory"]), "effort": r["effort"],
        "steps": json.loads(r["steps"]) if r["steps"] else None, "position": r["position"],
        "school": bool(r["school"]),
    }


def list_tasks(db: Database, kind: str | None = None) -> list[dict]:
    if kind:
        rows = db.query("SELECT * FROM tasks WHERE active = 1 AND kind = ? ORDER BY slot_key, position, id", (kind,))
    else:
        rows = db.query("SELECT * FROM tasks WHERE active = 1 ORDER BY kind, slot_key, position, id")
    return [task_dict(r) for r in rows]


def create_task(db: Database, data: dict, by_device: int | None = None) -> dict:
    kind = data.get("kind", "oneoff")
    if kind not in ("routine", "oneoff", "bonus"):
        raise Invalid("kind must be routine, oneoff or bonus")
    v = _clean_task(data)
    if kind == "oneoff" and not v.get("date"):
        v["date"] = date.today().isoformat()
    if kind == "routine" and not v.get("slot_key"):
        raise Invalid("a routine needs a slot")
    v.setdefault("mandatory", 0 if kind == "bonus" else 1)
    v.setdefault("icon", "⭐")
    if "position" not in v:   # a new task goes to the end of its list
        v["position"] = db.one("SELECT COALESCE(MAX(position), -1) + 1 AS n FROM tasks "
                               "WHERE active = 1 AND kind = ? AND slot_key IS ?", (kind, v.get("slot_key")))["n"]
    cols = ["kind", "created_by", *v.keys()]
    tid = db.execute(f"INSERT INTO tasks ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     (kind, by_device, *v.values()))
    return task_dict(db.one("SELECT * FROM tasks WHERE id = ?", (tid,)))


def update_task(db: Database, task_id: int, data: dict) -> dict:
    v = _clean_task(data, partial=True)
    if v:
        sets = ", ".join(f"{k} = ?" for k in v)
        db.execute(f"UPDATE tasks SET {sets} WHERE id = ? AND active = 1", (*v.values(), task_id))
    r = db.one("SELECT * FROM tasks WHERE id = ? AND active = 1", (task_id,))
    if not r:
        raise Invalid("unknown task")
    return task_dict(r)


def reorder_tasks(db: Database, ids: list) -> None:
    """The parents put a list (a slot's routine, the bonus catalog) in the order given."""
    if not isinstance(ids, list) or not ids or any(not isinstance(i, int) or isinstance(i, bool) for i in ids) \
            or len(set(ids)) != len(ids):
        raise Invalid("ids must be a list of distinct task ids")
    found = db.query(f"SELECT id FROM tasks WHERE active = 1 AND id IN ({','.join('?' * len(ids))})", tuple(ids))
    if len(found) != len(ids):
        raise Invalid("unknown task")
    with db.transaction():
        for i, tid in enumerate(ids):
            db.execute("UPDATE tasks SET position = ? WHERE id = ?", (i, tid))


def delete_task(db: Database, task_id: int) -> None:
    db.execute("UPDATE tasks SET active = 0 WHERE id = ?", (task_id,))


def require_bonus(db: Database, bonus_id: int, day: str | None, slot: str | None, by_device: int | None) -> dict:
    """An adult makes a bonus task mandatory once: it becomes a one-off task."""
    b = db.one("SELECT * FROM tasks WHERE id = ? AND kind = 'bonus' AND active = 1", (bonus_id,))
    if not b:
        raise Invalid("unknown bonus task")
    return create_task(db, {
        "kind": "oneoff", "title": b["title"], "icon": b["icon"], "effort": b["effort"],
        "steps": json.loads(b["steps"]) if b["steps"] else None,
        "date": day or date.today().isoformat(), "slot": slot, "mandatory": True,
    }, by_device)


# ------------------------------------------------------------------ slots

def list_slots(db: Database) -> list[dict]:
    return [
        {"id": r["id"], "key": r["key"], "label": r["label"],
         "weekdays": [int(x) for x in r["weekdays"].split(",") if x], "start": r["start"], "end": r["end"]}
        for r in db.query("SELECT * FROM slots ORDER BY position, start")
    ]


def replace_slots(db: Database, slots: list[dict]) -> list[dict]:
    clean = []
    for i, s in enumerate(slots):
        key = re.sub(r"[^a-z0-9_-]", "", str(s.get("key", "")).lower())
        label = str(s.get("label", "")).strip()
        days = s.get("weekdays") or []
        if not key or not label or not days:
            raise Invalid("each slot needs a key, a label and weekdays")
        if any(not isinstance(d, int) or d < 0 or d > 6 for d in days):
            raise Invalid("weekdays are 0 (Monday) to 6")
        if not HM.match(str(s.get("start", ""))) or not HM.match(str(s.get("end", ""))) or s["start"] >= s["end"]:
            raise Invalid("start and end are HH:MM, start before end")
        clean.append((key, label, ",".join(str(d) for d in sorted(set(days))), s["start"], s["end"], i))
    with db.transaction():
        db.execute("DELETE FROM slots")
        for row in clean:
            db.execute("INSERT INTO slots (key, label, weekdays, start, end, position) VALUES (?,?,?,?,?,?)", row)
    return list_slots(db)


# ------------------------------------------------------------------ devices & pairing

def create_pairing(db: Database, now: datetime | None = None) -> tuple[str, datetime]:
    now = now or _now()
    token = secrets.token_urlsafe(24)
    expires = now + PAIRING_TTL
    db.execute("INSERT INTO pairing_tokens (token_hash, expires_at) VALUES (?,?)",
               (_hash(token), expires.isoformat()))
    return token, expires


def pair(db: Database, token: str, name: str, now: datetime | None = None) -> str:
    now = now or _now()
    name = (name or "").strip()[:40] or "Téléphone"
    with db.transaction():
        r = db.one("SELECT * FROM pairing_tokens WHERE token_hash = ?", (_hash(token),))
        if not r or r["used_at"] or datetime.fromisoformat(r["expires_at"]) < now:
            raise Invalid("this pairing code is not valid anymore")
        db.execute("UPDATE pairing_tokens SET used_at = ? WHERE token_hash = ?", (now.isoformat(), r["token_hash"]))
        key = secrets.token_urlsafe(32)
        db.execute("INSERT INTO devices (name, key_hash) VALUES (?, ?)", (name, _hash(key)))
    return key


def device_for_key(db: Database, key: str) -> dict | None:
    r = db.one("SELECT * FROM devices WHERE key_hash = ? AND revoked_at IS NULL", (_hash(key),))
    if not r:
        return None
    db.execute("UPDATE devices SET last_seen = ? WHERE id = ?", (_now().isoformat(), r["id"]))
    return device_dict(r)


def device_dict(r) -> dict:
    return {"id": r["id"], "name": r["name"], "createdAt": r["created_at"], "lastSeen": r["last_seen"],
            "push": r["push_subscription"] is not None, "notify": json.loads(r["notify"])}


def list_devices(db: Database) -> list[dict]:
    return [device_dict(r) for r in db.query("SELECT * FROM devices WHERE revoked_at IS NULL ORDER BY id")]


def revoke_device(db: Database, device_id: int) -> None:
    db.execute("UPDATE devices SET revoked_at = ?, push_subscription = NULL WHERE id = ?",
               (_now().isoformat(), device_id))


def set_push(db: Database, device_id: int, subscription: dict | None) -> None:
    if subscription is not None:
        if not isinstance(subscription, dict) or not str(subscription.get("endpoint", "")).startswith("https://") \
                or not subscription.get("keys", {}).get("p256dh") or not subscription.get("keys", {}).get("auth"):
            raise Invalid("not a push subscription")
        subscription = {"endpoint": subscription["endpoint"], "keys": {
            "p256dh": subscription["keys"]["p256dh"], "auth": subscription["keys"]["auth"]}}
    db.execute("UPDATE devices SET push_subscription = ? WHERE id = ?",
               (json.dumps(subscription) if subscription else None, device_id))


def set_notify(db: Database, device_id: int, kinds: list[str]) -> None:
    kinds = [k for k in kinds if k in NOTIFY_KINDS]
    db.execute("UPDATE devices SET notify = ? WHERE id = ?", (json.dumps(kinds), device_id))


def set_mascot(db: Database, data: dict) -> dict:
    name = str(data.get("name", "")).strip()[:24]
    hue = data.get("hue")
    if name:
        db.execute("UPDATE mascot SET name = ? WHERE id = 1", (name,))
    if hue is not None:
        db.execute("UPDATE mascot SET hue = ? WHERE id = 1", (int(hue) % 360,))
    if "autoHue" in data:
        set_setting(db, "mascot_auto_hue", bool(data["autoHue"]))
    r = db.one("SELECT name, hue FROM mascot WHERE id = 1")
    return {"name": r["name"], "hue": r["hue"], "autoHue": auto_hue(db)}


def auto_hue(db: Database) -> bool:
    """Whether the mascot takes a new surprise colour every hour (on unless the parents turn it off)."""
    return bool(get_setting(db, "mascot_auto_hue", True))


BONUS_ACCESS = ("after_routine", "free")


def bonus_access(db: Database) -> str:
    """When the child may take bonus tasks: only once the routine that counts is done (default), or always."""
    v = get_setting(db, "bonus_access", "after_routine")
    return v if v in BONUS_ACCESS else "after_routine"


def set_bonus_access(db: Database, data: dict) -> dict:
    access = data.get("access")
    if access not in BONUS_ACCESS:
        raise Invalid("access must be after_routine or free")
    set_setting(db, "bonus_access", access)
    return {"access": access}


DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")   # index = date.weekday()
DEFAULT_NIGHT = {"start": "22:00", "end": "07:30"}
PIN_RE = re.compile(r"^\d{4}$")
PIN_ATTEMPTS = 5
PIN_LOCKOUT = timedelta(seconds=60)

_pin_failures = 0                       # in memory only: a restart clears it
_pin_locked_until: datetime | None = None
_pin_guard = threading.Lock()


def reset_night_failures() -> None:
    global _pin_failures, _pin_locked_until
    with _pin_guard:
        _pin_failures, _pin_locked_until = 0, None


def _night_days(db: Database) -> dict:
    stored = get_setting(db, "night_days")
    if not isinstance(stored, dict) or set(stored) != set(DAYS):
        return {d: dict(DEFAULT_NIGHT) for d in DAYS}
    return stored


def night_settings(db: Database) -> dict:
    return {"pinSet": get_setting(db, "night_pin") is not None, "days": _night_days(db)}


def _valid_window(w) -> bool:
    return (isinstance(w, dict) and set(w) == {"start", "end"}
            and all(isinstance(w[k], str) and HM.fullmatch(w[k]) for k in ("start", "end"))
            and w["start"] != w["end"])


def _pin_hash(pin: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 100_000).hex()


def set_night_settings(db: Database, data: dict) -> dict:
    days = data.get("days")
    pin = data.get("pin")
    if days is not None:
        if not isinstance(days, dict) or set(days) != set(DAYS) or not all(
                w is None or _valid_window(w) for w in days.values()):
            raise Invalid("bad night schedule")
    if pin is not None and not (isinstance(pin, str) and PIN_RE.fullmatch(pin)):
        raise Invalid("pin must be 4 digits")
    if days is not None:
        set_setting(db, "night_days", {d: (None if days[d] is None else
                                           {"start": days[d]["start"], "end": days[d]["end"]}) for d in DAYS})
    if pin is not None:
        salt = secrets.token_bytes(16)
        set_setting(db, "night_pin", {"salt": salt.hex(), "hash": _pin_hash(pin, salt)})
    return night_settings(db)


def night_locked(db: Database, now: datetime) -> bool:
    """True while `now` is inside a night window (and a PIN exists to unlock it)."""
    if get_setting(db, "night_pin") is None:
        return False
    days = _night_days(db)
    hm = now.strftime("%H:%M")
    today = days[DAYS[now.weekday()]]
    if today:
        start, end = today["start"], today["end"]
        if end <= start:
            if hm >= start:
                return True
        elif start <= hm < end:
            return True
    yesterday = days[DAYS[(now.weekday() - 1) % 7]]
    return bool(yesterday and yesterday["end"] <= yesterday["start"] and hm < yesterday["end"])


def check_night_pin(db: Database, pin, now: datetime) -> bool:
    """Right PIN or not. After 5 wrong ones in a row, refuses (TooMany) for 60 s without checking."""
    global _pin_failures, _pin_locked_until
    with _pin_guard:
        if _pin_locked_until is not None:
            if now < _pin_locked_until:
                raise TooMany("too many wrong pins")
            _pin_failures, _pin_locked_until = 0, None
        stored = get_setting(db, "night_pin")
        ok = (stored is not None and isinstance(pin, str) and PIN_RE.fullmatch(pin) is not None
              and secrets.compare_digest(_pin_hash(pin, bytes.fromhex(stored["salt"])), stored["hash"]))
        if ok:
            _pin_failures = 0
            return True
        _pin_failures += 1
        if _pin_failures >= PIN_ATTEMPTS:
            _pin_locked_until = now + PIN_LOCKOUT
        return False


def hourly_hue(at: datetime) -> int:
    """A surprise colour for this hour, the same all hour long and on every screen. Hours step around
    the colour wheel by the golden angle (137.5°) plus a random nudge of up to ±30°, so the colour
    never repeats a pattern and always changes visibly (at least 77° from one hour to the next)."""
    n = int(at.replace(minute=0, second=0, microsecond=0, tzinfo=None).timestamp() // 3600)
    nudge = int(hashlib.sha256(str(n).encode()).hexdigest()[:8], 16) % 61 - 30
    return round(n * 137.508 + nudge) % 360


def holidays(db: Database) -> list[dict]:
    stored = get_setting(db, "holidays", [])
    return sorted(({"from": p["from"], "to": p["to"]} for p in stored), key=lambda p: (p["from"], p["to"]))


def set_holidays(db: Database, data: dict) -> list[dict]:
    periods = data.get("periods") if isinstance(data, dict) else None
    if not isinstance(periods, list):
        raise Invalid("bad holiday period")
    clean = []
    for p in periods:
        if not isinstance(p, dict) or not all(isinstance(p.get(k), str) for k in ("from", "to")):
            raise Invalid("bad holiday period")
        try:
            a, b = date.fromisoformat(p["from"]), date.fromisoformat(p["to"])
        except ValueError as e:
            raise Invalid("bad holiday period") from e
        if a > b:
            raise Invalid("bad holiday period")
        clean.append({"from": a.isoformat(), "to": b.isoformat()})
    set_setting(db, "holidays", clean or None)
    return holidays(db)


def is_holiday(db: Database, day: date) -> bool:
    d = day.isoformat()
    return any(p["from"] <= d <= p["to"] for p in holidays(db))


FAMILY_SETTINGS = {"holidays", "night_days", "night_pin"}     # shared by all the children


def get_setting(db: Database, key: str, default=None):
    db = db.family if key in FAMILY_SETTINGS else db
    r = db.one("SELECT value FROM settings WHERE key = ?", (key,))
    return json.loads(r["value"]) if r else default


def set_setting(db: Database, key: str, value) -> None:
    db = db.family if key in FAMILY_SETTINGS else db
    if value is None:
        db.execute("DELETE FROM settings WHERE key = ?", (key,))
    else:
        db.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                   "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))


def child_label(db: Database) -> str:
    return get_setting(db, "child_name") or f"Enfant {db.child}"


def list_children(db: Database) -> list[dict]:
    return [{"id": c, "name": child_label(d)} for c, d in sorted(db.children.items())]


def add_child(db: Database, data: dict) -> Database:
    """A new child, with the default routines and bonus catalog."""
    name = " ".join(str(data.get("name") or "").split())
    if not name:
        raise Invalid("name is required")
    with db.lock:
        child = db.open_child(max(db.children) + 1)
        seed(child)
        set_child(child, {"name": name})
    return child


def get_child(db: Database) -> dict:
    return {"name": get_setting(db, "child_name", ""), "nicknames": get_setting(db, "child_nicknames", [])}


def set_child(db: Database, data: dict) -> dict:
    """The child's first name and nicknames, used only by the mascot's voice. Kept on the tablet."""
    name = " ".join(str(data.get("name", "")).split())[:30]
    raw = data.get("nicknames", [])
    if isinstance(raw, str):
        raw = raw.split(",")
    if not isinstance(raw, list):
        raise Invalid("nicknames must be a list")
    nicknames = []
    for n in raw:
        n = " ".join(str(n).split())[:30]
        if n and n not in nicknames:
            nicknames.append(n)
    if len(nicknames) > 12:
        raise Invalid("12 nicknames at most")
    set_setting(db, "child_name", name)
    set_setting(db, "child_nicknames", nicknames)
    return get_child(db)
