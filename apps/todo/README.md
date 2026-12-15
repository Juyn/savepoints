# Todo with a mascot

A todo for the living-room tablet: daily routines by time slot, one-off tasks entered by the
adults, bonus household tasks, and a mascot whose mood follows what gets done.

```
apps/todo/
  server/   Python 3 (stdlib + python3-cryptography): SQLite, mood engine, API, Web Push
  kiosk/    the view mounted into maison-kiosk (vanilla JS, served by the server)
  pwa/      the parents' app (installable PWA, push notifications, QR pairing)
  deploy/   systemd unit, certificate (Let's Encrypt, DNS challenge on Cloudflare), install script
```

## How it works

- **Two listeners.** `http://127.0.0.1:8081` for the kiosk on the tablet itself (read the board,
  check tasks, nothing else). `https://savepoints.thegeekfactory.tech` (LAN IP in public DNS,
  real certificate) for the parents' phones; every API call needs a device key.
- **Pairing.** No passwords: a phone gets its key by scanning a one-time QR code (10 minutes),
  shown on the tablet (`python3 -m savepoints_todo pair`) or by an already paired phone.
- **Mood rules.** During a slot the mascot encourages and brightens with each task; all done =
  joy; a slot ended with a few forgotten tasks = pensive, most forgotten = sad; the mood drifts
  back to neutral after 90 minutes; bonus tasks lift it (★ = 1 point, 2 points = one step).
- **Ahead of time.** Between two slots the tablet shows the next routine, and its tasks can be
  checked before it starts: they count at once, and the slot opens already (partly) done. A routine
  started this way sets the mood like a running one (encourage, then joy and content once it is
  all done), even right after a missed slot: what is being done matters more than what was not.
- **Unchecking on the tablet** takes two touches: the first turns the done task into a question
  ("Annuler ?") for 4 seconds, the second unchecks it. A touch right after a check is ignored.
- **Bonus and star jar.** On the tablet every bonus asks "As-tu bien fait … ?" (Valider / Pas
  encore) before it counts. A validated bonus brings its effort in stars (1 to 3), which fly into
  the jar under the mascot. The jar keeps them from day to day; in the parents' app (Aujourd'hui ›
  Cagnotte) an adult takes some out for a reward or empties it. An undone bonus takes its stars
  back. Routine and one-off tasks bring no stars.
- **Web Push** is implemented in `webpush.py` (RFC 8291 + RFC 8292) because `pywebpush` is not
  packaged in Debian 13; the encryption is tested against the RFC's own test vector.

## The mascot

Pistache, the one the child chose. `kiosk/pistache.js` is her whole body and behaviour in one
module drawn with the vendored three.js: `createMascot(container, { hue, vendor })` gives
`setMood(mood, energy)`, `celebrate(big)`, `react('bonus' | 'undo' | 'slot-start')`, `poke()`,
`setHue(degrees)`, `setIdle(on, zone)` and `dispose()`. The file comes as is from its own design
track: to change her, replace the file (and retake `kiosk/assets/pistache.webp`, her still picture
for screens without WebGL 2: a screenshot of the playground on a transparent background).
`kiosk/todo-view.js` decides when she reacts; her name and colour are set in the parents' app.

Playground: http://127.0.0.1:8180/mascot.html?api=http://127.0.0.1:8181 once `dev.sh` runs.

## Run it locally

```sh
apps/todo/dev.sh                    # real clock
apps/todo/dev.sh 2026-12-14T07:20   # fake clock: a Monday, during the morning slot
```

- Tablet view (in a harness that mimics maison-kiosk): http://127.0.0.1:8180 (the script prints the full link)
- Parents' app: http://localhost:8190. Browsers treat `localhost` as secure, so the service
  worker, "Install app" and push notifications work there without a certificate.
- The script prints a pairing link; `python3 -m savepoints_todo pair` (in `server/`) makes a new one.
- Data in `/tmp/savepoints-dev`: delete the folder to start over.

Tests: `cd apps/todo/server && python3 -m unittest discover -s tests -t .`

## Deploy on the tablet

1. From a checkout on a computer of the house: `sh apps/todo/deploy/push.sh` copies the committed
   files to `/home/home/savepoints` (the tablet has no git) and keeps the previous copy.
2. On the tablet: `sudo sh ~/savepoints/apps/todo/deploy/install.sh` (packages, service, and the
   certificate when the token is there). Run it again after each `push.sh`. Without a certificate
   the tablet view already works; the parents' app comes with the certificate.
   The Cloudflare token (Zone › DNS › Edit) lives only on the tablet, in
   `/etc/savepoints/cloudflare.ini`. `deploy/handoff.py` brings it there sealed: `key` on the
   tablet, `seal` where the token is, `open` on the tablet, then `install.sh` again.
3. Add the view to maison-kiosk: [kiosk/INTEGRATION.md](kiosk/INTEGRATION.md).
4. Pair the phones: `python3 -m savepoints_todo pair`.

## When a phone cannot reach the tablet

- `ERR_ADDRESS_UNREACHABLE` on the phone while the tablet screen works: the screen is served by
  the tablet itself, so it says nothing about its Wi-Fi. Seen twice on the Surface Go: its Wi-Fi
  chip (ath10k) hung while still listed as connected by the router; `deploy/wifi-watchdog.sh` now
  reloads the driver. Check from another computer: `ping 192.168.51.20`.
- Same error in Brave only, while `https://192.168.51.20/healthz` and Chrome work: Brave blocks
  the name pointing to a local address. Use Chrome for the parents' app.
- Pairing button that does nothing: the page may come from the service worker's offline copy
  while the tablet is unreachable. Retry in a private tab; the button now shows the error.

Open work: [TODO.md](TODO.md) (running Savepoints on another Android or Linux tablet).
