import { api } from "../api.js";
import { h, pageHeader } from "../lib/dom.js";
import { icon } from "../lib/icons.js";
import { state } from "../store.js";
import { showToast } from "../ui/toast.js";

export function mount(root) {
  const page = h("div", { class: "page" });
  root.appendChild(page);

  const banner = h("div");
  const deviceName = h("strong", { text: "Recherche de manette…" });
  const deviceBadge = h("span", { class: "badge", text: "—" });
  const deviceMeta = h("p", { class: "card-note", text: "" });
  const padGrid = h("div", { class: "pad-grid" });
  const axisList = h("div", { class: "axis-list" });
  const hatValue = h("span", { class: "mono", text: "(0, 0)" });
  const mappingBox = h("div", { class: "mapping-columns" });
  const mappingSource = h("p", { class: "card-note", text: "" });

  let lastButtonCount = -1;
  let polling = false;
  let stopped = false;
  let timer = null;
  let lastSnapshot = null;

  const openFile = async () => {
    const profile = state.status ? state.status.profile : "afirst";
    try {
      await api.openProfileFile(profile, "gamepad.toml");
    } catch (error) {
      showToast(error.message || "Impossible d'ouvrir gamepad.toml.", "error");
    }
  };

  const reload = async () => {
    try {
      const result = await api.reloadProfile();
      showToast(
        (result.errors || []).length
          ? "Profil rechargé, mais le mapping contient des erreurs."
          : "Profil et mapping rechargés.",
        (result.errors || []).length ? "warning" : "success",
      );
    } catch (error) {
      showToast(error.message || "Impossible de recharger le profil.", "error");
    }
  };

  page.append(
    pageHeader("Manette", "Appuie sur les boutons pour vérifier le mapping.", [
      h("button", { type: "button", class: "btn btn-secondary", onclick: openFile }, icon("edit", 16), "Éditer gamepad.toml"),
      h("button", { type: "button", class: "btn btn-primary", onclick: reload }, icon("refresh", 16), "Recharger"),
    ]),
    banner,
    h(
      "section",
      { class: "card" },
      h("div", { class: "card-head" }, h("h2", { class: "card-title" }, icon("gamepad", 16), "Périphérique"), deviceBadge),
      h("div", { class: "device-line" }, deviceName),
      deviceMeta,
    ),
    h(
      "div",
      { class: "grid grid-2" },
      h(
        "section",
        { class: "card" },
        h("div", { class: "card-head" }, h("h2", { class: "card-title" }, icon("sliders", 16), "Boutons bruts"), hatValue),
        padGrid,
        h("p", { class: "card-note", style: { marginTop: "10px" } }, "Les index correspondent à [buttons] dans gamepad.toml."),
      ),
      h(
        "section",
        { class: "card" },
        h("div", { class: "card-head" }, h("h2", { class: "card-title" }, icon("move", 16), "Axes")),
        axisList,
        h("p", { class: "card-note", style: { marginTop: "10px" } }, "Gâchettes : -1 au repos, +1 à fond sur ce type de manette."),
      ),
    ),
    h(
      "section",
      { class: "card" },
      h("div", { class: "card-head" }, h("h2", { class: "card-title" }, icon("layers", 16), "Mapping actif")),
      mappingSource,
      mappingBox,
    ),
  );

  async function poll() {
    if (polling || stopped || document.hidden) return;
    polling = true;
    try {
      const snapshot = await api.gamepad();
      lastSnapshot = snapshot;
      render(snapshot);
      banner.innerHTML = "";
    } catch (error) {
      banner.innerHTML = "";
      banner.appendChild(
        h(
          "div",
          { class: "banner banner-error" },
          icon("alert", 17),
          h("div", { text: error.message || "Impossible de lire la manette." }),
        ),
      );
    } finally {
      polling = false;
    }
  }

  function render(snapshot) {
    const connected = Boolean(snapshot.connected);
    deviceName.textContent = snapshot.name || (connected ? "Manette" : "Aucune manette détectée");
    deviceBadge.textContent = connected ? "Connectée" : "Déconnectée";
    deviceBadge.className = `badge ${connected ? "badge-on" : "badge-off"}`;
    deviceMeta.textContent = connected
      ? `Index ${snapshot.index} · ${snapshot.button_count} boutons · ${snapshot.axis_count} axes`
      : snapshot.error || "Branche une manette puis attends deux secondes (détection automatique).";

    const mapping = snapshot.mapping || { buttons: {}, axes: {} };
    mappingSource.textContent = "Index brut entre parenthèses ; modifie gamepad.toml si un bouton ne réagit pas.";
    renderMapping(mapping);

    const buttonCount = snapshot.button_count || 0;
    if (buttonCount !== lastButtonCount) {
      lastButtonCount = buttonCount;
      padGrid.innerHTML = "";
      if (!buttonCount) {
        padGrid.appendChild(h("p", { class: "card-note", text: "Aucun bouton à afficher." }));
      } else {
        const reverse = {};
        for (const [name, index] of Object.entries(mapping.buttons || {})) {
          if (!(index in reverse)) reverse[index] = name;
        }
        for (let index = 0; index < buttonCount; index += 1) {
          padGrid.appendChild(
            h(
              "div",
              { class: "pad-key", dataset: { index: String(index) } },
              h("span", { class: "pad-name", text: reverse[index] ? `${reverse[index]} · ${index}` : `bouton ${index}` }),
              h("span", { class: "pad-value", text: "0" }),
            ),
          );
        }
      }
    }
    const pressed = new Set(snapshot.buttons || []);
    for (const node of padGrid.querySelectorAll(".pad-key")) {
      const index = Number(node.dataset.index);
      const isPressed = pressed.has(index);
      node.classList.toggle("pressed", isPressed);
      node.querySelector(".pad-value").textContent = isPressed ? "1" : "0";
    }

    const axes = snapshot.axes || [];
    axisList.innerHTML = "";
    if (!axes.length) {
      axisList.appendChild(h("p", { class: "card-note", text: "Aucun axe à afficher." }));
    } else {
      const axisNames = Object.fromEntries(Object.entries(mapping.axes || {}).map(([name, index]) => [index, name]));
      axes.forEach((value, index) => {
        const percent = Math.max(0, Math.min(100, ((Number(value) + 1) / 2) * 100));
        axisList.appendChild(
          h(
            "div",
            { class: "axis-row" },
            h("span", { class: "axis-name", text: axisNames[index] ? `${axisNames[index]} (${index})` : `axe ${index}` }),
            h("div", { class: "progress" }, h("span", { class: "progress-fill", style: { width: `${percent}%` } })),
            h("span", { class: "axis-value", text: Number(value).toFixed(2) }),
          ),
        );
      });
    }
    hatValue.textContent = `hat ${JSON.stringify(snapshot.hat || [0, 0])}`;
  }

  function renderMapping(mapping) {
    mappingBox.innerHTML = "";
    const groups = [
      ["Boutons", mapping.buttons || {}],
      ["Axes", mapping.axes || {}],
    ];
    for (const [title, entries] of groups) {
      const items = Object.entries(entries);
      mappingBox.appendChild(
        h(
          "div",
          { class: "mapping-group" },
          h("h3", { text: title }),
          h(
            "div",
            { class: "mapping-list" },
            ...(items.length
              ? items.map(([name, index]) =>
                  h("div", { class: "mapping-item" }, h("span", { text: name }), h("code", { text: String(index) })),
                )
              : [h("p", { class: "card-note", text: "—" })]),
          ),
        ),
      );
    }
  }

  timer = window.setInterval(poll, 250);
  poll();

  return () => {
    stopped = true;
    if (timer) window.clearInterval(timer);
    lastSnapshot = null;
  };
}
