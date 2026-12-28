"""Gets the database ready for the app, then stops.

Docker Compose runs this before the app starts (the "migrate" service in compose.yaml).
It connects as the database's owner, which the app itself never does. Then it:

1. gives the app its own login, with the password from the app's secret file;
2. runs each file in the migrations folder once, in order, and remembers which ones ran;
3. opens the audit log, as soon as its table is there.

It is all or nothing: if any part fails, the database stays as it was.
"""

import os
from pathlib import Path

from psycopg import Connection
from psycopg.rows import DictRow

from .audit import open_log
from .config import load_settings
from .db import connect

MIGRATIONS = Path(__file__).parent / "migrations"


def set_up_app_login(conn: Connection[DictRow], password: str) -> None:
    """Create the login qsafe_app if it's missing, and set its password."""
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'qsafe_app'").fetchone():
        conn.execute("CREATE ROLE qsafe_app LOGIN")
    # This hashes the password (SCRAM-SHA-256) before sending it, so the database
    # never sees the password itself.
    conn.pgconn.change_password(b"qsafe_app", password.encode())


def run_new_migrations(conn: Connection[DictRow]) -> list[str]:
    """Run the files that haven't run on this database yet, and return their names."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            name       text PRIMARY KEY,
            applied_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    done = {row["name"] for row in conn.execute("SELECT name FROM schema_migrations")}
    new = [file for file in sorted(MIGRATIONS.glob("*.sql")) if file.stem not in done]
    for file in new:
        conn.execute(file.read_bytes())
        conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (file.stem,))
    return [file.stem for file in new]


def main() -> None:
    app_password = Path(os.environ["APP_PASSWORD_FILE"]).read_text(encoding="utf-8").strip()
    with connect(load_settings()) as conn:
        set_up_app_login(conn, app_password)
        applied = run_new_migrations(conn)
        if "006_audit_log" in applied:
            open_log(conn)
    # Leaving the block saved everything, so now it's true to say so.
    for name in applied:
        print(f"Applied {name}")
    print(f"The database is ready (new migrations: {len(applied)}).")


if __name__ == "__main__":
    main()
