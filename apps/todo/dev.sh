#!/bin/sh
# Runs the whole todo locally, without the tablet:
#   - parents' app:  http://localhost:8090   (Chrome: installable, push notifications work on localhost)
#   - kiosk view:    http://127.0.0.1:8080   (the tablet's screen, in a harness)
# Usage: apps/todo/dev.sh [YYYY-MM-DDTHH:MM]   optional fake clock, e.g. 2026-12-14T07:20 to see the morning slot
# Data goes to /tmp/savepoints-dev (delete it to start over). Ctrl+C stops everything.
set -eu
cd "$(dirname "$0")"
python3 -c "import cryptography" 2>/dev/null || { echo "Missing python3-cryptography: sudo apt install python3-cryptography"; exit 1; }
export SAVEPOINTS_DATA=${SAVEPOINTS_DATA:-/tmp/savepoints-dev}
export SAVEPOINTS_DEV_HTTP_PORT=${SAVEPOINTS_DEV_HTTP_PORT:-8090}
export SAVEPOINTS_VAPID_SUBJECT=${SAVEPOINTS_VAPID_SUBJECT:-https://savepoints.thegeekfactory.tech}
[ $# -ge 1 ] && export SAVEPOINTS_DEV_NOW="$1"

trap 'kill $(jobs -p) 2>/dev/null' INT TERM EXIT
(cd server && python3 -m savepoints_todo serve) &
(cd kiosk/dev && python3 -m http.server 8080 --bind 127.0.0.1 >/dev/null 2>&1) &
sleep 1.5
curl -fsS -o /dev/null http://127.0.0.1:${SAVEPOINTS_LOCAL_PORT:-8081}/healthz || { echo "The server did not start (port 8081 or $SAVEPOINTS_DEV_HTTP_PORT already in use?)"; exit 1; }
echo
echo "  Tablette (vue Todo) : http://127.0.0.1:8080"
echo "  Appli parents       : http://localhost:$SAVEPOINTS_DEV_HTTP_PORT"
(cd server && python3 -m savepoints_todo pair | sed -n 2p | sed 's/^/  /')
echo "  Nouveau QR / lien d'appairage : (cd apps/todo/server && python3 -m savepoints_todo pair)"
echo
wait
