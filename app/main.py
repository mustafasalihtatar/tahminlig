import logging
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app import admin, config
from app.db import create_tables
from app.deps import NotLoggedIn
from app.routes import router
from app.templating import BASE_DIR, render

SESSION_MAX_AGE = 14 * 24 * 60 * 60  # 14 gün

# Kendi modüllerimizin INFO loglarının (ör. kalan API kotası) görünmesi için.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()  # tablolar yoksa oluşturulur (Alembic yok)
    yield


app = FastAPI(title="tahminlig", lifespan=lifespan)

app.add_middleware(
    SessionMiddleware,
    secret_key=config.SECRET_KEY,
    max_age=SESSION_MAX_AGE,
    same_site="lax",
    https_only=config.ENV == "production",
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
app.include_router(router)
app.include_router(admin.router)


@app.exception_handler(NotLoggedIn)
def not_logged_in(request: Request, exc: NotLoggedIn):
    # Sadece GET sayfalarında "giriş sonrası buraya dön" bilgisi eklenir.
    target = "/login"
    if request.method == "GET":
        target += f"?next={quote(request.url.path)}"
    return RedirectResponse(target, status_code=303)


@app.exception_handler(StarletteHTTPException)
def http_error(request: Request, exc: StarletteHTTPException):
    return render(request, "error.html", status_code=exc.status_code, message=exc.detail)


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    # Bazı tarayıcılar <link rel="icon"> yerine doğrudan bu adresi ister.
    return RedirectResponse("/static/favicon.svg", status_code=301)


@app.api_route("/health", methods=["GET", "HEAD"])  # UptimeRobot HEAD atar
def health():
    return {"status": "ok"}
