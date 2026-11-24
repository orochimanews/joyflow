import { h } from "../lib/dom.js";
import { icon } from "../lib/icons.js";

let active = null;

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function openModal({ title, body, actions = [], size = "md", onClose = null }) {
  closeModal();
  const root = document.getElementById("modal-root");
  const titleId = `modal-title-${Math.random().toString(36).slice(2, 8)}`;
  const dialog = h(
    "div",
    {
      class: `modal modal-${size}`,
      role: "dialog",
      "aria-modal": "true",
      "aria-labelledby": titleId,
    },
    h(
      "div",
      { class: "modal-head" },
      h("h2", { id: titleId, text: title }),
      h(
        "button",
        {
          type: "button",
          class: "icon-btn modal-close",
          "aria-label": "Fermer",
          onclick: () => closeModal(true),
        },
        icon("x", 18),
      ),
    ),
    h("div", { class: "modal-body" }, body),
    actions.length
      ? h(
          "div",
          { class: "modal-actions" },
          ...actions.map((action) =>
            h(
              "button",
              {
                type: "button",
                class: `btn ${action.variant || "secondary"}`,
                onclick: async () => {
                  if (action.onClick) {
                    const result = await action.onClick();
                    if (result === false) return;
                  }
                  closeModal(true);
                },
              },
              action.icon ? icon(action.icon, 17) : null,
              h("span", { text: action.label }),
            ),
          ),
        )
      : null,
  );

  const overlay = h(
    "div",
    {
      class: "modal-overlay",
      onmousedown: (event) => {
        if (event.target === overlay) closeModal(true);
      },
    },
    dialog,
  );

  const previousFocus = document.activeElement;
  const previousOverflow = document.body.style.overflow;
  document.body.style.overflow = "hidden";
  root.appendChild(overlay);
  active = { overlay, dialog, onClose, previousFocus, previousOverflow };

  const onKeyDown = (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closeModal(true);
      return;
    }
    if (event.key !== "Tab") return;
    const focusables = Array.from(dialog.querySelectorAll(FOCUSABLE)).filter(
      (element) => element.offsetParent !== null,
    );
    if (!focusables.length) return;
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };
  active.keyHandler = onKeyDown;
  document.addEventListener("keydown", onKeyDown, true);

  requestAnimationFrame(() => {
    const target = dialog.querySelector("input, select, textarea") || dialog.querySelector(FOCUSABLE);
    if (target) target.focus();
  });

  return { close: () => closeModal(false) };
}

export function closeModal(triggerOnClose = false) {
  if (!active) return;
  const state = active;
  active = null;
  document.removeEventListener("keydown", state.keyHandler, true);
  document.body.style.overflow = state.previousOverflow;
  state.overlay.remove();
  if (state.previousFocus && typeof state.previousFocus.focus === "function") {
    try {
      state.previousFocus.focus();
    } catch (error) {
      /* ignore */
    }
  }
  if (triggerOnClose && state.onClose) state.onClose();
}

export function confirmDialog({ title, message, confirmLabel = "Confirmer", cancelLabel = "Annuler", danger = false }) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      resolve(value);
    };
    openModal({
      title,
      size: "sm",
      body: h("p", { class: "modal-text", text: message }),
      actions: [
        { label: cancelLabel, variant: "secondary", onClick: () => finish(false) },
        {
          label: confirmLabel,
          variant: danger ? "danger" : "primary",
          onClick: () => {
            finish(true);
          },
        },
      ],
      onClose: () => finish(false),
    });
  });
}
