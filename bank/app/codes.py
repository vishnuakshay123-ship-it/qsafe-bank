"""One-time codes from the customer's phone (crypto layer 5).

The phone and the bank share a random secret. Every 30 seconds, each of them mixes it
with the time (HMAC-SHA-1) and shortens the result to 6 digits. They never talk to each
other, yet they get the same code. The recipe is a standard: TOTP, RFC 6238. SHA-1 is
broken for signatures but not for this use, and every authenticator app supports it.

A quantum computer doesn't change much here: with no public key, Shor's algorithm has
nothing to work on.

The bank needs the secret itself to make the codes, so a hash won't do. It keeps the
secret encrypted with AES-256-GCM instead, and the key is never in the database. A stolen
copy of the database is not enough to make anyone's codes.
"""

import os
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor import InvalidToken
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from .config import load_settings

SECONDS = 30  # how long the phone shows each code

# The key that protects the phone secrets. Read once, when the program starts.
_data_key = AESGCM(bytes.fromhex(load_settings().data_key_file.read_text().strip()))


def new_secret() -> bytes:
    return os.urandom(20)  # 160 bits, the size the standard recommends


def matching_step(code: str, secret: bytes) -> int | None:
    """Which 30-second step a code belongs to, counted since 1970, or None if it's wrong.

    The step before and the step after count too, in case the phone's clock is a little off.
    """
    totp = TOTP(secret, 6, SHA1(), SECONDS)
    typed = code.replace(" ", "").encode()
    now = int(time.time()) // SECONDS
    for step in (now, now - 1, now + 1):
        try:
            totp.verify(typed, step * SECONDS)
            return step
        except InvalidToken:
            pass
    return None


def encrypt_secret(secret: bytes, username: str) -> bytes:
    """What goes into the database. The username is sealed in, so it opens only for this customer."""
    nonce = os.urandom(12)  # a fresh random number, so nothing is ever encrypted the same way twice
    return nonce + _data_key.encrypt(nonce, secret, username.encode())


def decrypt_secret(stored: bytes, username: str) -> bytes:
    return _data_key.decrypt(stored[:12], stored[12:], username.encode())
