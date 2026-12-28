"""Sets a customer's password. Run it while the bank is running, from the repository root:

    docker compose run --rm migrate python -m app.set_password sara

It runs in the "migrate" container because only the database's owner may write
passwords. The app itself can't.
"""

import sys
from getpass import getpass

from .audit import write_entry
from .config import load_settings
from .db import connect
from .passwords import hash_password

MIN_LENGTH = 12


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Say whose password to set, for example: python -m app.set_password sara")
    username = sys.argv[1]

    password = getpass(f"New password for {username}, at least {MIN_LENGTH} characters (typing stays hidden): ")
    if len(password) < MIN_LENGTH:
        sys.exit(f"That's shorter than {MIN_LENGTH} characters. Nothing was changed.")
    if getpass("Type it again: ") != password:
        sys.exit("The two didn't match. Nothing was changed.")

    with connect(load_settings()) as conn:
        changed = conn.execute(
            "UPDATE customers SET password_hash = %s, wrong_tries = 0 WHERE username = %s",
            (hash_password(password), username),
        ).rowcount
        if changed:
            write_entry(conn, "password set", customer=username)
    if not changed:
        sys.exit(f"There is no customer called {username}. Nothing was changed.")
    print(f"Saved a new password for {username}.")


if __name__ == "__main__":
    main()
