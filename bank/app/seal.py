"""The bank's seal on PDF files (crypto layer 8): an RSA signature inside the file.

The signature covers everything in the file except itself, so changing a single letter
breaks it. The PDF also carries the bank's certificate, so anyone who has the CA's
certificate can check the file, without asking the bank (see app/check_seal.py).

That is safe only while the private key stays private. Every sealed PDF gives away the
public key, and Shor's algorithm could work out the private key from it. Then an attacker
could seal statements of their own, and nobody could tell them from real ones.
"""

from io import BytesIO

from cryptography.hazmat.primitives.asymmetric.padding import PKCS1v15
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from pyhanko.keys import load_cert_from_pemder
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign.fields import MDPPerm, SigSeedSubFilter
from pyhanko.sign.signers import PdfSignatureMetadata, Signer, sign_pdf

from .check_seal import check_seal
from .config import load_settings

_settings = load_settings()

# The bank's private key, made by pki/make-statement-cert.sh. Read once, when the app starts.
_private_key = load_pem_private_key(_settings.statement_key_file.read_bytes(), password=None)


class BankSigner(Signer):
    """Makes the signature itself. pyHanko puts it into the PDF, together with the certificate.

    pyHanko has a signer of its own, but that one loads the key again for every signature,
    which takes most of the time.
    """

    async def async_sign_raw(self, data: bytes, digest_algorithm: str, dry_run: bool = False) -> bytes:
        return _private_key.sign(data, PKCS1v15(), SHA256())


_signer = BankSigner(signing_cert=load_cert_from_pemder(_settings.statement_cert_file))


def seal(pdf: bytes) -> bytes:
    """Sign a finished PDF. The signature goes inside the file, and allows no changes after it."""
    how = PdfSignatureMetadata(
        field_name="QSafeBank",
        md_algorithm="sha256",
        subfilter=SigSeedSubFilter.PADES,  # the European standard for signatures in PDFs
        certify=True,
        docmdp_permissions=MDPPerm.NO_CHANGES,
    )
    sealed = sign_pdf(IncrementalPdfFileWriter(BytesIO(pdf)), how, signer=_signer).getvalue()
    if check_seal(sealed)[0] != "genuine":
        raise RuntimeError("The new seal fails the bank's own check. Has its certificate run out?")
    return sealed
