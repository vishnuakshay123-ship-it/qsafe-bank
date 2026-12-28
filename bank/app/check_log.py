r"""Reads the whole audit log: was an entry changed, taken out or slipped in?

    docker compose exec app python -m app.check_log

The log alone can't show that its newest entries are gone, because what's left is still a perfect log,
only shorter. For that, db/backup.sh keeps notes outside the database. This compares them too:

    Get-Content backups\log-notes.txt | docker compose exec -T app python -m app.check_log --notes
"""

import json
import sys
from collections.abc import Iterator
from datetime import datetime

from .audit import fingerprint, signature_is_right
from .config import load_settings
from .db import connect

SHOWN = 20  # the newest entries. Older ones get the same check, but you see them only if something is wrong.
NOT_SHOWN = ("number", "time", "event", "transfer", "sha256", "previous")  # in their own place, or too long


def check(rows: list[dict]) -> Iterator[tuple[int, str, str]]:
    """Goes through the log from the first entry to the last. For each one: its number, its text and its problem.

    If all is well, the problem is "". Where an entry is missing, the text is "".
    """
    next_number, before = 1, None
    for row in rows:
        if row["number"] > next_number:
            last = row["number"] - 1
            yield next_number, "", "is missing" if last == next_number else f"to {last} are missing"
            before = None
        problem = problem_with(row, before)
        yield row["number"], row["entry"], problem
        before = None if problem else row["entry"]
        next_number = max(next_number, row["number"] + 1)
    if not rows:
        yield 1, "", "is missing: the log is empty"


def problem_with(row: dict, before: str | None) -> str:
    """What's wrong with an entry, or nothing. "before" is the text of the entry before it, if we can trust that one."""
    if not signature_is_right(row["entry"], row["signature"]):
        return "This isn't what the bank signed."
    entry = json.loads(row["entry"])
    if entry["number"] != row["number"]:
        return f"This is entry {entry['number']}, in the wrong place."
    if before is not None and entry["previous"] != fingerprint(before):
        return "The entry before it isn't the one that was there when the bank signed this."
    if entry["number"] == 1 and entry["event"] != "log opened":
        return 'The first entry should be "log opened", so the log didn\'t begin here.'
    return ""


def problem_with_note(note: str, log: dict[int, str]) -> tuple[int, str]:
    """Compares a note with the log. It has a backup's name, and the number and fingerprint of the newest entry then."""
    try:
        backup, number, noted = note.split()
        number = int(number)
    except ValueError:
        return 0, f"This isn't a note from db/backup.sh: {note}"
    if number not in log:
        return number, f"is gone, but the note from {backup} says it was there."
    if fingerprint(log[number]) != noted:
        return number, f"isn't the entry that the note from {backup} describes."
    return number, ""


def describe(text: str) -> str:
    """An entry on one line, for people to read."""
    try:
        entry = json.loads(text)
        time = datetime.fromisoformat(entry["time"])
        details = ", ".join(f"{name} {value}" for name, value in entry.items() if name not in NOT_SHOWN)
        return f"{time:%d %b %H:%M:%S} UTC  {entry['event']:21} {details}".rstrip()
    except (ValueError, KeyError, TypeError, AttributeError):
        return text[:100]  # somebody ruined it, so show what's there


def show(line: str) -> None:
    """Prints a line without hidden characters, because those could fool the reader."""
    print("".join(c if c.isprintable() else "?" for c in line))


def main() -> None:
    with connect(load_settings()) as conn:
        rows = conn.execute("SELECT number, entry, signature FROM audit.log ORDER BY number").fetchall()

    problems = 0
    found = list(check(rows))
    for place, (number, text, problem) in enumerate(found, start=1):
        if problem or place > len(found) - SHOWN:
            show(f"{'WRONG' if problem else 'ok':5} {number:5}  {describe(text) if text else problem}")
        if problem and text:
            show(f"{'':13}^ {problem}")
        problems += bool(problem)
    summary = f"Entries checked: {len(rows)}."

    if "--notes" in sys.argv:
        notes = [line.strip() for line in sys.stdin if line.strip()]
        log = {row["number"]: row["entry"] for row in rows}
        for number, problem in (problem_with_note(note, log) for note in notes):
            if problem:
                show(f"WRONG {number:5}  {problem}")
                problems += 1
        if not notes:
            show("WRONG There are no notes to compare with the log.")
            problems += 1
        summary += f" Notes checked: {len(notes)}."

    print(f"{summary} Problems found: {problems}.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
