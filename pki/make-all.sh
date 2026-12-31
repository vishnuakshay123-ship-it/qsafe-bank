#!/bin/sh
# Makes every password, key and certificate that a new bank needs, in the folder secrets/.
#
# Run it from the repository root, in the throwaway "tools" container:
#     docker compose run --rm tools sh /pki/make-all.sh
#
# You can run it again at any time: what's there already stays, and only what's missing is made.

set -eu
umask 077                                   # only the file's owner can read it
cd /secrets                                 # the folder secrets/ on the laptop

# A long random text, as hexadecimal digits. Nobody can guess it, and a quantum computer doesn't help.
random_text() {
    if [ -f "$1" ]; then
        echo "secrets/$1 is already there, so it stays."
    else
        text=$(openssl rand -hex "$2")
        printf %s "$text" > "$1"
        echo "Made secrets/$1, $3."
    fi
}
random_text db_owner_password.txt 24 "the password of the database's owner"
random_text db_password.txt 24 "the app's own password for the database"
random_text data_key.txt 32 "an AES-256 key for the secrets of the customers' phones"

# On a Linux server, hand the files to the containers' own users: number 10001 is the app's (see bank/Dockerfile),
# and 999 is PostgreSQL's. Windows doesn't need this.
chown 10001 db_password.txt data_key.txt 2> /dev/null || true
{ chown 999:10001 db_owner_password.txt && chmod 440 db_owner_password.txt; } 2> /dev/null || true

# Everything else has a recipe of its own.
follow() {
    if [ -f "$2" ]; then echo "secrets/$2 is already there, so it stays."; else sh "/pki/$1"; fi
}
follow make-certs.sh          tls-db/server.crt
follow make-token-key.sh      token/token.key
follow make-transfer-key.sh   transfer/transfer.key
follow make-statement-cert.sh statement/statement.crt
follow make-backup-key.sh     backup/backup.crt
follow make-audit-key.sh      audit/audit.key

echo
echo "The bank has all its passwords, keys and certificates. Never share the folder secrets/."
