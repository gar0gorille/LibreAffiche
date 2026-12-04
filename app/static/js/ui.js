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

/* ---------------------------------------------------------------
 * Photos
 * --------------------------------------------------------------- */

/**
 * Shrink a photo in the browser before upload (a phone photo is often
 * 5-12 MB: too slow on mobile data). The server resizes to 512 px anyway.
 * Returns a JPEG Blob, or the original file if the browser can't decode it
 * (e.g. HEIC on Chrome): the server knows how to handle it.
 */
export async function shrinkPhoto(file, maxSide = 1280) {
    try {
        // Browsers apply the EXIF rotation when decoding.
        const bitmap = await createImageBitmap(file);
        const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(bitmap.width * scale);
        canvas.height = Math.round(bitmap.height * scale);
        canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
        bitmap.close();
        const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
        return blob ?? file;
    } catch {
        return file;
    }
}

/** Full-screen view of a photo (the <dialog id="lightbox"> of map.html). */
export function openLightbox(src, caption = "") {
    const dialog = document.getElementById("lightbox");
    if (!dialog) return;
    dialog.querySelector("img").src = src;
    dialog.querySelector("img").alt = caption;
    dialog.querySelector("figcaption").textContent = caption;
    dialog.showModal();
}

const lightbox = document.getElementById("lightbox");
lightbox?.addEventListener("click", () => lightbox.close());
