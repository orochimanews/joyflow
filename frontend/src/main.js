import "./styles/main.css";

import { api } from "./api.js";
import { h } from "./lib/dom.js";
import { icon } from "./lib/icons.js";
import { applyAppearance, defaultSettings, markOffline, setSettings, setStatus, state, subscribe } from "./store.js";
import { showToast } from "./ui/toast.js";
import * as dashboard from "./pages/dashboard.js";
import * as gamepadPage from "./pages/gamepad.js";
import * as actionsPage from "./pages/actions.js";
import * as commandsPage from "./pages/commands.js";
import * as profilesPage from "./pages/profiles.js";
import * as logsPage from "./pages/logs.js";
import * as settingsPage from "./pages/settings.js";

const ROUTES = [
  { id: "accueil", label: "Accueil", icon: "home", page: dashboard, title: "Accueil" },
  { id: "manette", label: "Manette", icon: "gamepad", page: gamepadPage, title: "Manette" },
  { id: "actions", label: "Actions", icon: "sliders", page: actionsPage, title: "Actions" },
  { id: "commandes", label: "Commandes", icon: "terminal", page: commandsPage, title: "Commandes" },
  { id: "profils", label: "Profils", icon: "layers", page: profilesPage, title: "Profils" },
  { id: "journal", label: "Journal", icon: "list", page: logsPage, title: "Journal" },
  { id: "parametres", label: "Paramètres", icon: "gear", page: settingsPage, title: "Paramètres" },
];

const APP_TITLE = "Joyflow";
let activeCleanup = null;
let menuOpen = false;
let themeButton = null;
let joyPill = null;
let navElement = null;
let menuButton = null;
let pollTimer = null;
let polling = false;

function routeFromHash() {
  const hash = window.location.hash.replace(/^#\/?/, "");
  return ROUTES.find((route) => route.id === hash) || ROUTES[0];
}

function buildNav() {
  navElement = document.getElementById("main-nav");
  navElement.innerHTML = "";
  for (const route of ROUTES) {
    navElement.appendChild(
      h(
        "a",
        {
          class: "nav-link",
          href: `#/${route.id}`,
          dataset: { route: route.id },
          title: route.label,
          onclick: () => setMenuOpen(false),
        },
        icon(route.icon, 20),
        h("span", { class: "nav-link-label", text: route.label }),
      ),
    );
  }
}

function buildHeader() {
  const brand = document.getElementById("brand-icon");
  brand.appendChild(icon("gamepad", 26));

  joyPill = document.getElementById("joy-pill");
  joyPill.addEventListener("click", toggleJoy);
  themeButton = document.getElementById("theme-toggle");
  themeButton.addEventListener("click", toggleTheme);
  menuButton = document.getElementById("menu-toggle");
  menuButton.appendChild(icon("menu", 22));
  menuButton.addEventListener("click", () => setMenuOpen(!menuOpen));

  document.addEventListener("pointerdown", (event) => {
    if (menuOpen && !document.getElementById("topbar").contains(event.target)) setMenuOpen(false);
  });
  window.addEventListener("resize", () => {
    if (window.innerWidth > 860) setMenuOpen(false);
  });
}

function setMenuOpen(open) {
  menuOpen = open;
  navElement.classList.toggle("open", open);
  document.getElementById("topbar").classList.toggle("menu-open", open);
  menuButton.setAttribute("aria-expanded", String(open));
  menuButton.setAttribute("aria-label", open ? "Fermer le menu" : "Ouvrir le menu");
  menuButton.innerHTML = "";
  menuButton.appendChild(icon(open ? "x" : "menu", 22));
}

function updateNav(route) {
  for (const link of navElement.querySelectorAll(".nav-link")) {
    const active = link.dataset.route === route.id;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

function navigate() {
  const route = routeFromHash();
  if (!window.location.hash) {
    history.replaceState(null, "", `#/${route.id}`);
  }
  if (activeCleanup) {
    try {
      activeCleanup();
    } catch (error) {
      console.error("Page cleanup failed", error);
    }
    activeCleanup = null;
  }
  updateNav(route);
  document.title = `${route.title} · ${APP_TITLE}`;
  const view = document.getElementById("view");
  view.innerHTML = "";
  const cleanup = route.page.mount(view);
  activeCleanup = typeof cleanup === "function" ? cleanup : null;
  setMenuOpen(false);
  window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
}

function refreshHeader() {
  if (!themeButton) return;
  const theme = (state.settings || defaultSettings).ui.theme;
  themeButton.innerHTML = "";
  themeButton.appendChild(icon(theme === "light" ? "moon" : "sun", 20));
  themeButton.setAttribute(
    "title",
    theme === "light" ? "Passer au thème sombre" : "Passer au thème clair",
  );

  if (!joyPill) return;
  const enabled = Boolean(state.status && state.status.joy_enabled);
  joyPill.classList.toggle("on", enabled);
  joyPill.classList.toggle("offline", state.offline);
  joyPill.setAttribute("aria-pressed", String(enabled));
  joyPill.querySelector(".joy-label").textContent = state.offline ? "Hors ligne" : enabled ? "Joy ON" : "Joy OFF";
  joyPill.title = state.offline
    ? "Serveur Joyflow injoignable"
    : enabled
      ? "Désactiver le contrôle Joy"
      : "Activer le contrôle Joy";
}

async function toggleJoy() {
  if (!state.status || state.offline) {
    showToast("Serveur Joyflow injoignable : impossible de changer l'état Joy.", "error");
    return;
  }
  const target = !state.status.joy_enabled;
  joyPill.disabled = true;
  try {
    await api.setJoy(target);
    const status = await api.status();
    setStatus(status);
    showToast(target ? "Contrôle Joy activé." : "Contrôle Joy désactivé.", "success");
  } catch (error) {
    showToast(error.message || "Impossible de changer l'état Joy.", "error");
  } finally {
    joyPill.disabled = false;
  }
}

async function toggleTheme() {
  const current = (state.settings || defaultSettings).ui.theme;
  const next = current === "light" ? "dark" : "light";
  const previous = state.settings || defaultSettings;
  const nextSettings = {
    ...previous,
    ui: { ...previous.ui, theme: next },
  };
  setSettings(nextSettings);
  applyAppearance(nextSettings);
  refreshHeader();
  try {
    const response = await api.saveSettings({ ui: nextSettings.ui });
    setSettings(response.settings);
    applyAppearance(response.settings);
    refreshHeader();
  } catch (error) {
    setSettings(previous);
    applyAppearance(previous);
    refreshHeader();
    showToast(error.message || "Impossible d'enregistrer le thème.", "error");
  }
}

async function loadSettings() {
  try {
    const data = await api.settings();
    setSettings(data.settings);
    applyAppearance(data.settings);
    if (data.load_error) {
      showToast("Le fichier settings.toml est invalide : valeurs par défaut utilisées.", "warning");
    }
  } catch (error) {
    setSettings(defaultSettings);
    applyAppearance(defaultSettings);
    showToast("Paramètres inaccessibles, valeurs par défaut utilisées.", "warning");
  }
  refreshHeader();
}

async function pollStatus({ initial = false } = {}) {
  if (polling) return;
  polling = true;
  try {
    const status = await api.status();
    const wasOffline = state.offline;
    setStatus(status);
    if (wasOffline && !initial) showToast("Connexion au serveur rétablie.", "success");
  } catch (error) {
    if (!state.offline) {
      markOffline();
      showToast("Serveur Joyflow injoignable. Vérifie que le programme est lancé.", "error");
    } else {
      markOffline();
    }
  } finally {
    polling = false;
  }
}

function setupShortcuts() {
  document.addEventListener("keydown", (event) => {
    const mod = event.ctrlKey || event.metaKey;
    if (mod && !event.altKey && !event.shiftKey) {
      if (event.code === "Digit9") {
        event.preventDefault();
        window.location.hash = `#/${ROUTES[ROUTES.length - 1].id}`;
        return;
      }
      const match = /^Digit([1-8])$/.exec(event.code);
      if (match) {
        const index = Number(match[1]) - 1;
        if (ROUTES[index]) {
          event.preventDefault();
          window.location.hash = `#/${ROUTES[index].id}`;
        }
        return;
      }
    }
    if (event.key === "Escape") {
      if (menuOpen) {
        setMenuOpen(false);
        return;
      }
      const element = document.activeElement;
      if (element && ["INPUT", "TEXTAREA", "SELECT"].includes(element.tagName)) {
        element.blur();
      }
    }
  });
}

async function boot() {
  buildHeader();
  buildNav();
  refreshHeader();
  subscribe(refreshHeader);
  setupShortcuts();
  await loadSettings();
  window.addEventListener("hashchange", navigate);
  navigate();
  await pollStatus({ initial: true });
  pollTimer = window.setInterval(() => {
    if (!document.hidden) pollStatus();
  }, 1500);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) pollStatus();
  });
  window.addEventListener("beforeunload", () => {
    if (pollTimer) window.clearInterval(pollTimer);
  });
}

boot().catch((error) => {
  console.error(error);
  showToast("Erreur au démarrage de l'interface.", "error");
});
