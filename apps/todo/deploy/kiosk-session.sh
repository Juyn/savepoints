#!/bin/sh
# Started by labwc (savepoints-kiosk.service): the todo full screen, and the screen off when nobody uses it.
set -eu
URL=http://127.0.0.1:8081/kiosk/index.html
PROFILE=${XDG_RUNTIME_DIR:?}/savepoints-chromium
rm -rf "$PROFILE"
until curl -fso /dev/null --max-time 2 "$URL"; do sleep 1; done

# The page holds a wake lock while a routine has tasks left: the screen then stays on, or comes back on.
swayidle -w timeout "${KIOSK_IDLE:-600}" 'wlopm --off "*"' resume 'wlopm --on "*"' &

exec chromium --ozone-platform=wayland --kiosk --lang=fr \
  --user-data-dir="$PROFILE" --force-device-scale-factor="${KIOSK_SCALE:-1}" \
  --noerrdialogs --no-first-run --no-default-browser-check --password-store=basic \
  --disable-extensions --disable-background-networking --disable-features=Translate \
  --disable-pinch --overscroll-history-navigation=0 "$URL"
