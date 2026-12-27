"""Bank statements: one account, one month. Read from the ledger, then drawn as a PDF.

The bank's seal comes afterwards, see app/seal.py.
"""

from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone

from fpdf import FPDF
from fpdf.enums import TableBordersLayout, XPos, YPos
from fpdf.fonts import FontFace
from psycopg import Connection
from psycopg.rows import DictRow

from .accounts import accounts_of, customer_name

CHECK_PAGE = "https://qsafe.localhost/check-statement"
GREEN = (11, 93, 78)
TOTAL_PAGES = "\x01"  # stands for the number of pages until it's known. Customers can't type this character.


def months_with_transactions(conn: Connection[DictRow], customer_id: int) -> list[date]:
    """The first day of each month that can have a statement: the latest 12, newest first."""
    rows = conn.execute(
        """
        SELECT DISTINCT date_trunc('month', t.booked_at)::date AS month
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        WHERE a.customer_id = %s
        ORDER BY month DESC
        LIMIT 12
        """,
        (customer_id,),
    ).fetchall()
    return [row["month"] for row in rows]


def read_statement(
    conn: Connection[DictRow], customer_id: int, account_number: str, month: date
) -> dict | None:
    """Everything a statement says, but only for the customer's own accounts and only for months we offer."""
    account = next((a for a in accounts_of(conn, customer_id) if a["account_number"] == account_number), None)
    if account is None or month not in months_with_transactions(conn, customer_id):
        return None

    next_month = (month + timedelta(days=32)).replace(day=1)
    period = {"account_number": account_number, "start": month, "end": next_month}
    opening = conn.execute(
        """
        SELECT coalesce(sum(t.amount), 0) AS balance
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        WHERE a.account_number = %(account_number)s AND t.booked_at < %(start)s
        """,
        period,
    ).fetchone()["balance"]
    transactions = conn.execute(
        """
        SELECT t.booked_at, t.description, t.amount
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        WHERE a.account_number = %(account_number)s AND t.booked_at >= %(start)s AND t.booked_at < %(end)s
        ORDER BY t.booked_at, t.id
        """,
        period,
    ).fetchall()

    made_at = datetime.now(timezone.utc)
    return {
        "customer_name": customer_name(conn, customer_id),
        "account_number": account_number,
        "account_name": account["name"],
        "first_day": month,
        "last_day": min(next_month - timedelta(days=1), made_at.date()),
        "opening_balance": opening,
        "transactions": transactions,
        "made_at": made_at,
    }


class StatementPdf(FPDF):
    """A4 pages with the bank's name at the top, and three small lines at the bottom."""

    def header(self) -> None:
        self.set_text_color(*GREEN)
        self.set_font("Helvetica", "B", 18)
        self.cell(95, 12, "QSafe Bank")
        self.set_font("Helvetica", size=12)
        self.cell(0, 12, "Account statement", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(0)
        self.ln(6)

    def footer(self) -> None:
        self.set_y(-22)
        self.set_font("Helvetica", size=8)
        self.set_text_color(90)
        for line in (
            f"This file carries QSafe Bank's digital signature. Check it at {CHECK_PAGE}",
            "This is a demo bank. The bank, its customers and all of its data are made up.",
            f"{self.title}. Page {self.page_no()} of {TOTAL_PAGES}.",
        ):
            self.cell(0, 4, line, align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def draw(statement: Mapping) -> bytes:
    """The statement as a PDF, not sealed yet."""
    pdf = StatementPdf()
    pdf.alias_nb_pages(TOTAL_PAGES)
    pdf.set_auto_page_break(True, margin=26)  # leaves room for the lines at the bottom
    pdf.set_compression(False)  # so you can look inside with a text editor
    pdf.core_fonts_encoding = "cp1252"  # the letters that PDF's built-in fonts know
    pdf.set_lang("en")
    pdf.set_title(f"QSafe Bank statement {statement['account_number']}, {statement['first_day']:%B %Y}")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 12)
    for line in (
        statement["customer_name"],
        f"{statement['account_name']}, {statement['account_number']}",
        f"{statement['first_day']:%d %b %Y} to {statement['last_day']:%d %b %Y}",
        f"Made on {statement['made_at']:%d %b %Y, %H:%M} UTC",
    ):
        pdf.cell(0, 6, known_letters(line), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", size=11)  # only the name is bold
    pdf.ln(6)

    pdf.set_font("Helvetica", size=10)
    pdf.set_draw_color(200)
    balance = statement["opening_balance"]
    with pdf.table(
        col_widths=(22, 92, 38, 38),
        text_align=("LEFT", "LEFT", "RIGHT", "RIGHT"),
        borders_layout=TableBordersLayout.HORIZONTAL_LINES,
        headings_style=FontFace(emphasis="BOLD", color=GREEN),
        line_height=6,
        padding=1,
    ) as table:
        table.row(("Date", "Details", "Amount (USD)", "Balance (USD)"))
        table.row(("", "Opening balance", "", f"{balance:,.2f}"))
        for transaction in statement["transactions"]:
            balance += transaction["amount"]
            table.row((
                f"{transaction['booked_at']:%d %b}",
                known_letters(transaction["description"]),
                f"{transaction['amount']:+,.2f}",
                f"{balance:,.2f}",
            ))
        table.row(("", "Closing balance", "", f"{balance:,.2f}"), style=FontFace(emphasis="BOLD"))
    return bytes(pdf.output())


def known_letters(text: str) -> str:
    """The built-in fonts know only Western European letters. Anything else becomes a question mark."""
    return text.encode("cp1252", "replace").decode("cp1252")
