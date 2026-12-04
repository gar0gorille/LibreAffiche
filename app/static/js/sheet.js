/**
 * The side sheet (desktop) / bottom sheet (mobile) that shows a panel or a
 * form. Only one content at a time: opening a new one closes the previous
 * one and calls its onClose callback.
 */

const sheet = document.getElementById("sheet");
const body = sheet.querySelector(".sheet-body");
const closeButton = sheet.querySelector(".sheet-close");
const handle = sheet.querySelector(".sheet-handle");

let currentOnClose = null;

/** Show `html` in the sheet. Returns the content root element. */
export function openSheet(html, { onClose = null, label = "Détails" } = {}) {
    runOnClose();
    currentOnClose = onClose;

    body.innerHTML = html;
    body.scrollTop = 0;
    sheet.setAttribute("aria-label", label);
    sheet.classList.remove("expanded");
    sheet.hidden = false;
    // Reading a layout property forces the browser to apply "visible"
    // before "open"; otherwise both happen at once and nothing slides in.
    void sheet.offsetWidth;
    sheet.classList.add("open");
    return body;
}

export function closeSheet() {
    if (sheet.hidden) return;
    runOnClose();
    sheet.classList.remove("open", "expanded");
    const hide = () => {
        sheet.removeEventListener("transitionend", onTransitionEnd);
        if (!sheet.classList.contains("open")) {
            sheet.hidden = true;
            body.innerHTML = "";
        }
    };
    // Children (buttons...) also fire transitionend: wait for the sheet's own.
    const onTransitionEnd = (event) => {
        if (event.target === sheet && event.propertyName === "transform") hide();
    };
    sheet.addEventListener("transitionend", onTransitionEnd);
    setTimeout(hide, 400); // In case transitionend doesn't fire (reduced motion).
}

export function isSheetOpen() {
    return !sheet.hidden;
}

function runOnClose() {
    const callback = currentOnClose;
    currentOnClose = null;
    callback?.();
}

closeButton.addEventListener("click", closeSheet);
document.addEventListener("keydown", (event) => {
    // An open <dialog> (photo viewer) handles its own Escape first.
    if (event.key === "Escape" && !document.querySelector("dialog[open]")) closeSheet();
});

/* Mobile: tap the handle to expand to full height, swipe it down to close. */
let dragStartY = null;
let suppressClick = false; // A swipe also fires "click": ignore that one.

handle.addEventListener("click", () => {
    if (suppressClick) {
        suppressClick = false;
        return;
    }
    sheet.classList.toggle("expanded");
});

handle.addEventListener("pointerdown", (event) => {
    dragStartY = event.clientY;
    handle.setPointerCapture(event.pointerId);
});
handle.addEventListener("pointerup", (event) => {
    if (dragStartY === null) return;
    const delta = event.clientY - dragStartY;
    dragStartY = null;
    suppressClick = Math.abs(delta) > 10;
    if (delta > 60) {
        if (sheet.classList.contains("expanded")) sheet.classList.remove("expanded");
        else closeSheet();
    } else if (delta < -60) {
        sheet.classList.add("expanded");
    }
});
