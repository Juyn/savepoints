#!/bin/sh
# Shows the todo full screen on this machine's own display (Raspberry Pi OS or Debian, without a desktop).
# Run as root, after install.sh. Safe to run again.
#   sudo KIOSK_SCALE=0.6 sh apps/todo/deploy/install-kiosk.sh
# KIOSK_SCALE: the view is drawn for a screen about 1000 px high (600 px high: 0.6).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)

apt-get install -y --no-install-recommends labwc chromium swayidle wlopm curl fonts-quicksand
getent passwd kiosk >/dev/null || useradd --system --create-home --shell /usr/sbin/nologin kiosk
usermod -aG video,render,input kiosk

install -d -m 755 /etc/savepoints/labwc
install -m 644 "$HERE/labwc-rc.xml" /etc/savepoints/labwc/rc.xml
install -m 755 "$HERE/kiosk-session.sh" /etc/savepoints/kiosk-session.sh
install -m 644 "$HERE/kiosk-pam" /etc/pam.d/savepoints-kiosk
[ -f /etc/savepoints/kiosk.env ] || printf 'KIOSK_SCALE=%s\nKIOSK_IDLE=600\n' "${KIOSK_SCALE:-1}" > /etc/savepoints/kiosk.env
install -m 644 "$HERE/savepoints-kiosk.service" /etc/systemd/system/savepoints-kiosk.service
systemctl daemon-reload
systemctl enable savepoints-kiosk.service
systemctl restart savepoints-kiosk.service
