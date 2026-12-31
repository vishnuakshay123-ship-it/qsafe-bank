import hmac
import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import jwt
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_private_key
from jwt.utils import base64url_encode

from app.check_token import encode
from app.codes import decrypt_secret, matching_step
from app.tokens import make_token

from .practice import (
    FRONT_DOOR, PASSWORDS, PHONES, SETTINGS, Browser, as_owner, ask, customer_number, forget_wrong_tries,
    login_cookie, new_code, signed_in, wrong_code,
)


class SignIn(unittest.TestCase):
    """Signing in (crypto layers 4, 5 and 6)"""

    def setUp(self):
        forget_wrong_tries()

    def test_a_whole_visit(self):
        """Sara signs in at the front door, sends money, reads the receipt and signs out"""
        browser = Browser(FRONT_DOOR)
        self.assertEqual(browser.sign_in("sara").goes_to, "/accounts")
        self.assertIn("Sara Demo", browser.get("/accounts").text)
        receipt = browser.send("7.50", note="Coffee").goes_to
        self.assertIn("Transfer of 7.50 USD", browser.get(receipt).text)
        self.assertEqual(browser.post("/sign-out").goes_to, "/")
        self.assertEqual(browser.get("/accounts").goes_to, "/sign-in")

    def test_back_button(self):
        """After signing out, the Back button shows no balances, because browsers don't keep the pages"""
        self.assertEqual(signed_in("sara").get("/accounts").headers["Cache-Control"], "no-store")
        # They may keep the stylesheet, but have to ask each time whether it's still the newest.
        self.assertEqual(Browser().get("/static/bank.css").headers["Cache-Control"], "no-cache")

    def test_private_pages(self):
        """Without a login token, every private page sends you to the sign-in page"""
        for page in ("/accounts", "/send-money", "/statements", f"/transfers/{uuid4()}"):
            with self.subTest(page=page):
                self.assertEqual(Browser().get(page).goes_to, "/sign-in")
        self.assertEqual(Browser().send().goes_to, "/sign-in")
        self.assertEqual(Browser().post("/statements", account="QSB-1001", month="2026-12-01").goes_to, "/sign-in")

    def test_same_answer(self):
        """Every mistake gets the same answer, so Eve can't tell what was wrong"""
        right = PASSWORDS["sara"]
        tries = ("sara", "wrong", new_code()), ("sara", right, wrong_code()), ("nobody", right, "123456")
        answers = set()
        for name, password, code in tries:
            reply = Browser().sign_in(name, password, code)
            self.assertEqual(reply.status, 401)
            answers.add(reply.text.replace(name, "(the name)"))
        self.assertEqual(len(answers), 1)

    def test_used_code(self):
        """Each code works only once"""
        code = new_code()
        self.assertEqual(Browser().sign_in("sara", code=code).status, 303)
        self.assertEqual(Browser().sign_in("sara", code=code).status, 401)

    def test_lock(self):
        """After five wrong tries, even the right details don't help for 30 minutes"""
        for _ in range(5):
            self.assertEqual(Browser().sign_in("sara", password="wrong").status, 401)
        for minutes, status in ((0, 401), (29, 401), (2, 303)):
            with as_owner() as conn:
                conn.execute("UPDATE customers SET last_try_at = last_try_at - %s", (timedelta(minutes=minutes),))
            self.assertEqual(Browser().sign_in("sara").status, status)

    def test_passwords(self):
        """The bank keeps no passwords, only their Argon2id hashes"""
        stored = ask("SELECT password_hash FROM customers WHERE username = 'sara'")[0]["password_hash"]
        self.assertTrue(stored.startswith("$argon2id$v=19$m=65536,t=3,p=4$"))
        self.assertNotIn(PASSWORDS["sara"], stored)

    def test_standard_codes(self):
        """The phone codes follow the standard, RFC 6238, and one from a minute ago is too old"""
        secret = b"12345678901234567890"  # the standard's own example, with its codes at these moments (since 1970)
        for moment, code in {59: "287082", 1111111109: "081804", 1234567890: "005924", 2000000000: "279037"}.items():
            with patch("app.codes.time.time", return_value=moment):
                self.assertEqual(matching_step(code, secret), moment // 30)
            with patch("app.codes.time.time", return_value=moment + 60):
                self.assertIsNone(matching_step(code, secret))

    def test_phone_secret(self):
        """The secret of a phone is stored locked, and opens only for its own customer"""
        stored = ask("SELECT phone_secret FROM customers WHERE username = 'sara'")[0]["phone_secret"]
        self.assertNotIn(PHONES["sara"], stored)
        self.assertEqual(decrypt_secret(stored, "sara"), PHONES["sara"])
        with self.assertRaises(InvalidTag):
            decrypt_secret(stored, "omar")


class LoginToken(unittest.TestCase):
    """The login token (crypto layer 4)"""

    def test_cookie(self):
        """It's out of reach for scripts, for open lines and for other websites, and lasts 15 minutes"""
        browser = Browser()
        cookie = login_cookie(browser.sign_in("sara"))
        self.assertTrue(cookie["httponly"] and cookie["secure"])
        self.assertEqual((cookie["samesite"], cookie["path"], cookie["domain"]), ("strict", "/", ""))
        self.assertEqual(cookie["max-age"], "900")
        claims = jwt.decode(browser.token, options={"verify_signature": False})
        self.assertEqual(claims["exp"] - claims["iat"], 900)

    def test_forged_tokens(self):
        """The real one opens Sara's accounts, and Eve's forged ones open nothing"""
        real = make_token(customer_number("sara"))
        self.assertEqual(Browser(token=real).get("/accounts").status, 200)

        header, _, signature = real.split(".")
        claims = jwt.decode(real, options={"verify_signature": False})
        omar = str(customer_number("omar"))
        no_end = {name: value for name, value in claims.items() if name != "exp"}
        bank = load_pem_private_key(SETTINGS.token_key_file.read_bytes(), password=None)
        eve = generate_private_key(65537, 2048)

        # An old trick: say "HS256", which uses a password, and take the bank's public key as that password.
        public_key = bank.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
        text = f"{encode({'alg': 'HS256', 'typ': 'JWT'})}.{encode(claims)}"
        old_trick = f"{text}.{base64url_encode(hmac.digest(public_key, text.encode(), 'sha256')).decode()}"

        forged = {
            "Omar's number, with Sara's signature": f"{header}.{encode({**claims, 'sub': omar})}.{signature}",
            "no signature": jwt.encode(claims, None, algorithm="none"),
            "signed with Eve's own key": jwt.encode(claims, eve, algorithm="PS256"),
            "the public key used as a password": old_trick,
            "too old": jwt.encode({**claims, "exp": claims["iat"] - 1}, bank, algorithm="PS256"),
            "no end": jwt.encode(no_end, bank, algorithm="PS256"),
            "from another bank": jwt.encode({**claims, "iss": "eves-bank"}, bank, algorithm="PS256"),
            "not a token": "eve",
        }
        for trick, token in forged.items():
            with self.subTest(trick=trick):
                self.assertEqual(Browser(token=token).get("/accounts").goes_to, "/sign-in")
