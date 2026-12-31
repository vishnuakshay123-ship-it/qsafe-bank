import os
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal

from app.statements import draw

from .practice import Browser, Reply, balances, signed_in


def download(name: str = "sara", account: str = "QSB-1001") -> Reply:
    """This month's statement."""
    return signed_in(name).post("/statements", account=account, month=f"{datetime.now(timezone.utc):%Y-%m}-01")


class Statements(unittest.TestCase):
    """Bank statements (crypto layer 8)"""

    def assert_check(self, pdf, words):
        """What the bank's own check page says. Anyone may use it, without signing in."""
        self.assertIn(words, Browser().upload("/check-statement", pdf).text)

    def test_genuine(self):
        """A statement is genuine, and its closing balance is right"""
        pdf = download().body
        texts = re.findall(r"\((.*?)\) Tj", pdf.decode("cp1252"))  # everything that's written in it, in order
        self.assertEqual(texts[texts.index("Closing balance") + 1], f"{balances()['QSB-1001']:,.2f}")
        self.assert_check(pdf, "This is a genuine QSafe Bank statement")

    def test_changed(self):
        """One changed digit, or anything added at the end, and it isn't genuine any more"""
        pdf = download().body
        self.assert_check(pdf.replace(b"QSB-1001", b"QSB-1002"), "Someone changed it after it was signed")
        self.assert_check(pdf + b"\n% Paid in full\n", "Someone changed it after it was signed")

    def test_someone_elses_seal(self):
        """A seal with the bank's name on it, but made by Eve, isn't the bank's"""
        self.assert_check(eves_statement(), "The signature in it isn't QSafe Bank's")

    def test_no_seal(self):
        """A file without a seal, or one that isn't a PDF, gets refused"""
        self.assert_check(draw(MADE_UP), "It has no signature at all")
        self.assert_check(b"This is not a PDF", "This isn't a PDF that we can read")

    def test_many_files(self):
        """The bank checks two files at a time, so strangers can't keep all of it busy"""
        with ThreadPoolExecutor(8) as strangers:
            answers = list(strangers.map(lambda _: Browser().upload("/check-statement", b"%PDF").status, range(8)))
        self.assertIn(200, answers)
        self.assertIn(503, answers)  # "try again in a moment"

    def test_only_your_own(self):
        """Omar can't get Sara's statement"""
        self.assertEqual(download("omar", "QSB-2002").status, 200)
        self.assertEqual(download("omar", "QSB-1001").status, 404)


MADE_UP = {
    "customer_name": "Eve",
    "account_number": "QSB-6666",
    "account_name": "Current account",
    "first_day": datetime(2026, 12, 1),
    "last_day": datetime(2026, 12, 31),
    "opening_balance": Decimal("1000000.00"),
    "transactions": [],
    "made_at": datetime(2026, 12, 31, tzinfo=timezone.utc),
}


def eves_statement() -> bytes:
    """Eve runs the bank's own program with a key and a certificate that she made herself."""
    with tempfile.TemporaryDirectory() as folder:
        key, certificate = f"{folder}/eve.key", f"{folder}/eve.crt"
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-noenc", "-keyout", key, "-out", certificate,
             "-subj", "/O=QSafe Bank (demo)/CN=QSafe Bank Statements",
             "-addext", "keyUsage=critical,digitalSignature,nonRepudiation",
             "-addext", "extendedKeyUsage=1.3.6.1.5.5.7.3.36"],
            check=True, capture_output=True,
        )
        hers = {"STATEMENT_KEY_FILE": key, "STATEMENT_CERT_FILE": certificate, "CA_CERT_FILE": certificate}
        program = "import sys; from app.seal import seal; sys.stdout.buffer.write(seal(sys.stdin.buffer.read()))"
        done = subprocess.run(
            [sys.executable, "-c", program], input=draw(MADE_UP), capture_output=True, check=True, env=os.environ | hers
        )
        return done.stdout
