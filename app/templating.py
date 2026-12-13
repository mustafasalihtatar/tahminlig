from datetime import timezone
from pathlib import Path
from zlib import crc32

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app import clock
from app.deps import get_csrf_token
from app.scoring import points

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")

AVATAR_COLOR_COUNT = 7  # style.css içindeki .av-0 ... .av-6


def initials(username: str) -> str:
    return username[:2].upper()


def avatar_class(username: str) -> str:
    """Kullanıcı adından türetilen sabit renk (aynı ad her zaman aynı renk)."""
    return f"av-{crc32(username.encode()) % AVATAR_COLOR_COUNT}"


def crest_text(team: str) -> str:
    """Logo yokken armada görünen kısaltma: ilk kelimenin ilk üç harfi."""
    return team.split()[0][:3].upper()


def hhmm(moment) -> str:
    return clock.to_istanbul(moment).strftime("%H:%M")


def iso_utc(moment) -> str:
    """app.js'in okuyacağı UTC zaman damgası: 2026-12-12T18:00:00Z"""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


templates.env.filters["iso_utc"] = iso_utc
templates.env.filters["initials"] = initials
templates.env.filters["avatar_class"] = avatar_class
templates.env.filters["crest_text"] = crest_text
templates.env.filters["hhmm"] = hhmm
templates.env.globals["points"] = points
templates.env.globals["remaining"] = clock.remaining


def render(request: Request, name: str, user=None, status_code: int = 200, **context):
    """Şablonu çizer; her şablona kullanıcıyı ve CSRF token'ını ekler."""
    context["user"] = user
    context["csrf_token"] = get_csrf_token(request)
    return templates.TemplateResponse(request, name, context, status_code=status_code)
