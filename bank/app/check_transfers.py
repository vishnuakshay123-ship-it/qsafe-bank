"""Checks every transfer: is the bank's signature right, and does the ledger say the same?

    docker compose exec app python -m app.check_transfers

It can't notice a transfer that was deleted together with its ledger entries: nothing is left to check.
"""

import sys
from collections import defaultdict

from .config import load_settings
from .db import connect
from .transfers import signature_is_right

DEMO_ENTRIES = 16  # made by migrations/002_demo_customers.sql, before the bank signed anything


def problem_with(transfer: dict, entries: list[tuple]) -> str:
    """What's wrong with a transfer, or nothing."""
    if not signature_is_right(transfer):
        return "not what the bank signed"
    signed = [(transfer["from_account"], -transfer["amount"]), (transfer["to_account"], transfer["amount"])]
    if sorted(entries) != sorted(signed):
        return "the ledger says something else"
    return ""


def main() -> None:
    with connect(load_settings()) as conn:
        transfers = conn.execute("SELECT * FROM transfers ORDER BY made_at").fetchall()
        ledger = conn.execute(
            """
            SELECT t.transfer_id, a.account_number, t.amount
            FROM transactions t
            JOIN accounts a ON a.id = t.account_id
            """
        ).fetchall()

    entries = defaultdict(list)
    for row in ledger:
        entries[row["transfer_id"]].append((row["account_number"], row["amount"]))

    problems = 0
    for transfer in transfers:
        problem = problem_with(transfer, entries[transfer["id"]])
        problems += bool(problem)
        print(
            f"{'WRONG' if problem else 'ok':6}{transfer['made_at']:%d %b %H:%M} UTC  "
            f"{transfer['from_account']} to {transfer['to_account']}  {transfer['amount']:>12,.2f} USD  {problem}"
        )

    if len(entries[None]) != DEMO_ENTRIES:
        problems += 1
        print(f"WRONG {len(entries[None])} ledger entries belong to no transfer. It should be {DEMO_ENTRIES}, the demo data.")

    print(f"Transfers checked: {len(transfers)}. Problems found: {problems}.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
