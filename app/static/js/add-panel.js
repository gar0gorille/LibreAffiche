/**
 * "Add a panel" flow: the user taps the map, a draggable pin appears and
 * the sheet shows the creation form.
 */
import { ApiError, createPanel, fetchCommune } from "./api.js";
import { ACCESS, LEGALITY, PLACE_TYPE, optionsOf } from "./panel-status.js";
import { closeSheet, openSheet } from "./sheet.js";
import { choiceGroup, nextId, toast } from "./ui.js";

let addPanelMode = false;
let marker = null;

export function isAddPanelMode() {
    return addPanelMode;
}

/**
 * @param beforeStart  called when add mode starts (e.g. unselect a panel)
 */
export function setupAddPanel(map, maplibregl, refreshPanels, { beforeStart } = {}) {
    const button = document.getElementById("add-panel-button");
    const banner = document.getElementById("add-hint");
    const cancel = banner.querySelector(".add-hint-cancel");

    function setMode(enabled) {
        addPanelMode = enabled;
        button.setAttribute("aria-pressed", String(enabled));
        button.classList.toggle("active", enabled);
        button.querySelector(".fab-label").textContent = enabled ? "Annuler" : "Ajouter un panneau";
        banner.hidden = !enabled || Boolean(marker);
        map.getCanvas().style.cursor = enabled ? "crosshair" : "";
    }

    function stop() {
        marker?.remove();
        marker = null;
        setMode(false);
    }

    button.addEventListener("click", () => {
        if (addPanelMode) {
            closeSheet(); // Its onClose calls stop().
            stop();
        } else {
            beforeStart?.();
            closeSheet();
            setMode(true);
        }
    });
    cancel.addEventListener("click", stop);

    map.on("click", (event) => {
        if (!addPanelMode || marker) return;
        // Clicking an existing panel in add mode must not create a duplicate.
        if (map.getLayer("panels-points")
            && map.queryRenderedFeatures(event.point, { layers: ["panels-points"] }).length > 0) {
            toast("Il y a déjà un panneau ici.", "error");
            return;
        }

        const pin = document.createElement("div");
        pin.className = "new-pin";
        pin.innerHTML = '<span></span>';
        marker = new maplibregl.Marker({ element: pin, draggable: true, anchor: "bottom" })
            .setLngLat(event.lngLat)
            .addTo(map);
        banner.hidden = true;

        const form = openAddForm({ marker, refreshPanels, onDone: stop });
        map.easeTo({ center: event.lngLat, duration: 400 });
        marker.on("dragend", () => form.updateCommune());
    });
}

function openAddForm({ marker, refreshPanels, onDone }) {
    const ids = {
        address: nextId("address"),
        complement: nextId("complement"),
        capacity: nextId("capacity"),
    };

    const root = openSheet(`
        <article class="panel-sheet">
            <header class="ps-header">
                <p class="kicker">Nouveau panneau</p>
                <h2 class="display">Ajouter un lieu d'affichage</h2>
                <div class="commune-pill">
                    <span class="commune-icon" aria-hidden="true"></span>
                    <span class="commune-name">Recherche de la commune…</span>
                </div>
                <p class="hint">Fais glisser l'épingle pour ajuster la position.</p>
            </header>

            <form class="add-form stack" novalidate>
                <div class="field">
                    <label for="${ids.address}">Adresse</label>
                    <input id="${ids.address}" name="address" type="text" maxlength="500"
                           placeholder="Ex. 12 rue de Lille" autocomplete="off" required>
                </div>
                <div class="field">
                    <label for="${ids.complement}">Précision <span class="optional">facultatif</span></label>
                    <input id="${ids.complement}" name="address_complement" type="text" maxlength="500"
                           placeholder="Ex. mur à gauche de la mairie">
                </div>

                ${choiceGroup({ name: "place_type", legend: "Type de support", options: optionsOf(PLACE_TYPE), selected: "PANEL", compact: true })}
                ${choiceGroup({ name: "legality", legend: "Légalité", options: optionsOf(LEGALITY), selected: "UNKNOWN", compact: true })}
                ${choiceGroup({ name: "access", legend: "Accès", options: optionsOf(ACCESS), selected: "UNKNOWN", compact: true })}

                <div class="field">
                    <label for="${ids.capacity}">Nombre d'affiches possibles <span class="optional">facultatif</span></label>
                    <input id="${ids.capacity}" name="poster_capacity" type="number" min="1" step="1"
                           inputmode="numeric" placeholder="Ex. 4">
                </div>


                <p class="form-error" role="alert"></p>
                <button class="btn btn-primary" type="submit" disabled>Ajouter le panneau</button>
            </form>
        </article>`, { label: "Ajouter un panneau", onClose: onDone });

    const form = root.querySelector(".add-form");
    const submit = form.querySelector('button[type="submit"]');
    const error = form.querySelector(".form-error");
    const communeName = root.querySelector(".commune-name");
    let communeRequest = 0;

    async function updateCommune() {
        const request = ++communeRequest;
        const { lng, lat } = marker.getLngLat();
        submit.disabled = true;
        communeName.textContent = "Recherche de la commune…";
        try {
            const commune = await fetchCommune(lng, lat);
            if (request !== communeRequest || !root.isConnected) return;
            if (commune) {
                communeName.textContent = `${commune.commune_name} · ${commune.commune_code}`;
                submit.disabled = false;
            } else {
                communeName.textContent = "Aucune commune connue à cet endroit";
            }
        } catch (failure) {
            console.error("[add-panel] Commune introuvable", failure);
            if (request === communeRequest) communeName.textContent = "Service de localisation indisponible";
        }
    }



    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (submit.disabled) return;
        error.textContent = "";

        const address = form.elements.address.value.trim();
        if (!address) {
            error.textContent = "L'adresse est obligatoire.";
            form.elements.address.focus();
            return;
        }
        const capacityText = form.elements.poster_capacity.value.trim();
        const capacity = capacityText === "" ? null : Number(capacityText);
        if (capacity !== null && (!Number.isInteger(capacity) || capacity < 1)) {
            error.textContent = "Le nombre d'affiches doit être un entier positif.";
            return;
        }

        const { lng, lat } = marker.getLngLat();
        submit.disabled = true;
        submit.textContent = "Ajout en cours…";
        try {
            await createPanel({
                longitude: lng,
                latitude: lat,
                address,
                address_complement: form.elements.address_complement.value.trim() || null,
                poster_capacity: capacity,
                place_type: form.elements.place_type.value,
                legality: form.elements.legality.value,
                access: form.elements.access.value,
            });
        } catch (failure) {
            console.error("[add-panel] Création refusée", failure);
            error.textContent = failure instanceof ApiError && failure.status === 409
                ? "Un panneau existe déjà à moins de 5 mètres."
                : failure instanceof ApiError && failure.status === 422
                    ? `Données invalides : ${failure.message}`
                    : "Impossible d'ajouter ce panneau. Réessaie.";
            submit.disabled = false;
            submit.textContent = "Ajouter le panneau";
            return;
        }

        // Created: close even if the following refresh fails.
        toast(`Panneau ajouté : ${address}`);
        closeSheet();
        refreshPanels().catch((failure) => {
            console.warn("[add-panel] Panneau enregistré mais carte non actualisée", failure);
        });
    });

    void updateCommune();
    // Desktop only: on a phone, focusing would pop the keyboard over the map.
    if (window.matchMedia("(min-width: 720px)").matches) {
        setTimeout(() => form.elements.address.focus({ preventScroll: true }), 350);
    }
    return { updateCommune };
}
