#!/bin/sh
# Runs the whole todo locally, without the tablet:
#   - parents' app:  http://localhost:8190   (Chrome: installable, push notifications work on localhost)
#   - kiosk view:    http://127.0.0.1:8180   (the tablet's screen, in a harness)
# Ports differ from the tablet's (8080/8081) so it runs next to other local stacks;
# override with SAVEPOINTS_DEV_HTTP_PORT, SAVEPOINTS_LOCAL_PORT, KIOSK_DEV_PORT.
# Usage: apps/todo/dev.sh [YYYY-MM-DDTHH:MM]   optional fake clock, e.g. 2026-12-14T07:20 to see the morning slot
# Data goes to /tmp/savepoints-dev (delete it to start over). Ctrl+C stops everything.
set -eu
cd "$(dirname "$0")"
python3 -c "import cryptography" 2>/dev/null || { echo "Missing python3-cryptography: sudo apt install python3-cryptography"; exit 1; }
export SAVEPOINTS_DATA=${SAVEPOINTS_DATA:-/tmp/savepoints-dev}
export SAVEPOINTS_DEV_HTTP_PORT=${SAVEPOINTS_DEV_HTTP_PORT:-8190}
export SAVEPOINTS_LOCAL_PORT=${SAVEPOINTS_LOCAL_PORT:-8181}
KIOSK_DEV_PORT=${KIOSK_DEV_PORT:-8180}
export SAVEPOINTS_KIOSK_ORIGINS="http://127.0.0.1:$KIOSK_DEV_PORT,http://localhost:$KIOSK_DEV_PORT"
export SAVEPOINTS_VAPID_SUBJECT=${SAVEPOINTS_VAPID_SUBJECT:-https://savepoints.thegeekfactory.tech}
[ $# -ge 1 ] && export SAVEPOINTS_DEV_NOW="$1"

trap 'kill $(jobs -p) 2>/dev/null' INT TERM EXIT
(cd server && python3 -m savepoints_todo serve) &
(cd kiosk/dev && python3 -m http.server "$KIOSK_DEV_PORT" --bind 127.0.0.1 >/dev/null 2>&1) &
sleep 1.5
curl -fsS -o /dev/null http://127.0.0.1:$SAVEPOINTS_LOCAL_PORT/healthz || { echo "The server did not start (port $SAVEPOINTS_LOCAL_PORT or $SAVEPOINTS_DEV_HTTP_PORT already in use?)"; exit 1; }
echo
echo "  Tablette (vue Todo) : http://127.0.0.1:$KIOSK_DEV_PORT/?api=http://127.0.0.1:$SAVEPOINTS_LOCAL_PORT"
echo "  Appli parents       : http://localhost:$SAVEPOINTS_DEV_HTTP_PORT"
PAIRED=$(python3 -c "import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute('SELECT COUNT(*) FROM devices WHERE revoked_at IS NULL').fetchone()[0])" "$SAVEPOINTS_DATA/todo.sqlite3")
if [ "$PAIRED" = 0 ]; then
  (cd server && python3 -m savepoints_todo pair | sed -n 2p | sed 's/^/  /')
else
  echo "  Déjà $PAIRED appareil(s) appairé(s) : pas de nouveau QR."
fi
echo "  Nouveau lien d'appairage : (cd apps/todo/server && SAVEPOINTS_LOCAL_PORT=$SAVEPOINTS_LOCAL_PORT python3 -m savepoints_todo pair)"
echo
wait
