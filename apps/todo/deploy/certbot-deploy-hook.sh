#!/bin/sh
# Called by certbot after each issue/renewal: hands the certificate to the service user.
set -eu
DST=/var/lib/savepoints-todo/tls
install -d -o home -g home -m 700 "$DST"
install -o home -g home -m 644 "$RENEWED_LINEAGE/fullchain.pem" "$DST/fullchain.pem"
install -o home -g home -m 600 "$RENEWED_LINEAGE/privkey.pem" "$DST/privkey.pem"
systemctl try-restart savepoints-todo.service
