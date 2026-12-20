# Night lock Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Lock Pistache's kiosk view at night behind a PIN set in the parents' app; add a no-code padlock to maison-kiosk's light/heating screens from 23:00 to 08:30.

**Architecture:** Server stores the night schedule and a salted PIN hash in `settings`, exposes `nightLock` on the board and verifies the PIN on the kiosk's local server. The kiosk view intercepts interactions while locked and opens a PIN sheet; it relocks after 5 min idle. maison-kiosk (on the tablet only) gets a self-contained padlock overlay.

**Tech Stack:** Python stdlib + SQLite (server, `unittest`), vanilla JS ES modules without build (kiosk, PWA).

**Spec:** docs/superpowers/specs/2026-12-20-night-lock-design.md

## Global Constraints
- French user-visible copy, English code and comments, existing file style.
- Sheet copy verbatim: title « 😴 Pistache est en train de faire dodo… », text « laissons-la dormir ! »; lockout copy « Réessaie dans une minute ».
- Default schedule 22:00 → 07:30 every day; lock active only when a PIN is saved; PIN = exactly 4 digits.
- Kiosk relock after 5 min without touching the view (300 000 ms). maison-kiosk padlock: 23:00–08:30, relock after 45 s idle.
- Never send the PIN or its hash to any client. 5 wrong PINs in a row → refused for 60 s.
- Do not edit `apps/todo/kiosk/pistache.js`. Tests: `cd apps/todo/server && python3 -m unittest discover -q`.

## Review Focus
1. Window crossing midnight: at 06:00 Tuesday the lock comes from Monday's 22:00→07:30 window.
2. A day set to « pas de verrou » does not cancel the previous evening's window running into it.
3. No PIN saved → never locked, whatever the schedule.
4. Taps during the lock must not reach Pistache (no wake/celebrate) nor tasks.
5. Board polling at the boundary (07:30) unlocks the view without a PIN; at 22:00 an already open sheet gets replaced by the night sheet.

---

### Task 1: Server — schedule, PIN, board field, routes

**Files:** Modify `server/savepoints_todo/store.py`, `server/savepoints_todo/board.py`, `server/savepoints_todo/api.py`; Test `server/tests/test_store.py` (or the existing store test file), `server/tests/test_board.py`, `server/tests/test_api.py`.

**Interfaces — Produces:**
- `store.DAYS = ("mon","tue","wed","thu","fri","sat","sun")` (index = `date.weekday()`).
- `store.night_settings(db) -> {"pinSet": bool, "days": {day: {"start": "HH:MM", "end": "HH:MM"} | None}}` — default every day `{"start":"22:00","end":"07:30"}`, `pinSet` False.
- `store.set_night_settings(db, data) -> same shape`: `data` may carry `days` (all 7 keys, each `None` or valid HH:MM pair with `start != end`, else `Invalid("bad night schedule")`) and/or `pin` (`^\d{4}$` else `Invalid("pin must be 4 digits")`). Settings keys `night_days`, `night_pin` (`{"salt": hex, "hash": hex}` via `hashlib.pbkdf2_hmac("sha256", pin, salt, 100_000)`).
- `store.night_locked(db, now) -> bool`: False if no PIN; else True when `now` falls in the window of `now.date()` or of the previous day (a window starting on D ends on D+1 at `end` when `end <= start`).
- `store.check_night_pin(db, pin, now) -> bool` with a module-level failure counter: after 5 consecutive failures, raises `store.TooMany` (subclass of `Invalid`) for 60 s from the 5th failure, without checking; a success resets the counter.
- `board()` adds `"nightLock": store.night_locked(db, now)`.
- Routes: public (adult device) `GET /api/night-lock` → `night_settings`, `PUT /api/night-lock` → `set_night_settings`; LOCAL `POST /api/night-unlock {"pin"}` → `200 {"ok": true}` on success, `400 {"error": "wrong pin"}` on a wrong PIN, `429` while locked out.

- [ ] Write failing tests: defaults; set/get round trip without leaking pin/hash; invalid pin/schedule → 400; `night_locked` Monday 23:00 True, Tuesday 06:00 True (from Monday), Tuesday 07:31 False, Tuesday 12:00 False; Tuesday set to None but Monday window still locks Tuesday 06:00; no PIN → False; board exposes `nightLock`; unlock right/wrong PIN; 5 wrong → 429, and still 429 with the right PIN within 60 s (patch the clock); PUT without device key → 401; `/api/night-unlock` absent from the public server.
- [ ] Run → red. Implement. Run full suite → green. Commit.

### Task 2: Parents' app — « Nuit de Pistache » card

**Files:** Modify `pwa/app.js` (and `pwa/app.css` only if needed).

**Interfaces — Consumes:** `GET/PUT /api/night-lock` from Task 1.

- [ ] In `settings()`, after the « L'enfant » card, add `<section class="card"><h2>Nuit de Pistache</h2>…`: for each day (Lundi…Dimanche) a checkbox « verrou » plus two `<input type="time">` (start, end); a PIN field (`inputmode="numeric" maxlength="4" pattern="\d{4}"`, placeholder « •••• » when `pinSet`, else « Choisir un code »); a muted line « Le verrou n'est actif qu'avec un code. » when `!pinSet`; a « Enregistrer » button sending `PUT /api/night-lock` with `days` (and `pin` only if typed), then `toast('Enregistré')` and re-render.
- [ ] `node --check pwa/app.js`; full server suite stays green. Commit.

### Task 3: Kiosk — night interception and PIN sheet

**Files:** Modify `kiosk/todo-view.js`, `kiosk/todo-view.css`.

**Interfaces — Consumes:** `state.nightLock` from the board; `POST {api}/api/night-unlock`.

- [ ] Add `nightOpen = false` (unlocked by PIN) and an idle timer: any `pointerdown` in the root while `nightOpen` restarts a 300 000 ms timer that sets `nightOpen = false`.
- [ ] Capture-phase listeners on the root (`pointerdown` and `click`, `{capture: true}`): when `state?.nightLock && !nightOpen` and the event is not inside the night sheet, `preventDefault()` + `stopPropagation()` and `openSheet({ kind: 'night' })` (once, on `click`; just swallow `pointerdown`). This must also stop the stage's `pointerdown` wake.
- [ ] `renderNight()`: same sheet skeleton as `renderLocked()`, copy verbatim from Global Constraints, 4 dots + a 3×4 keypad (1–9, ✕ effacer, 0, ⌫). On the 4th digit POST the PIN: ok → `nightOpen = true`, start the idle timer, `closeSheet()`; 400 → shake class `sp-shake` and clear; 429 → show « Réessaie dans une minute » and clear.
- [ ] In the refresh path: if `!state.nightLock` → `nightOpen = false` and a `night` sheet closes; if `state.nightLock && !nightOpen` and another sheet is open → replace it with the night sheet.
- [ ] CSS for keypad/dots/shake following existing sheet styles. `node --check`. Commit. Controller verifies in the dev harness at 23:00.

### Task 4: maison-kiosk padlock (on the tablet, needs it reachable)

**Files:** `~/maison-kiosk/index.html`, `app.js`, CSS on the tablet; backup first: `cp -a ~/maison-kiosk ~/maison-kiosk.bak-$(date +%F)`.

- [ ] Read maison-kiosk to find the light and heating page(s) and how controls are wired.
- [ ] Add a padlock button top right of each of those pages; between 23:00 and 08:30 (local time, re-evaluated each minute) the page gets a `locked` class: controls greyed (`opacity`, `pointer-events: none` on everything but the padlock). Tap → unlocked 🔓; 45 000 ms without `pointerdown` on the page → locked again (if still in the window).
- [ ] Reload the kiosk and check on the tablet with the user.
