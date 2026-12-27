#!/bin/bash
# Puts the bank's database back to a backup that db/backup.sh made.
#
# Run it from the repository root:
#     docker compose run --rm restore                                     the newest backup
#     docker compose run --rm restore qsafe-2026-12-27_18-30-00.backup    an older one
#
# Only this job gets the private key that opens the backups. A real bank keeps it in a safe,
# far away from the backups, and takes it out only on a bad day.

set -euo pipefail                           # stop at the first problem, also in the middle of a pipe
stop() { echo "$1 Nothing has changed." >&2; exit 1; }

name="${1:-$(ls /backups | grep '\.backup$' | tail -n 1 || true)}"
name="${name##*[/\\]}"                      # "backups\qsafe-..." works too
[ -f "/backups/$name" ] || stop "There is no such backup in the folder backups/."

echo "This puts the whole bank back to $name."
echo "Everything that happened after that backup will be lost."
read -r -p "Type yes to go on: " answer || true
[ "$answer" = yes ] || stop "Stopped."

# The private key opens the AES key, and the AES key opens the database. The opened copy stays
# in memory (/work). OpenSSL finds out only at the end whether a backup is damaged, so nothing
# is used before that.
openssl cms -decrypt -binary -inform DER -in "/backups/$name" -inkey /run/secrets/backup_key -out /work/bank.dump ||
    stop "This backup doesn't open: it's damaged, or locked for another key."

# Empty the database and fill it again, in one transaction: if any part fails, it stays as it was.
export PGPASSWORD="$(cat /run/secrets/db_owner_password)" PGOPTIONS="--client-min-messages=warning"
pg_restore --file=/work/bank.sql /work/bank.dump
psql --quiet --single-transaction --set=ON_ERROR_STOP=1 \
    --command="DROP SCHEMA public CASCADE" \
    --command="CREATE SCHEMA public AUTHORIZATION pg_database_owner" \
    --command="GRANT USAGE ON SCHEMA public TO PUBLIC" \
    --file=/work/bank.sql > /dev/null ||
    stop "The backup couldn't be put back."

echo "Done. The bank is back to $name."
