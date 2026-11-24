import { api } from "../api.js";
import { h, pageHeader } from "../lib/dom.js";
import { icon } from "../lib/icons.js";
import { COMMAND_CATEGORY_LABELS } from "../lib/format.js";
import { showToast } from "../ui/toast.js";

function formatDefault(param) {
  if (param.required) return "requis";
  if (param.default === null || param.default === undefined) return "";
  if (typeof param.default === "boolean") return param.default ? "true" : "false";
  if (typeof param.default === "string" && param.default.length === 0) return "vide";
  return String(param.default);
}

function formatConstraints(param) {
  const parts = [];
  if (param.choices && param.choices.length) parts.push(param.choices.join(" | "));
  if (param.minimum !== null && param.minimum !== undefined) parts.push(`min ${param.minimum}`);
  if (param.maximum !== null && param.maximum !== undefined) parts.push(`max ${param.maximum}`);
  return parts.join(" · ");
}

export function mount(root) {
  const page = h("div", { class: "page" });
  root.appendChild(page);

  let commands = [];
  let loading = false;
  const content = h("div");
  const searchInput = h("input", {
    type: "search",
    class: "input",
    placeholder: "Rechercher une commande…",
    "aria-label": "Rechercher une commande",
  });
  let searchTimer = null;

  page.append(
    pageHeader("Commandes", "Le vocabulaire disponible dans actions.toml.", []),
    h(
      "div",
      { class: "card", style: { padding: "10px 12px" } },
      h(
        "div",
        { class: "settings-row" },
        h("div", { class: "field" }, h("label", { text: "Filtrer" }), searchInput),
        h("span", { class: "card-note", text: "Les paramètres sont détaillés dans chaque carte." }),
      ),
    ),
    content,
  );

  async function load() {
    if (loading) return;
    loading = true;
    content.innerHTML = "";
    content.appendChild(h("p", { class: "card-note", text: "Chargement du catalogue…" }));
    try {
      const response = await api.commands();
      commands = response.commands || [];
      render("");
    } catch (error) {
      content.innerHTML = "";
      content.appendChild(h("p", { class: "card-note", text: "Catalogue indisponible." }));
      showToast(error.message || "Impossible de charger les commandes.", "error");
    } finally {
      loading = false;
    }
  }

  function filterCommands(query) {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return commands;
    return commands.filter((command) => {
      const haystack = [
        command.name,
        command.summary,
        command.example,
        ...command.params.map((param) => `${param.name} ${param.description}`),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(normalized);
    });
  }

  function render(query) {
    content.innerHTML = "";
    const filtered = filterCommands(query);
    if (!filtered.length) {
      content.appendChild(h("p", { class: "card-note", text: "Aucune commande ne correspond à cette recherche." }));
      return;
    }
    const categories = new Map();
    for (const command of filtered) {
      if (!categories.has(command.category)) categories.set(command.category, []);
      categories.get(command.category).push(command);
    }
    const order = Object.keys(COMMAND_CATEGORY_LABELS);
    const orderedCategories = [...new Set([...order, ...categories.keys()])];
    for (const category of orderedCategories) {
      const items = categories.get(category);
      if (!items) continue;
      content.appendChild(
        h("h2", { class: "category-head", text: COMMAND_CATEGORY_LABELS[category] || category }),
      );
      const grid = h("div", { class: "command-grid", style: { marginTop: "8px", marginBottom: "12px" } });
      for (const command of items) {
        grid.appendChild(renderCommand(command));
      }
      content.appendChild(grid);
    }
  }

  function renderCommand(command) {
    return h(
      "article",
      { class: "command-card" },
      h(
        "div",
        { class: "command-head" },
        h("span", { class: "command-name", text: command.name }),
        command.analog ? h("span", { class: "badge badge-info", text: "analogique" }) : null,
      ),
      h("p", { class: "command-summary", text: command.summary }),
      h(
        "div",
        { class: "command-example" },
        h("code", { text: command.example }),
        h(
          "button",
          {
            type: "button",
            class: "icon-btn",
            style: { width: "32px", height: "32px", flex: "0 0 auto" },
            title: "Copier l'exemple",
            "aria-label": `Copier l'exemple de ${command.name}`,
            onclick: async () => {
              try {
                await navigator.clipboard.writeText(command.example);
                showToast("Exemple copié.", "success");
              } catch (error) {
                showToast("Copie impossible ; sélectionne le texte manuellement.", "warning");
              }
            },
          },
          icon("copy", 15),
        ),
      ),
      command.params.length
        ? h(
            "div",
            { class: "param-list" },
            ...command.params.map((param) =>
              h(
                "div",
                { class: "param" },
                h("span", { class: "param-name", text: param.name }),
                h(
                  "span",
                  { class: "param-desc" },
                  param.description,
                  h(
                    "span",
                    {
                      class: "param-meta",
                      text: [
                        param.type,
                        formatDefault(param) ? `défaut : ${formatDefault(param)}` : "",
                        formatConstraints(param),
                      ]
                        .filter(Boolean)
                        .join(" · "),
                    },
                  ),
                ),
              ),
            ),
          )
        : h("p", { class: "card-note", text: "Aucun paramètre." }),
    );
  }

  searchInput.addEventListener("input", () => {
    if (searchTimer) clearTimeout(searchTimer);
    searchTimer = setTimeout(() => render(searchInput.value), 120);
  });

  const onKeyDown = (event) => {
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
    const target = event.target;
    if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
    event.preventDefault();
    searchInput.focus();
  };
  document.addEventListener("keydown", onKeyDown);

  load();
  return () => {
    if (searchTimer) clearTimeout(searchTimer);
    document.removeEventListener("keydown", onKeyDown);
  };
}
