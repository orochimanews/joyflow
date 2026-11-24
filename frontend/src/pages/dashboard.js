import { api } from "../api.js";
import { h, pageHeader } from "../lib/dom.js";
import { icon } from "../lib/icons.js";
import { formatUptime, localTime, plural } from "../lib/format.js";
import { refreshStatus, state, subscribe } from "../store.js";
import { showToast } from "../ui/toast.js";

function modeLabel(mode) {
  if (!mode) return "—";
  if (mode === "*") return "Global";
  return mode.charAt(0).toUpperCase() + mode.slice(1);
}

export function mount(root) {
  const page = h("div", { class: "page" });
  root.appendChild(page);

  const banner = h("div", { class: "banner-slot" });
  const joyTitle = h("strong", { text: "Contrôle Joy" });
  const joySubtitle = h("span", { text: "Chargement de l'état…" });
  const switchNode = h("span", { class: "switch", "aria-hidden": "true" });
  const joySwitch = h(
    "button",
    {
      type: "button",
      class: "joy-switch",
      role: "switch",
      "aria-checked": "false",
      "aria-label": "Activer ou désactiver le contrôle Joy",
      onclick: toggleJoy,
    },
    h("span", { class: "joy-power" }, icon("power", 24)),
    h("span", { class: "joy-switch-text" }, joyTitle, joySubtitle),
    switchNode,
  );

  const gamepadValue = h("div", { class: "stat-value", text: "—" });
  const profileValue = h("div", { class: "stat-value", text: "—" });
  const modeValue = h("div", { class: "stat-value", text: "—" });
  const uptimeValue = h("div", { class: "stat-value", text: "—" });
  const dragBadge = h("span", { class: "badge badge-info", text: "Drag actif" });
  dragBadge.hidden = true;

  const modeRow = h("div", { class: "mode-row" });
  let modeSignature = "";
  let modePending = false;

  const activityList = h("div", { class: "activity-list" });
  const statsList = h("div", { class: "stat-list" });

  const hero = h(
    "section",
    { class: "joy-card" },
    joySwitch,
    h(
      "div",
      { class: "stat-row" },
      h("div", { class: "stat" }, h("div", { class: "stat-label", text: "Manette" }), gamepadValue),
      h("div", { class: "stat" }, h("div", { class: "stat-label", text: "Profil" }), profileValue),
      h("div", { class: "stat" }, h("div", { class: "stat-label", text: "Mode" }), h("div", { class: "stat-value" }, modeValue, " ", dragBadge)),
      h("div", { class: "stat" }, h("div", { class: "stat-label", text: "Actif depuis" }), uptimeValue),
    ),
    modeRow,
  );

  const refreshExtras = h(
    "button",
    {
      type: "button",
      class: "icon-btn",
      title: "Rafraîchir l'activité",
      "aria-label": "Rafraîchir l'activité",
      onclick: () => loadExtras(),
    },
    icon("refresh", 17),
  );

  const grid = h(
    "div",
    { class: "grid grid-2" },
    h(
      "section",
      { class: "card" },
      h("div", { class: "card-head" }, h("h2", { class: "card-title" }, icon("list", 16), "Activité récente"), refreshExtras),
      activityList,
    ),
    h(
      "section",
      { class: "card" },
      h("div", { class: "card-head" }, h("h2", { class: "card-title" }, icon("zap", 16), "Actions fréquentes")),
      statsList,
      h(
        "div",
        { class: "quick-links", style: { marginTop: "12px" } },
        h(
          "button",
          { type: "button", class: "btn btn-secondary btn-sm", onclick: reloadProfile },
          icon("refresh", 15),
          "Recharger le profil",
        ),
        h(
          "button",
          { type: "button", class: "btn btn-ghost btn-sm", onclick: openActions },
          icon("edit", 15),
          "Éditer actions.toml",
        ),
        h(
          "button",
          { type: "button", class: "btn btn-ghost btn-sm", onclick: openData },
          icon("folder", 15),
          "Dossier data",
        ),
      ),
    ),
  );

  page.append(
    pageHeader("Accueil", "Contrôle à la manette, en un coup d'œil.", [
      h(
        "a",
        { class: "btn btn-secondary", href: "#/manette" },
        icon("gamepad", 17),
        "Tester la manette",
      ),
    ]),
    banner,
    hero,
    grid,
  );

  function renderBanner() {
    banner.innerHTML = "";
    if (state.offline) {
      banner.appendChild(
        h(
          "div",
          { class: "banner banner-error" },
          icon("alert", 17),
          h("div", {}, h("strong", { text: "Serveur Joyflow injoignable." }), " Vérifie que le programme est lancé."),
        ),
      );
      return;
    }
    const errors = (state.status && state.status.config_errors) || [];
    if (errors.length) {
      banner.appendChild(
        h(
          "div",
          { class: "banner banner-warn" },
          icon("alert", 17),
          h(
            "div",
            {},
            h("strong", { text: "Erreurs dans le profil :" }),
            h("ul", {}, ...errors.slice(0, 5).map((message) => h("li", { text: message }))),
            errors.length > 5 ? h("p", { class: "small", text: `… et ${errors.length - 5} autre(s).` }) : null,
          ),
        ),
      );
    }
  }

  async function selectMode(mode) {
    if (modePending || !state.status) return;
    modePending = true;
    try {
      await api.setMode(mode);
      await refreshStatus();
      showToast(`Mode « ${modeLabel(mode)} » activé.`, "success");
    } catch (error) {
      showToast(error.message || "Impossible de changer de mode.", "error");
    } finally {
      modePending = false;
      renderModes();
    }
  }

  function renderModes() {
    const status = state.status;
    const modes = status ? status.modes : [];
    const signature = modes.join("|");
    if (signature !== modeSignature) {
      modeSignature = signature;
      modeRow.innerHTML = "";
      for (const mode of modes) {
        modeRow.appendChild(
          h(
            "button",
            {
              type: "button",
              class: "chip",
              dataset: { mode },
              onclick: () => selectMode(mode),
            },
            modeLabel(mode),
          ),
        );
      }
    }
    for (const chip of modeRow.querySelectorAll(".chip")) {
      chip.classList.toggle("active", Boolean(status) && chip.dataset.mode === status.mode);
    }
  }

  function sync() {
    const status = state.status;
    renderBanner();
    if (!status) {
      joyTitle.textContent = state.offline ? "Serveur hors ligne" : "Contrôle Joy";
      joySubtitle.textContent = state.offline ? "Impossible de joindre Joyflow." : "Chargement…";
      joySwitch.classList.remove("on");
      joySwitch.setAttribute("aria-checked", "false");
      gamepadValue.textContent = "—";
      profileValue.textContent = "—";
      modeValue.textContent = "—";
      uptimeValue.textContent = "—";
      modeRow.innerHTML = "";
      modeSignature = "";
      dragBadge.hidden = true;
      return;
    }
    const enabled = Boolean(status.joy_enabled);
    joySwitch.classList.toggle("on", enabled);
    joySwitch.setAttribute("aria-checked", String(enabled));
    joyTitle.textContent = enabled ? "Contrôle Joy activé" : "Contrôle Joy désactivé";
    const pad = status.gamepad || {};
    const padText = pad.connected ? pad.name : "Aucune manette détectée";
    joySubtitle.textContent = `${status.profile} · mode ${modeLabel(status.mode)} · ${padText}`;
    gamepadValue.textContent = pad.connected ? pad.name : "Hors ligne";
    profileValue.textContent = status.profile || "—";
    modeValue.textContent = modeLabel(status.mode);
    uptimeValue.textContent = formatUptime(status.uptime_s);
    dragBadge.hidden = !status.drag_active;
    renderModes();
  }

  async function toggleJoy() {
    if (!state.status) return;
    const target = !state.status.joy_enabled;
    joySwitch.disabled = true;
    try {
      await api.setJoy(target);
      await refreshStatus();
      showToast(target ? "Contrôle Joy activé." : "Contrôle Joy désactivé.", "success");
    } catch (error) {
      showToast(error.message || "Impossible de changer l'état Joy.", "error");
    } finally {
      joySwitch.disabled = false;
    }
  }

  async function reloadProfile() {
    try {
      const result = await api.reloadProfile();
      await refreshStatus();
      renderModes();
      const errorCount = (result.errors || []).length;
      if (errorCount) showToast(`Profil rechargé avec ${plural(errorCount, "erreur")}.`, "warning");
      else showToast("Profil rechargé.", "success");
      loadExtras();
    } catch (error) {
      showToast(error.message || "Impossible de recharger le profil.", "error");
    }
  }

  async function openData() {
    try {
      await api.openData();
    } catch (error) {
      showToast(error.message || "Impossible d'ouvrir le dossier data.", "error");
    }
  }

  async function openActions() {
    if (!state.status) return;
    try {
      await api.openProfileFile(state.status.profile, "actions.toml");
    } catch (error) {
      showToast(error.message || "Impossible d'ouvrir actions.toml.", "error");
    }
  }

  async function loadExtras() {
    const [logsResult, statsResult] = await Promise.allSettled([api.logs(5), api.stats(5)]);
    activityList.innerHTML = "";
    statsList.innerHTML = "";
    if (logsResult.status === "fulfilled") {
      const events = logsResult.value.events || [];
      if (!events.length) {
        activityList.appendChild(h("p", { class: "card-note", text: "Aucune activité enregistrée pour le moment." }));
      } else {
        for (const event of events) {
          activityList.appendChild(
            h(
              "div",
              { class: "activity-item", title: event.created_at },
              h("span", { class: "activity-time", text: localTime(event.created_at) }),
              h("span", { class: "activity-text", text: event.message }),
            ),
          );
        }
      }
    } else {
      activityList.appendChild(h("p", { class: "card-note", text: "Journal indisponible." }));
    }

    if (statsResult.status === "fulfilled") {
      const actions = statsResult.value.top_actions || [];
      if (!actions.length) {
        statsList.appendChild(h("p", { class: "card-note", text: "Les actions que tu utilises apparaîtront ici." }));
      } else {
        for (const action of actions) {
          statsList.appendChild(
            h(
              "div",
              { class: "stat-item" },
              h("span", { class: "mono", text: action.name }),
              h("span", { class: "count", text: String(action.count) }),
            ),
          );
        }
      }
    } else {
      statsList.appendChild(h("p", { class: "card-note", text: "Statistiques indisponibles." }));
    }
  }

  const unsubscribe = subscribe(sync);
  sync();
  loadExtras();

  return () => {
    unsubscribe();
  };
}
