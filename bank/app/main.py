"""QSafe Bank web app.

Run the whole bank with Docker Compose, from the repository root:
    docker compose up --build -d --wait
Then visit https://qsafe.localhost
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import send_money, sign_in
from .accounts import accounts_of, customer_name, latest_transactions
from .db import connect, database_is_up
from .pages import settings, templates

app = FastAPI(title="QSafe Bank", version="0.6.0")
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.include_router(sign_in.router)
app.include_router(send_money.router)


@app.middleware("http")
async def tell_browsers_what_to_keep(request: Request, call_next):
    """Pages are never kept: after signing out, the Back button must not bring back the balances.

    The stylesheet may be kept, but the browser has to ask each time if it's still the newest one.
    Otherwise, after an upgrade, it could show the new pages in the old style.
    """
    response = await call_next(request)
    is_static = request.url.path.startswith("/static/")
    response.headers["Cache-Control"] = "no-cache" if is_static else "no-store"  # "no-cache" means "ask first"
    return response


@app.middleware("http")
async def accept_only_our_own_forms(request: Request, call_next):
    """A form on another website must not be able to act for a customer who is signed in here.

    Browsers say where each request comes from, and a web page can't fake that header.
    """
    if request.method == "POST" and request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        return PlainTextResponse("This form didn't come from QSafe Bank.", status_code=403)
    return await call_next(request)


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    """The front page: the first thing Sara sees."""
    # Servers keep time in UTC, so logs from different places line up.
    made_at = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    return templates.TemplateResponse(request, "home.html", {"made_at": made_at})


@app.get("/accounts", response_class=HTMLResponse)
def accounts(
    request: Request, customer_id: Annotated[int, Depends(sign_in.signed_in_customer)]
) -> HTMLResponse:
    """The signed-in customer's own accounts. The guard turns everyone else away."""
    with connect(settings) as conn:
        page = {
            "customer_name": customer_name(conn, customer_id),
            "accounts": accounts_of(conn, customer_id),
            "transactions": latest_transactions(conn, customer_id),
        }
    return templates.TemplateResponse(request, "accounts.html", page)


@app.get("/health")
def health() -> JSONResponse:
    """'Are you running, and can you reach the database?' Docker uses this check."""
    if database_is_up(settings):
        return JSONResponse({"status": "ok", "database": "ok"})
    return JSONResponse({"status": "degraded", "database": "unreachable"}, status_code=503)
