"""Is this really the customer? The password and the phone code, checked together, with a limit on wrong tries."""

from datetime import timedelta

from psycopg import Connection
from psycopg.rows import DictRow

from .codes import decrypt_secret, matching_step
from .passwords import password_is_right

MAX_WRONG_TRIES = 5  # in a row
LOCKED_FOR = timedelta(minutes=30)

# Counts a try before it's checked, so sending hundreds at once doesn't get around the limit.
# If the customer is locked or doesn't exist, it changes nothing and returns nothing.
COUNT_THE_TRY = """
    UPDATE customers
    SET wrong_tries = CASE WHEN last_try_at < now() - %(locked_for)s THEN 1 ELSE wrong_tries + 1 END,
        last_try_at = now()
    WHERE username = %(username)s
      AND (wrong_tries < %(limit)s OR last_try_at < now() - %(locked_for)s)
    RETURNING id, username, password_hash, phone_secret
"""

# Everything was right: forget the wrong tries, and never accept this code or an older one again.
FINISH = """
    UPDATE customers
    SET wrong_tries = 0, last_code_step = %(step)s
    WHERE id = %(id)s AND last_code_step < %(step)s
"""


def identify(conn: Connection[DictRow], username: str, password: str, code: str) -> int | None:
    """The customer's number if the password and the code are both right, otherwise None.

    It never says what was wrong, so an attacker can't work on one part at a time.
    """
    # Only a real customer's try gets saved. Waiting for a slow disk could show who is a customer, so don't.
    conn.execute("SET LOCAL synchronous_commit = off")
    customer = _count_the_try(conn, username)

    # Both checks always run, and nobody at all gets the same slow password check as somebody.
    password_ok = password_is_right(password, customer["password_hash"] if customer else None)
    step = _step_of(code, customer)
    if password_ok and step and _finish(conn, customer, step):
        return customer["id"]
    return None


def confirm(conn: Connection[DictRow], customer_id: int, code: str) -> bool:
    """Checks a new code from a customer who is already signed in, before money leaves their account.

    So a stolen or forged login token alone is not enough to send money.
    """
    username = conn.execute(
        "SELECT username FROM customers WHERE id = %s", (customer_id,)
    ).fetchone()["username"]
    customer = _count_the_try(conn, username)
    step = _step_of(code, customer)
    return bool(step and _finish(conn, customer, step))


def _count_the_try(conn: Connection[DictRow], username: str) -> DictRow | None:
    return conn.execute(
        COUNT_THE_TRY, {"username": username, "limit": MAX_WRONG_TRIES, "locked_for": LOCKED_FOR}
    ).fetchone()


def _step_of(code: str, customer: DictRow | None) -> int | None:
    if not customer or not customer["phone_secret"]:
        return None
    return matching_step(code, decrypt_secret(customer["phone_secret"], customer["username"]))


def _finish(conn: Connection[DictRow], customer: DictRow, step: int) -> bool:
    """False if this code was already used."""
    return conn.execute(FINISH, {"id": customer["id"], "step": step}).rowcount == 1
