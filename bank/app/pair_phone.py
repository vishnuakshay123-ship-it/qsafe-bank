"""Pairs a customer's phone, so its authenticator app can show their sign-in codes.

    docker compose run --rm migrate python -m app.pair_phone sara

Think of it as a visit to the branch. The secret goes from this screen straight to the
phone's camera, never over a network. Pairing again replaces the old phone.
"""

import base64
import io
import sys
from datetime import datetime, timezone

import segno

from .audit import write_entry
from .codes import encrypt_secret, matching_step, new_secret
from .config import load_settings
from .db import connect


def show_qr_code(text: str) -> None:
    picture = io.StringIO()
    segno.make(text, error="l").terminal(picture, compact=True)
    for line in picture.getvalue().splitlines():
        print(f"\033[97;40m{line}\033[0m")  # white on black, whatever colours this window uses


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Say whose phone to pair, for example: python -m app.pair_phone sara")
    username = sys.argv[1]
    settings = load_settings()
    with connect(settings) as conn:
        if not conn.execute("SELECT 1 FROM customers WHERE username = %s", (username,)).fetchone():
            sys.exit(f"There is no customer called {username}. Nothing was changed.")

    secret = new_secret()
    key = base64.b32encode(secret).decode()
    show_qr_code(f"otpauth://totp/QSafe%20Bank:{username}?secret={key}&issuer=QSafe%20Bank")
    print("Scan this with the authenticator app on your phone.")
    print("Can't scan it? Choose to enter a setup key, and type this one:")
    print("   ", " ".join(key[i : i + 4] for i in range(0, len(key), 4)))
    print()

    # Save only after the phone shows a right code. Otherwise a failed scan would lock the customer out.
    for _ in range(3):
        step = matching_step(input("Type the 6-digit code from your phone: "), secret)
        if step:
            break
        print(f"That doesn't match. The bank's clock says {datetime.now(timezone.utc):%H:%M:%S} UTC.")
    else:
        sys.exit("Nothing was changed. Run the command again and scan the new QR code.")

    with connect(settings) as conn:
        conn.execute(
            "UPDATE customers SET phone_secret = %s, last_code_step = %s, wrong_tries = 0 WHERE username = %s",
            (encrypt_secret(secret, username), step, username),
        )
        write_entry(conn, "phone paired", customer=username)
    print(f"Paired. {username} now signs in with a password and a code from this phone.")


if __name__ == "__main__":
    main()
