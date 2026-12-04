/** Small UI helpers shared by every module. */

/** Escape user text before putting it in an HTML string (prevents XSS). */
export function escapeHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
}

export function formatDate(value) {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "Date inconnue";
    return date.toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
}

const RELATIVE = new Intl.RelativeTimeFormat("fr", { numeric: "auto" });
const UNITS = [
    ["year", 365 * 24 * 3600],
    ["month", 30 * 24 * 3600],
    ["week", 7 * 24 * 3600],
    ["day", 24 * 3600],
    ["hour", 3600],
    ["minute", 60],
];

/** "il y a 3 jours", "hier", "à l'instant"... */
export function relativeTime(value) {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    const seconds = (date.getTime() - Date.now()) / 1000;
    for (const [unit, size] of UNITS) {
        if (Math.abs(seconds) >= size) return RELATIVE.format(Math.round(seconds / size), unit);
    }
    return "à l'instant";
}

export function formatNumber(value, digits = 2) {
    return Number(value).toLocaleString("fr-FR", { maximumFractionDigits: digits });
}

let uid = 0;
/** Unique id prefix, so two forms never share input ids. */
export function nextId(prefix) {
    uid += 1;
    return `${prefix}-${uid}`;
}

/**
 * Radio buttons styled as chips. `options` is a list of
 * { value, label, color? }. Returns an HTML string.
 */
export function choiceGroup({ name, legend, options, selected, required = false, compact = false }) {
    const groupId = nextId(name);
    const chips = options.map(({ value, label, color }) => {
        const id = `${groupId}-${value}`;
        const style = color ? ` style="--chip-color:${color}"` : "";
        return `
            <input type="radio" class="chip-input" id="${id}" name="${name}"
                   value="${escapeHtml(value)}" ${value === selected ? "checked" : ""}
                   ${required ? "required" : ""}>
            <label class="chip${color ? " chip-colored" : ""}" for="${id}"${style}>
                ${color ? '<span class="chip-dot"></span>' : ""}${escapeHtml(label)}
            </label>`;
    }).join("");
    return `
        <fieldset class="choice-group${compact ? " compact" : ""}">
            <legend>${escapeHtml(legend)}</legend>
            <div class="chips">${chips}</div>
        </fieldset>`;
}

/* ---------------------------------------------------------------
 * Toast: short confirmation message at the bottom of the screen.
 * --------------------------------------------------------------- */
let toastTimer = null;

export function toast(message, kind = "success") {
    const element = document.getElementById("toast");
    if (!element) return;
    element.textContent = message;
    element.dataset.kind = kind;
    element.classList.add("visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => element.classList.remove("visible"), 3200);
}
