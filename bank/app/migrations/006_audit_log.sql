-- The audit log, the bank's logbook (crypto layer 8), see app/audit.py.
-- It lives in a schema of its own, apart from the bank's other tables. Restoring a backup turns those
-- back to an earlier day, but the log has to remember everything (see db/restore.sh).
--
-- "IF NOT EXISTS", because this file runs a second time after restoring a backup that's older than the log.

CREATE SCHEMA IF NOT EXISTS audit;

CREATE TABLE IF NOT EXISTS audit.log (
    number    bigint PRIMARY KEY,   -- 1, 2, 3, ... with no gaps
    entry     text NOT NULL,        -- exactly the text that the bank signed
    signature bytea NOT NULL        -- the bank's signature over that text
);

-- The app may add entries and read them. It can't change one or take one out.
GRANT USAGE ON SCHEMA audit TO qsafe_app;
GRANT SELECT, INSERT ON audit.log TO qsafe_app;
