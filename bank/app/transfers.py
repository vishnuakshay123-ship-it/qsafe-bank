"""Transfers, and the bank's signature on each one (crypto layer 7).

The signature covers the accounts, the amount, the note and the time. Changing a single
cent breaks it. So even someone who can edit the database can't change a transfer
without being caught (see app/check_transfers.py).

That is safe only while the private key stays private. Shor's algorithm could work it out
from the public key, and then an attacker could sign their own changes.
"""

import json
from collections.abc import Mapping
from datetime import timezone
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ec import ECDSA
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from psycopg import Connection
from psycopg.rows import DictRow

from .accounts import username_of
from .audit import about, write_entry
from .config import load_settings

# The bank's private key, on the elliptic curve P-256. Made by pki/make-transfer-key.sh.
_private_key = load_pem_private_key(load_settings().transfer_key_file.read_bytes(), password=None)
_public_key = _private_key.public_key()


def text_to_sign(transfer: Mapping) -> bytes:
    """The transfer written out in exactly one way, so the same transfer always gives the same bytes."""
    fields = {
        "type": "QSafe Bank transfer v1",  # so this signature can't be passed off as anything else
        "id": str(transfer["id"]),
        "from": transfer["from_account"],
        "to": transfer["to_account"],
        "amount": f"{transfer['amount']:.2f} USD",
        "note": transfer["note"],
        "made_at": transfer["made_at"].astimezone(timezone.utc).isoformat(),
    }
    return json.dumps(fields, sort_keys=True).encode()


def sign(transfer: Mapping) -> bytes:
    return _private_key.sign(text_to_sign(transfer), ECDSA(SHA256()))


def signature_is_right(transfer: Mapping) -> bool:
    try:
        _public_key.verify(transfer["signature"], text_to_sign(transfer), ECDSA(SHA256()))
    except InvalidSignature:
        return False
    return True


def make_transfer(conn: Connection[DictRow], customer_id: int, transfer: Mapping) -> str:
    """Sign the transfer and hand it to the database, which checks it and books it.

    Returns "done", or the reason why nothing happened (see migrations/005_transfers.sql).
    """
    result = conn.execute(
        """
        SELECT make_transfer(%(id)s, %(customer_id)s, %(from_account)s, %(to_account)s,
                             %(amount)s, %(note)s, %(made_at)s, %(signature)s) AS result
        """,
        {**transfer, "customer_id": customer_id, "signature": sign(transfer)},
    ).fetchone()["result"]
    if result == "done":
        write_entry(conn, "money sent", customer=username_of(conn, customer_id), **about(transfer))
    return result


def find_transfer(
    conn: Connection[DictRow], transfer_id: UUID, customer_id: int
) -> DictRow | None:
    """One transfer, but only for the customer who sent or received it."""
    return conn.execute(
        """
        SELECT * FROM transfers
        WHERE id = %s AND EXISTS (
            SELECT FROM accounts
            WHERE customer_id = %s AND account_number IN (from_account, to_account)
        )
        """,
        (transfer_id, customer_id),
    ).fetchone()
