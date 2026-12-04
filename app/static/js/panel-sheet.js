/**
 * Panel details in the sheet: place description, current poster state,
 * recent reports, and the two forms (report a poster / edit the place).
 */
import { ApiError, fetchCommune, updatePanel } from "./api.js";
import { createPanelEvent, fetchPanelEvents } from "./panel-events.js";
import {
    ACCESS,
    LEGALITY,
    PLACE_STATUS,
    PLACE_TYPE,
    POSTER_STATES,
    getPosterState,
    labelOf,
    optionsOf,
} from "./panel-status.js";
import { openSheet } from "./sheet.js";
import {
    choiceGroup,
    escapeHtml,
    formatDate,
    nextId,
    relativeTime,
    toast,
} from "./ui.js";

const PLACE_FIELDS = ["status", "place_type", "legality", "access"];
const RECENT_COUNT = 3;

/**
 * @param feature          MapLibre feature of the clicked panel
 * @param refreshPanels    reloads the GeoJSON of the map
 * @param applyOptimistic  (id, {key: value}) colours the dot immediately
 * @param onClose          called when the sheet closes
 */
export function openPanelSheet({ feature, refreshPanels, applyOptimistic, onClose }) {
    const props = feature?.properties ?? {};
    if (!props.id || !Array.isArray(feature?.geometry?.coordinates)) {
        console.error("[panel-sheet] Panneau sans identifiant ou coordonnées", feature);
        return;
    }
    const [longitude, latitude] = feature.geometry.coordinates;

    // Local copy of the panel, updated after each successful PATCH.
    const panel = {
        id: props.id,
        address: props.address ?? null,
        address_complement: props.address_complement ?? null,
        poster_capacity: props.poster_capacity ?? null,
        status: props.status ?? "UNKNOWN",
        place_type: props.place_type ?? "PANEL",
        legality: props.legality ?? "UNKNOWN",
        access: props.access ?? "UNKNOWN",
        latest_event_type: props.latest_event_type ?? null,
        latest_event_created_at: props.latest_event_created_at ?? null,
        commune_code: props.commune_code ?? "",
    };
    let events = null; // null while loading
    let showAllHistory = false;
    let closed = false;
    let historySequence = 0;

    const root = openSheet(renderLayout(panel), {
        label: `Panneau ${panel.address ?? ""}`,
        onClose: () => {
            closed = true;
            onClose?.();
        },
    });

    const el = {
        kicker: root.querySelector(".ps-kicker-type"),
        commune: root.querySelector(".ps-commune"),
        alert: root.querySelector(".ps-alert"),
        facts: root.querySelector(".ps-facts"),
        poster: root.querySelector(".ps-poster"),
        history: root.querySelector(".ps-history"),
        eventForm: root.querySelector(".event-form"),
        placeForm: root.querySelector(".place-form"),
    };

    function renderPlace() {
        el.kicker.textContent = labelOf(PLACE_TYPE, panel.place_type);
        el.facts.innerHTML = renderFacts(panel);
        const alert = placeAlert(panel.status);
        el.alert.hidden = !alert;
        el.alert.textContent = alert ?? "";
        el.alert.dataset.tone = PLACE_STATUS[panel.status]?.tone ?? "neutral";
    }

    function renderEvents() {
        el.poster.innerHTML = renderPoster(panel, events);
        el.history.innerHTML = renderHistory(events, showAllHistory);
    }

    async function loadHistory() {
        // Several loads can overlap (opening + after a POST): keep the latest.
        const sequence = ++historySequence;
        try {
            const result = await fetchPanelEvents(panel.id);
            if (closed || sequence !== historySequence) return;
            events = Array.isArray(result) ? result : [];
            renderEvents();
        } catch (error) {
            console.error("[panel-sheet] Historique non disponible", error);
            if (closed || sequence !== historySequence) return;
            el.history.innerHTML = '<p class="muted">Impossible de charger l\'historique.</p>';
        }
    }

    renderPlace();
    renderEvents();
    void loadHistory();

    fetchCommune(longitude, latitude)
        .then((commune) => {
            if (!closed && commune) el.commune.textContent = commune.commune_name;
        })
        .catch(() => { /* Keep the INSEE code already displayed. */ });

    /* ---------------- Tabs ---------------- */
    root.querySelectorAll('[role="tab"]').forEach((tab) => {
        tab.addEventListener("click", () => {
            root.querySelectorAll('[role="tab"]').forEach((other) => {
                const selected = other === tab;
                other.setAttribute("aria-selected", String(selected));
                root.querySelector(`#${other.getAttribute("aria-controls")}`).hidden = !selected;
            });
        });
    });

    el.history.addEventListener("click", (event) => {
        if (!event.target.closest(".toggle-history")) return;
        showAllHistory = !showAllHistory;
        el.history.innerHTML = renderHistory(events, showAllHistory);
    });

    /* ---------------- Report a poster (POST event) ---------------- */
    const purposeField = el.eventForm.querySelector(".purpose-field");
    el.eventForm.addEventListener("change", (event) => {
        if (event.target.name === "event_type") {
            purposeField.hidden = event.target.value !== "POSTER_ADDED";
        }
    });

    el.eventForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const form = el.eventForm;
        const error = form.querySelector(".form-error");
        const button = form.querySelector('button[type="submit"]');
        const eventType = form.elements.event_type.value;

        if (!Object.hasOwn(POSTER_STATES, eventType)) {
            error.textContent = "Choisis l'état de l'affichage.";
            return;
        }
        error.textContent = "";
        setBusy(button, true, "Envoi…");

        try {
            await createPanelEvent(panel.id, {
                event_type: eventType,
                comment: form.elements.comment.value.trim() || null,
                purpose: eventType === "POSTER_ADDED"
                    ? form.elements.purpose.value.trim() || null
                    : null,
            });
        } catch (failure) {
            console.error("[panel-sheet] Signalement refusé", failure);
            if (!closed) {
                error.textContent = failure.message || "Impossible d'enregistrer le signalement.";
                setBusy(button, false);
            }
            return;
        }

        // Saved: colour the dot now, then reconcile with the server.
        applyOptimistic(panel.id, { latest_event_type: eventType });
        toast("Signalement enregistré, merci !");
        if (!closed) {
            panel.latest_event_type = eventType;
            panel.latest_event_created_at = new Date().toISOString();
            form.reset();
            purposeField.hidden = true;
            setBusy(button, false);
        }
        refreshPanels().catch((failure) => {
            console.warn("[panel-sheet] Carte non rafraîchie", failure);
        });
        await loadHistory();
    });

    /* ---------------- Edit the place (PATCH) ---------------- */
    el.placeForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const form = el.placeForm;
        const error = form.querySelector(".form-error");
        const button = form.querySelector('button[type="submit"]');
        error.textContent = "";

        // Build the PATCH body with the changed fields only.
        const changes = {};
        for (const field of PLACE_FIELDS) {
            const value = form.elements[field].value;
            if (value && value !== panel[field]) changes[field] = value;
        }
        const capacityText = form.elements.poster_capacity.value.trim();
        const capacity = capacityText === "" ? null : Number(capacityText);
        if (capacity !== null && (!Number.isInteger(capacity) || capacity < 1)) {
            error.textContent = "Le nombre d'affiches doit être un entier positif.";
            return;
        }
        if (capacity !== panel.poster_capacity) changes.poster_capacity = capacity;

        if (Object.keys(changes).length === 0) {
            error.textContent = "Aucune modification à enregistrer.";
            return;
        }

        setBusy(button, true, "Enregistrement…");
        let updated;
        try {
            updated = await updatePanel(panel.id, changes);
        } catch (failure) {
            console.error("[panel-sheet] Modification refusée", failure);
            if (!closed) {
                error.textContent = failure instanceof ApiError && failure.status === 404
                    ? "Ce panneau n'existe plus."
                    : failure.message || "Impossible d'enregistrer les modifications.";
                setBusy(button, false);
            }
            return;
        }

        for (const field of [...PLACE_FIELDS, "poster_capacity"]) panel[field] = updated[field];
        applyOptimistic(panel.id, { status: panel.status });
        toast("Lieu mis à jour");
        if (!closed) {
            renderPlace();
            setBusy(button, false);
        }
        refreshPanels().catch((failure) => {
            console.warn("[panel-sheet] Carte non rafraîchie", failure);
        });
    });
}

/* ================================================================
 * Rendering (pure functions: data in, HTML string out)
 * ================================================================ */

function renderLayout(panel) {
    const eventTab = nextId("tab-event");
    const placeTab = nextId("tab-place");
    const capacityId = nextId("capacity");
    const purposeId = nextId("purpose");
    const commentId = nextId("comment");

    return `
        <article class="panel-sheet">
            <header class="ps-header">
                <p class="kicker">
                    <span class="ps-kicker-type"></span>
                    <span aria-hidden="true">·</span>
                    <span class="ps-commune">${escapeHtml(panel.commune_code)}</span>
                </p>
                <h2 class="display">${escapeHtml(panel.address || "Adresse inconnue")}</h2>
                ${panel.address_complement
                    ? `<p class="ps-complement">${escapeHtml(panel.address_complement)}</p>`
                    : ""}
            </header>

            <p class="ps-alert" role="status" hidden></p>
            <div class="ps-facts"></div>

            <section class="ps-section">
                <h3 class="section-title">Affichage</h3>
                <div class="ps-poster"></div>
            </section>

            <section class="ps-section">
                <h3 class="section-title">Derniers signalements</h3>
                <div class="ps-history" aria-live="polite"></div>
            </section>

            <section class="ps-section ps-actions">
                <div class="tabs" role="tablist">
                    <button type="button" role="tab" aria-selected="true"
                            aria-controls="${eventTab}">Signaler l'affichage</button>
                    <button type="button" role="tab" aria-selected="false"
                            aria-controls="${placeTab}">Modifier le lieu</button>
                </div>

                <form class="event-form stack" id="${eventTab}" role="tabpanel" novalidate>
                    ${choiceGroup({
                        name: "event_type",
                        legend: "Qu'est-ce que tu vois ?",
                        options: optionsOf(POSTER_STATES),
                        required: true,
                    })}
                    <div class="field purpose-field" hidden>
                        <label for="${purposeId}">Sujet de l'affiche</label>
                        <input id="${purposeId}" name="purpose" type="text" maxlength="200"
                               placeholder="Ex. Meeting du 12 mai, programme…">
                    </div>
                    <div class="field">
                        <label for="${commentId}">Commentaire <span class="optional">facultatif</span></label>
                        <textarea id="${commentId}" name="comment" rows="2"
                                  placeholder="Une précision utile…"></textarea>
                    </div>
                    <p class="form-error" role="alert"></p>
                    <button class="btn btn-primary" type="submit">Envoyer le signalement</button>
                </form>

                <form class="place-form stack" id="${placeTab}" role="tabpanel" hidden novalidate>
                    ${choiceGroup({ name: "status", legend: "Le lieu", options: optionsOf(PLACE_STATUS), selected: panel.status, compact: true })}
                    ${choiceGroup({ name: "place_type", legend: "Type de support", options: optionsOf(PLACE_TYPE), selected: panel.place_type, compact: true })}
                    ${choiceGroup({ name: "legality", legend: "Légalité", options: optionsOf(LEGALITY), selected: panel.legality, compact: true })}
                    ${choiceGroup({ name: "access", legend: "Accès", options: optionsOf(ACCESS), selected: panel.access, compact: true })}
                    <div class="field">
                        <label for="${capacityId}">Nombre d'affiches possibles</label>
                        <input id="${capacityId}" name="poster_capacity" type="number" min="1" step="1"
                               inputmode="numeric" value="${panel.poster_capacity ?? ""}" placeholder="Ex. 4">
                    </div>
                    <p class="form-error" role="alert"></p>
                    <button class="btn btn-primary" type="submit">Enregistrer</button>
                </form>
            </section>
        </article>`;
}

function renderFacts(panel) {
    const fact = (label, value, tone = "neutral") => `
        <div class="fact" data-tone="${tone}">
            <span>${escapeHtml(label)}</span>
            <strong>${escapeHtml(value)}</strong>
        </div>`;

    const capacity = panel.poster_capacity
        ? `${panel.poster_capacity} affiche${panel.poster_capacity > 1 ? "s" : ""}`
        : "—";

    return [
        fact("Lieu", labelOf(PLACE_STATUS, panel.status), PLACE_STATUS[panel.status]?.tone),
        fact("Légalité", labelOf(LEGALITY, panel.legality), LEGALITY[panel.legality]?.tone),
        fact("Accès", labelOf(ACCESS, panel.access), ACCESS[panel.access]?.tone),
        fact("Capacité", capacity),
    ].join("");
}

function placeAlert(status) {
    if (status === "GONE") return "Ce lieu a été signalé comme disparu.";
    if (status === "INACCESSIBLE") return "Ce lieu est signalé comme inaccessible.";
    return null;
}

function renderPoster(panel, events) {
    const latest = events?.length ? events.at(-1) : null;
    const type = latest?.event_type ?? panel.latest_event_type;
    const date = latest?.created_at ?? panel.latest_event_created_at;
    const state = getPosterState(type);

    const lastPoster = events?.findLast((event) => event.event_type === "POSTER_ADDED");
    let posterInfo = "";
    if (lastPoster) {
        posterInfo = `
            <div class="last-poster">
                <span class="eyebrow">Dernière affiche collée</span>
                <strong>${escapeHtml(lastPoster.purpose || "Sujet non précisé")}</strong>
                <small>${escapeHtml(formatDate(lastPoster.created_at))}</small>
            </div>`;
    } else if (events) {
        posterInfo = '<div class="last-poster empty">Aucune affiche collée signalée ici.</div>';
    }

    return `
        <div class="poster-card" style="--state-color:${state.color}">
            <span class="poster-swatch" aria-hidden="true"></span>
            <div>
                <span class="eyebrow">État actuel</span>
                <strong class="display">${escapeHtml(state.label)}</strong>
                <small>${date
                    ? `${escapeHtml(relativeTime(date))} · ${escapeHtml(formatDate(date))}`
                    : "Sois le premier à signaler l'état de ce panneau."}</small>
            </div>
        </div>
        ${posterInfo}`;
}

function renderHistory(events, showAll) {
    if (events === null) {
        return '<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton short"></div>';
    }
    if (events.length === 0) {
        return '<p class="muted">Aucun signalement pour le moment.</p>';
    }

    const recent = [...events].reverse(); // API order is oldest first.
    const shown = showAll ? recent : recent.slice(0, RECENT_COUNT);
    const items = shown.map((event) => {
        const state = getPosterState(event.event_type);
        return `
            <li class="timeline-item" style="--state-color:${state.color}">
                <span class="timeline-dot" aria-hidden="true"></span>
                <div class="timeline-body">
                    <div class="timeline-top">
                        <strong>${escapeHtml(state.label)}</strong>
                        <time datetime="${escapeHtml(event.created_at)}"
                              title="${escapeHtml(formatDate(event.created_at))}">
                            ${escapeHtml(relativeTime(event.created_at))}
                        </time>
                    </div>
                    ${event.purpose ? `<p class="purpose">${escapeHtml(event.purpose)}</p>` : ""}
                    ${event.comment ? `<p>${escapeHtml(event.comment)}</p>` : ""}
                </div>
            </li>`;
    }).join("");

    const toggle = recent.length > RECENT_COUNT
        ? `<button type="button" class="link-button toggle-history">
               ${showAll ? "Réduire" : `Voir tout l'historique (${recent.length})`}
           </button>`
        : "";

    return `<ol class="timeline">${items}</ol>${toggle}`;
}

function setBusy(button, busy, label) {
    if (busy) {
        button.dataset.label = button.textContent;
        button.textContent = label;
        button.disabled = true;
    } else {
        button.textContent = button.dataset.label ?? button.textContent;
        button.disabled = false;
    }
}
