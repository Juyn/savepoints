# TODO

## Run Savepoints on any tablet (Android or Linux)

Today the todo only runs on one setup: a Linux tablet (Debian) that serves the server itself and
shows the view inside an existing kiosk app (`maison-kiosk`, see `kiosk/INTEGRATION.md`). Goal: a
documented way to put it on another tablet, Android or Linux, without that kiosk.

What stands in the way now:
- **No standalone tablet page.** `kiosk/todo-view.js` is mounted by a host page; only the dev
  harness (`kiosk/dev/index.html`) shows it alone. Needs a real full-screen page served by the
  server (e.g. `/tablet/`), with the night pause and wake-up handled by the page itself.
- **The tablet API trusts the loopback.** The tablet reads and checks tasks on
  `http://127.0.0.1:8081` without a key, which only works when the server runs on the tablet.
  A tablet that is not the server needs its own device key (pair it like a phone, with a
  "tablet" role: board, check, uncheck only) and HTTPS like the parents' app.

Paths to write up and test:
- **Linux tablet (Debian/Ubuntu, Raspberry Pi with a screen).** Same as now: `deploy/push.sh` +
  `deploy/install.sh`, then a browser in kiosk mode on the standalone page (cage + chromium
  `--kiosk`, or a desktop session with autostart). Write the autologin + kiosk part as a script.
- **Android tablet, server elsewhere.** The server runs on an always-on machine of the house
  (Linux box, Raspberry Pi, NAS with Docker: needs a Dockerfile); the tablet only shows the page,
  in Chrome installed as an app, or in a kiosk browser app that keeps the screen on and relaunches
  the page. Needs the tablet pairing above.
- **Android tablet, server on the tablet (Termux).** Possible in theory (Python 3 and
  cryptography exist in Termux), but Android stops background apps: check if it stays up for days
  before recommending it.

Also to decide: whether the mascot (three.js, WebGL 2) runs smoothly on low-end tablets, or if
`?mascot=still` should be the default under some threshold; and how the Wi-Fi watchdog
(`deploy/wifi-watchdog.sh`, specific to the Surface Go chip) fits other hardware.
