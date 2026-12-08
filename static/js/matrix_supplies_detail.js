(function () {
  "use strict";

  // [key, label, max length, editable]
  const FIELDS = [
    ["op", "OP (Oferta primaria)", 250, false],
    ["os", "OS (Oferta secundaria)", 250, false],
    ["curp", "CURP", 100, true],
    ["dn", "DN", 100, true],
    ["iccid", "ICCID", 100, true],
    ["imei", "IMEI", 100, true],
    ["sku", "SKU", 100, true],
    ["rfc", "RFC", 100, true],
  ];
  const SEARCH_FIELDS = ["dn", "iccid"]; // the search looks only here and in the case number
  const SAVE_DELAY = 300; // ms after the last key

  const norm = (value) => String(value == null ? "" : value).trim().replace(/\.0+$/, "");
  const esc = (text) =>
    String(text == null ? "" : text).replace(/[&<>"']/g, (char) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]
    ));

  function csrf() {
    const found = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return found ? decodeURIComponent(found[1]) : "";
  }

  function post(url, data) {
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrf(), "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(data).toString(),
    }).then((response) => response.json().catch(() => ({ error: "Respuesta inválida." })));
  }

  // The box grows with its text: the whole value is always visible.
  function autosize(area) {
    area.style.height = "auto";
    area.style.height = area.scrollHeight + 2 + "px";
  }

  // True when the whole value, or one of the values inside it, is exactly the query.
  function sameValue(value, query) {
    const text = norm(value).toLowerCase();
    if (!text) return false;
    if (text === query) return true;
    return text.split(/[\s,;|]+/).some((part) => part === query);
  }

  // Cases that share exactly the same supplies go in one block.
  // Blocks keep the order of their first case; a case without supplies has the key "".
  function buildBlocks(groups, cases) {
    const supplyOf = new Map(); // case id -> indexes of its supplies
    groups.forEach((group, index) => {
      group.case_ids.forEach((id) => {
        if (!supplyOf.has(id)) supplyOf.set(id, []);
        supplyOf.get(id).push(index);
      });
    });
    const blocks = [];
    const byKey = new Map();
    cases.forEach((item) => {
      const list = (supplyOf.get(item.id) || []).slice().sort((a, b) => a - b);
      const key = list.join(",");
      let block = byKey.get(key);
      if (!block) {
        block = { groups: list, cases: [] };
        byKey.set(key, block);
        blocks.push(block);
      }
      block.cases.push(item);
    });
    return blocks;
  }

  function mount(root, config) {
    const editable = Boolean(config.editable);
    const cases = config.cases || [];
    const groups = (config.groups || []).map((group) => {
      const vals = {};
      FIELDS.forEach(([key]) => { vals[key] = group[key] || ""; });
      return { ids: group.ids.slice(), case_ids: group.case_ids.slice(), vals };
    });
    const blocks = buildBlocks(groups, cases);

    let query = "";
    let chain = Promise.resolve();
    const timers = new Map(); // "group:field" -> timer

    root.innerHTML =
      '<div class="sd-bar">' +
        '<input type="search" class="sd-search" placeholder="Buscar por DN, ICCID o número de caso" aria-label="Buscar insumos">' +
        '<span class="sd-count"></span>' +
      "</div>" +
      '<div class="sd-list"></div>';
    const list = root.querySelector(".sd-list");
    const count = root.querySelector(".sd-count");

    // Exact search: the whole DN, the whole ICCID or the case number (with or without "#").
    function wanted() {
      return query.toLowerCase().replace(/^#/, "").trim();
    }
    function isHit(item, q) {
      return Boolean(q) && norm(item.number).toLowerCase() === q;
    }
    function matches(block, q) {
      if (!q) return true;
      if (block.groups.some((index) => SEARCH_FIELDS.some((key) => sameValue(groups[index].vals[key], q)))) return true;
      return block.cases.some((item) => isHit(item, q));
    }

    function caseHtml(item, q) {
      return (
        '<div class="sd-case' + (isHit(item, q) ? " is-hit" : "") + '">' +
          '<div class="sd-case-head"><span class="sd-no">#' + esc(item.number) + "</span>" +
          '<strong class="sd-name">' + esc(item.name || "(sin nombre)") + "</strong></div>" +
          '<p class="sd-label">Escenario</p>' +
          (item.scenario
            ? '<p class="sd-scenario">' + esc(item.scenario) + "</p>"
            : '<p class="sd-scenario sd-muted">Sin escenario</p>') +
        "</div>"
      );
    }

    function fieldHtml(index, [key, label, max, canEdit]) {
      const value = groups[index].vals[key];
      const wide = key === "op" || key === "os";
      if (editable && canEdit) {
        // the first line break after <textarea> is dropped by the browser, so one is added
        return (
          '<label class="sd-field">' +
            '<span class="sd-label">' + label + "</span>" +
            '<textarea class="st-input sd-area" data-g="' + index + '" data-f="' + key + '" maxlength="' + max +
            '" rows="1" autocomplete="off" spellcheck="false">\n' + esc(value) + "</textarea>" +
          "</label>"
        );
      }
      return (
        '<div class="sd-field' + (wide ? " sd-field-wide" : "") + '">' +
          '<span class="sd-label">' + label + "</span>" +
          '<div class="sd-value">' + (value ? esc(value) : "—") + "</div>" +
        "</div>"
      );
    }

    function supplyHtml(index) {
      const readOnly = FIELDS.filter((field) => !(editable && field[3]));
      const editableFields = FIELDS.filter((field) => editable && field[3]);
      return (
        '<div class="sd-supply">' +
          readOnly.filter((field) => field[0] === "op" || field[0] === "os").map((field) => fieldHtml(index, field)).join("") +
          '<div class="sd-grid">' +
            FIELDS.filter((field) => field[0] !== "op" && field[0] !== "os").map((field) => fieldHtml(index, field)).join("") +
          "</div>" +
        "</div>"
      ).replace("%EDITABLE%", String(editableFields.length));
    }

    function render() {
      const q = wanted();
      const shown = blocks.filter((block) => matches(block, q));
      const casesShown = shown.reduce((total, block) => total + block.cases.length, 0);
      list.innerHTML = shown.length
        ? shown
            .map((block) => (
              '<article class="sd-block">' +
                '<div class="sd-cases">' + block.cases.map((item) => caseHtml(item, q)).join("") + "</div>" +
                '<div class="sd-supplies">' +
                  (block.groups.length
                    ? block.groups.map((index) => supplyHtml(index)).join("")
                    : '<p class="sd-none">Sin insumos</p>') +
                "</div>" +
              "</article>"
            ))
            .join("")
        : '<p class="sd-empty">Sin resultados.</p>';
      list.querySelectorAll("textarea").forEach(autosize);
      count.textContent =
        shown.length + " bloque" + (shown.length === 1 ? "" : "s") +
        " · " + casesShown + " caso" + (casesShown === 1 ? "" : "s");
    }

    // The same supply can be in two blocks: every box of it is kept equal.
    function areasOf(index, field) {
      return list.querySelectorAll('textarea[data-g="' + index + '"][data-f="' + field + '"]');
    }

    // Nothing is shown when a save works; a failed one marks the box in red.
    function save(index, field) {
      const group = groups[index];
      if (!group.ids.length) return;
      const value = group.vals[field];
      chain = chain
        .then(() => post(config.updateUrl, { ids: group.ids.join(","), field, value }))
        .then((result) => {
          areasOf(index, field).forEach((area) => {
            area.classList.toggle("is-invalid", !result.ok);
            area.title = result.ok ? "" : result.error || "No se pudo guardar.";
          });
        })
        .catch(() => {
          areasOf(index, field).forEach((area) => {
            area.classList.add("is-invalid");
            area.title = "Error de red: no se guardó.";
          });
        });
    }

    if (editable) {
      list.addEventListener("input", (event) => {
        const area = event.target.closest("textarea[data-f]");
        if (!area) return;
        const index = Number(area.dataset.g);
        const field = area.dataset.f;
        groups[index].vals[field] = area.value;
        autosize(area);
        areasOf(index, field).forEach((other) => {
          if (other !== area) {
            other.value = area.value;
            autosize(other);
          }
        });
        const key = index + ":" + field;
        clearTimeout(timers.get(key));
        timers.set(key, setTimeout(() => {
          timers.delete(key);
          save(index, field);
        }, SAVE_DELAY));
      });

      list.addEventListener("focusout", (event) => {
        const area = event.target.closest && event.target.closest("textarea[data-f]");
        if (!area) return;
        const index = Number(area.dataset.g);
        const field = area.dataset.f;
        const key = index + ":" + field;
        if (!timers.has(key)) return;
        clearTimeout(timers.get(key));
        timers.delete(key);
        save(index, field);
      });
    }

    root.querySelector(".sd-search").addEventListener("input", (event) => {
      query = event.target.value.trim();
      render();
    });

    window.addEventListener("resize", () => {
      list.querySelectorAll("textarea").forEach(autosize);
    });

    render();
  }

  function auto() {
    const root = document.getElementById("sd-root");
    const data = document.getElementById("detail-data");
    if (!root || !data) return;
    const parsed = JSON.parse(data.textContent);
    mount(root, {
      groups: parsed.groups,
      cases: parsed.cases,
      editable: root.hasAttribute("data-editable"),
      updateUrl: root.dataset.updateUrl,
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", auto);
  else auto();
})();