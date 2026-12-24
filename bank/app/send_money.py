"""The pages for sending money, and the receipt afterwards."""

import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from .accounts import accounts_of
from .db import connect
from .identity import MAX_WRONG_TRIES, confirm
from .pages import settings, templates
from .sign_in import signed_in_customer
from .transfers import find_transfer, make_transfer, signature_is_right

router = APIRouter()
SignedIn = Annotated[int, Depends(signed_in_customer)]

PROBLEMS = {
    "wrong amount": "Write the amount like 50 or 12.50.",
    "wrong account": "Check the account number. It has to exist, and it can't be the one you're paying from.",
    "not enough money": "There isn't enough money in that account.",
    "wrong code": "That code isn't right. Each code works once, so use a new one. "
    f"After {MAX_WRONG_TRIES} wrong tries in a row, your account is locked for a while.",
    "already made": "This form was already used. Open Send money again.",
}


def show_form(request: Request, customer_id: int, form: dict, problem: str = "") -> HTMLResponse:
    with connect(settings) as conn:
        page = {"accounts": accounts_of(conn, customer_id), "form": form, "error": PROBLEMS.get(problem)}
    return templates.TemplateResponse(request, "send_money.html", page, status_code=400 if problem else 200)


@router.get("/send-money", response_class=HTMLResponse)
def send_money_page(request: Request, customer_id: SignedIn) -> HTMLResponse:
    # The transfer gets its number now. If the form arrives twice, the number shows it's the same transfer.
    return show_form(request, customer_id, {"id": uuid4()})


@router.post("/send-money")
def send_money(
    request: Request,
    customer_id: SignedIn,
    id: Annotated[UUID, Form()],
    from_account: Annotated[str, Form()],
    to_account: Annotated[str, Form()],
    amount: Annotated[str, Form()],
    code: Annotated[str, Form()],
    note: Annotated[str, Form(max_length=60)] = "",
) -> Response:
    form = {
        "id": id,
        "from_account": printable(from_account),
        "to_account": printable(to_account).upper(),
        "amount": amount.strip(),
        "note": printable(note),
    }
    if not re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,2})?", form["amount"]) or Decimal(form["amount"]) == 0:
        return show_form(request, customer_id, form, "wrong amount")
    transfer = {**form, "amount": Decimal(form["amount"]), "made_at": datetime.now(timezone.utc)}

    with connect(settings) as conn:
        # One form at a time for each customer: a second click waits here until the first is finished.
        conn.execute("SELECT id FROM customers WHERE id = %s FOR UPDATE", (customer_id,))
        if find_transfer(conn, id, customer_id):
            result = "done"  # the same form again, perhaps a double click: just show the receipt
        elif not confirm(conn, customer_id, code):
            result = "wrong code"
        else:
            result = make_transfer(conn, customer_id, transfer)
            if result != "done":
                conn.rollback()  # no money moved, so the code can still be used
    if result != "done":
        return show_form(request, customer_id, form, result)
    return RedirectResponse(f"/transfers/{id}", status_code=303)


@router.get("/transfers/{transfer_id}", response_class=HTMLResponse)
def receipt(request: Request, transfer_id: UUID, customer_id: SignedIn) -> HTMLResponse:
    with connect(settings) as conn:
        transfer = find_transfer(conn, transfer_id, customer_id)
    if transfer is None:
        raise HTTPException(status_code=404)
    page = {"transfer": transfer, "signature_ok": signature_is_right(transfer)}
    return templates.TemplateResponse(request, "receipt.html", page)


def printable(text: str) -> str:
    """Single spaces, no hidden characters."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())
