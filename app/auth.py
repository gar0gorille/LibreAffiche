"""Who is making this request? FastAPI dependencies for the routes.

The session is a signed cookie (Starlette's SessionMiddleware, set up in
app/main.py) containing only {"user_id": "..."}. On every request we load
that user from the database: a deactivated account is refused immediately,
even if its cookie is still valid.

Usage in a route:   user: dict = Depends(get_current_user)
or for a router:    include_router(router, dependencies=[Depends(get_current_user)])
"""

from fastapi import Depends, HTTPException, Request, status

from app.enums import UserRole
from app.repositories.user import get_user

SESSION_KEY = "user_id"


def get_optional_user(request: Request) -> dict | None:
    """The signed-in user, or None. For pages that redirect instead of 401."""
    user_id = request.session.get(SESSION_KEY)
    if not user_id:
        return None
    user = get_user(user_id)
    if user is None or not user["is_active"]:
        request.session.clear()  # Deleted or deactivated: end the session.
        return None
    return user


def get_current_user(user: dict | None = Depends(get_optional_user)) -> dict:
    """The signed-in user, or HTTP 401 (the frontend then shows the login)."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not signed in",
        )
    return user


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """Signed in AND admin, or HTTP 403 (forbidden)."""
    if user["role"] != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin only",
        )
    return user


def sign_in(request: Request, user: dict) -> None:
    # clear() first: a fresh session on every sign-in, so a session id
    # planted before sign-in can't be reused ("session fixation").
    request.session.clear()
    request.session[SESSION_KEY] = user["id"]


def sign_out(request: Request) -> None:
    request.session.clear()
