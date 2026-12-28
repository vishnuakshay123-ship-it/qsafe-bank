#!/bin/bash
# Puts the bank's database back to a backup that db/backup.sh made.
#
# Run it from the repository root. Close the bank first, so nobody sends money meanwhile:
#     docker compose down
#     docker compose run --rm restore                                     the newest backup
#     docker compose run --rm restore qsafe-2026-12-27_18-30-00.backup    an older one
#     docker compose up -d --wait
#
# The audit log never goes back. It remembers what happened after the backup, and this restore too.
# Before a restore, let the inspector check that you can trust the log: app/check_log.py.
#
# Only this job gets the private key that opens the backups. A real bank keeps it in a safe,
# far away from the backups, and takes it out only on a bad day.

set -euo pipefail                           # stop at the first problem, also in the middle of a pipe
stop() { echo "$1 Nothing has changed." >&2; exit 1; }
ask() { psql --no-align --tuples-only --command="$1"; }

name="${1:-$(ls /backups | grep '\.backup$' | tail -n 1 || true)}"
name="${name##*[/\\]}"                      # "backups\qsafe-..." works too
[ -f "/backups/$name" ] || stop "There is no such backup in the folder backups/."
cp "/backups/$name" /work/locked            # so nobody can swap it between the check and the restore

# Did the bank make this backup itself? Then its fingerprint is in the audit log.
export PGPASSWORD="$(cat /run/secrets/db_owner_password)" PGOPTIONS="--client-min-messages=warning"
sha256=$(sha256sum < /work/locked | cut -d ' ' -f 1)
known=$(ask "SELECT count(*) FROM audit.log WHERE entry LIKE '%\"backup made\"%$sha256%'") ||
    stop "The audit log can't be read, so start the bank first."

echo "This puts the whole bank back to $name."
if [ "$known" != 0 ]; then
    echo "The audit log knows this backup."
else
    echo "WARNING: The audit log doesn't know this backup. That's normal on a new computer, or if the"
    echo "backup is older than the log. Otherwise, somebody may have planted it."
fi
echo "Everything that happened after the backup will be lost. Only the audit log remembers it."
read -r -p "Type yes to go on: " answer || true
[ "$answer" = yes ] || stop "Stopped."

# The private key opens the AES key, and the AES key opens the database. The opened copy stays
# in memory (/work). OpenSSL finds out only at the end whether a backup is damaged, so nothing
# is used before that.
openssl cms -decrypt -binary -inform DER -in /work/locked -inkey /run/secrets/backup_key -out /work/bank.dump ||
    stop "This backup doesn't open: it's damaged, or locked for another key."
pg_restore --schema=public --file=/work/bank.sql /work/bank.dump
pg_restore --schema=audit --table=log --data-only --file=/work/log.sql /work/bank.dump

# How far had the log got when this backup was made? 0 means that the backup is older than the log.
back_to=$(awk '/^[0-9]+\t/ && $1 + 0 > last { last = $1 + 0 } END { print last + 0 }' /work/log.sql)

# A bank on a new computer has only just opened its log. Then the log in the backup comes back too.
log=()
if [ "$back_to" != 0 ] && [ "$(ask "SELECT max(number) FROM audit.log")" = 1 ]; then
    log=(--command="DELETE FROM audit.log" --file=/work/log.sql)
fi

# Empty the database, fill it again and write that in the log, in one transaction: if any part
# fails, everything stays as it was.
psql --quiet --single-transaction --set=ON_ERROR_STOP=1 \
    --set=event="backup restored" --set=file="$name" --set=sha256="$sha256" --set=back_to="$back_to" \
    --command="DROP SCHEMA public CASCADE" \
    --command="CREATE SCHEMA public AUTHORIZATION pg_database_owner" \
    --command="GRANT USAGE ON SCHEMA public TO PUBLIC" \
    --file=/work/bank.sql "${log[@]}" --file=/db/write_entry.sql > /dev/null ||
    stop "The backup couldn't be put back."

echo "Done. The bank is back to $name."
echo "Now open the bank again:          docker compose up -d --wait"
echo "Then see which transfers it lost: docker compose exec app python -m app.check_transfers"
