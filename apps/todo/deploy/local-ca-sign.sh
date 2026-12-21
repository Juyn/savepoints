#!/bin/sh
# local-ca-sign.sh HOST DIR: writes savepoints-ca.crt, fullchain.pem and privkey.pem to DIR, and no authority key.
set -eu
umask 077
HOST=$1
cd "$2"
cat > ca.cnf <<CNF
[req]
distinguished_name = dn
prompt = no
[dn]
CN = Savepoints ($HOST)
[ca]
basicConstraints = critical,CA:TRUE,pathlen:0
keyUsage = critical,keyCertSign
subjectKeyIdentifier = hash
nameConstraints = critical,permitted;DNS:$HOST,excluded;IP:0.0.0.0/0.0.0.0,excluded;IP:0:0:0:0:0:0:0:0/0:0:0:0:0:0:0:0
[leaf]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = serverAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
subjectAltName = DNS:$HOST
CNF
openssl ecparam -name prime256v1 -genkey -noout -out ca.key
openssl ecparam -name prime256v1 -genkey -noout -out privkey.pem
openssl req -x509 -new -key ca.key -config ca.cnf -extensions ca -days 3650 -out savepoints-ca.crt
openssl req -new -key privkey.pem -config ca.cnf -subj "/CN=$HOST" -out leaf.csr
openssl x509 -req -in leaf.csr -CA savepoints-ca.crt -CAkey ca.key -days 3649 -extfile ca.cnf -extensions leaf -out leaf.crt 2>/dev/null
rm ca.key
openssl verify -CAfile savepoints-ca.crt leaf.crt >/dev/null
cat leaf.crt savepoints-ca.crt > fullchain.pem
