"""The pages for bank statements: downloading your own, and checking one that someone sent you."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response

from .accounts import accounts_of, username_of
from .audit import write_entry
from .check_seal import check_strangers_file
from .db import connect
from .pages import settings, templates
from .seal import seal
from .sign_in import SignedIn
from .statements import draw, months_with_transactions, read_statement

router = APIRouter()

RESULTS = {
    "genuine": "This is a genuine QSafe Bank statement. Nothing in it has changed since the bank signed it.",
    "changed": "Don't trust this file. Someone changed it after it was signed.",
    "not ours": "Don't trust this file. The signature in it isn't QSafe Bank's.",
    "not sealed": "Don't trust this file. It has no signature at all.",
    "unreadable": "This isn't a PDF that we can read.",
    "busy": "The bank is busy checking other files. Please try again in a moment.",
}


@router.get("/statements", response_class=HTMLResponse)
def statements_page(request: Request, customer_id: SignedIn) -> HTMLResponse:
    with connect(settings) as conn:
        page = {"accounts": accounts_of(conn, customer_id), "months": months_with_transactions(conn, customer_id)}
    return templates.TemplateResponse(request, "statements.html", page)


@router.post("/statements")
def download_statement(
    customer_id: SignedIn, account: Annotated[str, Form()], month: Annotated[date, Form()]
) -> Response:
    with connect(settings) as conn:
        statement = read_statement(conn, customer_id, account, month)
        if statement is None:
            raise HTTPException(status_code=404)
        customer = username_of(conn, customer_id)
        write_entry(conn, "statement downloaded", customer=customer, account=account, month=f"{month:%Y-%m}")
    filename = f"QSafe-Bank-{statement['account_number']}-{month:%Y-%m}.pdf"
    return Response(
        seal(draw(statement)),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/check-statement", response_class=HTMLResponse)
def check_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "check_statement.html")


@router.post("/check-statement", response_class=HTMLResponse)
def check_statement(request: Request, file: UploadFile) -> HTMLResponse:
    """Anyone may use this, even without an account. Nginx refuses files over 4 MB before they get here."""
    result, signed_at = check_strangers_file(file.file.read())
    page = {"filename": file.filename, "result": result, "message": RESULTS[result], "signed_at": signed_at}
    return templates.TemplateResponse(
        request, "check_statement.html", page, status_code=503 if result == "busy" else 200
    )
