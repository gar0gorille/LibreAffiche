/** Sign-in and sign-up forms: send JSON, then go to the map. */
import { requestJson } from "./api.js";

const form = document.querySelector(".auth-form");
const error = form.querySelector(".form-error");
const button = form.querySelector('button[type="submit"]');

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";

    // Every named input becomes a JSON field: {username, password, code?}.
    const data = Object.fromEntries(new FormData(form));
    if (Object.values(data).some((value) => !String(value).trim())) {
        error.textContent = "Remplis tous les champs.";
        return;
    }

    // Same rules as the server (app/schemas/user.py), with clear messages.
    if ("code" in data) {
        if (!/^[\p{L}\p{N}_-]{3,30}$/u.test(data.username.trim())) {
            error.textContent = "Nom d'utilisateur : 3 à 30 caractères, lettres, chiffres, _ ou - (sans espace).";
            return;
        }
        if (data.password.length < 8) {
            error.textContent = "Le mot de passe doit faire au moins 8 caractères.";
            return;
        }
    }

    const label = button.textContent;
    button.disabled = true;
    button.textContent = "Un instant…";
    try {
        await requestJson(form.dataset.endpoint, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(data),
        });
        window.location.assign("/");
    } catch (failure) {
        error.textContent = failure.message || "Impossible de se connecter. Réessaie.";
        button.disabled = false;
        button.textContent = label;
    }
});

form.querySelector("input:not([value]), input[value='']")?.focus();
