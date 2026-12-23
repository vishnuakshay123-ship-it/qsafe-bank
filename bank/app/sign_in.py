"""Signing in and out, and the guard that protects every private page."""

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from .db import connect
from .pages import COOKIE, settings, templates
from .passwords import password_is_right
from .tokens import LIFETIME, customer_in, make_token

router = APIRouter()


def signed_in_customer(request: Request) -> int:
    """The guard: returns the customer's number, or sends the visitor to the sign-in page."""
    customer_id = customer_in(request.cookies.get(COOKIE, ""))
    if customer_id is None:
        raise HTTPException(status_code=303, headers={"Location": "/sign-in"})
    return customer_id


@router.get("/sign-in", response_class=HTMLResponse)
def sign_in_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "sign_in.html")


@router.post("/sign-in")
def sign_in(
    request: Request, username: Annotated[str, Form()], password: Annotated[str, Form()]
) -> Response:
    username = username.replace("\0", "").strip().lower()  # PostgreSQL refuses a zero byte
    with connect(settings) as conn:
        customer = conn.execute(
            "SELECT id, password_hash FROM customers WHERE username = %s", (username,)
        ).fetchone()
    if not password_is_right(password, customer["password_hash"] if customer else None):
        # One message for both mistakes, so it doesn't reveal which usernames exist.
        page = {"username": username, "error": "That username and password don't match."}
        return templates.TemplateResponse(request, "sign_in.html", page, status_code=401)

    response = RedirectResponse("/accounts", status_code=303)
    response.set_cookie(
        COOKIE,
        make_token(customer["id"]),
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
