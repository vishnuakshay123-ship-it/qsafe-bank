"""What every page needs: the settings, the HTML templates and the login cookie's name."""

from decimal import Decimal
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from .config import load_settings
from .tokens import customer_in

settings = load_settings()

# Browsers accept a name starting with __Host- only over HTTPS and only from this exact website.
COOKIE = "__Host-session"


def money(amount: Decimal, sign: bool = False) -> str:
    """1234.5 becomes "1,234.50". With sign=True, money in gets a plus: "+1,234.50"."""
    text = f"{amount:+,.2f}" if sign else f"{amount:,.2f}"
    return text.replace("-", "\N{MINUS SIGN}")


def menu(request: Request) -> dict[str, bool]:
    """Tells every page whether to show "Sign in" or "Sign out"."""
    return {"signed_in": customer_in(request.cookies.get(COOKIE, "")) is not None}


templates = Jinja2Templates(directory=Path(__file__).parent / "templates", context_processors=[menu])
templates.env.filters["money"] = money
