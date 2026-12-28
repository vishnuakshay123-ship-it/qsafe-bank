"""Talking to the PostgreSQL database."""

import logging

import psycopg
from psycopg.rows import DictRow, dict_row

from .config import Settings

log = logging.getLogger(__name__)


def connect(settings: Settings) -> psycopg.Connection[DictRow]:
    """Open a connection. Each row comes back as a dictionary: {"name": "Savings account", ...}.

    Use it as `with connect(settings) as conn:`. Leaving the block saves the changes,
    or undoes them all if something failed, and closes the connection.
    """
    return psycopg.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_user,
        password=settings.db_password(),
        # Crypto layer 9: TLS locks the line. "verify-full" also checks the database's certificate:
        # it must come from our CA and show the name in host. If not, nothing is sent.
        sslmode="verify-full",
        sslrootcert=str(settings.ca_cert_file),
        connect_timeout=3,
        options="-c TimeZone=UTC",  # so every time we read is in UTC, whatever the server is set to
        row_factory=dict_row,
    )


def database_is_up(settings: Settings) -> bool:
    """Ask the database a trivial question, and report whether it answered."""
    try:
        with connect(settings) as conn:
            conn.execute("SELECT 1")
    except (OSError, psycopg.Error) as exc:
        # The details go to the server's log, never to the visitor.
        log.warning("Database check failed: %s", exc)
        return False
    return True
