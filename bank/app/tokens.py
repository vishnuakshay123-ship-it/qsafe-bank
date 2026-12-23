"""Login tokens (crypto layer 4): the signed pass a browser shows the bank on every visit.

A token says who the customer is and when it runs out. Anyone who holds one can read it,
but only the bank's private key can sign one, and changing a single letter breaks the
signature.

That is safe only while the private key stays private. Shor's algorithm could work it out
from the public key, and then an attacker could sign in as anyone.
"""

from datetime import datetime, timedelta, timezone

import jwt
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from .config import load_settings

ALGORITHM = "PS256"  # an RSA signature (RSA-PSS) over a SHA-256 hash
LIFETIME = timedelta(minutes=15)
ISSUER = "qsafe-bank"

# The bank's private key, made by pki/make-token-key.sh. Read once, when the app starts.
_private_key = load_pem_private_key(load_settings().token_key_file.read_bytes(), password=None)
_public_key = _private_key.public_key()


def make_token(customer_id: int) -> str:
    now = datetime.now(timezone.utc)
    claims = {"iss": ISSUER, "sub": str(customer_id), "iat": now, "exp": now + LIFETIME}
    return jwt.encode(claims, _private_key, algorithm=ALGORITHM)


def customer_in(token: str) -> int | None:
    """The customer a token belongs to, or None if it's missing, changed, forged or out of date."""
    try:
        claims = jwt.decode(
            token,
            _public_key,
            algorithms=[ALGORITHM],  # never let the token choose how it gets checked
            issuer=ISSUER,
            options={"require": ["iss", "sub", "iat", "exp"]},
        )
    except jwt.InvalidTokenError:
        return None
    return int(claims["sub"])
