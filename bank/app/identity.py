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
    RETURNING id, password_hash, phone_secret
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
    customer = conn.execute(
        COUNT_THE_TRY, {"username": username, "limit": MAX_WRONG_TRIES, "locked_for": LOCKED_FOR}
    ).fetchone()

    # Both checks always run, and nobody at all gets the same slow password check as somebody.
    password_ok = password_is_right(password, customer["password_hash"] if customer else None)
    step = None
    if customer and customer["phone_secret"]:
        step = matching_step(code, decrypt_secret(customer["phone_secret"], username))
    if not password_ok or step is None:
        return None

    code_is_new = conn.execute(FINISH, {"id": customer["id"], "step": step}).rowcount == 1
    return customer["id"] if code_is_new else None
