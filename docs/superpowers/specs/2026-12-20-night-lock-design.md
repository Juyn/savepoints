# Night lock — design (approved 2026-12-20)

## Why
At night the tablet should do nothing by accident or on the sly: the child should not play with Pistache or tick
tasks, and nobody should switch the bedroom light on at 6:30 by brushing the home-control page.

## Goals
1. **Pistache's night (savepoints kiosk view).** During a night window the view looks exactly as usual (Pistache
   visible, asleep or not). The first interaction anywhere in the view (Pistache, a task, the bonus button, a sheet)
   does nothing except open a sheet: title « 😴 Pistache est en train de faire dodo… », text « laissons-la dormir ! »,
   and a 4-digit PIN pad. The right PIN unlocks the view; it locks again after **5 minutes without touching the view**.
2. **Home-control padlock (maison-kiosk, on the tablet).** From **23:00 to 08:30** (fixed in code) the light/heating
   screen(s) show a padlock 🔒 top right; everything else on those screens is greyed and inert. One tap on the padlock
   (no code) opens it 🔓; it closes again after **45 s without touching the screen**.

## Non-goals
- No server-side refusal of checks at night: parents may still tick from their phone; the kiosk UI is the lock.
- No change to routines, bonuses, the bonus lock, or other maison-kiosk pages.
- The 23:00–08:30 padlock hours are not configurable.

## Settings (parents' app, savepoints)
- A card « Nuit de Pistache »: a 4-digit PIN, and for each weekday a start and end time or « pas de verrou ».
- A window starting on day D runs from D at `start` to D+1 at `end` when `end <= start` (e.g. 22:00→07:30),
  otherwise D `start` → D `end`. Default: 22:00 → 07:30 every day.
- The lock is active only once a PIN has been saved (my call: otherwise the tablet would be locked with no code).

## PIN handling (my calls)
- Stored salted and hashed (`hashlib.pbkdf2_hmac`), never sent to any screen; the board only says `nightLock: true|false`.
- Checked by the server (`POST /api/night-unlock`, on the kiosk's local server). 5 wrong PINs in a row → refused
  for 60 s (in memory; a restart clears it). The kiosk shows « Réessaie dans une minute ».

## Left to the builder
Exact markup and CSS of the PIN pad and padlock, provided they follow the existing styles; how maison-kiosk greys
its controls (read its code first — it lives only on the tablet in `~/maison-kiosk`; back it up before editing).
