"""What the tests need: customers with a password and a phone, browsers to visit the bank, and Eve's tools.

The practice branch has keys of its own, so nothing in here opens the real bank.
"""

import os
import secrets
import ssl
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from html import unescape
from http.client import HTTPMessage, HTTPSConnection
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from psycopg import Connection
from psycopg.rows import DictRow

from app.codes import SECONDS, encrypt_secret, new_secret
from app.config import load_settings
from app.db import connect
from app.pages import COOKIE
from app.passwords import hash_password
from app.tokens import make_token

SETTINGS = load_settings()  # the app's own settings, with its own login for the database
OWNER_PASSWORD_FILE = Path(os.environ["OWNER_PASSWORD_FILE"])

FRONT_DOOR = ("qsafe.localhost", 443)
APP = ("app.localhost", 8000)  # around the front door, because that one slows down anyone who comes too often
TRUST_OUR_CA = ssl.create_default_context(cafile=SETTINGS.ca_cert_file)

PASSWORDS = {"sara": secrets.token_urlsafe(), "omar": secrets.token_urlsafe()}
PHONES = {name: new_secret() for name in PASSWORDS}


# ---------- The database ----------

def as_owner(database: str = SETTINGS.db_name) -> Connection[DictRow]:
    """A connection with full control: to set things up, and for Eve. It saves every change at once."""
    owner = replace(SETTINGS, db_name=database, db_user="qsafe_owner", db_password_file=OWNER_PASSWORD_FILE)
    conn = connect(owner)
    conn.autocommit = True
    return conn


def ask(sql: str, *values: object) -> list[DictRow]:
    with as_owner() as conn:
        return conn.execute(sql, values).fetchall()


def balances() -> dict[str, Decimal]:
    rows = ask(
        """
        SELECT a.account_number, sum(t.amount) AS balance
        FROM accounts a
        JOIN transactions t ON t.account_id = a.id
        GROUP BY a.account_number
        """
    )
    return {row["account_number"]: row["balance"] for row in rows}


# ---------- The customers ----------

def give_out_passwords_and_phones() -> None:
    """In the real bank, app/set_password.py and app/pair_phone.py do this."""
    with as_owner() as conn:
        for name in PASSWORDS:
            conn.execute(
                "UPDATE customers SET password_hash = %s, phone_secret = %s WHERE username = %s",
                (hash_password(PASSWORDS[name]), encrypt_secret(PHONES[name], name), name),
            )


def code_on_phone(name: str, seconds_from_now: int = 0) -> str:
    return TOTP(PHONES[name], 6, SHA1(), SECONDS).generate(int(time.time()) + seconds_from_now).decode()


def new_code(name: str = "sara") -> str:
    """A code that wasn't used yet.

    Each code works once, and the next one comes after 30 seconds. The tests don't wait for that. Instead,
    they make the bank forget which code was the last.
    """
    with as_owner() as conn:
        conn.execute("UPDATE customers SET last_code_step = 0 WHERE username = %s", (name,))
    return code_on_phone(name)


def wrong_code(name: str = "sara") -> str:
    """A code that isn't on the phone now, or shortly before or after."""
    near = [code_on_phone(name, seconds) for seconds in (-60, -30, 0, 30, 60)]
    return next(code for code in ("000000", "111111", "222222", "333333", "444444", "555555") if code not in near)


def forget_wrong_tries() -> None:
    """Unlocks everyone. In the real bank, that takes 30 minutes."""
    with as_owner() as conn:
        conn.execute("UPDATE customers SET wrong_tries = 0")


def customer_number(name: str) -> int:
    return ask("SELECT id FROM customers WHERE username = %s", name)[0]["id"]


# ---------- Visiting the bank ----------

@dataclass
class Reply:
    status: int
    headers: HTTPMessage
    body: bytes

    @property
    def text(self) -> str:
        return unescape(self.body.decode(errors="replace"))

    @property
    def goes_to(self) -> str:
        """Where the bank sends the browser next."""
        return self.headers.get("Location", "")


class Browser:
    """Visits the bank and keeps the login token, like a real browser."""

    def __init__(self, door: tuple[str, int] = APP, token: str = "") -> None:
        self.door, self.token = door, token

    def get(self, page: str) -> Reply:
        return self._visit("GET", page, b"", {})

    def post(self, page: str, came_from: str = "same-origin", **form: object) -> Reply:
        kind = {"Content-Type": "application/x-www-form-urlencoded", "Sec-Fetch-Site": came_from}
        return self._visit("POST", page, urlencode(form).encode(), kind)

    def upload(self, page: str, file: bytes) -> Reply:
        line = secrets.token_hex()  # marks where the file begins and ends
        start = f'--{line}\r\nContent-Disposition: form-data; name="file"; filename="statement.pdf"\r\n\r\n'
        kind = {"Content-Type": f"multipart/form-data; boundary={line}"}
        return self._visit("POST", page, start.encode() + file + f"\r\n--{line}--\r\n".encode(), kind)

    def sign_in(self, name: str = "sara", password: str | None = None, code: str | None = None) -> Reply:
        """With the right details, unless a test gives other ones."""
        password = PASSWORDS[name] if password is None else password
        return self.post("/sign-in", username=name, password=password, code=code or new_code(name))

    def send(self, amount: object = "1.00", code: str | None = None, **changes: object) -> Reply:
        """Sends money from Sara's current account to Omar, unless a test says something else."""
        form = {"id": uuid4(), "from_account": "QSB-1001", "to_account": "QSB-2002", "amount": amount}
        return self.post("/send-money", code=code or new_code(), **(form | changes))

    def _visit(self, method: str, page: str, body: bytes, headers: dict[str, str]) -> Reply:
        with closing(HTTPSConnection(*self.door, context=TRUST_OUR_CA, timeout=30)) as line:
            line.request(method, page, body, {**headers, "Cookie": f"{COOKIE}={self.token}"})
            answer = line.getresponse()
            reply = Reply(answer.status, answer.headers, answer.read())
        cookie = login_cookie(reply)
        if cookie:
            self.token = cookie.value
        return reply


def login_cookie(reply: Reply):
    """The login cookie that the bank sent along, if any."""
    return SimpleCookie(reply.headers.get("Set-Cookie", "")).get(COOKIE)


def signed_in(name: str) -> Browser:
    """A browser with a fresh login token, as if the customer had just signed in."""
    forget_wrong_tries()
    return Browser(token=make_token(customer_number(name)))


# ---------- Eve and the inspectors ----------

@contextmanager
def eves_copy() -> Iterator[Connection[DictRow]]:
    """A copy of the whole database, so Eve can break things without spoiling the other tests."""
    with as_owner("postgres") as conn:
        conn.execute("DROP DATABASE IF EXISTS eve WITH (FORCE)")
        conn.execute(f'CREATE DATABASE eve TEMPLATE "{SETTINGS.db_name}" STRATEGY file_copy')
    with as_owner("eve") as conn:
        yield conn


def inspect(inspector: str, database: str = SETTINGS.db_name, notes: str = "") -> str:
    """Runs an inspector, such as app/check_log.py, the way the bank's staff do. Returns what it says."""
    done = subprocess.run(
        [sys.executable, "-m", f"app.{inspector}", *(["--notes"] if notes else [])],
        input=notes,
        capture_output=True,
        text=True,
        env={**os.environ, "DB_NAME": database},
    )
    return done.stdout + done.stderr
