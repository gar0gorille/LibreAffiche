import * as maplibregl from "https://unpkg.com/maplibre-gl@6.21.0/dist/maplibre-gl.mjs";
import { fetchPanels } from "./api.js";
import { isAddPanelMode, setupAddPanel } from "./add-panel.js";
import { openPanelSheet } from "./panel-sheet.js";
import { setupAccount } from "./team.js";
import { COLORS, HALO_PAINT, LEGEND_ENTRIES, PANEL_PAINT } from "./panel-status.js";

const SOURCE_ID = "panels";
const LAYER_ID = "panels-points";
const HALO_ID = "panels-halo";
// Below this zoom the visible area is too large: don't load panels.
const MIN_PANEL_ZOOM = 11;

const map = new maplibregl.Map({
    container: "map",
    style: "https://tiles.openfreemap.org/styles/positron",
    center: [3.16, 50.69], // Roubaix
    zoom: 13,
    attributionControl: { compact: true },
});
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(
    new maplibregl.GeolocateControl({
        positionOptions: { enableHighAccuracy: true },
        trackUserLocation: true,
    }),
    "top-right",
);

const zoomHint = document.getElementById("zoom-hint");
let requestSequence = 0;
let selectedId = null;

/* ----------------------------------------------------------------
 * Optimistic updates: after a successful POST/PATCH the dot changes
 * immediately through feature-state; once a GET confirms the same
 * value, the override is removed and the GeoJSON takes over again.
 * ---------------------------------------------------------------- */
const pending = new Map(); // panel id -> { key: value }

function applyOptimistic(panelId, values) {
    const id = String(panelId);
    pending.set(id, { ...pending.get(id), ...values });
    if (map.getSource(SOURCE_ID)) map.setFeatureState({ source: SOURCE_ID, id }, values);
}

function releaseConfirmed(features) {
    for (const feature of features) {
        const id = String(feature.properties?.id ?? "");
        const values = pending.get(id);
        if (!values) continue;
        const confirmed = Object.keys(values).filter((key) => feature.properties[key] === values[key]);
        if (confirmed.length === 0) continue;
        // Wait until MapLibre has drawn the new data, otherwise the old
        // colour could flash for a frame.
        map.once("idle", () => {
            const current = pending.get(id);
            for (const key of confirmed) {
                if (current?.[key] !== values[key]) continue;
                delete current[key];
                map.removeFeatureState({ source: SOURCE_ID, id }, key);
            }
            if (current && Object.keys(current).length === 0) pending.delete(id);
        });
    }
}

/** Reload the panels of the visible area. Old responses can't overwrite newer ones. */
async function refreshPanels() {
    const source = map.getSource(SOURCE_ID);
    if (!source) return null;

    const tooFar = map.getZoom() < MIN_PANEL_ZOOM;
    zoomHint.hidden = !tooFar;
    if (tooFar) return null;

    const sequence = ++requestSequence;
    const bounds = map.getBounds();
    const geojson = await fetchPanels(
        bounds.getWest(), bounds.getSouth(),
        bounds.getEast(), bounds.getNorth(),
    );
    if (sequence !== requestSequence) return null;

    source.setData(geojson);
    releaseConfirmed(geojson.features ?? []);
    return geojson;
}

/* ---------------- Selection ---------------- */
function select(id) {
    unselect();
    selectedId = String(id);
    map.setFeatureState({ source: SOURCE_ID, id: selectedId }, { selected: true });
}

function unselect() {
    if (selectedId === null) return;
    map.removeFeatureState({ source: SOURCE_ID, id: selectedId }, "selected");
    selectedId = null;
}

/* ---------------- Legend ---------------- */
function setupLegend() {
    const button = document.getElementById("legend-button");
    const content = document.getElementById("legend");
    const dot = (color, extra = "") => `<span class="legend-dot ${extra}" style="background:${color}"></span>`;

    content.innerHTML = `
        <p class="legend-title">État de l'affichage</p>
        ${LEGEND_ENTRIES.map((entry) => `
            <div class="legend-item">${dot(entry.color)}<span>${entry.label}</span></div>`).join("")}
        <p class="legend-title">Lieu</p>
        <div class="legend-item">${dot(COLORS.gone, "faded")}<span>Disparu</span></div>
        <div class="legend-item">${dot(COLORS.unknown, "ring")}<span>Inaccessible</span></div>`;

    button.addEventListener("click", () => {
        content.hidden = !content.hidden;
        button.setAttribute("aria-expanded", String(!content.hidden));
    });
    document.addEventListener("click", (event) => {
        if (!content.hidden && !event.target.closest(".legend-wrap")) {
            content.hidden = true;
            button.setAttribute("aria-expanded", "false");
        }
    });
}

/* ---------------- Map setup ---------------- */
map.on("load", async () => {
    map.addSource(SOURCE_ID, {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
        promoteId: "id", // Needed by setFeatureState.
    });
    map.addLayer({ id: HALO_ID, source: SOURCE_ID, type: "circle", paint: HALO_PAINT });
    map.addLayer({ id: LAYER_ID, source: SOURCE_ID, type: "circle", paint: PANEL_PAINT });

    map.on("click", LAYER_ID, (event) => {
        const feature = event.features?.[0];
        if (isAddPanelMode() || !feature) return;
        const id = String(feature.properties.id);
        // Open first: opening closes the previous sheet, whose onClose would
        // otherwise unselect the panel we are about to select.
        openPanelSheet({
            feature,
            refreshPanels,
            applyOptimistic,
            onClose: () => {
                if (selectedId === id) unselect();
            },
        });
        select(id);
        // On a phone the sheet covers the bottom half: keep the panel visible.
        const mobile = window.matchMedia("(max-width: 719px)").matches;
        map.easeTo({
            center: feature.geometry.coordinates,
            offset: mobile ? [0, -window.innerHeight * 0.22] : [200, 0],
            duration: 450,
        });
    });
    map.on("mouseenter", LAYER_ID, () => {
        if (!isAddPanelMode()) map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", LAYER_ID, () => {
        if (!isAddPanelMode()) map.getCanvas().style.cursor = "";
    });

    try {
        await refreshPanels();
    } catch (error) {
        console.error("[map] Impossible de charger les panneaux", error);
    }
});

map.on("moveend", () => {
    refreshPanels().catch((error) => {
        console.error("[map] Échec du rafraîchissement", error);
    });
});

setupLegend();
setupAccount();
setupAddPanel(map, maplibregl, refreshPanels, { beforeStart: unselect });
