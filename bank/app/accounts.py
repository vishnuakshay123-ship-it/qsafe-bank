"""Reading a customer's accounts and transactions.

Values go into the SQL through %s, never by gluing text together. That stops an
attacker from slipping in commands of their own (SQL injection).
"""

from psycopg import Connection
from psycopg.rows import DictRow


def customer_name(conn: Connection[DictRow], customer_id: int) -> str:
    return conn.execute(
        "SELECT full_name FROM customers WHERE id = %s", (customer_id,)
    ).fetchone()["full_name"]


def username_of(conn: Connection[DictRow], customer_id: int) -> str:
    return conn.execute("SELECT username FROM customers WHERE id = %s", (customer_id,)).fetchone()["username"]


def accounts_of(conn: Connection[DictRow], customer_id: int) -> list[DictRow]:
    """The customer's accounts. A balance is always the sum of the account's
    transactions, so the two can never disagree."""
    return conn.execute(
        """
        SELECT a.account_number, a.name, coalesce(sum(t.amount), 0) AS balance
        FROM accounts a
        LEFT JOIN transactions t ON t.account_id = a.id
        WHERE a.customer_id = %s
        GROUP BY a.id
        ORDER BY a.account_number
        """,
        (customer_id,),
    ).fetchall()


def latest_transactions(
    conn: Connection[DictRow], customer_id: int, limit: int = 10
) -> list[DictRow]:
    return conn.execute(
        """
        SELECT t.booked_at, t.description, t.amount, t.transfer_id, a.account_number
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        WHERE a.customer_id = %s
        ORDER BY t.booked_at DESC, t.id DESC
        LIMIT %s
        """,
        (customer_id, limit),
    ).fetchall()
