"""QSafe Bank web app.

Step 1.1: one web page and a health check, just enough to see the app run.

Start it from the bank folder:
    uvicorn app.main:app --reload
"""

from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

# The HTML templates sit next to this file, so the app finds them
# whichever folder it is started from.
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

app = FastAPI(title="QSafe Bank", version="0.1.0")


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    """The front page: the first thing Sara sees."""
    made_at = datetime.now().strftime("%H:%M:%S")
    return templates.TemplateResponse(request, "home.html", {"made_at": made_at})


@app.get("/health")
def health() -> dict[str, str]:
    """A quick 'are you running?' check. Docker and Nginx use it in later steps."""
    return {"status": "ok"}
