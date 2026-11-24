import { api } from "../api.js";
import { h, pageHeader } from "../lib/dom.js";
import { icon } from "../lib/icons.js";
import { plural } from "../lib/format.js";
import { refreshStatus, state } from "../store.js";
import { confirmDialog, closeModal, openModal } from "../ui/modal.js";
import { showToast } from "../ui/toast.js";

function modeLabel(mode) {
  return mode === "*" ? "Global" : mode.charAt(0).toUpperCase() + mode.slice(1);
}

export function mount(root) {
  const page = h("div", { class: "page" });
  root.appendChild(page);

  const grid = h("div", { class: "profile-grid" });
  const banner = h("div");
  let profiles = [];
  let loading = false;

  const createButton = h(
    "button",
    { type: "button", class: "btn btn-primary", onclick: openCreateModal },
    icon("plus", 17),
    "Nouveau profil",
  );

  page.append(
    pageHeader("Profils", "Chaque dossier de data/ est un profil complet.", [
      h("button", { type: "button", class: "btn btn-secondary", onclick: openData }, icon("folder", 16), "Dossier data"),
      createButton,
    ]),
    h(
      "div",
      { class: "banner banner-info" },
      icon("info", 17),
      h(
        "div",
        {},
        h("strong", { text: "Personnalisation :" }),
        " modifie les fichiers .toml du dossier puis utilise « Recharger » depuis les pages Actions ou Manette.",
      ),
    ),
    banner,
    grid,
  );

  async function openData() {
    try {
      await api.openData();
    } catch (error) {
      showToast(error.message || "Impossible d'ouvrir le dossier data.", "error");
    }
  }

  async function load() {
    if (loading) return;
    loading = true;
    grid.innerHTML = "";
    grid.appendChild(h("p", { class: "card-note", text: "Chargement des profils…" }));
    try {
      const response = await api.profiles();
      profiles = response.profiles || [];
      renderProfiles(response.active);
      banner.innerHTML = "";
    } catch (error) {
      grid.innerHTML = "";
      grid.appendChild(h("p", { class: "card-note", text: "Impossible de charger les profils." }));
      showToast(error.message || "Impossible de charger les profils.", "error");
    } finally {
      loading = false;
    }
  }

  function renderProfiles(activeName) {
    grid.innerHTML = "";
    if (!profiles.length) {
      grid.appendChild(h("p", { class: "card-note", text: "Aucun profil trouvé." }));
      return;
    }
    for (const profile of profiles) {
      const isActive = profile.active || profile.name === activeName;
      const canDelete = !isActive && profile.name !== "afirst";
      grid.appendChild(
        h(
          "article",
          { class: `profile-card ${isActive ? "active" : ""}` },
          h(
            "div",
            { class: "profile-head" },
            h("span", { class: "profile-name", text: profile.name }),
            isActive ? h("span", { class: "badge badge-on", text: "Actif" }) : null,
          ),
          h("p", { class: "profile-desc", text: profile.description || "Sans description." }),
          h(
            "div",
            { class: "profile-meta" },
            h("span", { class: "badge badge-info", text: `${plural(profile.action_count, "action")}` }),
            ...(profile.modes || []).map((mode) => h("span", { class: "badge", text: modeLabel(mode) })),
            profile.error_count
              ? h("span", { class: "badge badge-error", text: `${profile.error_count} erreur(s)` })
              : null,
            profile.fatal ? h("span", { class: "badge badge-error", text: "invalide" }) : null,
          ),
          h(
            "div",
            { class: "profile-actions" },
            isActive
              ? null
              : h(
                  "button",
                  {
                    type: "button",
                    class: "btn btn-primary btn-sm",
                    onclick: () => activate(profile.name),
                  },
                  icon("checkCircle", 15),
                  "Activer",
                ),
            h(
              "button",
              {
                type: "button",
                class: "btn btn-secondary btn-sm",
                onclick: () => openFolder(profile.name),
              },
              icon("folder", 15),
              "Ouvrir",
            ),
            h(
              "button",
              {
                type: "button",
                class: "btn btn-danger btn-sm",
                disabled: !canDelete,
                title: canDelete ? "Supprimer ce profil" : "Le profil actif et afirst sont protégés",
                onclick: () => remove(profile.name),
              },
              icon("circleX", 15),
              "Supprimer",
            ),
          ),
        ),
      );
    }
  }

  async function activate(name) {
    try {
      await api.activateProfile(name);
      await refreshStatus();
      showToast(`Profil « ${name} » activé.`, "success");
      await load();
    } catch (error) {
      showToast(error.message || "Impossible d'activer ce profil.", "error");
    }
  }

  async function openFolder(name) {
    try {
      await api.openProfileFolder(name);
    } catch (error) {
      showToast(error.message || "Impossible d'ouvrir le dossier.", "error");
    }
  }

  async function remove(name) {
    const confirmed = await confirmDialog({
      title: "Supprimer le profil",
      message: `Le dossier « ${name} » et tous ses fichiers seront supprimés définitivement. Continuer ?`,
      confirmLabel: "Supprimer",
      danger: true,
    });
    if (!confirmed) return;
    try {
      await api.deleteProfile(name);
      showToast(`Profil « ${name} » supprimé.`, "success");
      await load();
    } catch (error) {
      showToast(error.message || "Impossible de supprimer ce profil.", "error");
    }
  }

  function openCreateModal() {
    const nameInput = h("input", {
      type: "text",
      class: "input",
      name: "name",
      placeholder: "ex. gaming",
      maxlength: "32",
      pattern: "[A-Za-z0-9_-]{1,32}",
      required: true,
      autocomplete: "off",
    });
    const sourceSelect = h(
      "select",
      { class: "select", name: "source" },
      ...profiles.map((profile) =>
        h("option", { value: profile.name, text: profile.name, selected: profile.name === "afirst" }),
      ),
    );
    const activateInput = h("input", { type: "checkbox", checked: true });
    const errorBox = h("div");

    const form = h(
      "form",
      {
        class: "modal-form",
        onsubmit: async (event) => {
          event.preventDefault();
          await createProfile();
        },
      },
      h(
        "div",
        { class: "field" },
        h("label", { for: "profile-name", text: "Nom du profil" }),
        nameInput,
        h("span", { class: "field-hint", text: "Lettres, chiffres, '-' et '_' uniquement. Le dossier sera créé dans data/." }),
      ),
      h(
        "div",
        { class: "field" },
        h("label", { for: "profile-source", text: "Copier depuis" }),
        sourceSelect,
      ),
      h(
        "label",
        { class: "toggle-row", style: { cursor: "pointer" } },
        h("span", { class: "toggle-text" }, h("strong", { text: "Activer après création" }), h("span", { text: "Le profil devient le profil courant." })),
        activateInput,
      ),
      errorBox,
    );
    nameInput.id = "profile-name";
    sourceSelect.id = "profile-source";

    async function createProfile() {
      errorBox.innerHTML = "";
      const name = nameInput.value.trim();
      if (!/^[A-Za-z0-9_-]{1,32}$/.test(name)) {
        errorBox.appendChild(h("div", { class: "banner banner-error", text: "Nom invalide (1 à 32 caractères, sans espaces)." }));
        return false;
      }
      try {
        await api.createProfile({
          name,
          from_profile: sourceSelect.value,
          activate: activateInput.checked,
        });
        await refreshStatus();
        showToast(`Profil « ${name} » créé.`, "success");
        closeModal(true);
        await load();
        return true;
      } catch (error) {
        errorBox.appendChild(
          h("div", { class: "banner banner-error", text: error.message || "Impossible de créer le profil." }),
        );
        return false;
      }
    }

    openModal({
      title: "Nouveau profil",
      size: "sm",
      body: form,
      actions: [
        { label: "Annuler", variant: "secondary" },
        { label: "Créer", variant: "primary", onClick: createProfile },
      ],
    });
  }

  load();
  return () => {
    profiles = [];
  };
}
