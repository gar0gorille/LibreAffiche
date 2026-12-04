/**
 * Account menu (top right) and, for admins, the "Équipe" sheet:
 * create invitation links, see members, change roles, deactivate accounts.
 * The server checks every permission again: hiding a button is only UX.
 */
import {
    createInvitation,
    fetchInvitations,
    fetchTeam,
    logout,
    updateUser,
} from "./api.js";
import { openSheet } from "./sheet.js";
import { escapeHtml, formatDate, toast } from "./ui.js";

const me = document.body.dataset.username;

export function setupAccount() {
    const button = document.getElementById("user-button");
    const menu = document.getElementById("user-menu");
    if (!button || !menu) return;

    const setOpen = (open) => {
        menu.hidden = !open;
        button.setAttribute("aria-expanded", String(open));
    };
    button.addEventListener("click", () => setOpen(menu.hidden));
    document.addEventListener("click", (event) => {
        if (!menu.hidden && !event.target.closest(".menu-wrap")) setOpen(false);
    });

    document.getElementById("logout-button").addEventListener("click", async () => {
        try {
            await logout();
        } finally {
            window.location.assign("/login");
        }
    });

    document.getElementById("team-button")?.addEventListener("click", () => {
        setOpen(false);
        openTeamSheet();
    });
}

function openTeamSheet() {
    const root = openSheet(`
        <article class="panel-sheet team-sheet">
            <header class="ps-header">
                <p class="kicker">Administration</p>
                <h2 class="display">Équipe</h2>
            </header>

            <section class="ps-section">
                <h3 class="section-title">Inviter quelqu'un</h3>
                <p class="hint">Chaque lien ne sert qu'une fois et expire au bout de 7 jours.</p>
                <button type="button" class="btn btn-primary invite-button">Créer un lien d'invitation</button>
                <div class="invite-result" hidden></div>
                <div class="invite-list"></div>
            </section>

            <section class="ps-section">
                <h3 class="section-title">Membres</h3>
                <div class="team-list"><div class="skeleton"></div><div class="skeleton"></div></div>
            </section>
        </article>`, { label: "Équipe" });

    const inviteButton = root.querySelector(".invite-button");
    const inviteResult = root.querySelector(".invite-result");
    const inviteList = root.querySelector(".invite-list");
    const teamList = root.querySelector(".team-list");

    async function loadInvitations() {
        try {
            const invitations = await fetchInvitations();
            inviteList.innerHTML = invitations.length
                ? `<p class="eyebrow">Liens en attente</p>
                   <ul class="simple-list">${invitations.map((invitation) => `
                       <li>
                           <code>${escapeHtml(invitation.code)}</code>
                           <span>expire le ${escapeHtml(formatDate(invitation.expires_at))}</span>
                       </li>`).join("")}
                   </ul>`
                : "";
        } catch (failure) {
            console.error("[team] Invitations indisponibles", failure);
        }
    }

    async function loadTeam() {
        try {
            const users = await fetchTeam();
            teamList.innerHTML = `<ul class="member-list">${users.map(renderMember).join("")}</ul>`;
        } catch (failure) {
            teamList.innerHTML = '<p class="muted">Impossible de charger l\'équipe.</p>';
        }
    }

    inviteButton.addEventListener("click", async () => {
        inviteButton.disabled = true;
        try {
            const invitation = await createInvitation();
            const link = `${window.location.origin}/register?code=${encodeURIComponent(invitation.code)}`;
            inviteResult.innerHTML = `
                <div class="invite-card">
                    <span class="eyebrow">Code</span>
                    <strong class="display invite-code">${escapeHtml(invitation.code)}</strong>
                    <input class="invite-link" type="text" readonly value="${escapeHtml(link)}"
                           aria-label="Lien d'invitation">
                    <div class="invite-actions">
                        <button type="button" class="btn btn-secondary copy-link">Copier le lien</button>
                        ${navigator.share
                            ? '<button type="button" class="btn btn-secondary share-link">Partager</button>'
                            : ""}
                    </div>
                </div>`;
            inviteResult.hidden = false;
            inviteResult.querySelector(".copy-link").addEventListener("click", () => copy(link, inviteResult));
            inviteResult.querySelector(".share-link")?.addEventListener("click", () => {
                // Phone share sheet: Signal, WhatsApp, SMS...
                navigator.share({ title: "Rejoins LibreAffiche", text: "Ton lien d'invitation :", url: link })
                    .catch(() => { /* Cancelled by the user. */ });
            });
            void loadInvitations();
        } catch (failure) {
            toast(failure.message || "Impossible de créer l'invitation.", "error");
        } finally {
            inviteButton.disabled = false;
        }
    });

    teamList.addEventListener("click", async (event) => {
        const action = event.target.closest("[data-action]");
        if (!action) return;
        const changes = {
            promote: { role: "ADMIN" },
            demote: { role: "MEMBER" },
            deactivate: { is_active: false },
            reactivate: { is_active: true },
        }[action.dataset.action];
        if (action.dataset.action === "deactivate"
            && !window.confirm(`Désactiver le compte de ${action.dataset.username} ? Il perdra l'accès immédiatement.`)) {
            return;
        }

        action.disabled = true;
        try {
            await updateUser(action.dataset.userId, changes);
            toast("Compte mis à jour");
            await loadTeam();
        } catch (failure) {
            toast(failure.message || "Modification impossible.", "error");
            action.disabled = false;
        }
    });

    void loadInvitations();
    void loadTeam();
}

function renderMember(user) {
    const isAdmin = user.role === "ADMIN";
    const isMe = user.username === me;
    const button = (action, label, extra = "") => `
        <button type="button" class="mini-button ${extra}" data-action="${action}"
                data-user-id="${escapeHtml(user.id)}" data-username="${escapeHtml(user.username)}">
            ${label}
        </button>`;

    return `
        <li class="member${user.is_active ? "" : " inactive"}">
            <span class="member-avatar" aria-hidden="true">${escapeHtml(user.username.slice(0, 1).toUpperCase())}</span>
            <div class="member-info">
                <strong>${escapeHtml(user.username)}${isMe ? " <span class=\"optional\">(toi)</span>" : ""}</strong>
                <span>${isAdmin ? "Administrateur" : "Membre"}${user.is_active ? "" : " · désactivé"}
                      · depuis le ${escapeHtml(formatDate(user.created_at))}</span>
            </div>
            <div class="member-actions">
                ${user.is_active
                    ? (isAdmin ? button("demote", "Retirer admin") : button("promote", "Rendre admin"))
                    : ""}
                ${isMe ? "" : user.is_active
                    ? button("deactivate", "Désactiver", "danger")
                    : button("reactivate", "Réactiver")}
            </div>
        </li>`;
}

async function copy(text, container) {
    const input = container.querySelector(".invite-link");
    try {
        await navigator.clipboard.writeText(text);
        toast("Lien copié");
    } catch {
        // Clipboard API unavailable (http on a phone...): select the text.
        input.focus();
        input.select();
        toast("Sélectionné : copie-le manuellement", "error");
    }
}
