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

    if (!form.cursor || typeof form.cursor !== "object") {
      form.cursor = {};
    }
    if (typeof form.cursor.speed !== "number") {
      form.cursor.speed = 1.0;
    }
    if (typeof form.cursor.x_ratio !== "number") {
      form.cursor.x_ratio = 1.0;
    }
    const cursorRange = h("input", {
      type: "range",
      min: "25",
      max: "400",
      step: "5",
      value: String(Math.round(form.cursor.speed * 100)),
      "aria-label": "Vitesse du curseur",
    });
    const cursorValue = h("span", { class: "range-value" });
    function renderCursorSpeed() {
      cursorRange.value = String(Math.round(form.cursor.speed * 100));
      const percent = Math.round(form.cursor.speed * 100);
      cursorValue.textContent = `${percent} %`;
    }
    cursorRange.addEventListener("input", () => {
      form.cursor.speed = Math.round(Number(cursorRange.value)) / 100;
      renderCursorSpeed();
    });
    renderCursorSpeed();

    const cursorRatioRange = h("input", {
      type: "range",
      min: "25",
      max: "400",
      step: "5",
      value: String(Math.round(form.cursor.x_ratio * 100)),
      "aria-label": "Ratio largeur / hauteur du curseur",
    });
    const cursorRatioValue = h("span", { class: "range-value" });
    function renderCursorRatio() {
      cursorRatioRange.value = String(Math.round(form.cursor.x_ratio * 100));
      cursorRatioValue.textContent = `${Number(form.cursor.x_ratio).toFixed(2).replace(".", ",")} ×`;
    }
    cursorRatioRange.addEventListener("input", () => {
      form.cursor.x_ratio = Math.round(Number(cursorRatioRange.value)) / 100;
      renderCursorRatio();
    });
    renderCursorRatio();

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

    // -- Carré de mode (overlay) --------------------------------------
    if (!form.overlay || typeof form.overlay !== "object") {
      form.overlay = {
        enabled: true,
        size: 20,
        margin_x: 16,
        margin_y: 64,
        opacity: 100,
        background: "#1dbf3b",
        background_to: "#0a5a14",
        text_color: "#ffffff",
        labels: {},
      };
    }
    if (!form.overlay.labels || typeof form.overlay.labels !== "object") {
      form.overlay.labels = {};
    }
    form.overlay.background = String(form.overlay.background || "#1dbf3b").toLowerCase();
    form.overlay.background_to = String(form.overlay.background_to || "#0a5a14").toLowerCase();
    form.overlay.text_color = String(form.overlay.text_color || "#ffffff").toLowerCase();

    function overlayLabel(mode) {
      const custom = String((form.overlay.labels && form.overlay.labels[mode]) || "").trim();
      return custom || (mode ? mode.charAt(0).toUpperCase() : "?");
    }

    function knownModes() {
      return state.status && Array.isArray(state.status.modes) ? [...state.status.modes] : [];
    }

    function clampNumber(value, min, max, fallback) {
      const parsed = Math.round(Number(value));
      if (!Number.isFinite(parsed)) return fallback;
      return Math.max(min, Math.min(max, parsed));
    }

    const overlayPreview = h("div", { class: "overlay-preview" });
    function renderOverlayPreview() {
      overlayPreview.style.width = `${form.overlay.size}px`;
      overlayPreview.style.height = `${form.overlay.size}px`;
      overlayPreview.style.background = `linear-gradient(180deg, ${form.overlay.background}, ${form.overlay.background_to})`;
      overlayPreview.style.color = form.overlay.text_color;
      overlayPreview.style.opacity = String(form.overlay.opacity / 100);
      const modes = knownModes();
      const current = state.status && state.status.mode ? state.status.mode : modes[0] || "";
      overlayPreview.textContent = overlayLabel(current);
    }

    const overlaySwitch = h("button", {
      type: "button",
      class: "switch",
      role: "switch",
      "aria-checked": String(Boolean(form.overlay.enabled)),
      "aria-label": "Afficher le carré de mode",
    });
    overlaySwitch.addEventListener("click", () => {
      form.overlay.enabled = !form.overlay.enabled;
      overlaySwitch.setAttribute("aria-checked", String(form.overlay.enabled));
      overlayPreview.classList.toggle("is-disabled", !form.overlay.enabled);
    });
    if (!form.overlay.enabled) overlayPreview.classList.add("is-disabled");

    const overlaySizeRange = h("input", {
      type: "range",
      min: "12",
      max: "160",
      step: "2",
      value: String(form.overlay.size),
      "aria-label": "Taille du carré",
    });
    const overlaySizeValue = h("span", { class: "range-value" });
    const overlayOpacityRange = h("input", {
      type: "range",
      min: "20",
      max: "100",
      step: "5",
      value: String(form.overlay.opacity),
      "aria-label": "Opacité du carré",
    });
    const overlayOpacityValue = h("span", { class: "range-value" });
    const overlayMarginX = h("input", {
      type: "number",
      class: "input",
      min: "0",
      max: "2000",
      step: "1",
      value: String(form.overlay.margin_x),
      "aria-label": "Marge depuis le bord droit",
    });
    const overlayMarginY = h("input", {
      type: "number",
      class: "input",
      min: "0",
      max: "2000",
      step: "1",
      value: String(form.overlay.margin_y),
      "aria-label": "Marge depuis le bord bas",
    });
    const overlayBackground = h("input", {
      type: "color",
      class: "color-input",
      value: form.overlay.background,
      "aria-label": "Couleur de fond du carré",
    });
    const overlayBackgroundTo = h("input", {
      type: "color",
      class: "color-input",
      value: form.overlay.background_to,
      "aria-label": "Couleur bas du dégradé du carré",
    });
    const overlayTextColor = h("input", {
      type: "color",
      class: "color-input",
      value: form.overlay.text_color,
      "aria-label": "Couleur du texte du carré",
    });

    overlaySizeRange.addEventListener("input", () => {
      form.overlay.size = clampNumber(overlaySizeRange.value, 12, 160, 20);
      overlaySizeValue.textContent = `${form.overlay.size} px`;
      renderOverlayPreview();
    });
    overlayOpacityRange.addEventListener("input", () => {
      form.overlay.opacity = clampNumber(overlayOpacityRange.value, 20, 100, 100);
      overlayOpacityValue.textContent = `${form.overlay.opacity} %`;
      renderOverlayPreview();
    });
    overlayMarginX.addEventListener("change", () => {
      form.overlay.margin_x = clampNumber(overlayMarginX.value, 0, 2000, 16);
      overlayMarginX.value = String(form.overlay.margin_x);
    });
    overlayMarginY.addEventListener("change", () => {
      form.overlay.margin_y = clampNumber(overlayMarginY.value, 0, 2000, 64);
      overlayMarginY.value = String(form.overlay.margin_y);
    });
    overlayBackground.addEventListener("input", () => {
      form.overlay.background = overlayBackground.value;
      renderOverlayPreview();
    });
    overlayBackgroundTo.addEventListener("input", () => {
      form.overlay.background_to = overlayBackgroundTo.value;
      renderOverlayPreview();
    });
    overlayTextColor.addEventListener("input", () => {
      form.overlay.text_color = overlayTextColor.value;
      renderOverlayPreview();
    });
    renderOverlayPreview();
    overlaySizeValue.textContent = `${form.overlay.size} px`;
    overlayOpacityValue.textContent = `${form.overlay.opacity} %`;

    const overlayLabelRows = h("div", { class: "label-rows" });
    function renderOverlayLabelRows() {
      overlayLabelRows.innerHTML = "";
      const stored = Object.keys(form.overlay.labels).filter(
        (key) => String(form.overlay.labels[key]).trim() !== "",
      );
      const names = [...new Set([...knownModes(), ...stored])].sort();
      if (!names.length) {
        overlayLabelRows.appendChild(
          h("p", { class: "field-hint", text: "Charge un profil pour personnaliser la lettre de chaque mode." }),
        );
        return;
      }
      for (const mode of names) {
        const input = h("input", {
          type: "text",
          class: "input label-input",
          maxlength: "8",
          value: String(form.overlay.labels[mode] ?? ""),
          placeholder: mode.charAt(0).toUpperCase(),
          spellcheck: "false",
          "aria-label": `Lettre du mode ${mode}`,
          oninput: (event) => {
            form.overlay.labels[mode] = event.target.value;
            renderOverlayPreview();
          },
        });
        overlayLabelRows.appendChild(
          h("div", { class: "label-row" }, h("span", { class: "mono", text: mode }), input),
        );
      }
    }
    renderOverlayLabelRows();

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
        h("h2", {}, icon("move", 17), "Curseur"),
        h(
          "div",
          { class: "field" },
          h("label", { for: "cursor-speed-input", text: "Vitesse du curseur" }),
          h("div", { class: "range-field" }, cursorRange, cursorValue),
          h(
            "span",
            {
              class: "field-hint",
              text: "Multiplicateur appliqué à la vitesse du profil (100 % = valeur du profil). Le curseur accélère toujours progressivement et s'arrête net dès que tu relâches le stick.",
            },
          ),
        ),
        h(
          "div",
          { class: "field" },
          h("label", { for: "cursor-ratio-input", text: "Ratio largeur / hauteur" }),
          h("div", { class: "range-field" }, cursorRatioRange, cursorRatioValue),
          h(
            "span",
            {
              class: "field-hint",
              text: "L'écran étant plus large que haut, augmente ce ratio pour parcourir plus de distance à l'horizontale. 1,00 × = déplacement symétrique ; 1,50 × = le curseur va 1,5 fois plus vite en largeur qu'en hauteur. La hauteur reste inchangée et la molette n'est pas affectée.",
            },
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
        h("h2", {}, icon("circle", 17), "Carré de mode"),
        h(
          "div",
          { class: "toggle-row" },
          h(
            "div",
            { class: "toggle-text" },
            h("strong", { text: "Afficher un petit carré en bas à droite de l'écran" }),
            h("span", {
              text: "Indicateur toujours au premier plan qui affiche la lettre du mode actif et ne prend pas le focus.",
            }),
          ),
          overlaySwitch,
        ),
        h(
          "div",
          { class: "settings-row" },
          h(
            "div",
            { class: "field" },
            h("label", { for: "overlay-size-input", text: "Taille" }),
            h("div", { class: "range-field" }, overlaySizeRange, overlaySizeValue),
          ),
          h(
            "div",
            { class: "field" },
            h("label", { for: "overlay-opacity-input", text: "Opacité" }),
            h("div", { class: "range-field" }, overlayOpacityRange, overlayOpacityValue),
          ),
        ),
        h(
          "div",
          { class: "settings-row" },
          h(
            "div",
            { class: "field" },
            h("label", { for: "overlay-margin-x-input", text: "Marge droite (px)" }),
            overlayMarginX,
          ),
          h(
            "div",
            { class: "field" },
            h("label", { for: "overlay-margin-y-input", text: "Marge bas (px)" }),
            overlayMarginY,
          ),
        ),
        h(
          "div",
          { class: "settings-row" },
          h(
            "div",
            { class: "field" },
            h("label", { for: "overlay-background-input", text: "Haut du dégradé" }),
            overlayBackground,
          ),
          h(
            "div",
            { class: "field" },
            h("label", { for: "overlay-background-to-input", text: "Bas du dégradé" }),
            overlayBackgroundTo,
          ),
          h(
            "div",
            { class: "field" },
            h("label", { for: "overlay-text-color-input", text: "Couleur du texte" }),
            overlayTextColor,
          ),
        ),
        h(
          "div",
          { class: "field" },
          h("span", { class: "field-label", text: "Lettre par mode" }),
          overlayLabelRows,
          h("span", {
            class: "field-hint",
            text: "Laisse vide pour afficher la première lettre du mode. La liste vient du profil actif.",
          }),
        ),
        h(
          "div",
          { class: "overlay-preview-row" },
          overlayPreview,
          h("span", {
            class: "field-hint",
            text: "Aperçu avec le mode actuel. Les réglages sont appliqués à l'écran dès l'enregistrement.",
          }),
        ),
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
    cursorRange.id = "cursor-speed-input";
    cursorRatioRange.id = "cursor-ratio-input";
    overlaySizeRange.id = "overlay-size-input";
    overlayOpacityRange.id = "overlay-opacity-input";
    overlayMarginX.id = "overlay-margin-x-input";
    overlayMarginY.id = "overlay-margin-y-input";
    overlayBackground.id = "overlay-background-input";
    overlayBackgroundTo.id = "overlay-background-to-input";
    overlayTextColor.id = "overlay-text-color-input";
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
        cursor: { speed: form.cursor.speed, x_ratio: form.cursor.x_ratio },
        hotkeys: { toggle_joy: (form.hotkeys.toggle_joy || "").trim() },
        overlay: {
          enabled: Boolean(form.overlay.enabled),
          size: form.overlay.size,
          margin_x: form.overlay.margin_x,
          margin_y: form.overlay.margin_y,
          opacity: form.overlay.opacity,
          background: form.overlay.background,
          background_to: form.overlay.background_to,
          text_color: form.overlay.text_color,
          labels: { ...form.overlay.labels },
        },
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
