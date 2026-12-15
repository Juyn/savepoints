"""Pistache's voice: short lines written by Claude (Sonnet), with the plain built-in sentences as fallback.

A background thread asks Claude, once per moment of the day (morning, midday, afternoon, evening), for a
small pool of lines per situation, and keeps it in the database. The board then picks a line from that
pool; nothing waits on the network while the child uses the tablet.

Without the `anthropic` package, without ANTHROPIC_API_KEY, without credit, or on any error, the pool
stays empty and the tablet shows the built-in sentences (board.compute_mood's `reason`), as before.
The child's first name and nicknames are sent to the API with each request: that is their purpose.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from datetime import datetime, timedelta

from . import clock, store
from .db import Database

log = logging.getLogger("savepoints.voice")

MODEL = "claude-sonnet-5-5"
MAX_LEN = 90               # characters; the bubble holds about two short lines

# What Pistache can be talking about. The board picks one of the SITUATIONS for her bubble; the kiosk
# shows one of the EVENTS for a few seconds when something happens on the screen.
SITUATIONS = {
    "encourage": "une routine est en cours, il reste {n} tâche(s) de « {routine} »",
    "all_done": "toutes les tâches de « {routine} » sont faites, pendant la routine",
    "ahead": "la routine « {routine} » n'a pas commencé mais l'enfant s'y met en avance, il en reste {n}",
    "ready_ahead": "tout « {routine} » est déjà fait avant l'heure",
    "success": "la routine « {routine} » vient de se terminer et tout a été fait",
    "pensive": "la routine « {routine} » est finie avec {n} oubli(s) : rester doux, donner envie de mieux faire la prochaine fois",
    "sad": "la routine « {routine} » est passée presque sans rien de fait : un peu déçu mais tendre, jamais culpabilisant",
    "idle": "pas de routine en ce moment : Pistache se promène, dit bonjour, fait une petite blague",
    "thanks_bonus": "l'enfant vient d'aider à la maison (tâche bonus)",
}
EVENTS = {
    "check": "l'enfant vient de cocher une tâche",
    "bonus": "l'enfant vient de valider une tâche bonus et gagne des étoiles",
    "undo": "une tâche vient d'être décochée (oups, pas grave)",
    "slot_start": "une routine commence maintenant",
    "party": "l'enfant vient de finir toute sa routine : grande fête",
    "asleep": "Pistache dort (petite sieste ou la nuit) : une réplique endormie, avec des zzz ou un rêve rigolo",
    "woken": "l'enfant touche Pistache qui dormait : elle se réveille, un peu surprise, contente de le voir",
    "wakeup": "le matin, Pistache se réveille en s'étirant et dit bonjour",
}
PLACEHOLDERS = {"encourage": {"n", "routine"}, "all_done": {"routine"}, "ahead": {"n", "routine"},
                "ready_ahead": {"routine"}, "success": {"routine"}, "pensive": {"n", "routine"},
                "sad": {"routine"}}

SYSTEM = """Tu écris les répliques de {mascot}, une petite mascotte toute douce (une boule de poils turquoise \
avec deux feuilles sur la tête) qui vit sur la tablette du salon et accompagne un enfant de 8 ans dans ses \
routines de la journée.

Règles pour chaque réplique :
- en français, très courte : 3 à 10 mots, {max_len} caractères au plus ;
- adaptée à un enfant de 8 ans : positive, encourageante, jamais culpabilisante ni moqueuse envers l'enfant ;
- un peu d'humour bienvenu (jeux de mots, bêtises de mascotte, comparaisons rigolotes), sans second degré \
d'adulte ;
- varie les tournures d'une réplique à l'autre ; au plus un emoji par réplique, pas obligatoire ;
- tutoie l'enfant ; utilise parfois son prénom ou un de ses surnoms, pas à chaque réplique ;
- n'invente pas de faits sur l'enfant ou sa famille ;
- pour les situations qui en parlent, tu peux écrire {{n}} (un nombre) et {{routine}} (le nom de la \
routine) tels quels : ils seront remplacés. N'utilise aucune autre accolade."""


def moment_of(now: datetime) -> str:
    h = now.hour + now.minute / 60
    if h < 11:
        return "matin"
    if h < 16:
        return "journée"
    if h < 19:
        return "après-midi"
    return "soir"


def profile(db: Database) -> dict:
    name = store.get_setting(db, "child_name", "")
    nicknames = store.get_setting(db, "child_nicknames", [])
    return {"name": name, "nicknames": nicknames}


def _schema() -> dict:
    keys = list(SITUATIONS) + list(EVENTS)
    return {
        "type": "object",
        "properties": {k: {"type": "array", "items": {"type": "string"}} for k in keys},
        "required": keys,
        "additionalProperties": False,
    }


def _clean(key: str, lines: list) -> list[str]:
    """Keeps the lines that fit the bubble and only use the placeholders their situation has."""
    allowed = PLACEHOLDERS.get(key, set())
    out = []
    for line in lines if isinstance(lines, list) else []:
        if not isinstance(line, str):
            continue
        line = " ".join(line.split())
        if not line or len(line.replace("{n}", "0").replace("{routine}", "Matin")) > MAX_LEN:
            continue
        rest = line
        for p in allowed:
            rest = rest.replace("{" + p + "}", "")
        if "{" in rest or "}" in rest:
            continue
        out.append(line)
    return out[:10]


def pool(db: Database) -> dict | None:
    raw = store.get_setting(db, "voice_pool", None)
    return raw if isinstance(raw, dict) and isinstance(raw.get("lines"), dict) else None


def line_for(db: Database, say: dict, now: datetime) -> str | None:
    """A line from the pool for this situation, stable for a few minutes so the bubble does not flicker."""
    p = pool(db)
    if not p or not say or not str(p.get("key", "")).startswith(str(now.date())):
        return None
    options = p["lines"].get(say["key"]) or []
    if not options:
        return None
    seed = f'{say["key"]}|{say.get("routine")}|{say.get("n")}|{now.date()}|{(now.hour * 60 + now.minute) // 4}'
    pick = options[int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(options)]
    return pick.replace("{n}", str(say.get("n", ""))).replace("{routine}", str(say.get("routine", "")))


def cheers(db: Database) -> dict:
    p = pool(db)
    return {k: (p["lines"].get(k) or []) for k in EVENTS} if p else {}


class Voice:
    """Keeps the pool fresh in the background. Does nothing when Claude cannot be reached."""

    def __init__(self, db: Database, day_context):
        self.db = db
        self.day_context = day_context        # callable(now) -> dict: today's routines, for the prompt
        self.client = None
        self.status = "off"
        self.retry_at: datetime | None = None
        self.wake = threading.Event()
        if not os.environ.get("ANTHROPIC_API_KEY"):
            self.status = "off: pas de clé ANTHROPIC_API_KEY"
        else:
            self.status = "starting"

    def start(self) -> None:
        # The SDK takes a few seconds to import on the tablet: do it in the background, after the
        # listeners are up, so the kiosk never waits for it.
        if self.status == "starting":
            threading.Thread(target=self._run, daemon=True, name="voice").start()

    def _run(self) -> None:
        try:
            import anthropic  # optional dependency, from the venv made by install.sh
        except ImportError:
            self.status = "off: le paquet anthropic n'est pas installé"
            log.info("voice: %s", self.status)
            return
        self.anthropic = anthropic
        self.client = anthropic.Anthropic(timeout=60.0, max_retries=2)
        self.status = "on"
        log.info("voice: on")
        self._loop()

    def profile_changed(self) -> None:
        store.set_setting(self.db, "voice_pool", None)       # old lines may use an old nickname
        self.retry_at = None
        self.wake.set()

    def _wanted_key(self, now: datetime) -> str:
        prof = profile(self.db)
        mascot = self.db.one("SELECT name FROM mascot WHERE id = 1")["name"]
        return f"{now.date()}|{moment_of(now)}|{prof['name']}|{','.join(prof['nicknames'])}|{mascot}"

    def _loop(self) -> None:
        while True:
            try:
                now = clock.now()
                key = self._wanted_key(now)
                p = pool(self.db)
                if (not p or p.get("key") != key) and (not self.retry_at or now >= self.retry_at):
                    self.refresh(now, key)
            except Exception:  # never let the voice take the server down
                log.exception("voice loop")
            self.wake.wait(60)
            self.wake.clear()

    def refresh(self, now: datetime, key: str) -> bool:
        a = self.anthropic
        prof = profile(self.db)
        mascot = self.db.one("SELECT name FROM mascot WHERE id = 1")["name"]
        ctx = self.day_context(now)
        lines = [f"- {k} : {v}" for k, v in SITUATIONS.items()] + [f"- {k} : {v}" for k, v in EVENTS.items()]
        user = (
            f"Moment : {moment_of(now)}, {['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'][now.weekday()]}.\n"
            f"Prénom de l'enfant : {prof['name'] or '(non renseigné, ne pas inventer de prénom)'}.\n"
            f"Surnoms : {', '.join(prof['nicknames']) or '(aucun)'}.\n"
            f"Routines du jour : {', '.join(ctx.get('routines', [])) or '(aucune)'}.\n\n"
            f"Écris 6 répliques différentes pour chacune de ces situations, adaptées au moment de la journée :\n"
            + "\n".join(lines)
        )
        try:
            resp = self.client.beta.messages.create(
                model=MODEL,
                max_tokens=8000,
                system=SYSTEM.format(mascot=mascot, max_len=MAX_LEN),
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": _schema()}},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (a.AuthenticationError, a.PermissionDeniedError, a.PaymentRequiredError) as e:
            return self._fail(now, f"clé refusée ou crédit épuisé ({e.status_code})", hours=6)
        except a.BadRequestError as e:
            if "credit" in str(e.message).lower():
                return self._fail(now, "crédit épuisé", hours=6)
            log.error("voice: request rejected: %s", e.message)       # a bug on our side: say it loud
            return self._fail(now, "requête refusée (voir le journal)", hours=0.5)
        except a.RateLimitError:
            return self._fail(now, "trop de demandes", hours=0.5)
        except a.APIStatusError as e:
            return self._fail(now, f"erreur du service ({e.status_code})", hours=0.5)
        except a.APIConnectionError:
            return self._fail(now, "pas de réseau", hours=0.25)
        if resp.stop_reason == "refusal":
            return self._fail(now, "réponse refusée", hours=3)
        text = next((b.text for b in resp.content if b.type == "text"), "")
        try:
            data = json.loads(text)
        except ValueError:
            return self._fail(now, "réponse illisible", hours=0.5)
        cleaned = {k: _clean(k, data.get(k)) for k in list(SITUATIONS) + list(EVENTS)}
        if not any(cleaned.values()):
            return self._fail(now, "réponse vide", hours=0.5)
        store.set_setting(self.db, "voice_pool", {"key": key, "at": now.isoformat(timespec="seconds"),
                                                  "lines": cleaned})
        self.status, self.retry_at = "on", None
        log.info("voice: %d lines for %s", sum(len(v) for v in cleaned.values()), key)
        return True

    def _fail(self, now: datetime, why: str, hours: float) -> bool:
        self.status = f"en pause : {why}"
        self.retry_at = now + timedelta(hours=hours)
        log.warning("voice: %s, next try at %s", why, self.retry_at.strftime("%H:%M"))
        return False

    def info(self) -> dict:
        p = pool(self.db)
        return {"status": self.status, "model": MODEL, "generatedAt": p.get("at") if p else None}
