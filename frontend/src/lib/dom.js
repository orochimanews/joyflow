/** Minimal DOM builder to avoid unsafe HTML injection in page content. */
export function h(tag, props, ...children) {
  const element = document.createElement(tag);
  if (props) {
    for (const [key, value] of Object.entries(props)) {
      if (value === null || value === undefined || value === false) continue;
      if (key === "class") {
        element.className = value;
      } else if (key === "dataset") {
        Object.assign(element.dataset, value);
      } else if (key === "style" && typeof value === "object") {
        Object.assign(element.style, value);
      } else if (key.startsWith("on") && typeof value === "function") {
        element.addEventListener(key.slice(2).toLowerCase(), value);
      } else if (key === "html") {
        element.innerHTML = value; // Trusted static markup only (icons).
      } else if (key === "text") {
        element.textContent = value;
      } else if (key === "value") {
        element.value = value;
      } else if (key === "checked" || key === "disabled" || key === "selected") {
        element[key] = Boolean(value);
      } else {
        element.setAttribute(key, value);
      }
    }
  }
  append(element, children);
  return element;
}

export function append(parent, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    if (child instanceof Node) parent.appendChild(child);
    else parent.appendChild(document.createTextNode(String(child)));
  }
  return parent;
}

export function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

export function fragment(...children) {
  const node = document.createDocumentFragment();
  append(node, children);
  return node;
}

export function pageHeader(title, subtitle, actions = []) {
  return h(
    "div",
    { class: "page-head" },
    h("div", { class: "page-head-text" }, h("h1", { text: title }), subtitle ? h("p", { class: "page-subtitle", text: subtitle }) : null),
    actions.length ? h("div", { class: "page-head-actions" }, ...actions) : null,
  );
}

export function emptyState(title, message, action = null) {
  return h(
    "div",
    { class: "empty-state" },
    h("strong", { text: title }),
    h("p", { text: message }),
    action,
  );
}

export function codeBlock(text) {
  return h("code", { class: "code-line", text });
}
