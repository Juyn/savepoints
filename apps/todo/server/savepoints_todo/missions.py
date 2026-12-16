"""Homework missions: Claude reads the homework, then turns it into a short adventure lived by the mascot.

Flow (each Claude call runs in a background thread; the browser polls the mission):
    reading  -> read      Claude reads the homework (photo or text) and says what it understood
    building -> ready     after the adult's check and the child's choice of a world, Claude writes the mission
    active   -> done      the child plays it; progress is saved as it goes; the end gives a treasure

Privacy:
- the photo is sent to Claude once and never stored (only what Claude read is kept);
- the child's first name and nicknames are never sent: Claude writes "{enfant}", the browser puts the name
  back; the difficulties text has the name replaced before it leaves the tablet;
- Claude is asked to never copy a name it sees on the sheet.

Without ANTHROPIC_API_KEY (or the anthropic package) missions say so; SAVEPOINTS_MISSIONS_FAKE=1 answers with
a canned homework instead, for trying the app locally.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from datetime import timedelta

from . import clock, store
from .db import Database

log = logging.getLogger("savepoints.missions")

MODEL = "claude-opus-5-5"
GRADES = ["CP", "CE1", "CE2", "CM1", "CM2"]
TREASURES_PER_WORLD = 12

# The worlds the child can pick. Generic and original on purpose: no franchise names, characters or visuals.
WORLDS = {
    "dinos": ("Dinosaures", "🦕", "une vallée préhistorique avec un volcan endormi, des fougères géantes et de gentils dinosaures"),
    "cubes": ("Monde en cubes", "🟫", "un monde fait de cubes où l'on mine, construit et fabrique des objets bloc par bloc"),
    "creatures": ("Créatures de poche", "🥚", "une prairie où vivent de petites créatures originales qui éclosent, grandissent et évoluent quand on les aide"),
    "foot": ("Foot", "⚽", "un tournoi de football entre amis, avec des matchs, des passes et des buts"),
    "basket": ("Basket", "🏀", "un terrain de basket en plein air, des paniers à marquer et une équipe à encourager"),
    "animaux": ("Animaux", "🐾", "une réserve d'animaux à protéger et soigner"),
    "licornes": ("Licornes", "🦄", "un royaume de nuages où un arc-en-ciel a perdu ses couleurs et où vivent des licornes"),
    "espace": ("Espace", "🚀", "un voyage en fusée de planète en planète"),
}

DEFAULT_PROFILE = {
    "grade": "CE2",
    "difficulties": "",
    "oralFirst": True,        # say it first, write only what the school asks for
    "shortTrials": True,      # 5 minutes max per trial
    "movementBreaks": True,   # a short movement break between trials
    "hintsFirst": True,       # graded hints before the answer
    "visibleTimer": False,
    "maxMinutes": 25,
}


class Unavailable(RuntimeError):
    """Claude cannot be reached: no key, no package, no credit, no network."""


# ------------------------------------------------------------------ profile

def get_profile(db: Database) -> dict:
    p = dict(DEFAULT_PROFILE)
    p.update(store.get_setting(db, "missions_profile", {}) or {})
    return p


def set_profile(db: Database, data: dict) -> dict:
    p = get_profile(db)
    if "grade" in data:
        if data["grade"] not in GRADES:
            raise store.Invalid("grade must be one of " + ", ".join(GRADES))
        p["grade"] = data["grade"]
    if "difficulties" in data:
        p["difficulties"] = str(data["difficulties"] or "").strip()[:1200]
    for k in ("oralFirst", "shortTrials", "movementBreaks", "hintsFirst", "visibleTimer"):
        if k in data:
            p[k] = bool(data[k])
    if "maxMinutes" in data:
        try:
            p["maxMinutes"] = max(10, min(60, int(data["maxMinutes"])))
        except (TypeError, ValueError):
            raise store.Invalid("maxMinutes must be a number")
    store.set_setting(db, "missions_profile", p)
    return p


def _scrub(db: Database, text: str) -> str:
    """Replaces the child's first name and nicknames before a text leaves the tablet."""
    child = store.get_child(db)
    for n in [child["name"], *child["nicknames"]]:
        if n and len(n) >= 2:
            text = re.sub(r"\b" + re.escape(n) + r"\b", "l'enfant", text, flags=re.IGNORECASE)
    return text


# ------------------------------------------------------------------ storage

def _row(r) -> dict:
    out = {"id": r["id"], "status": r["status"], "createdAt": r["created_at"], "updatedAt": r["updated_at"],
           "source": r["source"], "world": r["world"], "error": r["error"]}
    for k in ("reading", "mission", "progress", "report"):
        out[k] = json.loads(r[k]) if r[k] else None
    return out


def get(db: Database, mid: int) -> dict:
    r = db.one("SELECT * FROM missions WHERE id = ?", (mid,))
    if not r:
        raise store.Invalid("no such mission")
    return _row(r)


def list_missions(db: Database, limit: int = 20) -> list[dict]:
    rows = db.query("SELECT * FROM missions ORDER BY id DESC LIMIT ?", (limit,))
    return [_row(r) for r in rows]


def _update(db: Database, mid: int, **cols) -> None:
    cols["updated_at"] = clock.now().isoformat(timespec="seconds")
    for k in ("reading", "mission", "progress", "report"):
        if k in cols and cols[k] is not None and not isinstance(cols[k], str):
            cols[k] = json.dumps(cols[k], ensure_ascii=False)
    sets = ", ".join(f"{k} = ?" for k in cols)
    db.execute(f"UPDATE missions SET {sets} WHERE id = ?", (*cols.values(), mid))


def treasures(db: Database) -> dict:
    rows = db.query("SELECT * FROM treasures WHERE revoked_at IS NULL ORDER BY id DESC")
    items = [{"id": r["id"], "missionId": r["mission_id"], "world": r["world"], "name": r["name"],
              "emoji": r["emoji"], "reason": r["reason"], "earnedAt": r["earned_at"]} for r in rows]
    worlds = [{"key": k, "label": v[0], "emoji": v[1], "count": sum(1 for i in items if i["world"] == k),
               "of": TREASURES_PER_WORLD} for k, v in WORLDS.items()]
    return {"items": items, "worlds": worlds}


def revoke_treasure(db: Database, tid: int) -> None:
    db.execute("UPDATE treasures SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
               (clock.now().isoformat(timespec="seconds"), tid))


# ------------------------------------------------------------------ Claude

READ_SYSTEM = """Tu lis la consigne d'un devoir donné à un élève d'école élémentaire en France ({grade}). \
La consigne vient d'une photo ou d'un texte tapé par un parent.

Dis ce que tu as compris, simplement, pour qu'un parent le vérifie en quelques secondes :
- transcris fidèlement la consigne utile (exercices, numéros, mots, nombres), sans les noms de personnes, \
d'école ou d'enseignant : ne recopie jamais un nom propre de personne que tu vois ;
- découpe en tâches concrètes ; pour chaque tâche, dis si elle se fait à l'oral, à l'écrit sur le cahier, \
si c'est une leçon à apprendre, une lecture ou du calcul ;
- dis ce que l'école demande d'écrire sur le cahier (vide si rien) ;
- estime la durée pour un enfant de cet âge, en minutes ;
- si l'image est illisible ou n'est pas un devoir, mets ok à false et explique en une phrase dans problem."""

BUILD_SYSTEM = """Tu conçois une « mission » : un devoir d'école transformé en courte aventure, vécue avec \
{mascot}, une petite mascotte toute douce (boule de poils turquoise avec deux feuilles sur la tête). \
L'enfant est en {grade}. L'univers choisi par l'enfant : {world}.

Le but est pédagogique avant d'être ludique. Règles :
- Découpe le devoir en {n_trials} épreuves courtes ({trial_minutes} minutes environ chacune) qui couvrent \
TOUT le devoir, dans l'ordre logique. Progression obligatoire : la 1re épreuve en mode "model" \
({mascot} montre la méthode en pensant à voix haute, avec un exemple résolu dans demo), puis "together" \
(on fait ensemble, très guidé), puis "solo" (l'enfant fait seul). S'il n'y a que 2 épreuves : model puis solo.
- Chaque épreuve : 2 à 6 items. Un item = une seule petite question. Ne donne JAMAIS la réponse dans \
prompt. answer = la réponse attendue, courte ; accept = d'autres écritures correctes (sans majuscule, \
avec ou sans article…).
- answer_mode : "type" si la réponse est courte et vérifiable (un mot, un nombre, une forme) ; "say" \
pour ce qui se dit à voix haute (réciter, lire, expliquer, inventer une phrase) : answer donne alors un \
exemple de bonne réponse ; "notebook" seulement pour ce que l'école demande d'écrire sur le cahier.
- {oral_rule}
- hints : exactement 3 indices gradués, du plus léger au plus guidé : 1) rappeler la stratégie ou la \
règle, 2) un exemple proche résolu, 3) on fait ensemble presque jusqu'au bout. Jamais la réponse brute.
- strategy : la technique à retenir, en quelques mots d'enfant (ex. « garder le radical, changer la fin »).
- Félicite l'effort et la stratégie, jamais « tu es intelligent / fort ». Ne culpabilise jamais. \
Une erreur est un indice, pas un échec.
- Langue : français, phrases courtes, vocabulaire d'un enfant de {grade}, tutoiement. \
Écris {{enfant}} là où tu veux le prénom de l'enfant (ne mets aucun autre prénom d'enfant).
- L'histoire reste douce, drôle et rassurante (pas de peur, pas de méchant effrayant). Univers \
générique et original : aucun personnage, nom ou marque existants.
- material : la liste courte du matériel vraiment utile pour CE devoir.
- breaks : 3 idées de pause mouvement de 1 à 2 minutes dans l'univers, dont une pour détendre les mains.
- reward : un trésor original de l'univers à ranger dans le coffre-fort (nom court + un emoji).
- parent : focus = la notion à revoir ensemble ; tip = une piste concrète pour aider ; answers = toutes \
les réponses attendues, lisibles par un adulte.
{difficulties}"""

READ_SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "problem": {"type": "string"},
        "subject": {"type": "string"},
        "notion": {"type": "string"},
        "consigne": {"type": "string"},
        "tasks": {"type": "array", "items": {
            "type": "object",
            "properties": {"text": {"type": "string"},
                           "kind": {"type": "string", "enum": ["oral", "ecrit", "lecon", "lecture", "calcul"]}},
            "required": ["text", "kind"], "additionalProperties": False}},
        "notebook": {"type": "string"},
        "minutes": {"type": "integer"},
    },
    "required": ["ok", "problem", "subject", "notion", "consigne", "tasks", "notebook", "minutes"],
    "additionalProperties": False,
}

_ITEM = {
    "type": "object",
    "properties": {
        "prompt": {"type": "string"},
        "answer": {"type": "string"},
        "accept": {"type": "array", "items": {"type": "string"}},
        "answer_mode": {"type": "string", "enum": ["type", "say", "notebook"]},
        "hints": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["prompt", "answer", "accept", "answer_mode", "hints"],
    "additionalProperties": False,
}
_TRIAL = {
    "type": "object",
    "properties": {
        "title": {"type": "string"}, "emoji": {"type": "string"},
        "mode": {"type": "string", "enum": ["model", "together", "solo"]},
        "story": {"type": "string"}, "goal": {"type": "string"}, "strategy": {"type": "string"},
        "demo": {"type": "array", "items": {"type": "string"}},
        "items": {"type": "array", "items": _ITEM},
        "notebook": {"type": "string"},
        "success": {"type": "string"},
    },
    "required": ["title", "emoji", "mode", "story", "goal", "strategy", "demo", "items", "notebook", "success"],
    "additionalProperties": False,
}
BUILD_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "intro": {"type": "string"},
        "companion": {"type": "string"},
        "material": {"type": "array", "items": {"type": "string"}},
        "trials": {"type": "array", "items": _TRIAL},
        "breaks": {"type": "array", "items": {
            "type": "object", "properties": {"emoji": {"type": "string"}, "text": {"type": "string"}},
            "required": ["emoji", "text"], "additionalProperties": False}},
        "reward": {"type": "object", "properties": {"name": {"type": "string"}, "emoji": {"type": "string"}},
                   "required": ["name", "emoji"], "additionalProperties": False},
        "parent": {"type": "object", "properties": {"focus": {"type": "string"}, "tip": {"type": "string"},
                                                    "answers": {"type": "string"}},
                   "required": ["focus", "tip", "answers"], "additionalProperties": False},
    },
    "required": ["title", "intro", "companion", "material", "trials", "breaks", "reward", "parent"],
    "additionalProperties": False,
}


class Claude:
    """One small client for the two requests. The import happens on first use, off the request thread."""

    def __init__(self):
        self.client = None
        self.fake = os.environ.get("SAVEPOINTS_MISSIONS_FAKE") == "1"

    def status(self) -> str:
        if self.fake:
            return "fake"
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return "off: pas de clé ANTHROPIC_API_KEY"
        return "on"

    def ask(self, system: str, content: list, schema: dict, max_tokens: int) -> dict:
        try:
            import anthropic
        except ImportError:
            raise Unavailable("le paquet anthropic n'est pas installé")
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise Unavailable("pas de clé ANTHROPIC_API_KEY sur la tablette")
        if self.client is None:
            self.client = anthropic.Anthropic(timeout=180.0, max_retries=2)
        a = anthropic
        try:
            resp = self.client.beta.messages.create(
                model=MODEL, max_tokens=max_tokens, system=system,
                messages=[{"role": "user", "content": content}],
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            )
        except (a.AuthenticationError, a.PermissionDeniedError) as e:
            raise Unavailable(f"clé refusée ({e.status_code})")
        except a.BadRequestError as e:
            if "credit" in str(e.message).lower():
                raise Unavailable("crédit épuisé")
            log.error("missions: request rejected: %s", e.message)
            raise Unavailable("requête refusée (voir le journal de la tablette)")
        except a.RateLimitError:
            raise Unavailable("trop de demandes, réessaie dans une minute")
        except a.APIStatusError as e:
            raise Unavailable(f"erreur du service ({e.status_code})")
        except a.APIConnectionError:
            raise Unavailable("pas de réseau")
        if resp.stop_reason == "refusal":
            raise Unavailable("demande refusée par le modèle")
        if resp.stop_reason == "max_tokens":
            raise Unavailable("réponse trop longue, réessaie")
        text = next((b.text for b in resp.content if b.type == "text"), "")
        try:
            return json.loads(text)
        except ValueError:
            raise Unavailable("réponse illisible")


def _trial_plan(profile: dict, energy: str, minutes: int) -> tuple[int, int]:
    trial_minutes = 5 if profile["shortTrials"] else 8
    n = 3 if minutes <= 25 else 4
    if energy == "tired":
        n = 2
    n = max(2, min(n, profile["maxMinutes"] // trial_minutes))
    return n, trial_minutes


def read_prompt(db: Database, text: str | None, image: dict | None) -> tuple[str, list]:
    p = get_profile(db)
    content: list = []
    if image:
        content.append({"type": "image", "source": {"type": "base64", "media_type": image["media_type"],
                                                     "data": image["data"]}})
    content.append({"type": "text", "text": ("Consigne tapée par le parent :\n" + _scrub(db, text)) if text
                    else "Voici la photo de la consigne."})
    return READ_SYSTEM.format(grade=p["grade"]), content


def build_prompt(db: Database, reading: dict, world: str, energy: str) -> tuple[str, list, int]:
    p = get_profile(db)
    mascot = db.one("SELECT name FROM mascot WHERE id = 1")["name"]
    n, tm = _trial_plan(p, energy, int(reading.get("minutes") or 20))
    diff = _scrub(db, p["difficulties"]).strip()
    system = BUILD_SYSTEM.format(
        mascot=mascot, grade=p["grade"], world=WORLDS[world][2], n_trials=n, trial_minutes=tm,
        oral_rule=("Oral d'abord : préfère \"say\" et \"type\" ; n'utilise \"notebook\" que pour ce que "
                   "l'école demande d'écrire, et propose de le dire à voix haute avant de l'écrire."
                   if p["oralFirst"] else "Équilibre oral et écrit selon la consigne."),
        difficulties=(f"Ce que les parents disent des difficultés de l'enfant (adapte-toi) : {diff}" if diff else ""),
    )
    if energy == "tired":
        system += "\nL'enfant se dit fatigué : épreuves plus courtes, plus d'oral, ton très doux."
    user = ("Voici le devoir tel que le parent l'a vérifié :\n" + json.dumps(
        {k: reading.get(k) for k in ("subject", "notion", "consigne", "tasks", "notebook")}, ensure_ascii=False))
    return system, [{"type": "text", "text": user}], n


def clean_mission(data: dict, n_trials: int) -> dict:
    """Keeps a mission the screens can show, whatever came back."""
    trials = []
    for t in (data.get("trials") or [])[:max(n_trials, 2)]:
        items = []
        for it in (t.get("items") or [])[:6]:
            if not str(it.get("prompt", "")).strip():
                continue
            hints = [str(h) for h in (it.get("hints") or []) if str(h).strip()][:3]
            while len(hints) < 3:
                hints.append("Relis la consigne doucement, une partie à la fois.")
            items.append({"prompt": str(it["prompt"]), "answer": str(it.get("answer", "")),
                          "accept": [str(a) for a in (it.get("accept") or [])][:8],
                          "answerMode": it.get("answer_mode") if it.get("answer_mode") in ("type", "say", "notebook") else "say",
                          "hints": hints})
        if items:
            trials.append({"title": str(t.get("title", "Épreuve")), "emoji": str(t.get("emoji", "⭐"))[:4],
                           "mode": t.get("mode") if t.get("mode") in ("model", "together", "solo") else "together",
                           "story": str(t.get("story", "")), "goal": str(t.get("goal", "")),
                           "strategy": str(t.get("strategy", "")), "demo": [str(d) for d in (t.get("demo") or [])][:6],
                           "items": items, "notebook": str(t.get("notebook", "")), "success": str(t.get("success", ""))})
    if not trials:
        raise Unavailable("la mission reçue est vide")
    r = data.get("reward") or {}
    p = data.get("parent") or {}
    return {
        "title": str(data.get("title", "Mission")), "intro": str(data.get("intro", "")),
        "companion": str(data.get("companion", "")),
        "material": [str(m) for m in (data.get("material") or [])][:8],
        "trials": trials,
        "breaks": [{"emoji": str(b.get("emoji", "🤸"))[:4], "text": str(b.get("text", ""))}
                   for b in (data.get("breaks") or []) if b.get("text")][:4],
        "reward": {"name": str(r.get("name", "Trésor mystère")), "emoji": str(r.get("emoji", "💎"))[:4]},
        "parent": {"focus": str(p.get("focus", "")), "tip": str(p.get("tip", "")), "answers": str(p.get("answers", ""))},
    }


# ------------------------------------------------------------------ the service

class Missions:
    def __init__(self, db: Database, claude: Claude | None = None):
        self.db = db
        self.claude = claude or Claude()

    def info(self) -> dict:
        return {"status": self.claude.status(), "model": MODEL,
                "worlds": [{"key": k, "label": v[0], "emoji": v[1]} for k, v in WORLDS.items()],
                "grades": GRADES}

    def _spawn(self, fn, *args) -> None:
        threading.Thread(target=fn, args=args, daemon=True, name="missions").start()

    # -- step 1: read
    def create(self, data: dict, device_id: int | None, wait: bool = False) -> dict:
        text = str(data.get("text") or "").strip()[:4000] or None
        image = data.get("image")
        if image is not None:
            if not isinstance(image, dict) or image.get("media_type") not in ("image/jpeg", "image/png", "image/webp") \
                    or not isinstance(image.get("data"), str) or not image["data"]:
                raise store.Invalid("image must be {media_type: image/jpeg|png|webp, data: base64}")
        if not text and not image:
            raise store.Invalid("text or image is required")
        now = clock.now().isoformat(timespec="seconds")
        mid = self.db.execute(
            "INSERT INTO missions (created_at, updated_at, status, source, created_by) VALUES (?, ?, 'reading', ?, ?)",
            (now, now, "photo" if image else "text", device_id))
        args = (mid, text, image)
        self._read(*args) if wait else self._spawn(self._read, *args)
        return get(self.db, mid)

    def _read(self, mid: int, text: str | None, image: dict | None) -> None:
        try:
            if self.claude.fake:
                reading = fake_reading(text)
            else:
                system, content = read_prompt(self.db, text, image)
                reading = self.claude.ask(system, content, READ_SCHEMA, 4000)
            reading["tasks"] = [t for t in reading.get("tasks", []) if str(t.get("text", "")).strip()][:12]
            if reading.get("ok") and not reading["tasks"]:
                reading["ok"], reading["problem"] = False, "Je n'ai trouvé aucune consigne."
            _update(self.db, mid, status="read", reading=reading, error=None)
        except Unavailable as e:
            _update(self.db, mid, status="failed", error=str(e))
        except Exception:
            log.exception("missions: read")
            _update(self.db, mid, status="failed", error="erreur inattendue (voir le journal)")

    def correct(self, mid: int, data: dict) -> dict:
        """The adult fixes what was read before the mission is built."""
        m = get(self.db, mid)
        if m["status"] not in ("read", "failed") or not m["reading"]:
            raise store.Invalid("nothing to correct")
        reading = m["reading"]
        if "tasks" in data:
            tasks = data["tasks"]
            if not isinstance(tasks, list):
                raise store.Invalid("tasks must be a list")
            reading["tasks"] = [{"text": str(t.get("text", ""))[:300], "kind": t.get("kind", "ecrit")}
                                for t in tasks if isinstance(t, dict) and str(t.get("text", "")).strip()][:12]
        if "consigne" in data:
            reading["consigne"] = str(data["consigne"])[:4000]
        _update(self.db, mid, reading=reading)
        return get(self.db, mid)

    # -- step 2: build
    def build(self, mid: int, data: dict, wait: bool = False) -> dict:
        m = get(self.db, mid)
        if m["status"] not in ("read", "failed", "ready") or not (m["reading"] or {}).get("ok"):
            raise store.Invalid("this mission cannot be built now")
        world = data.get("world")
        if world not in WORLDS:
            raise store.Invalid("unknown world")
        energy = data.get("energy") if data.get("energy") in ("tired", "ok", "great") else "ok"
        _update(self.db, mid, status="building", world=world, error=None,
                progress={"energy": energy})
        args = (mid, m["reading"], world, energy)
        self._build(*args) if wait else self._spawn(self._build, *args)
        return get(self.db, mid)

    def _build(self, mid: int, reading: dict, world: str, energy: str) -> None:
        try:
            if self.claude.fake:
                mission, n = fake_mission(energy), (2 if energy == "tired" else 3)
            else:
                system, content, n = build_prompt(self.db, reading, world, energy)
                mission = self.claude.ask(system, content, BUILD_SCHEMA, 16000)
            _update(self.db, mid, status="ready", mission=clean_mission(mission, n), error=None)
        except Unavailable as e:
            _update(self.db, mid, status="failed", error=str(e))
        except Exception:
            log.exception("missions: build")
            _update(self.db, mid, status="failed", error="erreur inattendue (voir le journal)")

    # -- step 3: play
    def save_progress(self, mid: int, progress: dict) -> dict:
        m = get(self.db, mid)
        if m["status"] not in ("ready", "active"):
            raise store.Invalid("this mission is not being played")
        if not isinstance(progress, dict) or len(json.dumps(progress)) > 60_000:
            raise store.Invalid("progress must be a small object")
        _update(self.db, mid, status="active", progress=progress)
        return {"ok": True}

    def finish(self, mid: int, data: dict) -> dict:
        m = get(self.db, mid)
        if m["status"] not in ("ready", "active") or not m["mission"]:
            raise store.Invalid("this mission is not being played")
        progress = data.get("progress") if isinstance(data.get("progress"), dict) else (m["progress"] or {})
        helped = [str(h)[:40] for h in (data.get("helped") or []) if h][:4]
        mission = m["mission"]
        report = make_report(mission, progress, helped)
        reward = mission["reward"]
        reason = report["reason"]
        with self.db.transaction() as db:
            _update(db, mid, status="done", progress=progress, report=report)
            db.execute("INSERT INTO treasures (mission_id, world, name, emoji, reason, earned_at) VALUES (?, ?, ?, ?, ?, ?)",
                       (mid, m["world"], reward["name"], reward["emoji"], reason, clock.now().isoformat(timespec="seconds")))
        return get(self.db, mid)

    def open_drafts(self) -> list[dict]:
        """Missions read but not started in the last 2 hours: a photo sent from a phone shows up on the laptop."""
        since = (clock.now() - timedelta(hours=2)).isoformat(timespec="seconds")
        rows = self.db.query("SELECT * FROM missions WHERE status IN ('reading','read','building','ready','active','failed') "
                             "AND updated_at >= ? ORDER BY id DESC LIMIT 5", (since,))
        return [_row(r) for r in rows]


def make_report(mission: dict, progress: dict, helped: list[str]) -> dict:
    items = progress.get("items") or {}
    per_trial = []
    hardest = None
    for ti, t in enumerate(mission["trials"]):
        hints = sum(int((items.get(f"{ti}.{ii}") or {}).get("hints", 0)) for ii in range(len(t["items"])))
        tries = sum(int((items.get(f"{ti}.{ii}") or {}).get("tries", 0)) for ii in range(len(t["items"])))
        per_trial.append({"title": t["title"], "mode": t["mode"], "hints": hints, "tries": tries})
        for ii, it in enumerate(t["items"]):
            s = items.get(f"{ti}.{ii}") or {}
            score = int(s.get("hints", 0)) * 2 + int(s.get("tries", 0))
            if score and (not hardest or score > hardest[0]):
                hardest = (score, it["prompt"])
    started, ended = progress.get("startedAt"), progress.get("endedAt")
    total_hints = sum(t["hints"] for t in per_trial)
    stuck = int(progress.get("tooHard", 0))
    if stuck:
        reason = "Tu as continué même quand c'était dur."
    elif total_hints:
        reason = "Tu as utilisé les indices comme un vrai explorateur, et tu as trouvé."
    else:
        reason = "Tu as appliqué la technique jusqu'au bout."
    return {"trials": per_trial, "hints": total_hints, "tooHard": stuck, "pauses": int(progress.get("pauses", 0)),
            "startedAt": started, "endedAt": ended, "hardest": hardest[1] if hardest else None,
            "helped": helped, "reason": reason}


# ------------------------------------------------------------------ fake answers (local tries, tests)

def fake_reading(text: str | None) -> dict:
    return {
        "ok": True, "problem": "", "subject": "Français", "notion": "Présent des verbes en -er",
        "consigne": text or "Conjugue chanter et jouer au présent. Écris 3 phrases avec « nous ».",
        "tasks": [{"text": "Conjuguer chanter et jouer au présent", "kind": "ecrit"},
                  {"text": "Écrire 3 phrases avec « nous »", "kind": "ecrit"}],
        "notebook": "Les 3 phrases avec « nous ».", "minutes": 20,
    }


def fake_mission(energy: str = "ok") -> dict:
    trials = [
        {"title": "Les empreintes", "emoji": "🐾", "mode": "model",
         "story": "Bébé Tricé a perdu sa maman. Ses traces sont des terminaisons de verbes !",
         "goal": "Voir comment le verbe chanter change avec la personne.",
         "strategy": "Garder le radical, changer l'empreinte",
         "demo": ["je chant-e", "tu chant-es", "il chant-e", "nous chant-ons", "vous chant-ez", "ils chant-ent"],
         "items": [{"prompt": "Dis à voix haute : je chante, tu chantes, il chante.", "answer": "je chante, tu chantes, il chante",
                    "accept": [], "answer_mode": "say",
                    "hints": ["Regarde les empreintes juste au-dessus.", "Commence par « je chant… » et ajoute -e.", "On le dit ensemble : je chant-e."]},
                   {"prompt": "Quelle empreinte pour « nous » ? nous chant…", "answer": "ons", "accept": ["-ons", "chantons", "nous chantons"],
                    "answer_mode": "type",
                    "hints": ["Regarde l'empreinte de nous.", "Avec danser : nous dans-ons.", "C'est o, n, s."]}],
         "notebook": "", "success": "Tu as suivi toutes les empreintes !"},
        {"title": "Le pont de lianes", "emoji": "👣", "mode": "together",
         "story": "Chaque bonne réponse pose une planche sur le pont.",
         "goal": "Conjuguer jouer avec la même technique.", "strategy": "Garder le radical, changer l'empreinte",
         "demo": [],
         "items": [{"prompt": "je jou…", "answer": "je joue", "accept": ["joue", "e"], "answer_mode": "type",
                    "hints": ["Le radical est jou-.", "je chante → je jou…", "jou + e"]},
                   {"prompt": "nous jou…", "answer": "nous jouons", "accept": ["jouons", "ons"], "answer_mode": "type",
                    "hints": ["Regarde l'empreinte de « nous » sur l'épreuve 1.", "nous chantons → nous jou…", "jou + ons"]},
                   {"prompt": "vous jou…", "answer": "vous jouez", "accept": ["jouez", "ez"], "answer_mode": "type",
                    "hints": ["L'empreinte de vous finit par z.", "vous chantez → vous jou…", "jou + ez"]}],
         "notebook": "", "success": "Le pont est réparé !"},
        {"title": "L'œuf mystère", "emoji": "🥚", "mode": "solo",
         "story": "L'œuf éclora quand tu auras dit et écrit tes 3 phrases.",
         "goal": "Écrire 3 phrases avec nous.", "strategy": "Dire d'abord, écrire ensuite",
         "demo": [],
         "items": [{"prompt": "Invente une phrase avec « nous » et un verbe en -er, dis-la à voix haute.",
                    "answer": "Nous jouons au ballon.", "accept": [], "answer_mode": "say",
                    "hints": ["Qui ? nous. Que fait-on ? un verbe en -er.", "Nous mangeons une pomme.", "Nous … au parc."]},
                   {"prompt": "Écris tes 3 phrases sur ton cahier.", "answer": "3 phrases avec nous + verbe en -ons",
                    "accept": [], "answer_mode": "notebook",
                    "hints": ["Une phrase commence par une majuscule.", "Nous dansons dans le salon.", "Dis-la, puis écris-la mot par mot."]}],
         "notebook": "Les 3 phrases avec « nous ».", "success": "L'œuf a éclos !"},
    ]
    if energy == "tired":
        trials = [trials[0], trials[2]]
    return {
        "title": "Le Volcan des verbes", "intro": "Bébé Tricé a perdu sa maman près du volcan. On suit ses traces avec {enfant} ?",
        "companion": "Bébé Tricé", "material": ["Cahier du jour", "Crayon et gomme"],
        "trials": trials,
        "breaks": [{"emoji": "🦒", "text": "Marche comme un diplodocus : 10 grands pas."},
                   {"emoji": "🖐️", "text": "Secoue les mains et fais 5 cercles avec les poignets."},
                   {"emoji": "🌋", "text": "Souffle sur le volcan : inspire 4, souffle 6."}],
        "reward": {"name": "Bébé Tricé cristal", "emoji": "🦕"},
        "parent": {"focus": "La terminaison -ons avec « nous ».", "tip": "Faites-lui trouver 3 autres verbes avec la même empreinte.",
                   "answers": "je joue, tu joues, il joue, nous jouons, vous jouez, ils jouent"},
    }
