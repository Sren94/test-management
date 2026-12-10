(function () {
  "use strict";

  // [key, label, kind, max length]
  // kind: "area" (text that grows), "select" (ID prueba, Región) or "date"
  const FIELDS = [
    ["test_id", "ID prueba", "select", 100],
    ["line_data", "Datos de línea", "area", 100],
    ["account", "Cuenta", "area", 50],
    ["region", "Región", "select", 2],
    ["cycle", "Ciclo", "area", 50],
    ["cutoff_date", "Fecha de corte", "date", 10],
    ["test_date", "Fecha de prueba", "date", 10],
    ["requested", "Solicitada", "area", 50],
    ["comments", "Comentarios", "area", 500],
  ];
  // the columns that "Copiar datos" puts in the clipboard, in this order
  const COPY_COLUMNS = [
    ["line_data", "Datos de línea"],
    ["account", "Cuenta"],
    ["region", "Región"],
    ["cycle", "Ciclo"],
    ["cutoff_date", "Fecha de corte"],
  ];
  const TEXT_KEYS = FIELDS.filter(([, , kind]) => kind === "area").map(([key]) => key);
  const SAVE_DELAY = 300; // ms after the last key
  const COLUMNS = FIELDS.length + 1; // the fields and the (hidden) column of the checkboxes
  const NAME_LIMIT = 50; // the name of a case is cut in the list so it stays readable
  const FLASH_TIME = 1800; // ms the "copied" notice stays in the button

  const esc = (text) =>
    String(text == null ? "" : text).replace(/[&<>"']/g, (char) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]
    ));

  // AAAA-MM-DD -> DD/MM/AAAA
  function formatDate(iso) {
    const found = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
    return found ? `${found[3]}/${found[2]}/${found[1]}` : "";
  }

  // Today in the browser, only to show a new row until the server answers with its own date.
  function localToday() {
    const now = new Date();
    const pad = (number) => String(number).padStart(2, "0");
    return now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate());
  }

  // A new row that has nothing written yet (the dates do not count).
  const hasText = (item) => item.test_id || item.region || TEXT_KEYS.some((key) => item[key]);

  function csrf() {
    const found = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return found ? decodeURIComponent(found[1]) : "";
  }

  async function post(url, data) {
    const response = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrf(), "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(data).toString(),
    });
    let body = {};
    try {
      body = await response.json();
    } catch (error) {
      /* not JSON */
    }
    if (!response.ok) throw new Error(body.error || "Error " + response.status);
    return body;
  }

  // The box grows with its text: the whole value is always visible.
  function autosize(area) {
    area.style.height = "auto";
    area.style.height = area.scrollHeight + 2 + "px";
  }

  // The saved invoices: the latest test day first; inside a day, in the order they were created.
  function byDate(a, b) {
    if (a.test_date !== b.test_date) return a.test_date < b.test_date ? 1 : -1;
    return a.id - b.id;
  }

  // --- copy as a table -----------------------------------------------------------
  // One text of the table, in one line (a line break or a tab would break the cells).
  const oneLine = (text) => String(text == null ? "" : text).replace(/\s*[\r\n\t]+\s*/g, " ").trim();

  function copyValue(item, key) {
    return key === "cutoff_date" ? formatDate(item[key]) : item[key] || "";
  }

  // Plain text: tabs between the cells, one line per row. Excel pastes it into cells.
  function copyText(items) {
    const lines = [COPY_COLUMNS.map(([, label]) => label).join("\t")];
    items.forEach((item) => {
      lines.push(COPY_COLUMNS.map(([key]) => oneLine(copyValue(item, key))).join("\t"));
    });
    return lines.join("\r\n");
  }

  // HTML table with borders. Word, Outlook and Teams paste it as a table (Excel too).
  function copyHtml(items) {
    const cell = "border:1px solid #888888;padding:4px 8px;";
    const head = COPY_COLUMNS.map(
      ([, label]) => '<th style="' + cell + 'background:#e5e7eb;font-weight:bold;text-align:left;">' + esc(label) + "</th>"
    ).join("");
    const rows = items.map(
      (item) =>
        "<tr>" +
        COPY_COLUMNS.map(([key]) => '<td style="' + cell + '">' + esc(oneLine(copyValue(item, key))) + "</td>").join("") +
        "</tr>"
    ).join("");
    return (
      '<table style="border-collapse:collapse;border:1px solid #888888;" border="1" cellspacing="0" cellpadding="4">' +
      "<thead><tr>" + head + "</tr></thead><tbody>" + rows + "</tbody></table>"
    );
  }

  // Puts the table in the clipboard: HTML and plain text together. The modern way needs
  // localhost or HTTPS; the other one (a selected hidden table) works everywhere.
  async function writeClipboard(html, text) {
    if (navigator.clipboard && window.ClipboardItem && window.isSecureContext) {
      await navigator.clipboard.write([
        new ClipboardItem({
          "text/html": new Blob([html], { type: "text/html" }),
          "text/plain": new Blob([text], { type: "text/plain" }),
        }),
      ]);
      return;
    }
    const holder = document.createElement("div");
    holder.innerHTML = html;
    holder.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0;";
    document.body.appendChild(holder);
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(holder);
    selection.removeAllRanges();
    selection.addRange(range);
    const copied = document.execCommand("copy");
    selection.removeAllRanges();
    holder.remove();
    if (!copied) throw new Error("No se pudo copiar.");
  }

  function mount(root, config) {
    const editable = Boolean(config.editable);
    const options = config.options || {};
    const regions = options.regions || [];
    // the cases of the matrix: [NO., label]
    const cases = (options.cases || []).map((item) => {
      const name = item.name || "";
      const short = name.length > NAME_LIMIT ? name.slice(0, NAME_LIMIT).trimEnd() + "…" : name;
      return [item.number, short ? item.number + " · " + short : item.number];
    });
    let counter = 0;
    let invoices = (config.invoices || []).map((item) => ({ ...item, uid: ++counter }));
    let chain = Promise.resolve();
    const timers = new Map(); // "uid:field" -> timer
    let selecting = false; // the "Seleccionar datos" mode
    const selected = new Set(); // the uid of the rows that are marked
    let flashTimer = null;

    root.innerHTML =
      '<div class="iv-bar">' +
        '<span class="iv-count"></span>' +
        '<div class="iv-tools">' +
          '<button type="button" class="btn btn--secondary iv-select-toggle">Seleccionar datos</button>' +
          '<button type="button" class="btn btn--secondary iv-select-all" hidden>Seleccionar todo</button>' +
          '<button type="button" class="btn btn--secondary iv-copy" hidden disabled>Copiar datos</button>' +
          '<button type="button" class="btn btn--secondary iv-cancel" hidden>Cancelar</button>' +
        "</div>" +
      "</div>" +
      '<div class="iv-wrap"><table class="iv-table">' +
        '<colgroup><col class="iv-col-select">' + FIELDS.map(([key]) => '<col class="iv-col-' + key + '">').join("") + "</colgroup>" +
        "<thead>" +
          '<tr><th class="iv-band" colspan="' + COLUMNS + '">Facturas</th></tr>' +
          '<tr><th class="iv-c-select"></th>' + FIELDS.map(([, label]) => "<th>" + esc(label) + "</th>").join("") + "</tr>" +
        "</thead>" +
        "<tbody></tbody>" +
        (editable
          ? '<tfoot><tr><td colspan="' + COLUMNS + '">' +
            '<button type="button" class="iv-add" title="Agregar factura" aria-label="Agregar factura">+</button>' +
            "</td></tr></tfoot>"
          : "") +
      "</table></div>";
    const tbody = root.querySelector("tbody");
    const count = root.querySelector(".iv-count");
    const selectToggle = root.querySelector(".iv-select-toggle");
    const selectAll = root.querySelector(".iv-select-all");
    const copyButton = root.querySelector(".iv-copy");
    const cancelButton = root.querySelector(".iv-cancel");

    function updateCount() {
      const total = invoices.length;
      count.textContent = total + " factura" + (total === 1 ? "" : "s");
    }

    // --- rows ----------------------------------------------------------------
    // The options of a list. The ID prueba that is saved stays in the list even when its
    // case is gone (the cases are deleted and created again when they are imported again).
    function choicesOf(key, item) {
      if (key === "region") return regions;
      const list = cases.slice();
      if (item.test_id && !list.some(([number]) => number === item.test_id)) {
        list.push([item.test_id, item.test_id]);
      }
      return list;
    }

    function labelOf(key, item) {
      const found = choicesOf(key, item).find(([code]) => code === item[key]);
      return found ? found[1] : item[key] || "";
    }

    function selectHtml(item, key, label) {
      const list = choicesOf(key, item)
        .map(([code, text]) => '<option value="' + esc(code) + '"' + (item[key] === code ? " selected" : "") + ">" + esc(text) + "</option>")
        .join("");
      return (
        '<select class="iv-select" data-f="' + key + '" aria-label="' + esc(label) + '">' +
        '<option value=""></option>' + list + "</select>"
      );
    }

    function cellHtml(item, [key, label, kind, max]) {
      const value = item[key] || "";
      const attrs = ' data-label="' + esc(label) + '" class="iv-c-' + key + '"';
      if (!editable) {
        if (kind === "date") return "<td" + attrs + '><div class="iv-text">' + (value ? formatDate(value) : "—") + "</div></td>";
        if (kind === "select") return "<td" + attrs + '><div class="iv-text">' + (value ? esc(labelOf(key, item)) : "—") + "</div></td>";
        return "<td" + attrs + '><div class="iv-text">' + (value ? esc(value) : "—") + "</div></td>";
      }
      if (kind === "select") return "<td" + attrs + ">" + selectHtml(item, key, label) + "</td>";
      if (kind === "date") {
        return "<td" + attrs + '><input type="date" class="iv-date" data-f="' + key + '" value="' + esc(value) + '" aria-label="' + esc(label) + '"></td>';
      }
      // the first line break after <textarea> is dropped by the browser, so one is added
      return (
        "<td" + attrs + '><textarea class="iv-area" data-f="' + key + '" maxlength="' + max +
        '" rows="1" aria-label="' + esc(label) + '" autocomplete="off" spellcheck="false">\n' +
        esc(value) + "</textarea></td>"
      );
    }

    function rowHtml(item) {
      const marked = selected.has(item.uid);
      return (
        '<tr class="iv-row' + (marked ? " is-selected" : "") + '" data-u="' + item.uid + '">' +
        '<td class="iv-c-select" data-label="Seleccionar"><input type="checkbox" class="iv-check" aria-label="Seleccionar factura"' +
        (marked ? " checked" : "") + "></td>" +
        FIELDS.map((field) => cellHtml(item, field)).join("") +
        "</tr>"
      );
    }

    function emptyRow() {
      return (
        '<tr class="iv-empty-row"><td class="iv-empty" colspan="' + COLUMNS + '">Todavía no hay facturas.' +
        (editable ? " Usa el + para agregar una." : "") + "</td></tr>"
      );
    }

    function render() {
      const saved = invoices.filter((item) => item.id !== null).sort(byDate);
      const drafts = invoices.filter((item) => item.id === null); // the new rows stay at the end
      const shown = [...saved, ...drafts];
      tbody.innerHTML = shown.length ? shown.map(rowHtml).join("") : emptyRow();
      tbody.querySelectorAll("textarea").forEach(autosize);
      updateCount();
      updateSelection();
    }

    function focusRow(item) {
      const row = tbody.querySelector('.iv-row[data-u="' + item.uid + '"]');
      const control = row && row.querySelector("select, textarea");
      if (control) {
        control.focus();
        control.scrollIntoView({ block: "nearest" });
      }
    }

    // The + adds one row at the end. It is not saved until something is written in it.
    function addRecord() {
      let draft = invoices.find((item) => item.id === null && !hasText(item));
      if (draft) {
        focusRow(draft);
        return;
      }
      draft = {
        id: null,
        uid: ++counter,
        test_id: "",
        line_data: "",
        account: "",
        region: "",
        cycle: "",
        cutoff_date: "",
        test_date: localToday(),
        requested: "",
        comments: "",
      };
      invoices.push(draft);
      const empty = tbody.querySelector(".iv-empty-row");
      if (empty) empty.remove();
      tbody.insertAdjacentHTML("beforeend", rowHtml(draft));
      tbody.querySelectorAll("textarea").forEach(autosize);
      updateCount();
      updateSelection();
      focusRow(draft);
    }

    // --- select and copy -------------------------------------------------------
    function updateSelection() {
      const total = invoices.length;
      root.classList.toggle("is-selecting", selecting);
      selectToggle.hidden = selecting;
      selectAll.hidden = !selecting || total === 0;
      copyButton.hidden = !selecting;
      cancelButton.hidden = !selecting;
      copyButton.disabled = selected.size === 0;
      if (flashTimer === null) {
        copyButton.textContent = "Copiar datos" + (selected.size ? " (" + selected.size + ")" : "");
      }
      selectAll.textContent = total && selected.size === total ? "Quitar selección" : "Seleccionar todo";
      tbody.querySelectorAll(".iv-row").forEach((row) => {
        const marked = selected.has(Number(row.dataset.u));
        row.classList.toggle("is-selected", marked);
        const check = row.querySelector(".iv-check");
        if (check) check.checked = marked;
      });
    }

    function setSelecting(on) {
      selecting = on;
      if (!on) selected.clear();
      updateSelection();
    }

    // A short notice in the button ("¡Copiado!"), then it goes back to its normal text.
    function flash(message) {
      clearTimeout(flashTimer);
      copyButton.textContent = message;
      flashTimer = setTimeout(() => {
        flashTimer = null;
        updateSelection();
      }, FLASH_TIME);
    }

    async function copySelected() {
      // the marked rows, in the order they are on the screen
      const items = [...tbody.querySelectorAll(".iv-row")]
        .map((row) => invoices.find((item) => item.uid === Number(row.dataset.u)))
        .filter((item) => item && selected.has(item.uid));
      if (!items.length) return;
      try {
        await writeClipboard(copyHtml(items), copyText(items));
        flash("¡Copiado!");
      } catch (error) {
        flash("No se pudo copiar");
      }
    }

    selectToggle.addEventListener("click", () => setSelecting(true));
    cancelButton.addEventListener("click", () => setSelecting(false));
    copyButton.addEventListener("click", copySelected);
    selectAll.addEventListener("click", () => {
      if (selected.size === invoices.length) selected.clear();
      else invoices.forEach((item) => selected.add(item.uid));
      updateSelection();
    });
    tbody.addEventListener("change", (event) => {
      const check = event.target.closest(".iv-check");
      const row = check && check.closest(".iv-row");
      if (!row) return;
      const uid = Number(row.dataset.u);
      if (check.checked) selected.add(uid);
      else selected.delete(uid);
      updateSelection();
    });

    // --- autosave --------------------------------------------------------------
    // Nothing is shown when a save works; a failed one marks the field in red.
    function save(item, field) {
      chain = chain.then(async () => {
        const find = () => tbody.querySelector('.iv-row[data-u="' + item.uid + '"] [data-f="' + field + '"]');
        const mark = (message) => {
          const control = find();
          if (!control) return;
          control.classList.toggle("is-invalid", Boolean(message));
          control.title = message || "";
        };
        try {
          const value = item[field];
          if (item.id === null) {
            // the invoice is created with the first field that is written
            const data = await post(config.createUrl, { field, value });
            item.id = data.id;
            if (field !== "test_date" && data.test_date) {
              item.test_date = data.test_date; // the day the server took as today
              const input = tbody.querySelector('.iv-row[data-u="' + item.uid + '"] [data-f="test_date"]');
              if (input && document.activeElement !== input) input.value = item.test_date;
            }
          } else {
            await post(config.updateUrl(item.id), { field, value });
          }
          mark("");
        } catch (error) {
          mark(error instanceof TypeError ? "Error de red: no se guardó." : error.message);
        }
      });
    }

    function invoiceOf(control) {
      const row = control.closest(".iv-row");
      return row ? invoices.find((item) => item.uid === Number(row.dataset.u)) : null;
    }

    function schedule(item, field, delay) {
      const key = item.uid + ":" + field;
      clearTimeout(timers.get(key));
      timers.set(key, setTimeout(() => {
        timers.delete(key);
        save(item, field);
      }, delay));
    }

    if (editable) {
      tbody.addEventListener("input", (event) => {
        const control = event.target.closest("[data-f]");
        const item = control && invoiceOf(control);
        if (!item) return;
        const field = control.dataset.f;
        if (field === "test_date" && !control.value) return; // a date still being typed
        item[field] = control.value;
        if (control.tagName === "TEXTAREA") autosize(control);
        schedule(item, field, SAVE_DELAY);
      });

      tbody.addEventListener("focusout", (event) => {
        const control = event.target.closest && event.target.closest("[data-f]");
        const item = control && invoiceOf(control);
        if (!item) return;
        const field = control.dataset.f;
        if (field === "test_date" && !control.value) {
          control.value = item.test_date; // the test date cannot stay empty
          return;
        }
        const key = item.uid + ":" + field;
        if (!timers.has(key)) return;
        clearTimeout(timers.get(key));
        timers.delete(key);
        save(item, field);
      });

      root.querySelector(".iv-add").addEventListener("click", addRecord);
    }

    window.addEventListener("resize", () => {
      tbody.querySelectorAll("textarea").forEach(autosize);
    });

    render();
  }

  function auto() {
    const root = document.getElementById("iv-root");
    const data = document.getElementById("invoices-data");
    if (!root || !data) return;
    const parsed = JSON.parse(data.textContent);
    const template = root.dataset.updateUrl || "";
    mount(root, {
      invoices: parsed.invoices,
      options: parsed.options,
      editable: root.hasAttribute("data-editable"),
      createUrl: root.dataset.createUrl,
      updateUrl: (id) => template.replace("/invoices/0/update/", "/invoices/" + id + "/update/"),
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", auto);
  else auto();
})();