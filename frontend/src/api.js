const BASE = "/api";

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function detailToMessage(detail) {
  if (!detail) return "Erreur inconnue.";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        const location = Array.isArray(item.loc) ? item.loc.filter((part) => part !== "body").join(".") : "";
        return `${location ? `${location} : ` : ""}${item.msg || JSON.stringify(item)}`;
      })
      .join(" · ");
  }
  return JSON.stringify(detail);
}

async function request(path, { method = "GET", body, timeout = 15000 } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(`${BASE}${path}`, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
    const text = await response.text();
    let payload = null;
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (error) {
        payload = { detail: text };
      }
    }
    if (!response.ok) {
      throw new ApiError(detailToMessage(payload && payload.detail), response.status);
    }
    return payload;
  } catch (error) {
    if (error.name === "AbortError") {
      throw new ApiError("Le serveur Joyflow ne répond pas (délai dépassé).", 0);
    }
    if (error instanceof ApiError) throw error;
    throw new ApiError("Connexion au serveur Joyflow impossible.", 0);
  } finally {
    clearTimeout(timer);
  }
}

export const api = {
  health: () => request("/health"),
  status: () => request("/status"),
  setJoy: (enabled) => request("/joy", { method: "POST", body: { enabled } }),
  toggleJoy: () => request("/joy/toggle", { method: "POST" }),
  setMode: (name) => request("/mode", { method: "POST", body: { name } }),
  gamepad: () => request("/gamepad"),
  stats: (limit = 6) => request(`/stats?limit=${limit}`),

  profiles: () => request("/profiles"),
  createProfile: (payload) => request("/profiles", { method: "POST", body: payload }),
  activateProfile: (name) => request(`/profiles/${encodeURIComponent(name)}/activate`, { method: "POST" }),
  deleteProfile: (name) => request(`/profiles/${encodeURIComponent(name)}`, { method: "DELETE" }),
  reloadProfile: () => request("/profiles/reload", { method: "POST" }),
  openProfileFolder: (name) => request(`/profiles/${encodeURIComponent(name)}/open`, { method: "POST" }),
  openProfileFile: (name, path) =>
    request(`/profiles/${encodeURIComponent(name)}/open-file`, { method: "POST", body: { path } }),

  actions: () => request("/actions"),
  commands: () => request("/commands"),
  profile: () => request("/profile"),

  settings: () => request("/settings"),
  saveSettings: (payload) => request("/settings", { method: "PUT", body: payload }),
  logs: (limit = 100, level = null) =>
    request(`/logs?limit=${limit}${level ? `&level=${encodeURIComponent(level)}` : ""}`),
  openData: () => request("/system/open-data", { method: "POST" }),
};
