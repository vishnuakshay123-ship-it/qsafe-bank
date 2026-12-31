#!/bin/sh
# Makes the key pair that locks and opens the database's backups (crypto layer 10).
#
# Run it from the repository root, in the throwaway "tools" container:
#     docker compose run --rm tools sh /pki/make-backup-key.sh
#
# Running it again never replaces the private key, because a new one couldn't open the
# older backups. It only renews the certificate.
#
# Phase 1 uses a classical RSA key on purpose: Shor's algorithm breaks it.

set -eu
umask 077                                   # only the file's owner can read it
cd /secrets                                 # the folder secrets/ on the laptop
mkdir -p backup

if [ -f backup/backup.key ]; then
    echo "secrets/backup/backup.key is already there, so it stays."
else
    openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out backup/backup.key
    echo "Made secrets/backup/backup.key, an RSA-2048 private key. It opens the backups."
fi

# The public key goes into a certificate, because the backup format asks for one. Nobody has
# to trust it, so it simply signs itself. It says: "My key may only lock other keys."
openssl req -x509 -new -key backup/backup.key -config /dev/null -days 1000 \
    -subj "/O=QSafe Bank (demo)/CN=QSafe Bank Backups" -addext "keyUsage=critical,keyEncipherment" \
    -out backup/backup.crt
chmod 644 backup/backup.crt                # anyone may read the public half
echo "Made secrets/backup/backup.crt, with the public key. It locks the backups."
