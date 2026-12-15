# Savepoints

Small family tools, each one in `apps/`, sharing what they can in `packages/`.

| App | What it does |
|---|---|
| [`apps/todo`](apps/todo) | Routines and tasks on the living-room tablet, with a mascot whose mood follows what gets done; a PWA for the adults. Next: [run it on any Android or Linux tablet](apps/todo/TODO.md). |

`packages/web-vendor` holds third-party browser code vendored as is (no build, no CDN at runtime):
- `qrcode.js`: QR Code Generator for JavaScript, Kazuhiko Arase, MIT license.
- `three/`: three.js r187 (0.187.0), three.js authors, MIT license (see `three/LICENSE`).

No personal data lives in this repository: names, schedules and tasks are entered in the apps
and stay in their databases on the tablet.
