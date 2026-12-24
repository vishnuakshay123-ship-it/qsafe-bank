"""Checking passwords (crypto layer 6).

The bank never keeps a password, only an Argon2id hash of it. A hash can't be turned
back into the password; an attacker who steals one can only guess and compare.
Argon2id makes every guess slow and hungry for memory, on purpose.

A quantum computer doesn't change much here: Shor's algorithm doesn't apply to hashes.
"""

import secrets
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

# The library's defaults, from the Argon2 standard (RFC 9106): 3 passes over 64 MB of memory.
_hasher = PasswordHasher()

# At most four checks at once, so a flood of sign-ins can't use up the server's memory. The rest wait.
_turns = BoundedSemaphore(4)

# Stands in for a customer who doesn't exist. See password_is_right.
_nobody = _hasher.hash(secrets.token_hex())


def hash_password(password: str) -> str:
    """The text to store. It includes a random salt, so equal passwords get different hashes."""
    return _hasher.hash(password)


def password_is_right(password: str, stored_hash: str | None) -> bool:
    """Check a password against the stored hash.

    An unknown customer has no hash. We still do the same slow work for them, so the
    time it takes doesn't reveal which usernames exist.
    """
    try:
        with _turns:
            _hasher.verify(stored_hash or _nobody, password)
    except VerificationError:
        return False
    return stored_hash is not None
