# Accès aux bonus — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Les tâches bonus ne sont accessibles qu'une fois la routine en cours (ou la dernière terminée) finie, sauf si les parents choisissent l'accès libre.

**Architecture:** Le serveur calcule le verrou à partir des créneaux du jour (`board.py`), l'expose dans le tableau (`bonusLock`, `bonusAccess`) et refuse de cocher un bonus verrouillé. Le réglage vit dans la table `settings` (`bonus_access`). L'appli parents affiche un interrupteur qui enregistre aussitôt ; la tablette grise le bouton ✨ Bonus et affiche une fenêtre explicative.

**Tech Stack:** Python 3 stdlib + SQLite (`apps/todo/server`), tests `unittest` ; JS module sans bundler (`apps/todo/kiosk/todo-view.js`, `apps/todo/pwa/app.js`).

**Spec:** `docs/superpowers/specs/2026-12-16-bonus-access-design.md`

## Global Constraints

- Clé de réglage : `bonus_access` ; valeurs `"after_routine"` (défaut, y compris clé absente) et `"free"`.
- Seules les tâches **obligatoires** (`mandatory`) de la routine qui compte entrent dans le verrou ; les tâches « dans la journée » jamais.
- Routine qui compte : le créneau `active` ; sinon le dernier créneau `ended` (fin la plus tardive) ; sinon aucun → bonus ouverts.
- Un créneau sans tâche obligatoire compte comme fini.
- Verrou calculé à chaque lecture, jamais stocké.
- Tests serveur : `cd apps/todo/server && python3 -m unittest discover -q` (pytest n'est pas installé).
- Code et commentaires en anglais ; textes visibles en français. Ne pas toucher `pistache.js`.
- Commits : pas d'identité git configurée → variables ponctuelles `GIT_AUTHOR_NAME/EMAIL`, `GIT_COMMITTER_NAME/EMAIL` = `Claude` / `noreply@anthropic.com` ; terminer par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Ne pas pousser.

## Review Focus

1. **Tâche décochée après coup** : décocher une tâche de la routine finie reverrouille les bonus → test `test_uncheck_relocks` (tâche 1).
2. **Créneau commencé, routine précédente finie** : à 13 h, la routine de l'après-midi non faite verrouille, même si le matin est fini → `test_next_slot_relocks` (tâche 1).
3. **Écran périmé qui coche un bonus** : l'API refuse en 400, le bonus n'est pas compté → `test_check_locked_bonus_refused` (tâche 2).
4. **Mode libre** : aucun verrou, même routine non faite → `test_free_never_locks` (tâche 1) et `test_check_bonus_when_free` (tâche 2).
5. **Valeur de réglage invalide** : `PUT /api/bonus-access` avec autre chose que les deux valeurs → 400 → `test_bonus_access_invalid` (tâche 2).

---

### Task 1: Calcul du verrou et exposition dans le tableau

**Files:**
- Modify: `apps/todo/server/savepoints_todo/store.py` (à côté de `auto_hue`, ~l. 330)
- Modify: `apps/todo/server/savepoints_todo/board.py` (nouvelle fonction ; `board()` ~l. 252-290)
- Test: `apps/todo/server/tests/test_board.py` (nouvelle classe `BonusLock(Base)`)

**Interfaces:**
- Produces:
  - `store.BONUS_ACCESS = ("after_routine", "free")`
  - `store.bonus_access(db: Database) -> str` — valeur du réglage, `"after_routine"` si absent.
  - `board.bonus_lock(slots: list[Slot], now: datetime, access: str) -> dict | None` — `None` si ouvert, sinon `{"slot": key, "label": label, "remaining": n}` (`n` = tâches obligatoires non faites du créneau qui compte).
  - `board()` ajoute `"bonusAccess": str` et `"bonusLock": dict | None`.

- [ ] **Step 1: Write the failing tests** dans `test_board.py`, classe `BonusLock(Base)`, en utilisant `MONDAY` (créneaux `matin` 07:00–08:15, `ecole`, `soir`) et `self.routine_ids(...)` + `store.check(self.db, id, now=...)` :
  - `test_before_first_slot_open` : `board(self.db, at(MONDAY, "06:30"))["bonusLock"] is None`.
  - `test_active_slot_unfinished_locks` : à 07:20 sans rien coché → `bonusLock == {"slot": "matin", "label": <label du créneau matin>, "remaining": len(obligatoires du matin)}` ; `bonusAccess == "after_routine"`.
  - `test_active_slot_done_opens` : toutes les tâches obligatoires du matin cochées à 07:20 → `None`.
  - `test_between_slots_uses_last_ended` : matin non fini, à 08:30 (après la fin, avant le créneau suivant) → verrou sur `"matin"` ; matin fini → `None`.
  - `test_uncheck_relocks` : matin fini puis `store.uncheck` d'une tâche → verrou `remaining == 1`.
  - `test_next_slot_relocks` : matin fini, à l'heure de début du créneau suivant → verrou sur ce créneau.
  - `test_slot_without_mandatory_is_done` : rendre non obligatoires toutes les tâches du matin (`UPDATE tasks SET mandatory=0 ...`) → `None` à 07:20.
  - `test_free_never_locks` : `store.set_setting(self.db, "bonus_access", "free")` → `None` à 07:20 sans rien coché, `bonusAccess == "free"`.

- [ ] **Step 2: Run to verify they fail**
  Run: `cd apps/todo/server && python3 -m unittest tests.test_board -q`
  Expected: erreurs `KeyError: 'bonusLock'` / `AttributeError`.

- [ ] **Step 3: Implement** `store.BONUS_ACCESS`, `store.bonus_access(db)` (via `get_setting`, retombe sur `"after_routine"` pour toute valeur inconnue), `board.bonus_lock(slots, now, access)` (logique des Global Constraints, statut via `Slot.status(now)`, restant via `Slot.missed`), et les deux champs dans `board()`.

- [ ] **Step 4: Run to verify they pass** — même commande, puis la suite complète : `python3 -m unittest discover -q` → `OK`.

- [ ] **Step 5: Commit** — `Bonus lock: the current routine (or the last one) must be done first`.

### Task 2: Application côté API et réglage

**Files:**
- Modify: `apps/todo/server/savepoints_todo/api.py` (route `PUT /api/bonus-access` dans la liste des routes adultes ~l. 111-116 ; `r_check` ~l. 238)
- Modify: `apps/todo/server/savepoints_todo/store.py`
- Test: `apps/todo/server/tests/test_api.py`

**Interfaces:**
- Consumes: `store.BONUS_ACCESS`, `store.bonus_access`, `board.bonus_lock`, `board.build_day`.
- Produces:
  - `store.set_bonus_access(db, data: dict) -> dict` — `data["access"]` doit être dans `BONUS_ACCESS`, sinon `store.Invalid("access must be after_routine or free")` ; renvoie `{"access": <valeur>}`.
  - `PUT /api/bonus-access` (adultes appairés uniquement, comme `/api/mascot`) → `{"access": ...}`.
  - `r_check` : si la tâche est un bonus actif et que `bonus_lock(...)` n'est pas `None` → `store.Invalid("bonus locked: finish the routine first")` (400 via le gestionnaire existant), aucune complétion écrite.

- [ ] **Step 1: Write the failing tests** dans `test_api.py` (suivre `call(...)` et la clé d'appareil des tests existants ; le serveur local est celui de la tablette). Figer l'heure avec le mécanisme d'horloge déjà utilisé par les tests (`clock`) ou, à défaut, construire l'état pour que la routine en cours soit non finie :
  - `test_check_locked_bonus_refused` : routine en cours non finie → `POST /api/tasks/<bonus>/check` renvoie 400 et `store.stars(db)["balance"]` inchangé.
  - `test_check_bonus_when_free` : après `PUT /api/bonus-access {"access": "free"}` (200, `{"access": "free"}`) → le même check renvoie 200.
  - `test_bonus_access_invalid` : `PUT /api/bonus-access {"access": "never"}` → 400.
  - `test_bonus_access_requires_device` : sans clé sur le serveur public → 401.

- [ ] **Step 2: Run to verify they fail** — `python3 -m unittest tests.test_api -q` → 404 / 200 inattendus.

- [ ] **Step 3: Implement** `store.set_bonus_access`, la route et le contrôle dans `r_check` (utiliser `board_mod.build_day(app.db, now.date())` et `clock.now()` ; ne pas dupliquer la logique du verrou).

- [ ] **Step 4: Run** — `python3 -m unittest discover -q` → `OK`.

- [ ] **Step 5: Commit** — `Bonus lock enforced by the API; parents set it with PUT /api/bonus-access`.

### Task 3: Interrupteur dans l'appli parents

**Files:**
- Modify: `apps/todo/pwa/app.js` (fonction `settings()`, carte « L'enfant » ~l. 310-322 ; écouteurs ~l. 348)

**Interfaces:**
- Consumes: `b.bonusAccess` (déjà chargé via `/api/board` dans `settings()`), `PUT /api/bonus-access`.

- [ ] **Step 1: Implement** dans la carte « L'enfant », hors du formulaire `#child` (pour ne pas dépendre de « Enregistrer ») : `<label class="switch"><input type="checkbox" id="bonus-access" ${b.bonusAccess !== 'free' ? 'checked' : ''}> Bonus seulement une fois la routine finie</label>` suivi de `<p class="muted">Sinon, les tâches bonus restent accessibles à tout moment.</p>`. À `change` : `api('/api/bonus-access', 'PUT', { access: checked ? 'after_routine' : 'free' })` puis `toast('Enregistré')`.

- [ ] **Step 2: Verify** — `node --check apps/todo/pwa/app.js` → pas d'erreur.

- [ ] **Step 3: Commit** — `Parents' app: switch for bonus access`.

### Task 4: Bouton verrouillé sur la tablette

**Files:**
- Modify: `apps/todo/kiosk/todo-view.js` (rendu du bouton ; `openSheet`/`renderBonus` ~l. 537-570 ; clic ~l. 641 ; re-rendu du sheet ~l. 516)
- Modify: `apps/todo/kiosk/todo-view.css` (après `.sp-bonus-btn:active` ~l. 134)

**Interfaces:**
- Consumes: `state.bonusLock` (`null` ou `{slot, label, remaining}`).

- [ ] **Step 1: Implement**
  - Au rendu : `.sp-bonus-btn` reçoit la classe `sp-locked` quand `state.bonusLock`, et son libellé devient `<span>🔒</span> Bonus` (sinon `<span>✨</span> Bonus`).
  - Clic sur le bouton : `openSheet({ kind: state.bonusLock ? 'locked' : 'bonus' })`.
  - Nouveau `renderLocked()` sur le modèle de `renderBonus` (même `sp-sheet-box`, `sp-head`, bouton `sp-close`) : titre `🔒 Les bonus attendent`, texte `Les bonus s'ouvrent quand ta routine « ${label} » est finie.` puis `Encore ${n} tâche${n > 1 ? 's' : ''} !`.
  - Au rafraîchissement : si le sheet ouvert est `bonus` ou `confirm` (d'un bonus) et que `state.bonusLock` devient non nul → basculer sur `locked` ; si le sheet est `locked` et que le verrou tombe → basculer sur `bonus`.
  - CSS : `.sp-bonus-btn.sp-locked { filter: grayscale(.8); opacity: .75; }`.

- [ ] **Step 2: Verify** — `node --check apps/todo/kiosk/todo-view.js` ; puis harness local `sh apps/todo/dev.sh 2026-12-14T07:20` (horloge simulée en créneau du matin) et ouvrir `http://127.0.0.1:8180/?api=http://127.0.0.1:8181` : bouton grisé 🔒, la fenêtre indique la routine et le nombre restant ; après avoir coché les tâches obligatoires du matin, le bouton redevient ✨ et ouvre le catalogue.

- [ ] **Step 3: Commit** — `Kiosk: locked bonus button explains which routine to finish`.
