"""Team management, for admins only.

`dependencies=[Depends(require_admin)]` on the router protects every route
below at once: a member gets 403, someone signed out gets 401.
"""

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.auth import require_admin
from app.enums import UserRole
from app.repositories.user import (
    count_active_admins,
    create_invitation,
    get_user,
    list_pending_invitations,
    list_users,
    update_user,
)
from app.schemas.user import InvitationResponse, UserResponse, UserUpdate

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


@router.post(
    "/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un code d'invitation (usage unique, 7 jours)",
)
def new_invitation(admin: dict = Depends(require_admin)):
    invitation = create_invitation(created_by=admin["id"])
    return {**invitation, "created_by": admin["username"]}


@router.get(
    "/invitations",
    response_model=list[InvitationResponse],
    summary="Codes encore utilisables",
)
def pending_invitations():
    return list_pending_invitations()


@router.get("/users", response_model=list[UserResponse], summary="Membres de l'équipe")
def team():
    return list_users()


@router.patch(
    "/users/{user_id}",
    response_model=UserResponse,
    summary="Changer le rôle ou désactiver un compte",
)
def edit_user(
    changes: UserUpdate,
    user_id: str = Path(description="Identifiant du compte"),
    admin: dict = Depends(require_admin),
):
    fields = changes.model_dump(exclude_unset=True, mode="json")
    target = get_user(user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # Never lock the team out: the last active admin can't be demoted or
    # deactivated. (You can't remove your own rights by mistake either.)
    loses_admin = target["role"] == UserRole.ADMIN and target["is_active"] and (
        fields.get("role") == UserRole.MEMBER or fields.get("is_active") is False
    )
    if loses_admin and count_active_admins() <= 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Il doit rester au moins un administrateur actif",
        )
    if target["id"] == admin["id"] and fields.get("is_active") is False:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tu ne peux pas désactiver ton propre compte",
        )

    return update_user(user_id, fields)
