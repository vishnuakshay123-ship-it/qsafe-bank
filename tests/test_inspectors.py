import json
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import psycopg

from app.audit import fingerprint, write_entry
from app.db import connect
from app.transfers import sign

from .practice import (
    PASSWORDS, SETTINGS, Browser, ask, customer_number, eves_copy, inspect, signed_in, wrong_code,
)
from .test_statements import download

ALL_GOOD = "Problems found: 0."
NEWEST = "(SELECT id FROM transfers ORDER BY made_at DESC LIMIT 1)"  # the newest transfer


class AuditLog(unittest.TestCase):
    """The audit log and the inspectors (crypto layers 7 and 8)"""

    def setUp(self):
        self.start = newest_entry()["number"]

    def new_entries(self):
        rows = ask("SELECT entry FROM audit.log WHERE number > %s ORDER BY number", self.start)
        return [json.loads(row["entry"]) for row in rows]

    def test_everything_gets_an_entry(self):
        """Everything important gets an entry, also what the bank refused"""
        browser = Browser()
        browser.sign_in("sara", password="wrong")
        browser.sign_in("sara")
        browser.send()
        browser.send(code=wrong_code())
        download()
        events = ["sign-in refused", "signed in", "money sent", "transfer refused", "statement downloaded"]
        self.assertEqual([entry["event"] for entry in self.new_entries()], events)

    def test_nothing_private(self):
        """No password and no customer's note ends up in it"""
        Browser().post("/sign-in", username=PASSWORDS["sara"], password="sara", code="123456")  # in the wrong box
        signed_in("sara").send(note="Birthday present")
        text = json.dumps(self.new_entries())
        self.assertNotIn(PASSWORDS["sara"].lower(), text.lower())
        self.assertNotIn("Birthday", text)

    def test_honest_bank(self):
        """Both inspectors are happy with everything that happened in this bank"""
        for inspector in ("check_log", "check_transfers"):
            self.assertIn(ALL_GOOD, inspect(inspector))


class AppsPassword(unittest.TestCase):
    """If Eve gets the app's password for the database"""

    def assert_forbidden(self, *commands):
        for sql in commands:
            with self.subTest(sql=sql), connect(SETTINGS) as conn:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    conn.execute(sql)

    def test_ledger(self):
        """She can't touch the ledger"""
        self.assert_forbidden(
            "INSERT INTO transactions (account_id, amount, description) VALUES (3, 1000000, 'Salary')",
            "UPDATE transactions SET amount = 1000000",
            "DELETE FROM transactions",
            "UPDATE transfers SET to_account = 'QSB-2002'",
            "DELETE FROM transfers",
            "UPDATE accounts SET customer_id = 2",
            "DROP TABLE transactions",
        )

    def test_customers(self):
        """She can't give a customer another password or another phone"""
        self.assert_forbidden("UPDATE customers SET password_hash = ''", "UPDATE customers SET phone_secret = ''")

    def test_log(self):
        """She can't change or delete an entry in the audit log"""
        self.assert_forbidden("UPDATE audit.log SET entry = ''", "DELETE FROM audit.log", "TRUNCATE audit.log")

    def test_computer(self):
        """She can't read files or start programs on the database's computer"""
        self.assert_forbidden("SELECT pg_read_file('/etc/passwd')", "COPY customers TO PROGRAM 'cat'")


class OwnersPassword(unittest.TestCase):
    """If Eve gets the owner's password, she can change everything, but not unnoticed"""

    def assert_noticed(self, inspector, tricks):
        for trick, (sql, remark) in tricks.items():
            with self.subTest(trick=trick):
                with eves_copy() as eve:
                    eve.execute(sql)
                self.assertIn(remark, inspect(inspector, "eve"))

    def test_ledger(self):
        """The inspector of the ledger sees what she did to a transfer"""
        self.assertEqual(signed_in("sara").send().status, 303)  # this is the one
        self.assert_noticed("check_transfers", {
            "she raises an amount, everywhere": (
                f"UPDATE transactions SET amount = amount * 100 WHERE transfer_id = {NEWEST};"
                f"UPDATE transfers SET amount = amount * 100 WHERE id = {NEWEST}",
                "not what the bank signed",
            ),
            "she changes only the balances": (
                f"UPDATE transactions SET amount = amount * 100 WHERE transfer_id = {NEWEST}",
                "the ledger says something else",
            ),
            "she deletes a transfer": (
                f"DELETE FROM transactions WHERE transfer_id = {NEWEST}; DELETE FROM transfers WHERE id = {NEWEST}",
                "in the audit log, but gone from the ledger",
            ),
            "she makes money out of nothing": (
                "INSERT INTO transactions (account_id, amount, description) VALUES (3, 1000000, 'Salary')",
                "17 ledger entries belong to no transfer",
            ),
        })

    def test_log(self):
        """The inspector of the log sees what she did to an entry"""
        self.assert_noticed("check_log", {
            "she changes one": (
                "UPDATE audit.log SET entry = replace(entry, 'log opened', 'log closed') WHERE number = 1",
                "This isn't what the bank signed",
            ),
            "she tears one out": ("DELETE FROM audit.log WHERE number = 2", "is missing"),
            "she swaps two": (
                "UPDATE audit.log SET number = 0 WHERE number = 2; UPDATE audit.log SET number = 2 WHERE number = 3;"
                "UPDATE audit.log SET number = 3 WHERE number = 0",
                "in the wrong place",
            ),
            "she adds a copy of an old one": (
                "INSERT INTO audit.log SELECT last.number + 1, first.entry, first.signature FROM audit.log AS first,"
                "(SELECT max(number) AS number FROM audit.log) AS last WHERE first.number = 1",
                "in the wrong place",
            ),
            "she takes everything": ("DELETE FROM audit.log", "the log is empty"),
        })

    def test_another_history(self):
        """She can't use an entry that the bank signed in a copy of the bank, because the next one doesn't fit"""
        with eves_copy() as eve:  # in this copy, something else happened after the first entry
            eve.execute("DELETE FROM audit.log WHERE number > 1")
            write_entry(eve, "signed in", customer="omar")
            other = eve.execute("SELECT entry, signature FROM audit.log WHERE number = 2").fetchone()
        with eves_copy() as eve:
            eve.execute("UPDATE audit.log SET entry = %(entry)s, signature = %(signature)s WHERE number = 2", other)
        self.assertIn("The entry before it isn't the one that was there", inspect("check_log", "eve"))

    def test_torn_off_end(self):
        """If she tears off the end of the log, only the note outside the database shows it"""
        with eves_copy() as eve:
            eve.execute("DELETE FROM audit.log WHERE number = (SELECT max(number) FROM audit.log)")
        self.assertIn(ALL_GOOD, inspect("check_log", "eve"))
        self.assertIn("is gone", inspect("check_log", "eve", notes=note()))


class StolenKeys(unittest.TestCase):
    """If she also has one of the bank's private keys, as Shor's algorithm could give her"""

    def test_transfer_key(self):
        """With the key for transfers she signs one of her own, but the audit log doesn't know it"""
        hers = {"id": uuid4(), "from_account": "QSB-1001", "to_account": "QSB-2002", "amount": Decimal("900.00")}
        hers |= {"note": "", "made_at": datetime.now(timezone.utc)}
        with eves_copy() as eve:
            eve.execute(
                "SELECT make_transfer(%(id)s, %(payer)s, %(from_account)s, %(to_account)s, %(amount)s, %(note)s,"
                " %(made_at)s, %(signature)s)",
                hers | {"payer": customer_number("sara"), "signature": sign(hers)},
            )
        self.assertIn("the audit log doesn't know it", inspect("check_transfers", "eve"))

    def test_log_key(self):
        """With the key for the log she writes it all anew, but the note still gives her away"""
        with eves_copy() as eve:
            eve.execute("DELETE FROM audit.log WHERE number > 1")
            for _ in range(newest_entry()["number"]):
                write_entry(eve, "signed in", customer="omar")
        self.assertIn(ALL_GOOD, inspect("check_log", "eve"))
        self.assertIn("isn't the entry", inspect("check_log", "eve", notes=note()))


def newest_entry() -> dict:
    return ask("SELECT number, entry FROM audit.log ORDER BY number DESC LIMIT 1")[0]


def note() -> str:
    """What db/backup.sh would write down now."""
    newest = newest_entry()
    return f"tonight.backup  {newest['number']}  {fingerprint(newest['entry'])}"
