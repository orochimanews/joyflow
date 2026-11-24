import { h } from "../lib/dom.js";
import { icon } from "../lib/icons.js";

let root = null;

function ensureRoot() {
  if (!root) root = document.getElementById("toast-root");
  return root;
}

export function showToast(message, type = "success", { duration } = {}) {
  const container = ensureRoot();
  if (!container) return;
  const toast = h(
    "div",
    {
      class: `toast toast-${type}`,
      role: type === "error" ? "alert" : "status",
    },
    h("span", { class: "toast-icon" }, icon(type === "error" ? "alert" : type === "warning" ? "alert" : type === "info" ? "info" : "checkCircle", 18)),
    h("span", { class: "toast-message", text: message }),
    h(
      "button",
      {
        type: "button",
        class: "toast-close",
        "aria-label": "Fermer le message",
        onclick: () => dismiss(toast),
      },
      icon("x", 14),
    ),
  );
  container.appendChild(toast);
  const timeout = duration ?? (type === "error" ? 6500 : 3800);
  const timer = setTimeout(() => dismiss(toast), timeout);
  toast.addEventListener("mouseenter", () => clearTimeout(timer), { once: true });
  return toast;
}

function dismiss(toast) {
  if (!toast || !toast.isConnected) return;
  toast.classList.add("toast-out");
  setTimeout(() => toast.remove(), 180);
}
