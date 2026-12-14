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
- **Web Push** is implemented in `webpush.py` (RFC 8291 + RFC 8292) because `pywebpush` is not
  packaged in Debian 13; the encryption is tested against the RFC's own test vector.

## Develop

```sh
cd apps/todo/server
python3 -m unittest discover -s tests -t .                      # tests
SAVEPOINTS_DATA=/tmp/sp SAVEPOINTS_DEV_NOW=2026-12-14T07:20 python3 -m savepoints_todo serve
cd ../kiosk/dev && python3 -m http.server 8080 --bind 127.0.0.1  # kiosk harness on :8080
```

`SAVEPOINTS_DEV_NOW` shifts the clock, to see a slot running. For the PWA locally, give a
self-signed certificate with `SAVEPOINTS_TLS_CERT`/`SAVEPOINTS_TLS_KEY` and
`SAVEPOINTS_PUBLIC_PORT=8443` (service workers and push need a trusted certificate, so they only
work on the real host).

## Deploy on the tablet

1. Copy the repository to `/home/home/savepoints`.
2. `sudo CLOUDFLARE_API_TOKEN=… sh apps/todo/deploy/install.sh` (packages, certificate, service).
3. Add the view to maison-kiosk: [kiosk/INTEGRATION.md](kiosk/INTEGRATION.md).
4. Pair the phones: `python3 -m savepoints_todo pair`.
