"""Default slots, routines and bonus catalog. Everything is editable from the parents' app."""
from __future__ import annotations

from .db import Database

WEEKDAYS = "0,1,3,4"   # Mon, Tue, Thu, Fri
WEDNESDAY = "2"
WEEKEND = "5,6"

# (key, label, weekdays, start, end)
SLOTS = [
    ("matin", "Matin", WEEKDAYS, "07:00", "08:15"),
    ("matin", "Matin", WEDNESDAY, "07:00", "08:15"),
    ("matin", "Matin", WEEKEND, "07:00", "11:00"),
    ("ecole", "Retour d'école", WEEKDAYS, "16:30", "18:00"),
    ("activite", "Avant l'activité", WEDNESDAY, "13:00", "15:30"),
    ("sport", "Retour du sport", WEDNESDAY, "17:30", "19:30"),
    ("soir", "Soir", WEEKDAYS, "19:30", "20:30"),
    ("soir", "Soir", WEDNESDAY, "19:30", "20:30"),
    ("soir", "Soir", WEEKEND, "19:30", "21:00"),
]

# (slot_key, icon, title)
ROUTINES = [
    ("matin", "👕", "S'habiller"),
    ("matin", "🥣", "Prendre son petit-déj"),
    ("matin", "🪥", "Se brosser les dents"),
    ("matin", "💇", "Se coiffer"),
    ("matin", "🎒", "Préparer son cartable"),
    ("ecole", "🍎", "Prendre son goûter"),
    ("ecole", "✏️", "Faire ses devoirs"),
    ("ecole", "🎒", "Ranger son cartable"),
    ("activite", "👟", "Préparer son sac de sport"),
    ("activite", "🧥", "Mettre ses chaussures et son manteau"),
    ("sport", "🧺", "Vider son sac de sport"),
    ("sport", "🧦", "Mettre ses affaires sales au panier"),
    ("soir", "🚿", "Prendre sa douche"),
    ("soir", "🩳", "Mettre son pyjama"),
    ("soir", "🪥", "Se brosser les dents"),
    ("soir", "👖", "Préparer ses habits pour demain"),
]

# (effort 1-3, icon, title, steps or None). Sources for ages: AAP (healthychildren.org,
# "Chores and Responsibility", ages 8-10) and CAF. Big chores are split into steps.
BONUS = [
    (1, "🍽️", "Mettre la table", None),
    (1, "🧽", "Débarrasser la table", None),
    (1, "🧺", "Mettre son linge sale au panier", None),
    (1, "👟", "Ranger les chaussures de l'entrée", None),
    (1, "🪴", "Arroser les plantes", None),
    (1, "📬", "Ramener le courrier", None),
    (1, "🗑️", "Vider les petites poubelles", None),
    (2, "🛏️", "Faire son lit", None),
    (2, "🛒", "Ranger les courses", None),
    (2, "👚", "Plier et ranger son linge propre", None),
    (2, "🧦", "Trier le linge par couleurs", None),
    (2, "🪶", "Faire les poussières d'un meuble", None),
    (2, "🧹", "Balayer la cuisine", None),
    (2, "🥪", "Se préparer un goûter tout seul", None),
    (3, "🧸", "Ranger sa chambre", ["Le linge au panier", "Les jouets dans les bacs", "Le bureau", "Le sol dégagé"]),
    (3, "🌀", "Passer l'aspirateur dans une pièce", None),
    (3, "🥕", "Aider à préparer le dîner", None),
    (3, "🍴", "Vider le lave-vaisselle (avec un adulte)", ["Les assiettes", "Les verres", "Les couverts sauf couteaux pointus"]),
    (3, "🫧", "Lancer une machine (avec un adulte)", ["Trier blanc et couleurs", "Remplir le tambour", "Mettre la lessive"]),
]


def seed(db: Database) -> None:
    import json

    if not db.is_empty():
        return
    with db.transaction():
        for pos, (key, label, days, start, end) in enumerate(SLOTS):
            db.execute(
                "INSERT INTO slots (key, label, weekdays, start, end, position) VALUES (?,?,?,?,?,?)",
                (key, label, days, start, end, pos),
            )
        for pos, (slot, icon, title) in enumerate(ROUTINES):
            db.execute(
                "INSERT INTO tasks (kind, title, icon, slot_key, mandatory, position) VALUES ('routine',?,?,?,1,?)",
                (title, icon, slot, pos),
            )
        for pos, (effort, icon, title, steps) in enumerate(BONUS):
            db.execute(
                "INSERT INTO tasks (kind, title, icon, mandatory, effort, steps, position) VALUES ('bonus',?,?,0,?,?,?)",
                (title, icon, effort, json.dumps(steps, ensure_ascii=False) if steps else None, pos),
            )
