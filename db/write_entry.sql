-- Adds a signed entry to the audit log, for the two jobs that aren't Python: backup.sh and restore.sh.
-- It does the same as write_entry() in bank/app/audit.py, and it's the last thing in a transaction too.

SELECT pg_advisory_xact_lock(1) AS lock \gset

-- Only a restore says how far back the bank went.
\if :{?back_to}
\else
    \set back_to null
\endif

SELECT next.number,
       json_strip_nulls(json_build_object(
           'number', next.number,
           'time', to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"'),
           'event', :'event',
           'file', :'file',
           'sha256', :'sha256',
           'back to entry', :back_to,
           'previous', coalesce(encode(sha256(convert_to(last.entry, 'UTF8')), 'hex'), '')
       )) AS entry
FROM (SELECT coalesce(max(number), 0) + 1 AS number FROM audit.log) AS next
LEFT JOIN audit.log AS last ON last.number = next.number - 1
\gset

-- psql runs the command between the backquotes. OpenSSL signs the entry there, with the log's private key.
\set sign 'openssl dgst -sha256 -sign /run/secrets/audit_key'
\set pss '-sigopt rsa_padding_mode:pss -sigopt rsa_pss_saltlen:digest'
\set signature `printf %s :'entry' | :sign :pss | base64 --wrap=0`

-- No signature, no entry: an empty one becomes NULL, and the table refuses that.
INSERT INTO audit.log (number, entry, signature)
VALUES (:number, :'entry', decode(nullif(:'signature', ''), 'base64'))
RETURNING number, encode(sha256(convert_to(entry, 'UTF8')), 'hex') AS fingerprint;
