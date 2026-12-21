#!/bin/sh
# Called by certbot after each issue/renewal: hands the certificate to the service user.
set -eu
DST=/var/lib/savepoints-todo/tls
OWNER=$(stat -c %U /var/lib/savepoints-todo)
GROUP=$(stat -c %G /var/lib/savepoints-todo)
install -d -o "$OWNER" -g "$GROUP" -m 700 "$DST"
install -o "$OWNER" -g "$GROUP" -m 644 "$RENEWED_LINEAGE/fullchain.pem" "$DST/fullchain.pem"
install -o "$OWNER" -g "$GROUP" -m 600 "$RENEWED_LINEAGE/privkey.pem" "$DST/privkey.pem"
systemctl try-restart savepoints-todo.service
