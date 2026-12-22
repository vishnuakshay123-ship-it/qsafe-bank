"""QSafe Bank web app.

Step 1.1: one web page and a health check.
Step 1.2: the health check also asks the database, which runs in its own container.

Run the whole bank with Docker Compose, from the repository root:
    docker compose up --build -d --wait

Or run just the app on your laptop, from the bank folder. The database check
then reports "unreachable", because no database runs there:
    uvicorn app.main:app --reload
"""

from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from .config import load_settings
from .db import database_is_up

settings = load_settings()

# The HTML templates sit next to this file, so the app finds them
# whichever folder it is started from.
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

app = FastAPI(title="QSafe Bank", version="0.2.0")


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    """The front page: the first thing Sara sees."""
    # Servers keep time in UTC, so logs from different places line up.
    made_at = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    return templates.TemplateResponse(request, "home.html", {"made_at": made_at})


@app.get("/health")
def health() -> JSONResponse:
    """'Are you running, and can you reach the database?' Docker uses this check."""
    if database_is_up(settings):
        return JSONResponse({"status": "ok", "database": "ok"})
    return JSONResponse({"status": "degraded", "database": "unreachable"}, status_code=503)
