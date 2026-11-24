import { api } from "../api.js";
import { h, pageHeader } from "../lib/dom.js";
import { icon } from "../lib/icons.js";
import { CATEGORY_LABELS, LEVEL_LABELS, localDateTime } from "../lib/format.js";
import { showToast } from "../ui/toast.js";

const LEVELS = [
  { value: null, label: "Tous" },
  { value: "info", label: "Info" },
  { value: "warning", label: "Attention" },
  { value: "error", label: "Erreurs" },
];

export function mount(root) {
  const page = h("div", { class: "page" });
  root.appendChild(page);

  let level = null;
  let loading = false;
  let stopped = false;
  let timer = null;

  const list = h("div", { class: "log-list" });
  const filters = h("div", { class: "chip-row" });
  const refreshButton = h(
    "button",
    { type: "button", class: "btn btn-secondary", onclick: () => load() },
    icon("refresh", 16),
    "Rafraîchir",
  );

  page.append(
    pageHeader("Journal", "Événements de l'application, dates locales.", [refreshButton]),
    filters,
    list,
  );

  function renderFilters() {
    filters.innerHTML = "";
    for (const item of LEVELS) {
      filters.appendChild(
        h(
          "button",
          {
            type: "button",
            class: `chip ${level === item.value ? "active" : ""}`,
            onclick: () => {
              level = item.value;
              renderFilters();
              load();
            },
          },
          item.label,
        ),
      );
    }
  }

  async function load() {
    if (loading || stopped) return;
    loading = true;
    try {
      const response = await api.logs(150, level);
      renderEvents(response.events || []);
    } catch (error) {
      if (!list.children.length) {
        list.appendChild(h("p", { class: "card-note", text: "Journal indisponible." }));
      }
      showToast(error.message || "Impossible de charger le journal.", "error");
    } finally {
      loading = false;
    }
  }

  function renderEvents(events) {
    list.innerHTML = "";
    if (!events.length) {
      list.appendChild(h("p", { class: "card-note", text: "Aucun événement pour ce filtre." }));
      return;
    }
    for (const event of events) {
      list.appendChild(
        h(
          "div",
          { class: "log-row" },
          h("span", { class: "log-time", text: localDateTime(event.created_at), title: event.created_at }),
          h(
            "span",
            {
              class: `badge ${
                event.level === "error"
                  ? "badge-error"
                  : event.level === "warning"
                    ? "badge-warn"
                    : "badge-info"
              }`,
              text: LEVEL_LABELS[event.level] || event.level,
            },
          ),
          h("span", { class: "log-category", text: CATEGORY_LABELS[event.category] || event.category }),
          h("span", { class: "log-message", text: event.message }),
          event.detail
            ? h(
                "details",
                { class: "log-detail" },
                h("summary", { text: "Détail" }),
                h("div", { style: { marginTop: "4px", whiteSpace: "pre-wrap" }, text: event.detail }),
              )
            : null,
        ),
      );
    }
  }

  renderFilters();
  load();
  timer = window.setInterval(() => {
    if (!document.hidden) load();
  }, 6000);

  return () => {
    stopped = true;
    if (timer) window.clearInterval(timer);
  };
}
