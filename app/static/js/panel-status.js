/**
 * Labels and colours of every value exchanged with the API.
 *
 * Keys must match the backend exactly:
 *   - POSTER_STATES  <-> app/schemas/panel_event.py  EventType
 *   - PLACE_*        <-> app/enums.py
 */

export const COLORS = Object.freeze({
    violet: "#4C0297",
    purple: "#7F13B2",
    red: "#D1271C",
    orange: "#EA610B",
    yellow: "#FFD400",
    ink: "#212320",
    unknown: "#9C93AD",
    gone: "#BDB8AE",
});

/** State of the posters (latest event). Drives the colour of the dots. */
export const POSTER_STATES = Object.freeze({
    POSTER_ADDED:      { label: "Affiche collée",           short: "Collée",      color: COLORS.violet },
    VISIBLE:           { label: "Affiche visible",          short: "Visible",     color: COLORS.purple },
    PARTIALLY_COVERED: { label: "Partiellement recouverte", short: "En partie",   color: COLORS.orange },
    COVERED:           { label: "Recouverte",               short: "Recouverte",  color: COLORS.red },
    EMPTY:             { label: "Panneau vide",             short: "Vide",        color: COLORS.yellow },
    POSTER_REMOVED:    { label: "Affiche arrachée",         short: "Arrachée",    color: COLORS.ink },
});

export const UNKNOWN_POSTER_STATE = Object.freeze({
    label: "Pas encore de signalement",
    short: "Inconnu",
    color: COLORS.unknown,
});

export function getPosterState(eventType) {
    return Object.hasOwn(POSTER_STATES, eventType) ? POSTER_STATES[eventType] : UNKNOWN_POSTER_STATE;
}

/* ---------------------------------------------------------------
 * Description of the place (app/enums.py).
 * --------------------------------------------------------------- */
export const PLACE_STATUS = Object.freeze({
    EXISTS:       { label: "Existe",       tone: "ok" },
    GONE:         { label: "Disparu",      tone: "muted" },
    INACCESSIBLE: { label: "Inaccessible", tone: "danger" },
    UNKNOWN:      { label: "À vérifier",   tone: "neutral" },
});

export const PLACE_TYPE = Object.freeze({
    PANEL: { label: "Panneau officiel" },
    WALL:  { label: "Mur" },
    OTHER: { label: "Autre support" },
});

export const LEGALITY = Object.freeze({
    LEGAL:     { label: "Légal",     tone: "ok" },
    TOLERATED: { label: "Toléré",    tone: "warn" },
    ILLEGAL:   { label: "Interdit",  tone: "danger" },
    UNKNOWN:   { label: "Inconnue",  tone: "neutral" },
});

export const ACCESS = Object.freeze({
    EASY:    { label: "Facile",    tone: "ok" },
    MEDIUM:  { label: "Moyen",     tone: "warn" },
    HARD:    { label: "Difficile", tone: "danger" },
    UNKNOWN: { label: "Inconnu",   tone: "neutral" },
});

export function labelOf(table, value, fallback = "—") {
    return Object.hasOwn(table, value) ? table[value].label : fallback;
}

/** [{ value, label }] for choiceGroup(). */
export function optionsOf(table) {
    return Object.entries(table).map(([value, info]) => ({ value, label: info.label, color: info.color }));
}

/* ---------------------------------------------------------------
 * MapLibre paint expressions.
 *
 * feature-state (set right after a successful POST/PATCH) has priority
 * over the GeoJSON properties, so the dot changes colour instantly.
 * It needs `promoteId: "id"` on the source.
 * --------------------------------------------------------------- */
const placeStatus = ["coalesce", ["feature-state", "status"], ["get", "status"]];
const posterState = [
    "coalesce",
    ["feature-state", "latest_event_type"],
    ["get", "latest_event_type"],
    "",
];
const isGone = ["==", placeStatus, "GONE"];
const isInaccessible = ["==", placeStatus, "INACCESSIBLE"];
const isSelected = ["boolean", ["feature-state", "selected"], false];

export const PANEL_PAINT = {
    "circle-color": [
        "case",
        isGone, COLORS.gone,
        [
            "match", posterState,
            ...Object.entries(POSTER_STATES).flatMap(([type, { color }]) => [type, color]),
            UNKNOWN_POSTER_STATE.color,
        ],
    ],
    "circle-radius": [
        "interpolate", ["linear"], ["zoom"],
        11, ["case", isSelected, 8, 4],
        16, ["case", isSelected, 14, 9],
    ],
    "circle-opacity": ["case", isGone, 0.6, 1],
    "circle-stroke-color": ["case", isInaccessible, COLORS.red, "#FFFCF4"],
    "circle-stroke-width": ["case", isInaccessible, 3, isSelected, 3, 1.5],
};

/** Soft violet halo drawn under the selected panel. */
export const HALO_PAINT = {
    "circle-color": COLORS.violet,
    "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, 16, 16, 26],
    "circle-opacity": ["case", isSelected, 0.22, 0],
    "circle-blur": 0.4,
};

export const LEGEND_ENTRIES = [...Object.values(POSTER_STATES), UNKNOWN_POSTER_STATE];
