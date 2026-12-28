"""The audit log, the bank's logbook (crypto layer 8): who signed in, what money was sent, who got a new password.

Every entry has a number, the time, and the fingerprint (SHA-256) of the entry before it. Then the bank
signs it (RSA-2048). So nobody can quietly change an entry, take one out or slip one in, not even
somebody with full control over the database (see app/check_log.py).

That is safe only while the private key stays private. Shor's algorithm could work it out from the
public key, and then an attacker could write the whole log anew, with perfect signatures.
"""

import json
from collections.abc import Mapping
from datetime import datetime, timezone
from hashlib import sha256

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.padding import MGF1, PSS
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from psycopg import Connection
from psycopg.rows import DictRow

from .config import load_settings

# The bank's private key for this log and nothing else. Made by pki/make-audit-key.sh.
_private_key = load_pem_private_key(load_settings().audit_key_file.read_bytes(), password=None)
_public_key = _private_key.public_key()
_padding = PSS(mgf=MGF1(SHA256()), salt_length=PSS.DIGEST_LENGTH)

_WRITING = 1  # the number we gave to the lock that lets one writer in at a time (also in db/write_entry.sql)


def write_entry(conn: Connection[DictRow], event: str, **details: object) -> None:
    """Adds an entry at the end of the log, in the same transaction as the event itself.

    So the bank saves both or neither: no money moves without an entry. Make this the last thing
    a transaction does, because until it ends, everybody else who wants to write has to wait.
    """
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_WRITING,))
    last = conn.execute("SELECT number, entry FROM audit.log ORDER BY number DESC LIMIT 1").fetchone()
    number = last["number"] + 1 if last else 1
    entry = json.dumps(
        {
            "number": number,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event,
            **details,
            "previous": fingerprint(last["entry"]) if last else "",
        }
    )
    signature = _private_key.sign(entry.encode(), _padding, SHA256())
    conn.execute("INSERT INTO audit.log (number, entry, signature) VALUES (%s, %s, %s)", (number, entry, signature))


def fingerprint(entry: str) -> str:
    return sha256(entry.encode()).hexdigest()


def signature_is_right(entry: str, signature: bytes) -> bool:
    try:
        _public_key.verify(signature, entry.encode(), _padding, SHA256())
    except InvalidSignature:
        return False
    return True


def about(transfer: Mapping) -> dict[str, str]:
    """What the log says about a transfer. Not the note, because that's the customer's private business."""
    return {
        "transfer": str(transfer["id"]),
        "from": transfer["from_account"],
        "to": transfer["to_account"],
        "amount": f"{transfer['amount']:.2f} USD",
    }


def open_log(conn: Connection[DictRow]) -> None:
    """Writes the first entry, and takes stock of the transfers that were made before the log.

    It runs again after restoring a backup from before the log. Then the log is already open, and it only
    takes stock.
    """
    if not conn.execute("SELECT 1 FROM audit.log LIMIT 1").fetchone():
        write_entry(conn, "log opened")
    for transfer in conn.execute("SELECT * FROM transfers ORDER BY made_at").fetchall():
        write_entry(conn, "earlier transfer", **about(transfer))
