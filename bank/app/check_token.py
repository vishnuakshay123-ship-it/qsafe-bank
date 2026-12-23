"""Shows what's inside a login token and whether the bank accepts it.

    docker compose exec app python -m app.check_token "paste the token here"

It also tries what Eve would try: change the customer number and keep the old signature.
Phase 3 comes back to this, with a signing key worked out by Shor's algorithm.
"""

import base64
import json
import sys
from datetime import datetime, timezone

import jwt

from .tokens import customer_in


def encode(part: dict) -> str:
    """A token's parts are JSON, written in the web-safe alphabet called base64url."""
    return base64.urlsafe_b64encode(json.dumps(part).encode()).rstrip(b"=").decode()


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit('Paste the token in quotes: python -m app.check_token "eyJ..."')
    token = sys.argv[1].strip()
    try:
        parts = jwt.decode_complete(token, options={"verify_signature": False})
    except jwt.InvalidTokenError:
        sys.exit("That isn't a complete login token. Copy the whole value and try again.")
    header, claims, signature = parts["header"], parts["payload"], parts["signature"]
    runs_out = datetime.fromtimestamp(claims["exp"], timezone.utc)

    print("What the token says")
    print(f"  customer number   {claims['sub']}")
    print(f"  runs out          {runs_out:%H:%M:%S} UTC (now {datetime.now(timezone.utc):%H:%M:%S})")
    print(f"  signed with       {header['alg']}, {len(signature)} bytes")
    print(f"  whole token       {len(token)} characters")

    other = "2" if claims["sub"] == "1" else "1"
    edited = f"{encode(header)}.{encode({**claims, 'sub': other})}.{token.split('.')[2]}"
    print()
    print("Does the bank accept it?")
    print(f"  as it is                          {'yes' if customer_in(token) else 'no'}")
    print(f"  edited to say customer {other}          {'yes' if customer_in(edited) else 'no'}")


if __name__ == "__main__":
    main()
