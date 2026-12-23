"""QSafe Bank web app.

Run the whole bank with Docker Compose, from the repository root:
    docker compose up --build -d --wait
Then visit https://qsafe.localhost
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .accounts import accounts_of, find_customer, latest_transactions
from .config import load_settings
from .db import connect, database_is_up

HERE = Path(__file__).parent

settings = load_settings()
app = FastAPI(title="QSafe Bank", version="0.4.0")
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")


def money(amount: Decimal, sign: bool = False) -> str:
    """1234.5 becomes "1,234.50". With sign=True, money in gets a plus: "+1,234.50"."""
    text = f"{amount:+,.2f}" if sign else f"{amount:,.2f}"
    return text.replace("-", "\N{MINUS SIGN}")


templates.env.filters["money"] = money


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    """The front page: the first thing Sara sees."""
    # Servers keep time in UTC, so logs from different places line up.
    made_at = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    return templates.TemplateResponse(request, "home.html", {"made_at": made_at})


@app.get("/accounts", response_class=HTMLResponse)
def accounts(request: Request) -> HTMLResponse:
    """Sara's accounts. Until Step 1.5 adds sign-in, every visitor sees them."""
    with connect(settings) as conn:
        customer = find_customer(conn, "sara")
        page = {
            "customer": customer,
            "accounts": accounts_of(conn, customer["id"]),
            "transactions": latest_transactions(conn, customer["id"]),
        }
    return templates.TemplateResponse(request, "accounts.html", page)


@app.get("/health")
def health() -> JSONResponse:
    """'Are you running, and can you reach the database?' Docker uses this check."""
    if database_is_up(settings):
        return JSONResponse({"status": "ok", "database": "ok"})
    return JSONResponse({"status": "degraded", "database": "unreachable"}, status_code=503)
