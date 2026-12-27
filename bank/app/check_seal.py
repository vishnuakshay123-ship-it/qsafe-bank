"""Is a PDF really from QSafe Bank, and is it still unchanged? (crypto layer 8)

Checking needs only the CA's certificate, and nothing secret.

On the bank's website, strangers may send files to be checked. A hostile file can keep
this code busy for hours. So the website runs it as a separate program, stops it when it
takes too long, and never runs more than two at once.
"""

import logging
import subprocess
import sys
from datetime import datetime, timezone
from io import BytesIO
from threading import BoundedSemaphore

from pyhanko.keys import load_cert_from_pemder
from pyhanko.pdf_utils.reader import PdfFileReader
from pyhanko.sign.validation import validate_pdf_signature
from pyhanko.sign.validation.settings import KeyUsageConstraints
from pyhanko.sign.validation.status import SignatureCoverageLevel
from pyhanko_certvalidator import ValidationContext

from .config import load_settings

log = logging.getLogger(__name__)
_ca = load_cert_from_pemder(load_settings().ca_cert_file)

# What the signer's certificate must be made for: signing documents (see pki/statement.cnf).
FOR_DOCUMENTS = KeyUsageConstraints(key_usage={"non_repudiation"}, extd_key_usage={"1.3.6.1.5.5.7.3.36"})

TIME_LIMIT = 10  # seconds
_two_at_once = BoundedSemaphore(2)  # however many files arrive, the bank keeps enough power for its customers


def check_seal(pdf: bytes) -> tuple[str, datetime | None]:
    """Returns "genuine" and the time of the signature, or the reason why the file isn't genuine."""
    try:
        signatures = PdfFileReader(BytesIO(pdf)).embedded_signatures
        if not signatures:
            return "not sealed", None
        status = validate_pdf_signature(
            signatures[0],
            ValidationContext(trust_roots=[_ca]),  # trust our own CA, and nobody else
            key_usage_settings=FOR_DOCUMENTS,
        )
    except Exception as exc:  # a stranger's file can be broken in countless ways
        log.warning("Can't read a PDF: %r", exc)
        return "unreadable", None

    whole_file = status.coverage == SignatureCoverageLevel.ENTIRE_FILE  # nothing was added afterwards
    if not (status.intact and status.valid and whole_file):
        return "changed", None
    if not status.trusted:
        return "not ours", None
    return "genuine", status.signer_reported_dt.astimezone(timezone.utc)


def check_strangers_file(pdf: bytes) -> tuple[str, datetime | None]:
    """The same check, but in a program of its own that can't slow down the rest of the bank."""
    if not _two_at_once.acquire(blocking=False):
        return "busy", None  # nobody waits in line, because a long line would block the bank's other pages
    try:
        done = subprocess.run(
            [sys.executable, "-m", __name__], input=pdf, capture_output=True, timeout=TIME_LIMIT, check=True
        )
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        log.warning("Gave up on a PDF: %s", exc)
        return "unreadable", None
    finally:
        _two_at_once.release()
    result, _, signed_at = done.stdout.decode().strip().partition(" at ")
    return result, datetime.fromisoformat(signed_at) if signed_at else None


def main() -> None:
    result, signed_at = check_seal(sys.stdin.buffer.read())
    print(f"{result} at {signed_at.isoformat()}" if signed_at else result)


if __name__ == "__main__":
    main()
