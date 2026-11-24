import { api } from "../api.js";
import { h, pageHeader } from "../lib/dom.js";
import { icon } from "../lib/icons.js";
import { applyAppearance, refreshStatus, setSettings, state } from "../store.js";
import { showToast } from "../ui/toast.js";

const THEMES = [
  { value: "dark", label: "Sombre", icon: "moon" },
  { value: "light", label: "Clair", icon: "sun" },
];

export function mount(root) {
  const page = h("div", { class: "page" });
  root.appendChild(page);

  let saved = null;
  let form = null;
  let paths = null;
  let hotkeyError = "";
  let loadError = null;
  let saving = false;

  const content = h("div");
  const headReload = h(
    "button",
    { type: "button", class: "btn btn-secondary", onclick: () => load(true) },
    icon("refresh", 16),
    "Recharger",
  );

  page.append(
    pageHeader("Paramètres", "Préférences enregistrées pour la prochaine ouverture.", [headReload]),
    content,
  );

  async function load(fromUser = false) {
    content.innerHTML = "";
    content.appendChild(h("p", { class: "card-note", text: "Chargement des paramètres…" }));
    try {
      const response = await api.settings();
      saved = response.settings;
      form = structuredClone(saved);
      paths = response.paths;
      hotkeyError = response.hotkey_status ? response.hotkey_status.error : "";
      loadError = response.load_error || null;
      setSettings(saved);
      applyAppearance(saved);
      render();
      if (fromUser) showToast("Paramètres rechargés depuis le disque.", "success");
    } catch (error) {
      content.innerHTML = "";
      content.appendChild(
        h(
          "div",
          { class: "banner banner-error" },
          icon("alert", 17),
          h("div", { text: error.message || "Impossible de charger les paramètres." }),
        ),
      );
    }
  }

  function render() {
    content.innerHTML = "";
    if (!form) return;

    if (loadError) {
      content.appendChild(
        h(
          "div",
          { class: "banner banner-warn" },
          icon("alert", 17),
          h("div", {}, h("strong", { text: "settings.toml invalide :" }), ` ${loadError}`),
        ),
      );
    }

    const themeButtons = h("div", { class: "segmented" });
    const fontInput = h("input", {
      type: "number",
      value: String(form.ui.font_size),
      min: "13",
      max: "20",
      step: "1",
      "aria-label": "Taille de police",
    });
    const fontMinus = h("button", { type: "button", "aria-label": "Diminuer la taille", text: "−" });
    const fontPlus = h("button", { type: "button", "aria-label": "Augmenter la taille", text: "+" });

    function setFontSize(value) {
      const clamped = Math.max(13, Math.min(20, Number(value) || 15));
      form.ui.font_size = clamped;
      fontInput.value = String(clamped);
      document.documentElement.style.setProperty("--font-base", `${clamped}px`);
    }

    fontMinus.addEventListener("click", () => setFontSize(form.ui.font_size - 1));
    fontPlus.addEventListener("click", () => setFontSize(form.ui.font_size + 1));
    fontInput.addEventListener("change", () => setFontSize(fontInput.value));
    fontInput.addEventListener("keydown", (event) => {
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setFontSize(form.ui.font_size + 1);
      } else if (event.key === "ArrowDown") {
        event.preventDefault();
        setFontSize(form.ui.font_size - 1);
      }
    });

    function renderTheme() {
      themeButtons.innerHTML = "";
      for (const theme of THEMES) {
        themeButtons.appendChild(
          h(
            "button",
            {
              type: "button",
              class: form.ui.theme === theme.value ? "active" : "",
              onclick: () => {
                form.ui.theme = theme.value;
                applyAppearance({ ...form, ui: { ...form.ui } });
                renderTheme();
              },
            },
            icon(theme.icon, 15),
            theme.label,
          ),
        );
      }
    }
    renderTheme();

    const joyStartSwitch = h("button", {
      type: "button",
      class: "switch",
      role: "switch",
      "aria-checked": String(Boolean(form.app.joy_on_start)),
      "aria-label": "Activer Joy au démarrage",
    });
    joyStartSwitch.addEventListener("click", () => {
      form.app.joy_on_start = !form.app.joy_on_start;
      joyStartSwitch.setAttribute("aria-checked", String(form.app.joy_on_start));
    });

    const hotkeyInput = h("input", {
      type: "text",
      class: "input",
      value: form.hotkeys.toggle_joy || "",
      placeholder: "<ctrl>+<alt>+j",
      maxlength: "120",
      spellcheck: "false",
      autocomplete: "off",
      oninput: (event) => {
        form.hotkeys.toggle_joy = event.target.value;
      },
    });
    const hotkeyStatus = h("div");
    function renderHotkeyStatus() {
      hotkeyStatus.innerHTML = "";
      if (hotkeyError) {
        hotkeyStatus.appendChild(
          h("div", { class: "banner banner-warn" }, icon("alert", 17), h("div", { text: hotkeyError })),
        );
      }
    }
    renderHotkeyStatus();

    const activeProfile = state.status ? state.status.profile : saved.app.profile;
    const saveButton = h(
      "button",
      { type: "submit", class: "btn btn-primary", disabled: saving },
      icon("checkCircle", 17),
      saving ? "Enregistrement…" : "Enregistrer",
    );

    const formNode = h(
      "form",
      {
        class: "settings-form",
        onsubmit: async (event) => {
          event.preventDefault();
          await save();
        },
      },
      h(
        "section",
        { class: "settings-section" },
        h("h2", {}, icon("sun", 17), "Apparence"),
        h(
          "div",
          { class: "settings-row" },
          h(
            "div",
            { class: "field", style: { minWidth: "180px" } },
            h("span", { class: "field-label", text: "Thème" }),
            themeButtons,
          ),
          h(
            "div",
            { class: "field" },
            h("span", { class: "field-label", text: "Taille de police" }),
            h("div", { class: "number-input" }, fontMinus, fontInput, fontPlus),
          ),
        ),
      ),
      h(
        "section",
        { class: "settings-section" },
        h("h2", {}, icon("power", 17), "Démarrage"),
        h(
          "div",
          { class: "toggle-row" },
          h(
            "div",
            { class: "toggle-text" },
            h("strong", { text: "Activer Joy au lancement" }),
            h("span", { text: "L'état Joy actuel n'est pas modifié tant que tu ne redémarres pas." }),
          ),
          joyStartSwitch,
        ),
        h(
          "div",
          { class: "data-row" },
          h("span", { class: "data-label", text: "Profil actif" }),
          h(
            "span",
            { class: "data-value" },
            h("span", { class: "mono", text: activeProfile || "—" }),
            " · ",
            h("a", { href: "#/profils", text: "gérer les profils" }),
          ),
        ),
      ),
      h(
        "section",
        { class: "settings-section" },
        h("h2", {}, icon("keyboard", 17), "Raccourci global"),
        h(
          "div",
          { class: "field" },
          h("label", { for: "hotkey-input", text: "Activer / désactiver Joy" }),
          hotkeyInput,
          h(
            "span",
            {
              class: "field-hint",
              text: "Exemple : <ctrl>+<alt>+j. Laisse vide pour désactiver le raccourci global.",
            },
          ),
        ),
        hotkeyStatus,
      ),
      h(
        "section",
        { class: "settings-section" },
        h("h2", {}, icon("folder", 17), "Fichiers"),
        h(
          "div",
          { class: "file-paths" },
          h(
            "div",
            { class: "file-path" },
            h("span", { text: "Données :" }),
            h("code", { text: paths ? paths.data_dir : "—" }),
          ),
          h(
            "div",
            { class: "file-path" },
            h("span", { text: "Réglages :" }),
            h("code", { text: paths ? paths.settings_file : "—" }),
          ),
        ),
        h(
          "div",
          { class: "settings-row" },
          h(
            "button",
            { type: "button", class: "btn btn-secondary btn-sm", onclick: openData },
            icon("folder", 15),
            "Ouvrir le dossier data",
          ),
          h(
            "span",
            { class: "card-note", text: "settings.toml se modifie aussi à la main, application fermée." },
          ),
        ),
      ),
      h(
        "div",
        { class: "settings-actions" },
        saveButton,
        h(
          "button",
          { type: "button", class: "btn btn-ghost", onclick: () => load(true) },
          "Annuler les modifications",
        ),
      ),
    );
    hotkeyInput.id = "hotkey-input";
    content.appendChild(formNode);

    async function save() {
      if (saving) return;
      saving = true;
      saveButton.disabled = true;
      saveButton.innerHTML = "";
      saveButton.append(icon("refresh", 17), "Enregistrement…");
      const payload = {
        ui: { theme: form.ui.theme, font_size: form.ui.font_size },
        app: { joy_on_start: Boolean(form.app.joy_on_start) },
        hotkeys: { toggle_joy: (form.hotkeys.toggle_joy || "").trim() },
      };
      try {
        const response = await api.saveSettings(payload);
        saved = response.settings;
        form = structuredClone(saved);
        setSettings(saved);
        applyAppearance(saved);
        hotkeyError = response.hotkey_status ? response.hotkey_status.error : "";
        showToast("Paramètres enregistrés.", "success");
        if (hotkeyError) {
          showToast(`Paramètres enregistrés, mais le raccourci global est inactif : ${hotkeyError}`, "warning", {
            duration: 6500,
          });
        }
        try {
          await refreshStatus();
        } catch (error) {
          /* Keep the saved settings even if the status refresh fails. */
        }
        render();
      } catch (error) {
        showToast(error.message || "Impossible d'enregistrer les paramètres.", "error");
      } finally {
        saving = false;
        if (saveButton.isConnected) {
          saveButton.disabled = false;
          saveButton.innerHTML = "";
          saveButton.append(icon("checkCircle", 17), "Enregistrer");
        }
      }
    }
  }

  async function openData() {
    try {
      await api.openData();
    } catch (error) {
      showToast(error.message || "Impossible d'ouvrir le dossier data.", "error");
    }
  }

  load();

  return () => {
    // Revert unsaved previews (theme, font size) when leaving the page.
    applyAppearance(state.settings);
  };
}
