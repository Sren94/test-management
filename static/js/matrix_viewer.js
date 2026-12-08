(function (global) {
  "use strict";

  const CASE_SHORT = [
    ["number", "NO."],
    ["block", "Vertical/Dominio"],
    ["complexity", "Complejidad"],
    ["case_type", "Tipo de caso de prueba"],
    ["region", "Región"],
  ];
  const CASE_LONG = [
    ["scenario", "Escenario"],
    ["expected_result", "Resultado esperado"],
    ["preconditions", "Precondiciones"],
  ];
  // Hand-edited fields (saved cases only). "options" is the key inside the page options.
  const TRACKING = [
    { name: "channel_region", label: "Canal/Región", kind: "select", options: "channels", blank: true },
    { name: "jira_id", label: "ID Jira", kind: "text" },
    { name: "status", label: "Estatus", kind: "select", options: "statuses" },
    { name: "execution_date", label: "Fecha de ejecución", kind: "date" },
    { name: "comment", label: "Comentario", kind: "textarea", long: true },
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
  const LINK_FILTERS = [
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
  const labelOf = (choices, value) => {
    const found = (choices || []).find(([key]) => key === value);
    return found ? found[1] : value || "";
  };
  const formatDate = (iso) => {
    if (!iso) return "";
    const [year, month, day] = iso.split("-");
    return `${day}/${month}/${year}`;
  };

  // The status select takes the color of its value (same colors as the chips).
  function paintStatus(control, value) {
    const kept = control.className.split(" ").filter((name) => name && !name.startsWith("mv-st-"));
    control.className = [...kept, "mv-st-" + value].join(" ");
  }

  // Saves go one after another, so a slow answer never overwrites a newer value.
  let queue = Promise.resolve();
  const enqueue = (task) => {
    queue = queue.then(task).catch(() => {});
    return queue;
  };

  // --- chips -----------------------------------------------------------------
  function listChip(item, config) {
    if (item.id !== undefined) {  // saved case: execution status
      const label = labelOf((config.options || {}).statuses, item.status);
      return el("span", { class: "mv-chip mv-st-" + item.status }, label);
    }
    if (item.link_status) {  // import preview: how the case links with its steps
      return el("span", { class: "mv-chip " + (item.link_status === "ok" ? "mv-chip-ok" : "mv-chip-warn") }, item.link_label);
    }
    return null;
  }

  // --- read-only fields ------------------------------------------------------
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

  // --- supplies --------------------------------------------------------------
  const SUPPLY_FIELDS = [
    ["curp", "CURP"],
    ["dn", "DN"],
    ["iccid", "ICCID"],
    ["imei", "IMEI"],
    ["sku", "SKU"],
    ["rfc", "RFC"],
  ];

  // The supplies of the case (read only: they are edited in the Insumos tab).
  function suppliesBlock(supplies) {
    const parts = [el("h4", {}, "Insumo")];
    const columns = SUPPLY_FIELDS.filter(([key]) => supplies.some((supply) => supply[key]));
    if (!supplies.length) {
      parts.push(el("p", { class: "muted" }, "Este caso todavía no tiene insumos."));
    } else if (!columns.length) {
      parts.push(el("p", { class: "muted" }, "Los insumos de este caso todavía no tienen datos."));
    } else {
      const header = el("tr", {}, columns.map(([, label]) => el("th", {}, label)));
      const rows = supplies.map((supply) => el("tr", {}, columns.map(([key]) => el("td", {}, supply[key] || ""))));
      parts.push(
        el("div", { class: "mv-supply-table" }, el("table", { class: "table" }, el("thead", {}, header), el("tbody", {}, rows)))
      );
    }
    return el("section", { class: "mv-block" }, parts);
  }

  // --- copy case -------------------------------------------------------------
  // Fields copied from each supply, in this order; the empty ones are left out.
  const SUPPLY_COPY = [
    ["dn", "DN"],
    ["iccid", "ICCID"],
    ["curp", "CURP"],
    ["rfc", "RFC"],
  ];

  function caseText(item) {
    const lines = [
      `Caso ${item.number || "s/n"}:`,
      item.name || "",
      "",
      `Escenario: ${item.scenario || ""}`,
      "",
      "Resultado esperado:",
      item.expected_result || "",
    ];
    const blocks = (item.supplies || [])
      .map((supply) => SUPPLY_COPY.filter(([key]) => supply[key]).map(([key, label]) => `${label}: ${supply[key]}`))
      .filter((block) => block.length);
    if (blocks.length) {
      lines.push("", "Insumos");
      blocks.forEach((block, index) => {
        if (index) lines.push("");
        lines.push(...block);
      });
    }
    return lines.join("\n");
  }

  async function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return;
    }
    // Fallback for pages without HTTPS.
    const area = document.createElement("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.append(area);
    area.select();
    const copied = document.execCommand("copy");
    area.remove();
    if (!copied) throw new Error("No se pudo copiar");
  }

  function copyButton(item) {
    const button = el("button", { type: "button", class: "btn btn--secondary mv-copy" }, "Copiar caso");
    let timer = null;
    button.addEventListener("click", async () => {
      clearTimeout(timer);
      try {
        await copyText(caseText(item));
        button.textContent = "Copiado ✓";
      } catch (error) {
        button.textContent = "No se pudo copiar";
      }
      timer = setTimeout(() => {
        button.textContent = "Copiar caso";
      }, 2000);
    });
    return button;
  }

  // --- editable fields (autosave) --------------------------------------------
  function trackingField(def, item, config, onStatus) {
    const choices = def.options ? (config.options || {})[def.options] || [] : [];
    const value = item[def.name] || "";

    if (!config.editable) {
      let text = value;
      if (def.kind === "select") text = labelOf(choices, value);
      if (def.kind === "date") text = formatDate(value);
      return field(def.label, text, def.long);
    }

    const id = `mv-${def.name}-${item.id}`;
    const indicator = el("span", { class: "mv-save", "aria-live": "polite" });
    let control;
    if (def.kind === "select") {
      control = el(
        "select",
        { class: "mv-input", id },
        def.blank ? el("option", { value: "" }, "— Sin asignar —") : null,
        choices.map(([key, label]) => el("option", { value: key }, label))
      );
    } else if (def.kind === "textarea") {
      control = el("textarea", { class: "mv-input", id, rows: "3" });
    } else {
      control = el("input", { class: "mv-input", id, type: def.kind === "date" ? "date" : "text" });
      if (def.kind === "text") control.maxLength = 100;
    }
    control.value = value;
    if (def.name === "status") paintStatus(control, value);

    let confirmed = value; // last value the server accepted
    let sent = value; // last value sent
    let timer = null;

    function send() {
      clearTimeout(timer);
      const next = control.value;
      if (next === sent) return;
      sent = next;
      indicator.textContent = "Guardando…";
      indicator.className = "mv-save";
      enqueue(async () => {
        try {
          const body = new FormData();
          body.append("field", def.name);
          body.append("value", next);
          const response = await fetch(config.updateUrl(item.id), {
            method: "POST",
            body,
            headers: { "X-CSRFToken": config.csrf },
            credentials: "same-origin",
          });
          let data = {};
          try {
            data = await response.json();
          } catch (error) {
            /* not JSON */
          }
          if (!response.ok) throw new Error(data.error || "Error " + response.status);
          confirmed = data.value;
          item[def.name] = data.value;
          control.classList.remove("is-invalid");
          if (def.name === "status") paintStatus(control, data.value);
          indicator.textContent = "Guardado ✓";
          indicator.className = "mv-save is-ok";
          setTimeout(() => {
            if (indicator.textContent === "Guardado ✓") indicator.textContent = "";
          }, 2000);
          if (def.name === "status") onStatus();
        } catch (error) {
          sent = confirmed; // a later change retries
          control.classList.add("is-invalid");
          indicator.textContent = error.message;
          indicator.className = "mv-save is-error";
        }
      });
    }

    if (def.kind === "select" || def.kind === "date") {
      control.addEventListener("change", send);
    } else {
      control.addEventListener("input", () => {
        clearTimeout(timer);
        timer = setTimeout(send, 700);
      });
      control.addEventListener("change", send);
      control.addEventListener("blur", send);
    }

    return el(
      "div",
      { class: "mv-field" + (def.long ? " mv-field-long" : "") },
      el("dt", {}, el("label", { for: id }, def.label), indicator),
      el("dd", {}, control)
    );
  }

  function trackingBlock(item, config, onStatus) {
    return el(
      "section",
      { class: "mv-block" },
      el("h4", {}, "Seguimiento", config.editable ? el("span", { class: "mv-hint" }, " · los cambios se guardan solos") : null),
      el(
        "dl",
        { class: "mv-fields" },
        TRACKING.filter((def) => !def.long).map((def) => trackingField(def, item, config, onStatus)),
        TRACKING.filter((def) => def.long).map((def) => trackingField(def, item, config, onStatus))
      )
    );
  }

  // --- steps and case panel --------------------------------------------------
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

  function casePanel(item, config, onStatus) {
    const saved = item.id !== undefined;
    const sheet = item.sheet || {};
    const hasSheetData = Object.values(sheet).some(Boolean);
    // In the import preview the comment still comes from the Excel; in a saved case it is edited.
    const caseLong = saved ? CASE_LONG : [...CASE_LONG, ["comment", "Comentario"]];
    return el(
      "div",
      {},
      el(
        "header",
        { class: "mv-head" },
        el("span", { class: "mv-number" }, item.number ? `NO. ${item.number}` : "Sin NO."),
        el("h3", {}, item.name || "(sin nombre)"),
        saved ? null : listChip(item, config),
        copyButton(item)
      ),
      fieldsBlock("Caso de prueba", CASE_SHORT, caseLong, item),
      saved ? suppliesBlock(item.supplies || []) : null,
      saved ? trackingBlock(item, config, onStatus) : null,
      hasSheetData ? fieldsBlock("Hoja de pasos", SHEET_SHORT, SHEET_LONG, sheet) : null,
      stepsBlock(item.steps || [])
    );
  }

  // --- viewer ----------------------------------------------------------------
  function mount(root, cases, config) {
    config = config || {};
    const options = config.options || {};
    const saved = cases.length > 0 && cases[0].id !== undefined;
    const filterKey = saved ? "status" : "link_status";
    const filterOptions = saved ? [["", "Todos los estatus"], ...(options.statuses || [])] : LINK_FILTERS;
    const showFilter = saved ? Boolean(options.statuses) : cases.some((item) => item.link_status);

    const search = el("input", {
      type: "search",
      class: "mv-search",
      placeholder: "Buscar por NO., nombre o escenario…",
      "aria-label": "Buscar casos",
    });
    const filter = showFilter
      ? el("select", { class: "mv-filter", "aria-label": "Filtrar" }, filterOptions.map(([value, label]) => el("option", { value }, label)))
      : null;
    const count = el("span", { class: "mv-count" });
    const list = el("ul", { class: "mv-list", role: "listbox", "aria-label": "Casos de prueba" });
    const panel = el("div", { class: "mv-panel" });
    const haystack = cases.map((item) => `${item.number} ${item.name} ${item.scenario} ${item.block}`.toLowerCase());

    let visible = cases.map((_, index) => index);
    let selected = visible.length ? visible[0] : -1;
    let buttons = new Map();

    function renderPanel() {
      panel.replaceChildren(
        selected >= 0 ? casePanel(cases[selected], config, renderList) : el("p", { class: "muted" }, "No hay casos que coincidan.")
      );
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
            el("span", { class: "mv-item-meta" }, plural((item.steps || []).length, "paso"), listChip(item, config))
          );
          button.addEventListener("click", () => select(index));
          buttons.set(index, button);
          return el("li", {}, button);
        })
      );
    }

    function applyFilter() {
      const text = search.value.trim().toLowerCase();
      const value = filter ? filter.value : "";
      visible = cases
        .map((_, index) => index)
        .filter((index) => (!text || haystack[index].includes(text)) && (!value || cases[index][filterKey] === value));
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
    if (!root || !data) return;
    const optionsNode = document.getElementById("matrix-options");
    const tokenInput = document.querySelector(".mv-card [name=csrfmiddlewaretoken]");
    const template = root.dataset.updateUrl || "";
    mount(root, JSON.parse(data.textContent), {
      editable: root.dataset.editable === "1" && Boolean(tokenInput) && Boolean(template),
      options: optionsNode ? JSON.parse(optionsNode.textContent) : {},
      csrf: tokenInput ? tokenInput.value : "",
      updateUrl: (id) => template.replace("/cases/0/", `/cases/${id}/`),
    });
  });
})(window);