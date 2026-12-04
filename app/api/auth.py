"""Sign in, sign up with an invitation code, sign out."""

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.auth import get_current_user, sign_in, sign_out
from app.repositories.user import (
    InvalidInvitationError,
    UsernameTakenError,
    get_user_for_login,
    register_with_invitation,
)
from app.schemas.user import LoginRequest, RegisterRequest, UserResponse
from app.security import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=UserResponse, summary="Se connecter")
def login(credentials: LoginRequest, request: Request):
    user = get_user_for_login(credentials.username.strip())

    # Always verify (even for an unknown user, see verify_password), and
    # always the same message: an attacker can't learn which usernames exist.
    password_ok = verify_password(
        credentials.password,
        user["password_hash"] if user else None,
    )
    if not password_ok or not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiant ou mot de passe incorrect",
        )

    sign_in(request, user)
    return user


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un compte avec un code d'invitation",
)
def register(data: RegisterRequest, request: Request):
    try:
        user = register_with_invitation(
            code=data.code,
            username=data.username,
            password_hash=hash_password(data.password),
        )
    except InvalidInvitationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Code d'invitation invalide, déjà utilisé ou expiré",
        ) from exc
    except UsernameTakenError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce nom d'utilisateur est déjà pris",
        ) from exc

    sign_in(request, user)  # Signed in right away after signing up.
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Se déconnecter")
def logout(request: Request):
    sign_out(request)


@router.get("/me", response_model=UserResponse, summary="Utilisateur connecté")
def me(user: dict = Depends(get_current_user)):
    return user
