import { api } from "./api.js";

const listeners = new Set();

export const state = {
  status: null,
  settings: null,
  offline: false,
};

export const defaultSettings = {
  ui: { theme: "dark", font_size: 15 },
  app: { profile: "afirst", joy_on_start: true },
  hotkeys: { toggle_joy: "<ctrl>+<alt>+j" },
};

function emit() {
  for (const listener of listeners) {
    try {
      listener(state);
    } catch (error) {
      console.error("State listener failed", error);
    }
  }
}

export function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function setStatus(status) {
  state.status = status;
  state.offline = false;
  emit();
}

export function markOffline() {
  state.offline = true;
  emit();
}

export function setSettings(settings) {
  state.settings = settings;
  emit();
}

export function applyAppearance(settings = state.settings) {
  const ui = { ...defaultSettings.ui, ...(settings && settings.ui ? settings.ui : {}) };
  const theme = ui.theme === "light" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.setProperty("--font-base", `${ui.font_size || 15}px`);
  try {
    localStorage.setItem("joyflow-theme", theme);
  } catch (error) {
    /* ignore storage errors */
  }
}

/** Fetch a fresh status; throws on network/API errors (callers show toasts). */
export async function refreshStatus() {
  const status = await api.status();
  setStatus(status);
  return status;
}
