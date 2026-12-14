#!/bin/sh
# Installs or updates Savepoints · todo on the tablet. Run as root from the repository copy:
#   sudo CLOUDFLARE_API_TOKEN=... sh apps/todo/deploy/install.sh
# The token (Zone › DNS › Edit) is only needed the first time, for the certificate.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
HOST=${SAVEPOINTS_HOST:-savepoints.thegeekfactory.tech}

apt-get install -y --no-install-recommends python3-cryptography certbot python3-certbot-dns-cloudflare fonts-noto-color-emoji

install -d -m 755 /etc/savepoints
[ -f /etc/savepoints/todo.env ] || install -m 644 "$HERE/todo.env.example" /etc/savepoints/todo.env
install -d -o home -g home -m 750 /var/lib/savepoints-todo
install -m 755 "$HERE/certbot-deploy-hook.sh" /etc/savepoints/certbot-deploy-hook.sh

if [ ! -d "/etc/letsencrypt/live/$HOST" ]; then
  : "${CLOUDFLARE_API_TOKEN:?set CLOUDFLARE_API_TOKEN for the first certificate}"
  umask 077
  printf 'dns_cloudflare_api_token = %s\n' "$CLOUDFLARE_API_TOKEN" > /etc/savepoints/cloudflare.ini
  certbot certonly --non-interactive --agree-tos --register-unsafely-without-email \
    --dns-cloudflare --dns-cloudflare-credentials /etc/savepoints/cloudflare.ini \
    --dns-cloudflare-propagation-seconds 30 \
    -d "$HOST" --deploy-hook /etc/savepoints/certbot-deploy-hook.sh
fi

install -m 644 "$HERE/savepoints-todo.service" /etc/systemd/system/savepoints-todo.service
systemctl daemon-reload
systemctl enable savepoints-todo.service
systemctl restart savepoints-todo.service
sleep 2
systemctl --no-pager --lines=5 status savepoints-todo.service
curl -fsS http://127.0.0.1:8081/healthz && echo " local OK"
