"""Checks every transfer: is the bank's signature right, and do the ledger and the audit log say the same?

    docker compose exec app python -m app.check_transfers

It compares in both directions. So it also notices a transfer that somebody deleted, because the log
still knows it. LOST means that a restore took the transfer away: the backup was older. Nobody cheated,
but the customer has to send the money again.
"""

import json
import sys
from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime

from psycopg import IsolationLevel

from .audit import about
from .check_log import check, show
from .config import load_settings
from .db import connect
from .transfers import signature_is_right

DEMO_ENTRIES = 16  # made by migrations/002_demo_customers.sql, before the bank signed anything


def transfers_in(log: dict[int, dict]) -> tuple[dict[str, dict], set[str]]:
    """All transfers in the log, by their ID, and the IDs of those that should be in the ledger now.

    A restore makes the ledger as old as the backup. So this reads the log from the end to the beginning,
    and at every restore it jumps back to the last entry from before that backup.
    """
    known = {entry["transfer"]: entry for entry in log.values() if "transfer" in entry}
    expected = set()
    number = max(log, default=0)
    while number > 0:
        entry = log.get(number, {})
        if "back to entry" in entry:
            number = min(entry["back to entry"], number - 1)
        else:
            if "transfer" in entry:
                expected.add(entry["transfer"])
            number -= 1
    return known, expected


def problem_with(transfer: dict, entries: list[tuple], known: dict[str, dict], expected: set[str]) -> str:
    """What's wrong with a transfer in the ledger, or nothing."""
    if not signature_is_right(transfer):
        return "not what the bank signed"
    signed = [(transfer["from_account"], -transfer["amount"]), (transfer["to_account"], transfer["amount"])]
    if sorted(entries) != sorted(signed):
        return "the ledger says something else"
    details = about(transfer)
    in_log = known.get(details["transfer"])
    if not in_log:
        return "the audit log doesn't know it"
    if any(in_log[name] != value for name, value in details.items()):
        return "the audit log says something else"
    if details["transfer"] not in expected:
        return "a restore took it away, but it's back"
    return ""


def show_transfer(word: str, time: datetime, details: Mapping, remark: str = "") -> None:
    accounts = f"{details['from']} to {details['to']}"
    show(f"{word:6}{time:%d %b %H:%M} UTC  {accounts}  {details['amount']:>16}  {remark}".rstrip())


def main() -> None:
    with connect(load_settings()) as conn:
        conn.isolation_level = IsolationLevel.REPEATABLE_READ  # all three lists from the same moment
        transfers = conn.execute("SELECT * FROM transfers ORDER BY made_at").fetchall()
        ledger = conn.execute(
            """
            SELECT t.transfer_id, a.account_number, t.amount
            FROM transactions t
            JOIN accounts a ON a.id = t.account_id
            """
        ).fetchall()
        rows = conn.execute("SELECT number, entry, signature FROM audit.log ORDER BY number").fetchall()

    problems = 0
    checked = list(check(rows))
    log = {number: json.loads(text) for number, text, problem in checked if not problem}
    if len(log) < len(checked):
        problems += 1
        print("WRONG The audit log has problems. Look at those first: python -m app.check_log")
    known, expected = transfers_in(log)

    entries = defaultdict(list)
    for row in ledger:
        entries[row["transfer_id"]].append((row["account_number"], row["amount"]))

    for transfer in transfers:
        problem = problem_with(transfer, entries[transfer["id"]], known, expected)
        problems += bool(problem)
        show_transfer("WRONG" if problem else "ok", transfer["made_at"], about(transfer), problem)
        known.pop(str(transfer["id"]), None)

    # The transfers that are still in "known" aren't in the ledger.
    for transfer_id, entry in known.items():
        time = datetime.fromisoformat(entry["time"])
        if transfer_id in expected:
            problems += 1
            show_transfer("WRONG", time, entry, "in the audit log, but gone from the ledger")
        else:
            show_transfer("LOST", time, entry, "a restore took it away")

    if len(entries[None]) != DEMO_ENTRIES:
        problems += 1
        print(f"WRONG {len(entries[None])} ledger entries belong to no transfer, but the demo data has {DEMO_ENTRIES}.")

    print(f"Transfers checked: {len(transfers)}. Problems found: {problems}.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
