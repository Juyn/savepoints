#!/bin/sh
# Installs or updates Savepoints · todo on the tablet. Run as root from the repository copy:
#   sudo sh apps/todo/deploy/install.sh
# Safe to run again: it only does what is missing, then restarts the service.
#
# The certificate of the parents' app needs a Cloudflare token (Zone › DNS › Edit) in
# /etc/savepoints/cloudflare.ini. Put it there with handoff.py (see the README), or pass it once as
# CLOUDFLARE_API_TOKEN=... Without it the tablet view works and the parents' app stays off.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
HOST=${SAVEPOINTS_HOST:-savepoints.thegeekfactory.tech}
INI=/etc/savepoints/cloudflare.ini
LIVE=/etc/letsencrypt/live/$HOST

apt-get install -y --no-install-recommends python3-cryptography python3-venv certbot python3-certbot-dns-cloudflare fonts-noto-color-emoji

# Pistache's voice uses the Anthropic SDK, which Debian 13 does not package: a venv that also sees the
# Debian packages above. Without network the install goes on; the voice then stays off (plain sentences).
VENV=/opt/savepoints/venv
[ -x "$VENV/bin/python3" ] || python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install --quiet --no-cache-dir --upgrade anthropic || echo "anthropic not installed: Pistache keeps her plain sentences."

install -d -m 755 /etc/savepoints
[ -f /etc/savepoints/todo.env ] || install -m 600 "$HERE/todo.env.example" /etc/savepoints/todo.env
chmod 600 /etc/savepoints/todo.env      # it can hold ANTHROPIC_API_KEY; systemd reads it as root
install -d -o home -g home -m 750 /var/lib/savepoints-todo
install -m 755 "$HERE/certbot-deploy-hook.sh" /etc/savepoints/certbot-deploy-hook.sh

install -m 644 "$HERE/savepoints-todo.service" /etc/systemd/system/savepoints-todo.service
# Wi-Fi watchdog: the tablet's Wi-Fi chip (ath10k) can hang while still associated, or stop hearing broadcasts (wifi-heard.py)
install -m 755 "$HERE/wifi-watchdog.sh" /etc/savepoints/wifi-watchdog.sh
install -m 755 "$HERE/wifi-heard.py" /etc/savepoints/wifi-heard.py
install -m 644 "$HERE/wifi-watchdog.service" "$HERE/wifi-watchdog.timer" /etc/systemd/system/
# Touchscreen: the ELAN chip can stop answering. The udev rule keeps its I2C controller awake, the
# watchdog rebinds the driver when the chip still stops answering.
install -m 755 "$HERE/touch-watchdog.py" /etc/savepoints/touch-watchdog.py
install -m 644 "$HERE/touch-watchdog.service" /etc/systemd/system/touch-watchdog.service
install -m 644 "$HERE/91-touch-i2c-awake.rules" /etc/udev/rules.d/91-touch-i2c-awake.rules
udevadm control --reload
udevadm trigger --action=bind /sys/bus/pci/devices/0000:00:15.1 2>/dev/null || true
systemctl daemon-reload
systemctl enable savepoints-todo.service
systemctl enable --now wifi-watchdog.timer
systemctl enable touch-watchdog.service
systemctl restart touch-watchdog.service

if [ ! -d "$LIVE" ]; then
  if [ -n "${CLOUDFLARE_API_TOKEN:-}" ]; then
    (umask 077; printf 'dns_cloudflare_api_token = %s\n' "$CLOUDFLARE_API_TOKEN" > "$INI")
  fi
  if [ -f "$INI" ]; then
    chmod 600 "$INI"
    certbot certonly --non-interactive --agree-tos --register-unsafely-without-email \
      --dns-cloudflare --dns-cloudflare-credentials "$INI" \
      --dns-cloudflare-propagation-seconds 30 \
      -d "$HOST" --deploy-hook /etc/savepoints/certbot-deploy-hook.sh
  else
    echo "No Cloudflare token in $INI: no certificate yet, the parents' app stays off."
  fi
fi
# hand the certificate to the service (also done by certbot at each renewal)
if [ -d "$LIVE" ]; then
  RENEWED_LINEAGE="$LIVE" sh /etc/savepoints/certbot-deploy-hook.sh
fi

systemctl restart savepoints-todo.service
# wait for it to answer (up to 30 s: the first start after an update compiles the venv's modules)
python3 - <<'PY'
import time, urllib.request as u
for _ in range(30):
    try:
        print(u.urlopen("http://127.0.0.1:8081/healthz", timeout=5).read().decode(), "local OK")
        break
    except OSError:
        time.sleep(1)
else:
    print("WARNING: savepoints-todo does not answer on 127.0.0.1:8081: journalctl -u savepoints-todo -n 50")
PY
systemctl --no-pager --lines=5 status savepoints-todo.service

# The kiosk loads the todo view once, when its page opens: reload it so the screen shows this version.
# Here the kiosk is cage + Chromium started from tty1's autologin; skip with KIOSK_RELOAD=0.
if [ "${KIOSK_RELOAD:-1}" = 1 ] && pgrep -x cage >/dev/null && systemctl is-active --quiet getty@tty1; then
  echo "Reloading the kiosk (a few seconds of black screen)."
  systemctl restart getty@tty1
fi
