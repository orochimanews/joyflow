const DEFAULT_LOCALE = "fr-FR";

export function localDateTime(value) {
  if (!value) return "—";
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(DEFAULT_LOCALE, {
    dateStyle: "short",
    timeStyle: "medium",
  }).format(date);
}

export function localTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(DEFAULT_LOCALE, { timeStyle: "medium" }).format(date);
}

export function formatUptime(seconds) {
  const total = Math.max(0, Math.round(Number(seconds) || 0));
  if (total < 60) return `${total} s`;
  const minutes = Math.floor(total / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return `${hours} h ${String(minutes % 60).padStart(2, "0")}`;
}

export const LEVEL_LABELS = {
  debug: "débogage",
  info: "info",
  warning: "attention",
  error: "erreur",
};

export const CATEGORY_LABELS = {
  app: "application",
  actions: "actions",
  engine: "moteur",
  gamepad: "manette",
  hotkeys: "raccourcis",
  joy: "joy",
  mode: "mode",
  profile: "profil",
  profiles: "profils",
  settings: "paramètres",
};

export const TRIGGER_LABELS = {
  press: "appui",
  release: "relâchement",
  hold: "maintien",
  analog: "analogique",
};

export const COMMAND_CATEGORY_LABELS = {
  mouse: "Souris",
  cursor: "Curseur et molette",
  keyboard: "Clavier",
  flow: "Enchaînement",
  control: "Contrôle Joyflow",
  system: "Système",
  macros: "Macros",
};

export function truncate(value, max = 140) {
  const text = String(value || "");
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

export function plural(count, singular, pluralForm = `${singular}s`) {
  return `${count} ${count > 1 ? pluralForm : singular}`;
}

export function debounce(fn, delay = 200) {
  let timer = null;
  return (...args) => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}
