"""Talking to the PostgreSQL database.

Step 1.2 only checks that the database answers. The bank's tables arrive in Step 1.4.
"""

import logging

import psycopg

from .config import Settings

log = logging.getLogger(__name__)


def database_is_up(settings: Settings) -> bool:
    """Connect, ask the database a trivial question, and report whether it answered."""
    try:
        with psycopg.connect(
            host=settings.db_host,
            port=settings.db_port,
            dbname=settings.db_name,
            user=settings.db_user,
            password=settings.db_password(),
            connect_timeout=3,
        ) as conn:
            conn.execute("SELECT 1")
    except (OSError, psycopg.Error) as exc:
        # The details go to the server's log, never to the visitor.
        log.warning("Database check failed: %s", exc)
        return False
    return True
