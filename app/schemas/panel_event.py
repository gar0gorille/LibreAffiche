"""Schémas de création et de lecture des événements d'un panneau."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, computed_field

from app.storage import photo_url


# IMPORTANT : ces valeurs sont échangées telles quelles entre l'API et le JS.
# Un événement décrit un signalement, pas le statut d'existence du panneau
# stocké dans panels.status (par exemple « EXISTS »).
# Si cette liste évolue, mettre aussi à jour les choix/couleurs du frontend.
EventType = Literal[
    "POSTER_ADDED",        # Une nouvelle affiche a été collée.
    "VISIBLE",             # L'affiche est visible.
    "PARTIALLY_COVERED",   # L'affiche est partiellement recouverte.
    "COVERED",             # L'affiche est recouverte.
    "EMPTY",               # Le panneau ne porte plus d'affiche.
    "POSTER_REMOVED",      # Un retrait d'affiche a été signalé.
]


class PanelEventCreate(BaseModel):
    """Corps envoyé à POST /panels/{panel_id}/events/.

    L'identifiant du panneau est dans l'URL ; la date et la provenance doivent
    être déterminées par le serveur et non imposées par le client.
    """

    event_type: EventType
    comment: str | None = None  # Facultatif ; une chaîne vide reste acceptée.
    # Sujet de l'affiche ("Meeting 12 mai"...), surtout utile pour POSTER_ADDED.
    purpose: str | None = None


class PanelEventResponse(BaseModel):
    """Représentation d'un événement enregistré en base de données."""

    event_id: str
    panel_id: str
    created_at: datetime
    event_type: EventType
    comment: str | None
    purpose: str | None = None
    source_id: str | None
    source: str | None
    # Username of whoever reported it; null for events before sign-in.
    author: str | None = None

    # File name in the database; exclude=True keeps it out of the JSON.
    photo: str | None = Field(default=None, exclude=True)

    @computed_field
    @property
    def photo_url(self) -> str | None:
        """What the browser needs: "/photos/<name>.webp", or null."""
        return photo_url(self.photo)
