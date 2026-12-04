/**
 * Historique d'un panneau : correspond aux routes du router FastAPI :
 *   GET  /panels/{panel_id}/events/
 *   POST /panels/{panel_id}/events/
 *
 * Ne jamais utiliser l'ancien endpoint /panel-events/?panel_id=...
 */
import { requestJson } from "./api.js";

function eventsUrl(panelId) {
    // encodeURIComponent sécurise l'identifiant dans le chemin de l'URL.
    return `/panels/${encodeURIComponent(String(panelId))}/events/`;
}

export function fetchPanelEvents(panelId) {
    return requestJson(eventsUrl(panelId));
}

export function createPanelEvent(panelId, panelEvent) {
    // Forme attendue par PanelEventCreate : { event_type, comment? }.
    return requestJson(eventsUrl(panelId), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(panelEvent),
    });
}

/**
 * PUT /panels/{id}/events/{event_id}/photo, as multipart/form-data.
 * No Content-Type header: the browser sets it, with the multipart boundary.
 */
export function uploadEventPhoto(panelId, eventId, photo, filename = "photo.jpg") {
    const body = new FormData();
    body.append("photo", photo, filename);
    return requestJson(
        `${eventsUrl(panelId)}${encodeURIComponent(String(eventId))}/photo`,
        { method: "PUT", body },
    );
}
