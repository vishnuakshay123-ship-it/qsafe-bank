#!/bin/bash
# Makes one encrypted backup of the bank's database (crypto layer 10).
#
# Run it from the repository root. A real bank does this every night:
#     docker compose run --rm backup
#
# There are two locks, a common design called envelope encryption:
#   1. AES-256-GCM locks the database, with a new random key for every backup.
#   2. RSA-2048 locks that AES key, so it can travel inside the same file.
#
# Locking needs only the bank's public key. The private key, which opens the backups, isn't
# here, so a thief who copies the backups and everything in this container can't open them.
#
# But Shor's algorithm works out the private key from the public one. Then lock 2 opens, and
# lock 1 with it, also in backups that were stolen years before.

set -euo pipefail                           # stop at the first problem, also in the middle of a pipe
umask 077                                   # only the file's owner can read it

name="qsafe-$(date -u +%Y-%m-%d_%H-%M-%S).backup"
trap 'rm -f "/backups/$name.unfinished"' EXIT

# pg_dump hands the database straight to OpenSSL, so it never lies on a disk unlocked.
export PGPASSWORD="$(cat /run/secrets/db_owner_password)"
pg_dump --format=custom |
    openssl cms -encrypt -binary -stream -outform DER -aes-256-gcm -out "/backups/$name.unfinished" \
        -recip /backup_cert -keyopt rsa_padding_mode:oaep -keyopt rsa_oaep_md:sha256

# The audit log gets the backup's fingerprint. If somebody plants another backup, restore.sh notices.
sha256=$(sha256sum < "/backups/$name.unfinished" | cut -d ' ' -f 1)
note=$(psql --quiet --no-align --tuples-only --field-separator="  " --single-transaction --set=ON_ERROR_STOP=1 \
    --set=event="backup made" --set=file="$name" --set=sha256="$sha256" --file=/db/write_entry.sql)
mv "/backups/$name.unfinished" "/backups/$name"

# The log can't show that somebody tore out its last pages. So this note stays outside the database:
# the number and the fingerprint of the newest entry. app/check_log.py compares them with the log.
echo "$name  $note" >> /backups/log-notes.txt

echo "Made backups/$name ($(stat -c %s "/backups/$name") bytes)."
echo "Added a note about the audit log to backups/log-notes.txt."
