#!/bin/bash
# The fire drill: lose data, and get it back from a backup. A backup that nobody ever restored is only a hope.
#
# tests/compose.yaml runs this in the practice branch, before the other tests. It uses the real scripts,
# db/backup.sh and db/restore.sh.

set -euo pipefail
export PGPASSWORD="$(cat /run/secrets/db_owner_password)" PGOPTIONS="--client-min-messages=warning"
ask() { psql --no-align --tuples-only --command="$1"; }
ledger() { ask "SELECT md5(string_agg(t::text, ';' ORDER BY id)) FROM transactions AS t"; }    # its fingerprint
failed() { echo "The fire drill failed: $1" >&2; exit 1; }

before=$(ledger)
bash /db/backup.sh
backup=$(ls /backups/*.backup)

# The bad day: the whole ledger is gone.
ask "DELETE FROM transactions"
[ "$(ledger)" != "$before" ] || failed "the ledger is still there."

# A damaged backup must be refused, and change nothing.
head --bytes=-1000 "$backup" > /backups/damaged.backup
if bash /db/restore.sh damaged.backup <<< yes; then failed "a damaged backup was restored."; fi
rm /backups/damaged.backup

# The good backup brings everything back.
bash /db/restore.sh <<< yes
[ "$(ledger)" = "$before" ] || failed "the ledger isn't what it was."

# Without the right key, nobody opens it.
if openssl cms -decrypt -inform DER -in "$backup" -inkey /run/secrets/audit_key -out /work/stolen 2> /dev/null; then
    failed "another key opens the backup."
fi
echo "The fire drill went well."
