(function (global) {
  "use strict";

  const CASE_SHORT = [
    ["number", "NO."],
    ["block", "Vertical/Dominio"],
    ["complexity", "Complejidad"],
    ["case_type", "Tipo de caso de prueba"],
  ];
  const CASE_LONG = [
    ["scenario", "Escenario"],
    ["expected_result", "Resultado esperado"],
    ["preconditions", "Precondiciones"],
    ["comment", "Comentario"],
  ];
  const SHEET_SHORT = [
    ["sisap_folio", "Folio SISAP"],
    ["phase", "Fase"],
  ];
  const SHEET_LONG = [
    ["name", "Nombre"],
    ["summary", "Summary"],
    ["preconditions", "Precondiciones"],
    ["input_data", "Datos de entrada"],
  ];
  const STEP_COLUMNS = [
    ["step_id", "ID-Paso"],
    ["action", "Pasos"],
    ["expected_result", "Resultado esperado"],
    ["comments", "Comentarios"],
  ];
  const STATUS_FILTERS = [
    ["", "Todos los casos"],
    ["ok", "Coinciden"],
    ["no_steps", "Sin pasos"],
    ["no_matrix", "Sin matriz"],
  ];

  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    Object.entries(props || {}).forEach(([key, value]) => {
      if (key === "class") node.className = value;
      else node.setAttribute(key, value);
    });
    children.flat().forEach((child) => {
      node.append(child instanceof Node ? child : document.createTextNode(child ?? ""));
    });
    return node;
  }

  const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;

  function chip(item) {
    return el("span", { class: "mv-chip " + (item.status === "ok" ? "mv-chip-ok" : "mv-chip-warn") }, item.status_label);
  }

  function field(label, value, long) {
    return el(
      "div",
      { class: "mv-field" + (long ? " mv-field-long" : "") },
      el("dt", {}, label),
      el("dd", { class: "mv-pre" }, value || "—")
    );
  }

  function fieldsBlock(title, shortFields, longFields, source) {
    return el(
      "section",
      { class: "mv-block" },
      el("h4", {}, title),
      el(
        "dl",
        { class: "mv-fields" },
        shortFields.map(([key, label]) => field(label, source[key], false)),
        longFields.map(([key, label]) => field(label, source[key], true))
      )
    );
  }

  function stepsBlock(steps) {
    const title = el("h4", {}, `Pasos (${steps.length})`);
    if (!steps.length) {
      return el("section", { class: "mv-block" }, title, el("p", { class: "muted" }, "Este caso no tiene pasos."));
    }
    const head = el("tr", {}, STEP_COLUMNS.map(([, label]) => el("th", {}, label)));
    const rows = steps.map((step) =>
      el("tr", {}, STEP_COLUMNS.map(([key]) => el("td", { class: "mv-pre" }, step[key] || (key === "step_id" ? "—" : ""))))
    );
    return el(
      "section",
      { class: "mv-block" },
      title,
      el("div", { class: "table-wrap" }, el("table", { class: "table" }, el("thead", {}, head), el("tbody", {}, rows)))
    );
  }

  function casePanel(item) {
    const sheet = item.sheet || {};
    const hasSheetData = Object.values(sheet).some(Boolean);
    return el(
      "div",
      {},
      el(
        "header",
        { class: "mv-head" },
        el("span", { class: "mv-number" }, item.number ? `NO. ${item.number}` : "Sin NO."),
        el("h3", {}, item.name || "(sin nombre)"),
        item.status ? chip(item) : null
      ),
      fieldsBlock("Caso de prueba", CASE_SHORT, CASE_LONG, item),
      hasSheetData ? fieldsBlock("Hoja de pasos", SHEET_SHORT, SHEET_LONG, sheet) : null,
      stepsBlock(item.steps || [])
    );
  }

  function mount(root, cases) {
    const search = el("input", {
      type: "search",
      class: "mv-search",
      placeholder: "Buscar por NO., nombre o escenario…",
      "aria-label": "Buscar casos",
    });
    const filter = cases.some((item) => item.status)
      ? el("select", { class: "mv-filter", "aria-label": "Filtrar por estado" }, STATUS_FILTERS.map(([value, label]) => el("option", { value }, label)))
      : null;
    const count = el("span", { class: "mv-count" });
    const list = el("ul", { class: "mv-list", role: "listbox", "aria-label": "Casos de prueba" });
    const panel = el("div", { class: "mv-panel" });
    const haystack = cases.map((item) => `${item.number} ${item.name} ${item.scenario} ${item.block}`.toLowerCase());

    let visible = cases.map((_, index) => index);
    let selected = visible.length ? visible[0] : -1;
    let buttons = new Map();

    function renderPanel() {
      panel.replaceChildren(selected >= 0 ? casePanel(cases[selected]) : el("p", { class: "muted" }, "No hay casos que coincidan."));
    }

    function select(index) {
      if (buttons.has(selected)) buttons.get(selected).setAttribute("aria-selected", "false");
      selected = index;
      if (buttons.has(selected)) buttons.get(selected).setAttribute("aria-selected", "true");
      renderPanel();
    }

    function renderList() {
      buttons = new Map();
      count.textContent = `${visible.length} de ${cases.length} casos`;
      list.replaceChildren(
        ...visible.map((index) => {
          const item = cases[index];
          const button = el(
            "button",
            { type: "button", class: "mv-item", role: "option", "aria-selected": String(index === selected) },
            el("span", { class: "mv-item-no" }, item.number || "s/n"),
            el("span", { class: "mv-item-name" }, item.name || "(sin nombre)"),
            el("span", { class: "mv-item-meta" }, plural((item.steps || []).length, "paso"), item.status ? chip(item) : null)
          );
          button.addEventListener("click", () => select(index));
          buttons.set(index, button);
          return el("li", {}, button);
        })
      );
    }

    function applyFilter() {
      const text = search.value.trim().toLowerCase();
      const status = filter ? filter.value : "";
      visible = cases
        .map((_, index) => index)
        .filter((index) => (!text || haystack[index].includes(text)) && (!status || cases[index].status === status));
      if (!visible.includes(selected)) selected = visible.length ? visible[0] : -1;
      renderList();
      renderPanel();
    }

    list.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      event.preventDefault();
      const position = visible.indexOf(selected) + (event.key === "ArrowDown" ? 1 : -1);
      if (position < 0 || position >= visible.length) return;
      select(visible[position]);
      buttons.get(visible[position]).focus();
    });
    search.addEventListener("input", applyFilter);
    if (filter) filter.addEventListener("change", applyFilter);

    root.replaceChildren(
      el("div", { class: "mv" }, el("aside", { class: "mv-side" }, el("div", { class: "mv-tools" }, search, filter, count), list), panel)
    );
    renderList();
    renderPanel();
  }

  global.MatrixViewer = { mount };

  // Detail page: the data comes in the page as JSON.
  document.addEventListener("DOMContentLoaded", () => {
    const root = document.getElementById("mv-root");
    const data = document.getElementById("matrix-data");
    if (root && data) mount(root, JSON.parse(data.textContent));
  });
})(window);