import re
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from http.client import HTTPConnection, HTTPException

import psycopg

from app.db import connect

from .practice import APP, FRONT_DOOR, SETTINGS, Browser

# What Phase 1 plans, in the words of pki/check-tls.sh. Phase 4 changes this list first, and then the bank.
PLANNED = {
    "1. Key exchange": "X25519, 253 bits",
    "2. Certificate key": "rsaEncryption (2048 bit)",
    "Handshake signature": "rsa_pss_rsae_sha256",
    "3. Encryption": "TLS_AES_256_GCM_SHA384",
    "TLS version": "TLSv1.3",
    "Certificate check": "OK",
    "the older TLS 1.2?": "no",
    "encryption with 128-bit keys?": "no",
    "a client that insists on post-quantum ML-KEM?": "no",
}


class Lines(unittest.TestCase):
    """The locked lines (crypto layers 1, 2, 3 and 9)"""

    def test_front_door(self):
        """The front door uses exactly the cryptography that Phase 1 plans"""
        check = ["sh", "pki/check-tls.sh", "qsafe.localhost:443", str(SETTINGS.ca_cert_file)]
        done = subprocess.run(check, capture_output=True, text=True)
        report = dict(re.findall(r"^ +(\S.*?)  +(\S.*?)(?:  .*)?$", done.stdout, re.MULTILINE))  # its first two columns
        for what, plan in PLANNED.items():
            with self.subTest(what=what):
                self.assertEqual(report.get(what), plan, done.stderr)

    def test_https_only(self):
        """Browsers are told to use nothing but HTTPS"""
        rule = Browser(FRONT_DOOR).get("/").headers["Strict-Transport-Security"]
        self.assertEqual(rule, "max-age=31536000")

    def test_too_many_visits(self):
        """The front door slows down anyone who tries to sign in too often"""
        with ThreadPoolExecutor(20) as crowd:
            answers = list(crowd.map(lambda _: Browser(FRONT_DOOR).get("/sign-in").status, range(20)))
        self.assertIn(200, answers)
        self.assertIn(429, answers)  # "too many requests"

    def test_app_line(self):
        """The app doesn't answer over an open line"""
        line = HTTPConnection(*APP, timeout=10)
        with self.assertRaises((OSError, HTTPException)):
            line.request("GET", "/health")
            line.getresponse()

    def test_database_line(self):
        """The database doesn't either, and it locks its line with TLS 1.3 and AES-256"""
        with self.assertRaisesRegex(psycopg.OperationalError, "no encryption"):
            psycopg.connect(
                host=SETTINGS.db_host,
                port=SETTINGS.db_port,
                dbname=SETTINGS.db_name,
                user=SETTINGS.db_user,
                password=SETTINGS.db_password(),
                sslmode="disable",
            )
        with connect(SETTINGS) as conn:
            line = conn.execute("SELECT version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid()").fetchone()
        self.assertEqual(line, {"version": "TLSv1.3", "cipher": "TLS_AES_256_GCM_SHA384"})

    def test_wrong_name(self):
        """The app hangs up on a database that can't prove its name"""
        with self.assertRaisesRegex(psycopg.OperationalError, "does not match host name"):
            connect(replace(SETTINGS, db_host="db"))  # the same database, but this name isn't on its certificate
