import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from app.db import connect
from app.transfers import make_transfer

from .practice import SETTINGS, balances, customer_number, new_code, signed_in, wrong_code


class SendMoney(unittest.TestCase):
    """Sending money (crypto layer 7)"""

    def setUp(self):
        self.sara, self.before = signed_in("sara"), balances()

    def assert_moved(self, amount, to_account="QSB-2002"):
        """Exactly this much left Sara's current account and arrived, and nothing else changed."""
        moved = {account: balance - self.before[account] for account, balance in balances().items()}
        self.assertEqual(moved, dict.fromkeys(moved, 0) | {"QSB-1001": -Decimal(amount), to_account: Decimal(amount)})

    def assert_refused(self, reply, status, words):
        self.assertEqual(reply.status, status)
        self.assertIn(words, reply.text)
        self.assertEqual(balances(), self.before)

    def test_money_arrives(self):
        """The money arrives, and not a cent gets lost"""
        self.assertEqual(self.sara.send("12.50").status, 303)
        self.assert_moved("12.50")

    def test_receipt(self):
        """Sender and receiver see the signed receipt, and nobody else does"""
        receipt = self.sara.send().goes_to
        for name in ("sara", "omar"):
            self.assertIn("The bank signed this transfer", signed_in(name).get(receipt).text)
        own_savings = self.sara.send(to_account="QSB-1002").goes_to
        self.assertEqual(self.sara.get(own_savings).status, 200)
        self.assertEqual(signed_in("omar").get(own_savings).status, 404)

    def test_same_form_twice(self):
        """The same form twice, even at the same moment, sends the money once"""
        form = {"amount": "2.00", "id": uuid4(), "code": new_code()}
        with ThreadPoolExecutor(4) as clicks:
            receipts = list(clicks.map(lambda _: self.sara.send(**form).goes_to, range(4)))
        self.assertEqual(receipts, [f"/transfers/{form['id']}"] * 4)
        self.assert_moved("2.00")

    def test_code(self):
        """Without a new code from the phone, no money moves"""
        self.assert_refused(self.sara.send(code=wrong_code()), 400, "That code isn't right")
        used = new_code()
        self.assertEqual(self.sara.send("4.00", code=used).status, 303)
        self.before = balances()
        self.assert_refused(self.sara.send("4.00", code=used), 400, "That code isn't right")

    def test_guessing_codes(self):
        """After five wrong codes, even the right one doesn't help, so Eve can't try them all"""
        for _ in range(5):
            self.sara.send(code=wrong_code())
        self.assert_refused(self.sara.send(code=new_code()), 400, "your account is locked for a while")

    def test_too_much(self):
        """Nobody can spend more than they have"""
        too_much = self.before["QSB-1001"] + Decimal("0.01")
        self.assert_refused(self.sara.send(too_much), 400, "There isn't enough money")

    def test_many_at_once(self):
        """Not even with eight payments at the same moment"""
        third = (self.before["QSB-1001"] / 3).quantize(Decimal("0.01")) - 1  # so there's enough for exactly three
        sara = customer_number("sara")

        def pay(_):
            """Straight to the part of the app that books transfers, because each phone code allows only one."""
            transfer = {"id": uuid4(), "from_account": "QSB-1001", "to_account": "QSB-1002", "amount": third}
            transfer |= {"note": "", "made_at": datetime.now(timezone.utc)}
            with connect(SETTINGS) as conn:
                return make_transfer(conn, sara, transfer)

        with ThreadPoolExecutor(8) as crowd:
            results = sorted(crowd.map(pay, range(8)))
        self.assertEqual(results, ["done"] * 3 + ["not enough money"] * 5)
        self.assert_moved(third * 3, to_account="QSB-1002")
        # Back again, so there's money for the other tests.
        self.assertEqual(self.sara.send(third * 3, from_account="QSB-1002", to_account="QSB-1001").status, 303)

    def test_accounts(self):
        """Sara can't pay from Omar's account, to the same account or to one that doesn't exist"""
        for payer, receiver in (("QSB-2002", "QSB-1001"), ("QSB-1001", "QSB-1001"), ("QSB-1001", "QSB-9999")):
            with self.subTest(payer=payer, receiver=receiver):
                reply = self.sara.send(from_account=payer, to_account=receiver)
                self.assert_refused(reply, 400, "Check the account number")

    def test_strange_amounts(self):
        """Strange amounts are refused"""
        for amount in ("0", "0.00", "-5", "1e3", "12.345", "1,000", "NaN", "\N{ARABIC-INDIC DIGIT FIVE}", "9999999999"):
            with self.subTest(amount=amount):
                self.assert_refused(self.sara.send(amount), 400, "Write the amount like 50 or 12.50")

    def test_other_websites(self):
        """A form on another website can't send Sara's money"""
        self.assert_refused(self.sara.send(came_from="cross-site"), 403, "didn't come from QSafe Bank")

    def test_note(self):
        """A note is only text: programs for Omar's browser don't run, nor do commands for the database"""
        note = "<script>steal()</script>'); DELETE FROM transfers; --"
        self.sara.send(note=note)
        page = signed_in("omar").get("/accounts")
        self.assertIn(note, page.text)
        self.assertNotIn(b"<script", page.body)
