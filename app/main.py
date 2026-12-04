import os
from datetime import timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.commune import router as commune_router
from app.api.panel import router as panel_router
from app.api.panel_event import router as panel_event_router
from app.auth import get_current_user, get_optional_user
from app.security import get_session_secret
from app.storage import PHOTO_DIR, PHOTO_URL_PREFIX


BASE_DIR = Path(__file__).resolve().parent

SESSION_DURATION = timedelta(days=30)


app = FastAPI(
    title="LibreAffiche API",
    version="0.1.0",
)

# Signed session cookie (see app/auth.py).
app.add_middleware(
    SessionMiddleware,
    secret_key=get_session_secret(),
    session_cookie="libreaffiche_session",
    max_age=int(SESSION_DURATION.total_seconds()),
    # Not sent with requests started from other websites (CSRF protection).
    same_site="lax",
    # Only sent over HTTPS. Must be on in production; off for http://localhost.
    https_only=os.getenv("COOKIE_SECURE", "false").lower() == "true",
)


# API. Everything except /auth requires a signed-in user: one dependency
# per router instead of one check in every route.
signed_in = [Depends(get_current_user)]
app.include_router(auth_router)
app.include_router(admin_router)  # Has its own, stricter check (admin).
app.include_router(panel_router, dependencies=signed_in)
app.include_router(panel_event_router, dependencies=signed_in)
app.include_router(commune_router, dependencies=signed_in)


# Static files (JS, CSS): public, they contain no data.
app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static",
)


# Photos are data: served by a route that checks the session, not by a
# public static mount.
PHOTO_DIR.mkdir(parents=True, exist_ok=True)


@app.get(f"{PHOTO_URL_PREFIX}/{{filename}}", include_in_schema=False)
def photo_file(filename: str, user: dict = Depends(get_current_user)):
    # Only plain "<uuid>.webp" names: no "../" tricks to read other files.
    if Path(filename).name != filename or not filename.endswith(".webp"):
        raise HTTPException(status_code=404)
    path = PHOTO_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404)
    # A photo never changes (new photo = new name): the browser may keep it.
    return FileResponse(path, media_type="image/webp",
                        headers={"Cache-Control": "private, max-age=604800"})


# HTML pages
templates = Jinja2Templates(
    directory=BASE_DIR / "templates"
)


@app.get("/", response_class=HTMLResponse)
def map_page(request: Request, user: dict | None = Depends(get_optional_user)):
    if user is None:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="map.html",
        context={"user": user},
    )


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: dict | None = Depends(get_optional_user)):
    if user is not None:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request=request, name="login.html")


@app.get("/register", response_class=HTMLResponse)
def register_page(
    request: Request,
    code: str = "",
    user: dict | None = Depends(get_optional_user),
):
    if user is not None:
        return RedirectResponse("/", status_code=303)
    # The code from the invitation link pre-fills the form.
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={"code": code},
    )
