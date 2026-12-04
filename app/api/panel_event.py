"""Routes HTTP des signalements (événements) associés à un panneau.

Un événement est une observation horodatée : COVERED, VISIBLE, EMPTY, etc.
L'historique ne modifie pas ``panels.status``. Le dernier événement est
rechargé par le repository des panneaux pour déterminer la couleur MapLibre.
"""

from fastapi import APIRouter, Depends, File, HTTPException, Path, UploadFile, status

from app.auth import get_current_user
from app.repositories.panel import get_panel
from app.repositories.panel_event import (
    add_panel_event,
    get_panel_history,
    set_event_photo,
)
from app.schemas.panel_event import PanelEventCreate, PanelEventResponse
from app.storage import (
    MAX_UPLOAD_BYTES,
    InvalidPhotoError,
    delete_photo,
    save_photo,
)


router = APIRouter(prefix="/panels/{panel_id}/events", tags=["events"])


def _ensure_panel_exists(panel_id: str) -> None:
    """Vérifie l'existence du panneau pour les routes POST et GET.

    Sans contrôle, un POST vers un ID inconnu échouerait potentiellement sur
    la clé étrangère SQL et renverrait un code 500 au lieu d'un code 404.
    Un panneau existant sans événement doit en revanche avoir un historique [].

    Note : cela ajoute une lecture SQL avant le POST/GET. À grande échelle,
    on pourra créer un ``panel_exists`` léger dans le repository.
    """
    if get_panel(panel_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Panel not found",
        )


@router.post(
    "/",
    response_model=PanelEventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Signaler un nouvel événement sur un panneau",
)
def create_panel_event(
    panel_event: PanelEventCreate,
    panel_id: str = Path(description="Identifiant du panneau concerné"),
    user: dict = Depends(get_current_user),
):
    """Crée un signalement sur un panneau existant.

    Le corps est validé par Pydantic : seuls les six ``EventType`` autorisés
    sont acceptés (sinon HTTP 422). L'horodatage est fourni par PostgreSQL.
    """
    _ensure_panel_exists(panel_id)

    event = add_panel_event(
        panel_id=panel_id,
        event_type=panel_event.event_type,
        comment=panel_event.comment,
        purpose=panel_event.purpose,
        user_id=user["id"],
    )
    return {**event, "author": user["username"]}


@router.get(
    "/",
    response_model=list[PanelEventResponse],
    summary="Lire l'historique des événements d'un panneau",
)
def read_panel_event_history(
    panel_id: str = Path(description="Identifiant du panneau concerné"),
):
    """Liste les événements du plus ancien au plus récent.

    - panneau inexistant : 404 ;
    - panneau existant sans signalement : 200 avec liste vide [] ;
    - panneau avec signalements : 200 avec les événements ordonnés.
    """
    _ensure_panel_exists(panel_id)
    return get_panel_history(panel_id)


@router.put(
    "/{event_id}/photo",
    response_model=PanelEventResponse,
    summary="Ajouter (ou remplacer) la photo d'un signalement",
)
def upload_event_photo(
    panel_id: str = Path(description="Identifiant du panneau concerné"),
    event_id: str = Path(description="Identifiant du signalement"),
    photo: UploadFile = File(description="Image (JPEG, PNG, WebP, HEIC...)"),
):
    """Envoi en ``multipart/form-data`` avec un champ ``photo``.

    L'image est réduite à 512 px, convertie en WebP et nettoyée de ses
    métadonnées (position GPS...). Par panneau, seules 2 photos sont gardées :
    celle de la dernière affiche collée et la plus récente.

    - fichier trop lourd : 413 ;
    - fichier qui n'est pas une image : 422 ;
    - panneau ou signalement inexistant : 404.

    A plain ``def`` (not ``async def``) on purpose: reading the file and
    Pillow's processing are slow, blocking work. FastAPI runs plain ``def``
    routes in a thread pool, so other requests are not blocked meanwhile.
    """
    # Read at most one byte more than allowed: enough to know it's too big,
    # without loading a huge file in memory.
    data = photo.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Photo trop lourde (max {MAX_UPLOAD_BYTES // (1024 * 1024)} Mo)",
        )

    try:
        filename = save_photo(data)
    except InvalidPhotoError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    event = set_event_photo(panel_id=panel_id, event_id=event_id, filename=filename)
    if event is None:
        delete_photo(filename)  # Nothing points to it: don't leave it behind.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found",
        )

    return event
