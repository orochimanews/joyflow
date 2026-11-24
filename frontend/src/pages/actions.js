import { api } from "../api.js";
import { h, pageHeader } from "../lib/dom.js";
import { icon } from "../lib/icons.js";
import { plural, TRIGGER_LABELS } from "../lib/format.js";
import { state } from "../store.js";
import { showToast } from "../ui/toast.js";

function modeLabel(mode) {
  if (mode === "*") return "Global";
  return mode.charAt(0).toUpperCase() + mode.slice(1);
}

export function mount(root) {
  const page = h("div", { class: "page" });
  root.appendChild(page);

  let data = null;
  let filter = "all";
  let loading = false;

  const banner = h("div");
  const filterRow = h("div", { class: "chip-row" });
  const content = h("div");

  const reloadButton = h(
    "button",
    { type: "button", class: "btn btn-secondary", onclick: reloadProfile },
    icon("refresh", 16),
    "Recharger",
  );
  const editButton = h(
    "button",
    { type: "button", class: "btn btn-secondary", onclick: openActionsFile },
    icon("edit", 16),
    "Éditer main.toml",
  );

  page.append(
    pageHeader("Actions", "Liaisons entre la manette et les commandes.", [editButton, reloadButton]),
    banner,
    filterRow,
    content,
  );

  async function openActionsFile() {
    const profile = data ? data.profile : state.status ? state.status.profile : "";
    if (!profile) return;
    try {
      await api.openProfileFile(profile, "actions/main.toml");
    } catch (error) {
      showToast(error.message || "Impossible d'ouvrir main.toml.", "error");
    }
  }

  async function reloadProfile() {
    try {
      const result = await api.reloadProfile();
      const errors = result.errors || [];
      showToast(
        errors.length ? `Profil rechargé avec ${plural(errors.length, "erreur")}.` : "Profil rechargé.",
        errors.length ? "warning" : "success",
      );
      await load();
    } catch (error) {
      showToast(error.message || "Impossible de recharger le profil.", "error");
    }
  }

  async function load() {
    if (loading) return;
    loading = true;
    content.innerHTML = "";
    content.appendChild(h("p", { class: "card-note", text: "Chargement des actions…" }));
    try {
      data = await api.actions();
      if (filter !== "all" && !data.modes.some((mode) => mode.name === filter) && filter !== "*") {
        filter = "all";
      }
      renderFilters();
      renderActions();
      renderBanner();
    } catch (error) {
      content.innerHTML = "";
      content.appendChild(h("p", { class: "card-note", text: "Impossible de charger les actions." }));
      showToast(error.message || "Impossible de charger les actions.", "error");
    } finally {
      loading = false;
    }
  }

  function renderBanner() {
    banner.innerHTML = "";
    if (!data) return;
    const errors = data.errors || [];
    const warnings = data.warnings || [];
    if (errors.length) {
      banner.appendChild(
        h(
          "div",
          { class: "banner banner-error" },
          icon("alert", 17),
          h(
            "div",
            {},
            h("strong", { text: `${plural(errors.length, "erreur")} dans le profil` }),
            h("ul", {}, ...errors.slice(0, 8).map((message) => h("li", { text: message }))),
            errors.length > 8 ? h("p", { class: "small", text: `… et ${errors.length - 8} autre(s).` }) : null,
          ),
        ),
      );
    } else if (warnings.length) {
      banner.appendChild(
        h(
          "div",
          { class: "banner banner-warn" },
          icon("alert", 17),
          h("div", {}, h("strong", { text: `${plural(warnings.length, "avertissement")}` }), ` ${warnings[0]}`),
        ),
      );
    }
  }

  function renderFilters() {
    filterRow.innerHTML = "";
    if (!data) return;
    const countAll = data.actions.length;
    filterRow.appendChild(
      h(
        "button",
        { type: "button", class: `chip ${filter === "all" ? "active" : ""}`, onclick: () => setFilter("all") },
        "Tous",
        h("span", { class: "chip-count", text: String(countAll) }),
      ),
    );
    for (const mode of data.modes) {
      const count = data.actions.filter((action) => action.mode === mode.name).length;
      filterRow.appendChild(
        h(
          "button",
          {
            type: "button",
            class: `chip ${filter === mode.name ? "active" : ""}`,
            onclick: () => setFilter(mode.name),
          },
          modeLabel(mode.name),
          mode.behavior === "oneshot" ? h("span", { class: "chip-count", text: "oneshot" }) : null,
          h("span", { class: "chip-count", text: String(count) }),
        ),
      );
    }
    const globals = data.actions.filter((action) => action.mode === "*").length;
    if (globals) {
      filterRow.appendChild(
        h(
          "button",
          { type: "button", class: `chip ${filter === "*" ? "active" : ""}`, onclick: () => setFilter("*") },
          "Global",
          h("span", { class: "chip-count", text: String(globals) }),
        ),
      );
    }
  }

  function setFilter(value) {
    filter = value;
    renderFilters();
    renderActions();
  }

  function renderActions() {
    content.innerHTML = "";
    if (!data) return;
    const actions = data.actions.filter((action) => filter === "all" || action.mode === filter);
    if (!actions.length) {
      content.appendChild(h("p", { class: "card-note", text: "Aucune action pour ce filtre." }));
      return;
    }
    const groups = new Map();
    for (const action of actions) {
      if (!groups.has(action.mode)) groups.set(action.mode, []);
      groups.get(action.mode).push(action);
    }
    const order = [...data.modes.map((mode) => mode.name)];
    if (groups.has("*")) order.push("*");
    for (const mode of order) {
      const modeActions = groups.get(mode);
      if (!modeActions || !modeActions.length) continue;
      content.appendChild(
        h(
          "h2",
          { class: "category-head", text: `${modeLabel(mode)} · ${plural(modeActions.length, "action")}` },
        ),
      );
      const list = h("div", { class: "action-list", style: { marginTop: "8px", marginBottom: "10px" } });
      for (const action of modeActions) {
        const errorList = action.errors || [];
        list.appendChild(
          h(
            "article",
            { class: `action-row ${errorList.length ? "has-errors" : ""}` },
            h(
              "div",
              { class: "action-name" },
              h("strong", { text: action.label || action.name }),
              h("span", { text: action.label ? action.name : `mode ${modeLabel(action.mode)}` }),
            ),
            h(
              "div",
              { class: "action-input" },
              action.button
                ? h("span", { class: "input-tag", text: action.button })
                : h("span", { class: "input-tag unbound", text: "Non liée" }),
              h("span", { class: "badge", text: TRIGGER_LABELS[action.trigger] || action.trigger }),
              action.enabled ? null : h("span", { class: "badge badge-off", text: "désactivée" }),
            ),
            h(
              "div",
              { class: "action-commands" },
              ...(action.commands.length
                ? action.commands.map((command) => h("code", { class: "code-line", text: command }))
                : [h("span", { class: "card-note", text: "Aucune commande" })]),
            ),
            errorList.length
              ? h("div", { class: "action-errors", text: errorList.join(" · ") })
              : null,
          ),
        );
      }
      content.appendChild(list);
    }
  }

  load();
  return () => {
    data = null;
  };
}
