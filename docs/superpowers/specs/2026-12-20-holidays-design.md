# Holiday mode — design (approved 2026-12-20)

## Why
During school holidays the routines still mention homework and the school bag. Parents want those tasks to disappear
for the holidays, chosen task by task, without deleting them.

## Decisions (from the user)
- Each task gets a checkbox « Associée à l'école » in the parents' app (routine tasks and « dans la journée » tasks).
- Holiday mode removes the school tasks; a routine keeps its other tasks (option a: « Retour d'école » keeps the snack).
- The parents choose holiday periods « de quand à quand ».

## Design
- Task flag `school` (bool, default false), editable like the other task fields (create/update), returned by the task API.
- Settings: a list of holiday periods `{"from": "YYYY-MM-DD", "to": "YYYY-MM-DD"}` (both inclusive, `from <= to`),
  several periods can be saved ahead (my call: Toussaint, Noël, été… typed once).
- On a holiday day, school tasks are absent from the day's board (kiosk and parents' today view): they count neither
  for a routine's progress, nor for the bonus lock, nor for reminders/notifications.
- A routine left with no task on a holiday day is hidden for that day (my call: avoids an empty slot shown as done).
- Outside holidays nothing changes. Past days keep what was done (history is not rewritten).
- Parents' app: a « Vacances » card listing periods (add with two date inputs, delete each); the board says
  `holiday: true|false` so the today view can show « 🏖️ Vacances » (my call).

## Left to the builder
Schema migration style (follow db.py), exact markup of the card and checkbox, following existing styles.
