#!/bin/sh
# HTTPS for the parents' app without a domain name: a private authority signs the certificate of
# SAVEPOINTS_HOST, then its key is destroyed. Each phone installs the authority once.
# Run as root, after install.sh. Run it again to share the authority with another phone.
#   sudo sh apps/todo/deploy/local-ca.sh
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ENV=/etc/savepoints/todo.env
CA=/etc/savepoints/ca
HOST=$(sed -n 's/^SAVEPOINTS_HOST=//p' "$ENV")

if [ ! -f "$CA/savepoints-ca.crt" ]; then
  T=$(mktemp -d)
  trap 'rm -rf "$T"' EXIT
  sh "$HERE/local-ca-sign.sh" "$HOST" "$T"
  sed -i 's/^SAVEPOINTS_PUBLIC_PORT=.*/SAVEPOINTS_PUBLIC_PORT=443/; s/^SAVEPOINTS_PLAIN_HTTP=/#&/' "$ENV"
  RENEWED_LINEAGE="$T" sh "$HERE/certbot-deploy-hook.sh"
  install -d -m 755 "$CA"
  install -m 644 "$T/savepoints-ca.crt" "$CA/savepoints-ca.crt"
fi

systemctl stop savepoints-ca-share.service 2>/dev/null || true
systemd-run --quiet --collect --unit=savepoints-ca-share -p DynamicUser=yes -p RuntimeMaxSec=1h \
  -p WorkingDirectory="$CA" /usr/bin/python3 -m http.server 8000
echo "For one hour, the phone can download the authority: http://$HOST:8000/savepoints-ca.crt"
openssl x509 -in "$CA/savepoints-ca.crt" -noout -fingerprint -sha256 -enddate
