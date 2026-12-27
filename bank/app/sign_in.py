"""Signing in and out, and the guard that protects every private page."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from .db import connect
from .identity import LOCKED_FOR, MAX_WRONG_TRIES, identify
from .pages import COOKIE, settings, templates
from .tokens import LIFETIME, customer_in, make_token

router = APIRouter()

# One message for every mistake, so it doesn't reveal which part was wrong or who is a customer.
NO_MATCH = (
    "Those details don't match. "
    f"After {MAX_WRONG_TRIES} wrong tries in a row, the account is locked for {LOCKED_FOR.seconds // 60} minutes."
)


def signed_in_customer(request: Request) -> int:
    """The guard: returns the customer's number, or sends the visitor to the sign-in page."""
    customer_id = customer_in(request.cookies.get(COOKIE, ""))
    if customer_id is None:
        raise HTTPException(status_code=303, headers={"Location": "/sign-in"})
    return customer_id


# A page that asks for "customer_id: SignedIn" is private: the guard runs before it.
SignedIn = Annotated[int, Depends(signed_in_customer)]


@router.get("/sign-in", response_class=HTMLResponse)
def sign_in_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "sign_in.html")


@router.post("/sign-in")
def sign_in(
    request: Request,
    username: Annotated[str, Form()],
    password: Annotated[str, Form()],
    code: Annotated[str, Form()],
) -> Response:
    username = username.replace("\0", "").strip().lower()  # PostgreSQL refuses a zero byte
    with connect(settings) as conn:
        customer_id = identify(conn, username, password, code)
    if customer_id is None:
        page = {"username": username, "error": NO_MATCH}
        return templates.TemplateResponse(request, "sign_in.html", page, status_code=401)

    response = RedirectResponse("/accounts", status_code=303)
    response.set_cookie(
        COOKIE,
        make_token(customer_id),
        max_age=int(LIFETIME.total_seconds()),
        secure=True,  # sent only over HTTPS
        httponly=True,  # hidden from JavaScript, so a malicious script can't steal it
        samesite="strict",  # never sent along when another website links to us
    )
    return response


@router.post("/sign-out")
def sign_out() -> Response:
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
    return response
