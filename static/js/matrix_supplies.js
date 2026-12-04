(function () {
  "use strict";

  const MAX_BYTES = 10 * 1024 * 1024;
  const SUPPLY_KEYS = [
    ["curp", "CURP"],
    ["dn", "DN"],
    ["iccid", "ICCID"],
    ["imei", "IMEI"],
    ["sku", "SKU"],
    ["rfc", "RFC"],
  ];
  const KEY_LABELS = { id: "ID", ...Object.fromEntries(SUPPLY_KEYS) };

  const panel = document.getElementById("supplies-panel");
  if (!panel) return;

  const $ = (id) => document.getElementById(id);

  // The two import panels are never open together.
  const open = $("sp-open");
  if (open) {
    open.addEventListener("click", () => {
      const casesPanel = $("import-panel");
      if (casesPanel) casesPanel.hidden = true;
      panel.hidden = false;
      panel.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }
  const casesOpen = $("mw-open");
  if (casesOpen) casesOpen.addEventListener("click", () => { panel.hidden = true; });

  const ids = {
    file: "sp-file",
    pick: "sp-pick",
    pickLabel: "sp-pick-label",
    fileName: "sp-file-name",
    sheets: "sp-sheets",
    sheet: "sp-sheet",
    sheetHint: "sp-sheet-hint",
    status: "sp-status",
    spinner: "sp-spinner",
    error: "sp-error",
    result: "sp-result",
    summary: "sp-summary",
    notes: "sp-notes",
    preview: "sp-preview",
    save: "sp-save",
    cancel: "sp-cancel",
  };
  const ui = {};
  const missing = [];
  Object.entries(ids).forEach(([key, id]) => {
    const node = $(id);
    if (node) ui[key] = node;
    else missing.push(id);
  });
  const tokenInput = panel.querySelector("[name=csrfmiddlewaretoken]");
  if (missing.length || !tokenInput) {
    console.error("matrix_supplies: no se pudo iniciar. Faltan elementos:", missing, tokenInput ? "" : "csrf");
    return;
  }

  const csrf = tokenInput.value;
  const replacing = panel.dataset.replace === "1";
  const stages = panel.querySelectorAll(".mw-step");

  let requestId = 0; // ignores answers of outdated previews
  let timer = null;
  let detected = null;

  // --- helpers ---------------------------------------------------------------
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

  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      body: body || new FormData(),
      headers: { "X-CSRFToken": csrf },
      credentials: "same-origin",
    });
    let data = {};
    try {
      data = await response.json();
    } catch (error) {
      /* not JSON */
    }
    if (!response.ok) throw new Error(data.error || "Error " + response.status);
    return data;
  }

  function setStage(stage) {
    stages.forEach((item, index) => {
      const number = index + 1;
      item.classList.toggle("is-active", number === stage);
      item.classList.toggle("is-done", number < stage);
      item.classList.toggle("is-locked", number > stage);
      item.querySelector(".mw-dot").textContent = number < stage ? "✓" : String(number);
    });
  }

  function setStatus(text, busy) {
    ui.status.textContent = text || "";
    ui.spinner.hidden = !busy;
  }

  function showError(message) {
    ui.error.textContent = message || "";
    ui.error.hidden = !message;
  }

  function resetResult() {
    ui.result.hidden = true;
    ui.preview.replaceChildren();
    ui.summary.replaceChildren();
    ui.notes.replaceChildren();
    ui.save.disabled = true;
  }

  function fillSelect(select, names, selected) {
    select.replaceChildren(el("option", { value: "" }, "— Elige una hoja —"));
    names.forEach((name) => select.append(el("option", { value: name }, name)));
    select.value = selected || "";
  }

  function updateHint() {
    ui.sheetHint.hidden = !(ui.sheet.value && ui.sheet.value === detected);
  }

  function sizeText(bytes) {
    return bytes >= 1024 * 1024 ? (bytes / 1024 / 1024).toFixed(1) + " MB" : Math.max(1, Math.round(bytes / 1024)) + " KB";
  }

  // --- preview ---------------------------------------------------------------
  function chip(value, label, alert) {
    return el("div", { class: "mw-chip" + (alert && value ? " is-alert" : "") }, el("strong", {}, String(value)), el("span", {}, label));
  }

  function renderSummary(summary) {
    ui.summary.replaceChildren(
      chip(summary.supplies, "Insumos a crear"),
      chip(summary.cases, "Casos con insumos"),
      chip(summary.cases_without, "Casos sin insumos", true),
      chip(summary.unmatched, "IDs sin caso", true)
    );
  }

  function note(title, items, warn) {
    if (!items.length) return null;
    return el(
      "details",
      { class: "mw-note" + (warn ? " is-warn" : "") },
      el("summary", {}, `${title} (${items.length})`),
      el("ul", {}, items.map((item) => el("li", {}, item)))
    );
  }

  function renderNotes(payload) {
    const { data, link } = payload;
    const unmatched = link.unmatched.map((item) => `ID ${item.id} (fila ${item.row} del Excel)`);
    const found = Object.entries(data.columns).map(([key, text]) => `${KEY_LABELS[key] || key} ← columna «${text}»`);
    const absent = data.missing.map((key) => KEY_LABELS[key] || key);
    ui.notes.replaceChildren(
      ...[
        note("IDs que no existen en la matriz", unmatched, true),
        note("Avisos", [...link.warnings, ...data.warnings], true),
        note("Columnas detectadas", found, false),
        note("Columnas que no están en el archivo", absent, false),
      ].filter(Boolean)
    );
  }

  // The preview uses the same viewer as the saved supplies (read only).
  function renderViewer(items) {
    if (!items.length) {
      ui.preview.replaceChildren(el("p", { class: "muted" }, "No hay insumos que coincidan con los casos de la matriz."));
      return;
    }
    if (typeof SuppliesViewer === "undefined") {
      throw new Error("No se cargó el visor de insumos. Recarga la página con Ctrl+F5.");
    }
    const cases = [];
    const seen = new Set();
    items.forEach((item) => {
      if (seen.has(item.case_id)) return;
      seen.add(item.case_id);
      cases.push({ id: item.case_id, number: item.number, name: item.name });
    });
    const rows = items.map((item) => ({ case_id: item.case_id, number: item.number, name: item.name, ...item.values }));
    ui.preview.replaceChildren();
    SuppliesViewer.mount(ui.preview, { cases, rows, editable: false, showFilter: false });
  }

  async function runPreview() {
    const current = ++requestId;
    resetResult();
    showError("");
    updateHint();
    if (!ui.sheet.value) {
      setStage(2);
      setStatus("Elige la hoja de insumos para ver la vista previa.");
      return;
    }
    setStatus("Analizando el Excel…", true);
    const body = new FormData();
    body.append("supplies_sheet", ui.sheet.value);
    try {
      const payload = await post(panel.dataset.previewUrl, body);
      if (current !== requestId) return;
      setStatus("");
      renderSummary(payload.link.summary);
      renderNotes(payload);
      renderViewer(payload.link.items);
      ui.result.hidden = false;
      ui.save.disabled = payload.link.summary.supplies === 0;
      setStage(3);
    } catch (error) {
      if (current !== requestId) return;
      setStage(2);
      setStatus("");
      showError(error.message);
    }
  }

  function schedulePreview(delay) {
    clearTimeout(timer);
    timer = setTimeout(runPreview, delay);
  }

  // --- file ------------------------------------------------------------------
  function resetFile() {
    ui.file.value = "";
    ui.fileName.hidden = true;
    ui.fileName.textContent = "";
    ui.pickLabel.textContent = "Subir archivo Excel";
    ui.pick.classList.remove("is-secondary");
    ui.sheets.hidden = true;
  }

  async function handleFile(file) {
    requestId++;
    resetResult();
    showError("");
    setStatus("");
    if (!file) {
      resetFile();
      setStage(1);
      return;
    }
    if (!file.name.toLowerCase().endsWith(".xlsx")) {
      resetFile();
      setStage(1);
      showError("El archivo debe ser un .xlsx.");
      return;
    }
    if (file.size > MAX_BYTES) {
      resetFile();
      setStage(1);
      showError("El archivo supera los 10 MB.");
      return;
    }

    ui.pick.disabled = true;
    setStatus("Subiendo y leyendo las hojas…", true);
    const body = new FormData();
    body.append("file", file);
    try {
      const data = await post(panel.dataset.uploadUrl, body);
      detected = data.supplies;
      ui.fileName.textContent = `${file.name} · ${sizeText(file.size)}`;
      ui.fileName.hidden = false;
      ui.pickLabel.textContent = "Cambiar archivo";
      ui.pick.classList.add("is-secondary");
      fillSelect(ui.sheet, data.sheets, data.supplies);
      updateHint();
      ui.sheets.hidden = false;
      setStage(2);
      setStatus("");
      if (data.supplies) schedulePreview(0);
      else setStatus("No se detectó la hoja de insumos. Elígela de la lista.");
    } catch (error) {
      resetFile();
      setStage(1);
      setStatus("");
      showError(error.message);
    } finally {
      ui.pick.disabled = false;
    }
  }

  function resetPanel() {
    requestId++;
    resetFile();
    setStatus("");
    showError("");
    resetResult();
    setStage(1);
  }

  ui.pick.addEventListener("click", () => ui.file.click());
  ui.file.addEventListener("change", () => handleFile(ui.file.files[0]));
  ui.sheet.addEventListener("change", () => schedulePreview(200));

  ui.save.addEventListener("click", async () => {
    if (replacing && !confirm("Se reemplazarán TODOS los insumos actuales de esta matriz. ¿Continuar?")) return;
    ui.save.disabled = true;
    setStatus("Guardando los insumos…", true);
    showError("");
    const body = new FormData();
    body.append("supplies_sheet", ui.sheet.value);
    if (replacing) body.append("replace", "1");
    try {
      const data = await post(panel.dataset.saveUrl, body);
      window.location.href = data.redirect;
    } catch (error) {
      setStatus("");
      ui.save.disabled = false;
      showError(error.message);
    }
  });

  ui.cancel.addEventListener("click", async () => {
    try {
      await post(panel.dataset.cancelUrl);
    } catch (error) {
      /* the file expires by itself */
    }
    resetPanel();
    panel.hidden = true;
  });
})();