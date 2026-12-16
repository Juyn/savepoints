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

# The worlds the child can pick: the universes children ask for, by their real names. Claude may use what
# everybody knows of them (places, objects, creatures) in the story; the hero stays the mascot, and the
# pictures stay our own (a backdrop of the same family, drawn in house). "autre" = a universe typed freely.
WORLDS = {
    "minecraft": ("Minecraft", "⛏️", "l'univers de Minecraft : minage, fabrication, blocs, biomes, creepers, diamants"),
    "pokemon": ("Pokémon", "⚡", "l'univers des Pokémon : capturer, entraîner, faire évoluer, badges d'arène"),
    "dinos": ("Dinosaures", "🦕", "une vallée préhistorique avec un volcan endormi et des dinosaures"),
    "foot": ("Foot", "⚽", "un tournoi de football : matchs, passes, buts, coupe"),
    "basket": ("Basket", "🏀", "un match de basket : paniers, dribbles, équipe"),
    "animaux": ("Animaux", "🐾", "une réserve d'animaux à protéger et soigner"),
    "licornes": ("Licornes", "🦄", "un royaume de nuages et de licornes où un arc-en-ciel a perdu ses couleurs"),
    "espace": ("Espace", "🚀", "un voyage en fusée de planète en planète"),
    "autre": ("Autres univers", "✨", ""),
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
    items = [{"id": r["id"], "missionId": r["mission_id"], "world": r["world"] if r["world"] in WORLDS else "autre", "name": r["name"],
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
({mascot} montre la méthode en pensant à voix haute, avec l'exemple résolu de la leçon), puis "together" \
(on fait ensemble, très guidé), puis "solo" (l'enfant fait seul). S'il n'y a que 2 épreuves : model puis solo.
Le but n'est pas de « faire le devoir » mais de COMPRENDRE la notion pour réussir le devoir.
- Chaque épreuve COMMENCE par une vraie petite leçon (lesson), affichée avant les questions :
  rule = la règle ou la notion expliquée simplement, avec les vrais mots de l'école, et le pourquoi ;
  table = un petit tableau visuel quand il aide (conjugaison, décomposition d'un nombre, famille de \
mots, tableau de calcul…), une liste de lignes de cellules ; entoure de [crochets] la partie à \
remarquer (ex. "nous", "chant[ons]") ; laisse vide si inutile ;
  steps = un exemple résolu pas à pas, une étape par élément, en pensant à voix haute (« Je cherche… \
donc… ») ; tip = une astuce ou un moyen mnémotechnique pour s'en souvenir.
  La leçon est la plus complète en "model", plus courte en "together", un simple rappel en "solo".
- Chaque épreuve : 2 à 6 items. Un item = une seule petite question. Ne donne JAMAIS la réponse dans \
prompt. answer = la réponse attendue, courte ; accept = d'autres écritures correctes (sans majuscule, \
avec ou sans article…).
- Varie les formats pour garder l'attention : "choose" (QCM : choices = 3 propositions dont la bonne, \
les autres étant les erreurs typiques d'un enfant de cet âge), compléter, trouver et corriger l'erreur \
d'un camarade imaginaire, expliquer avec ses mots, relier à la vie de tous les jours. Pour les autres \
modes, choices est vide.
- explain : pour chaque item, une phrase qui dit POURQUOI la bonne réponse est juste, en citant la règle \
(affichée après la réponse, juste ou fausse).
- takeaway : « ce que j'ai appris » en une phrase que l'enfant pourrait redire.
- answer_mode : "type" si la réponse est courte et vérifiable (un mot, un nombre, une forme) ; "say" \
pour ce qui se dit à voix haute (réciter, lire, expliquer, inventer une phrase) : answer donne alors un \
exemple de bonne réponse ; "notebook" seulement pour ce que l'école demande d'écrire sur le cahier.
- {oral_rule}
- hints : exactement 3 indices gradués, du plus léger au plus guidé : 1) rappeler la stratégie ou la \
règle, 2) un exemple proche résolu, 3) on fait ensemble presque jusqu'au bout. Jamais la réponse brute.
- strategy : la technique à retenir, en quelques mots d'enfant (ex. « garder le radical, changer la fin »).
- Félicite l'effort et la stratégie, jamais « tu es intelligent / fort ». Ne culpabilise jamais. \
Une erreur est un indice, pas un échec.
- L'histoire habille le travail, elle ne remplace JAMAIS le vocabulaire de l'école : emploie les vrais \
mots de la notion (terminaison, radical, sujet, verbe, unité, dizaine, retenue…), tels que la maîtresse les \
dit. Aucune métaphore à la place d'une notion (pas d'« empreinte » pour une terminaison, pas de « bloc » \
pour une dizaine). L'univers sert au décor, aux récompenses et aux encouragements.
- Langue : français, phrases courtes, vocabulaire d'un enfant de {grade}, tutoiement. \
Écris {{enfant}} là où tu veux le prénom de l'enfant (ne mets aucun autre prénom d'enfant).
- L'histoire reste douce, drôle et rassurante (pas de peur, pas de méchant effrayant). Tu peux citer \
ce que tout le monde connaît de l'univers (lieux, objets, créatures), mais le héros reste {mascot}.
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
        "answer_mode": {"type": "string", "enum": ["choose", "type", "say", "notebook"]},
        "choices": {"type": "array", "items": {"type": "string"}},
        "hints": {"type": "array", "items": {"type": "string"}},
        "explain": {"type": "string"},
    },
    "required": ["prompt", "answer", "accept", "answer_mode", "choices", "hints", "explain"],
    "additionalProperties": False,
}
_TRIAL = {
    "type": "object",
    "properties": {
        "title": {"type": "string"}, "emoji": {"type": "string"},
        "mode": {"type": "string", "enum": ["model", "together", "solo"]},
        "story": {"type": "string"}, "goal": {"type": "string"}, "strategy": {"type": "string"},
        "lesson": {"type": "object", "properties": {
            "rule": {"type": "string"},
            "table": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
            "steps": {"type": "array", "items": {"type": "string"}},
            "tip": {"type": "string"}},
            "required": ["rule", "table", "steps", "tip"], "additionalProperties": False},
        "items": {"type": "array", "items": _ITEM},
        "notebook": {"type": "string"},
        "success": {"type": "string"},
        "takeaway": {"type": "string"},
    },
    "required": ["title", "emoji", "mode", "story", "goal", "strategy", "lesson", "items", "notebook", "success", "takeaway"],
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


def world_text(world: str, world_name: str) -> str:
    if world == "autre":
        return f"« {world_name} » (un univers choisi librement par l'enfant)"
    label, _, desc = WORLDS[world]
    return f"{label}, {desc}"


def build_prompt(db: Database, reading: dict, world: str, energy: str, world_name: str = "") -> tuple[str, list, int]:
    p = get_profile(db)
    mascot = db.one("SELECT name FROM mascot WHERE id = 1")["name"]
    n, tm = _trial_plan(p, energy, int(reading.get("minutes") or 20))
    diff = _scrub(db, p["difficulties"]).strip()
    system = BUILD_SYSTEM.format(
        mascot=mascot, grade=p["grade"], world=world_text(world, world_name), n_trials=n, trial_minutes=tm,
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


def _lesson(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    table = [[str(c)[:40] for c in row][:6] for row in (raw.get("table") or []) if isinstance(row, list) and row][:8]
    return {"rule": str(raw.get("rule", "")), "table": table,
            "steps": [str(x) for x in (raw.get("steps") or []) if str(x).strip()][:6], "tip": str(raw.get("tip", ""))}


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
            mode = it.get("answer_mode") if it.get("answer_mode") in ("choose", "type", "say", "notebook") else "say"
            choices = [str(c) for c in (it.get("choices") or []) if str(c).strip()][:4]
            if mode == "choose" and (len(choices) < 2 or str(it.get("answer", "")) not in choices):
                mode = "type"                      # a QCM without its answer among the choices cannot be played
            items.append({"prompt": str(it["prompt"]), "answer": str(it.get("answer", "")),
                          "accept": [str(a) for a in (it.get("accept") or [])][:8],
                          "answerMode": mode, "choices": choices if mode == "choose" else [],
                          "hints": hints, "explain": str(it.get("explain", ""))})
        if items:
            trials.append({"title": str(t.get("title", "Épreuve")), "emoji": str(t.get("emoji", "⭐"))[:4],
                           "mode": t.get("mode") if t.get("mode") in ("model", "together", "solo") else "together",
                           "story": str(t.get("story", "")), "goal": str(t.get("goal", "")),
                           "strategy": str(t.get("strategy", "")), "lesson": _lesson(t.get("lesson")),
                           "items": items, "notebook": str(t.get("notebook", "")), "success": str(t.get("success", "")),
                           "takeaway": str(t.get("takeaway", ""))})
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
        world_name = " ".join(str(data.get("worldName") or "").split())[:40]
        if world == "autre" and not world_name:
            raise store.Invalid("worldName is required for another universe")
        energy = data.get("energy") if data.get("energy") in ("tired", "ok", "great") else "ok"
        _update(self.db, mid, status="building", world=world, error=None,
                progress={"energy": energy, "worldName": world_name})
        args = (mid, m["reading"], world, energy, world_name)
        self._build(*args) if wait else self._spawn(self._build, *args)
        return get(self.db, mid)

    def _build(self, mid: int, reading: dict, world: str, energy: str, world_name: str = "") -> None:
        try:
            if self.claude.fake:
                mission, n = fake_mission(energy), (2 if energy == "tired" else 3)
            else:
                system, content, n = build_prompt(self.db, reading, world, energy, world_name)
                mission = self.claude.ask(system, content, BUILD_SCHEMA, 16000)
            mission = clean_mission(mission, n)
            mission["worldName"] = world_name or WORLDS[world][0]
            _update(self.db, mid, status="ready", mission=mission, error=None)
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
    lesson = {"rule": "Au présent, un verbe en -er garde son radical et change sa terminaison selon la personne.",
              "table": [["je", "chant[e]"], ["tu", "chant[es]"], ["il / elle", "chant[e]"],
                        ["nous", "chant[ons]"], ["vous", "chant[ez]"], ["ils / elles", "chant[ent]"]],
              "steps": ["Je trouve l'infinitif : chanter.", "J'enlève -er : il reste le radical chant-.",
                        "Je regarde la personne : nous.", "J'ajoute la terminaison de nous : -ons → nous chantons."],
              "tip": "Les terminaisons muettes : -e, -es, -e, -ent ne s'entendent pas, mais elles s'écrivent !"}
    trials = [
        {"title": "La règle", "emoji": "🧭", "mode": "model",
         "story": "Pistache ouvre son carnet d'explorateur : on regarde d'abord comment ça marche.",
         "goal": "Comprendre comment le verbe chanter change avec la personne.",
         "strategy": "Je garde le radical, je change la terminaison", "lesson": lesson,
         "items": [{"prompt": "Dans « nous chantons », quelle est la terminaison ?", "answer": "-ons",
                    "accept": [], "answer_mode": "choose", "choices": ["-ons", "-ez", "-ent", "-es"],
                    "hints": ["Regarde la ligne « nous » du tableau.", "Le radical est chant-, ce qui reste après, c'est la terminaison.",
                              "nous chant + ons"],
                    "explain": "Avec nous, la terminaison est toujours -ons : nous chant-ons."},
                   {"prompt": "Dis à voix haute : je chante, tu chantes, il chante.", "answer": "je chante, tu chantes, il chante",
                    "accept": [], "answer_mode": "say",
                    "hints": ["Regarde les trois premières lignes du tableau.", "Commence par « je chant… » et ajoute -e.",
                              "On le dit ensemble : je chant-e."],
                    "explain": "Ces trois formes se prononcent pareil : c'est l'écrit qui change (-e, -es, -e)."}],
         "notebook": "", "success": "Tu connais la règle !",
         "takeaway": "Radical + terminaison : chant- ne bouge pas, la fin change avec la personne."},
        {"title": "À deux avec Pistache", "emoji": "🤝", "mode": "together",
         "story": "Pistache essaie avec jouer. Aide-le à ne pas se tromper !",
         "goal": "Conjuguer jouer avec la même méthode.", "strategy": "Je garde le radical, je change la terminaison",
         "lesson": {"rule": "Même méthode pour tous les verbes en -er.", "table": [["jouer", "jou[er]"], ["radical", "jou-"]],
                    "steps": [], "tip": "Trouve d'abord le radical, ensuite la personne."},
         "items": [{"prompt": "nous jou…", "answer": "nous jouons", "accept": ["jouons", "ons", "-ons"], "answer_mode": "type",
                    "hints": ["Le radical est jou-.", "nous chantons → nous jou…", "jou + ons"],
                    "explain": "jou- + -ons = nous jouons."},
                   {"prompt": "Pistache a écrit « vous jouer ». Quelle est la bonne forme ?", "answer": "vous jouez",
                    "accept": [], "answer_mode": "choose", "choices": ["vous jouer", "vous jouez", "vous jouons"],
                    "hints": ["« jouer » avec -er, c'est l'infinitif, pas le présent.", "Regarde la ligne « vous ».", "vous + -ez"],
                    "explain": "Avec vous, la terminaison est -ez. « jouer » (-er) est l'infinitif : ça s'entend pareil, mais ça ne s'écrit pas pareil !"},
                   {"prompt": "ils jou…", "answer": "ils jouent", "accept": ["jouent", "ent", "-ent"], "answer_mode": "type",
                    "hints": ["Ça ne s'entend pas, mais ça s'écrit.", "ils chantent → ils jou…", "jou + ent"],
                    "explain": "Avec ils, -ent est muet : on dit « jou », on écrit « jouent »."}],
         "notebook": "", "success": "Pistache a tout bon grâce à toi !",
         "takeaway": "-ez pour vous, -ent muet pour ils : on ne les entend pas toujours, on les écrit quand même."},
        {"title": "Mes phrases", "emoji": "✍️", "mode": "solo",
         "story": "Maintenant c'est toi l'expert : invente tes phrases.",
         "goal": "Écrire 3 phrases avec nous.", "strategy": "Dire d'abord, écrire ensuite",
         "lesson": {"rule": "nous + verbe en -ons.", "table": [], "steps": ["Je dis ma phrase.", "Je l'écris mot par mot.",
                                                                            "Je vérifie la terminaison -ons."], "tip": ""},
         "items": [{"prompt": "Invente une phrase avec « nous » et un verbe en -er, dis-la à voix haute.",
                    "answer": "Nous jouons au ballon.", "accept": [], "answer_mode": "say",
                    "hints": ["Qui ? nous. Que fait-on ? un verbe en -er.", "Nous mangeons une pomme.", "Nous … au parc."],
                    "explain": "Vérifie : ton verbe finit bien par -ons ?"},
                   {"prompt": "Écris tes 3 phrases sur ton cahier.", "answer": "3 phrases avec nous + verbe en -ons",
                    "accept": [], "answer_mode": "notebook",
                    "hints": ["Une phrase commence par une majuscule.", "Nous dansons dans le salon.", "Dis-la, puis écris-la mot par mot."],
                    "explain": "Relis chaque phrase : majuscule, point, et -ons après nous."}],
         "notebook": "Les 3 phrases avec « nous ».", "success": "Mission accomplie !",
         "takeaway": "Avant d'écrire, je dis ma phrase ; après, je vérifie la terminaison."},
    ]
    if energy == "tired":
        trials = [trials[0], trials[2]]
    return {
        "title": "Le Volcan des verbes", "intro": "On part en mission avec {enfant} : trois épreuves sur le présent des verbes en -er !",
        "companion": "", "material": ["Cahier du jour", "Crayon et gomme"],
        "trials": trials,
        "breaks": [{"emoji": "🦒", "text": "Marche comme un grand dinosaure : 10 grands pas."},
                   {"emoji": "🖐️", "text": "Secoue les mains et fais 5 cercles avec les poignets."},
                   {"emoji": "🌋", "text": "Souffle sur le volcan : inspire 4, souffle 6."}],
        "reward": {"name": "Cristal des verbes", "emoji": "💎"},
        "parent": {"focus": "La terminaison -ons avec « nous », -ez avec « vous » (à ne pas confondre avec l'infinitif -er).",
                   "tip": "Faites-lui trouver 3 autres verbes en -er à conjuguer avec « nous ».",
                   "answers": "je joue, tu joues, il joue, nous jouons, vous jouez, ils jouent"},
    }
