(function () {
  "use strict";

  const MAX_BYTES = 10 * 1024 * 1024;

  const panel = document.getElementById("import-panel");
  if (!panel) return;

  const $ = (id) => document.getElementById(id);

  // "Reimportar" opens the panel. It is wired first so it works whatever happens next.
  const open = $("mw-open");
  if (open) {
    open.addEventListener("click", () => {
      panel.hidden = false;
      panel.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  const ids = {
    file: "mw-file",
    pick: "mw-pick",
    pickLabel: "mw-pick-label",
    fileName: "mw-file-name",
    sheets: "mw-sheets",
    matrix: "mw-matrix-sheet",
    steps: "mw-steps-sheet",
    matrixHint: "mw-matrix-hint",
    stepsHint: "mw-steps-hint",
    status: "mw-status",
    spinner: "mw-spinner",
    error: "mw-error",
    result: "mw-result",
    summary: "mw-summary",
    notes: "mw-notes",
    viewer: "mw-viewer",
    save: "mw-save",
    cancel: "mw-cancel",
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
    console.error("matrix_importer: no se pudo iniciar. Faltan elementos:", missing, tokenInput ? "" : "csrf");
    return;
  }

  const csrf = tokenInput.value;
  const replacing = panel.dataset.replace === "1";
  const stages = panel.querySelectorAll(".mw-step");

  let requestId = 0; // ignores answers of outdated previews
  let timer = null;
  let detected = { matrix: null, steps: null };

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

  // Excel writes a carriage return as the text "_x000D_". Turn it into a real line break.
  const clean = (text) => String(text ?? "").replace(/_x000D_/gi, "\r").replace(/\r\n?/g, "\n");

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
    ui.viewer.replaceChildren();
    ui.summary.replaceChildren();
    ui.notes.replaceChildren();
    ui.save.disabled = true;
  }

  function fillSelect(select, names, selected) {
    select.replaceChildren(el("option", { value: "" }, "— Elige una hoja —"));
    names.forEach((name) => select.append(el("option", { value: name }, name)));
    select.value = selected || "";
  }

  function updateHints() {
    ui.matrixHint.hidden = !(ui.matrix.value && ui.matrix.value === detected.matrix);
    ui.stepsHint.hidden = !(ui.steps.value && ui.steps.value === detected.steps);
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
      chip(summary.total, "Casos"),
      chip(summary.steps, "Pasos"),
      chip(summary.ok, "Coinciden"),
      chip(summary.no_steps, "Sin pasos", true),
      chip(summary.no_matrix, "Sin matriz", true)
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

  function renderNotes(data) {
    ui.notes.replaceChildren(
      ...[note("Diferencias entre matriz y pasos", data.discrepancies, true), note("Avisos de lectura", data.warnings, false)].filter(Boolean)
    );
  }

  // The import JSON -> the shape the viewer needs (same as the saved matrix).
  function toViewerCases(data) {
    const values = (block) =>
      Object.fromEntries((block ? block.fields : []).map((item) => [item.key, clean(item.value)]));
    return data.cases.map((item) => {
      const matrix = values(item.matrix);
      const sheet = values(item.steps);
      return {
        number: matrix.id || clean(item.id),
        block: matrix.block || "",
        scenario: matrix.scenario || "",
        complexity: matrix.complexity || "",
        name: matrix.case_name || clean(item.name),
        case_type: matrix.case_type || "",
        expected_result: matrix.expected_result || "",
        preconditions: matrix.preconditions || "",
        region: matrix.region || "",
        comment: matrix.comment || "",
        link_status: item.status,
        link_label: item.status_label,
        sheet: {
          name: sheet.name || "",
          summary: sheet.summary || "",
          preconditions: sheet.preconditions || "",
          input_data: sheet.input_data || "",
          sisap_folio: sheet.sisap_folio || "",
          phase: sheet.phase || "",
        },
        steps: item.steps
          ? item.steps.steps.map((step) => ({
              step_id: clean(step.step_id),
              action: clean(step.action),
              expected_result: clean(step.expected_result),
              comments: clean(step.comments),
            }))
          : [],
      };
    });
  }

  async function runPreview() {
    const current = ++requestId;
    resetResult();
    showError("");
    updateHints();
    if (!ui.matrix.value || !ui.steps.value) {
      setStage(2);
      setStatus("Elige las dos hojas para ver la vista previa.");
      return;
    }
    if (ui.matrix.value === ui.steps.value) {
      setStage(2);
      setStatus("");
      showError("Elige dos hojas distintas.");
      return;
    }
    setStatus("Analizando el Excel…", true);
    const body = new FormData();
    body.append("matrix_sheet", ui.matrix.value);
    body.append("steps_sheet", ui.steps.value);
    try {
      const { data } = await post(panel.dataset.previewUrl, body);
      if (current !== requestId) return;
      setStatus("");
      renderSummary(data.summary);
      renderNotes(data);
      if (typeof MatrixViewer === "undefined") throw new Error("No se cargó el visor de casos. Recarga la página con Ctrl+F5.");
      MatrixViewer.mount(ui.viewer, toViewerCases(data));
      ui.result.hidden = false;
      ui.save.disabled = data.summary.total === 0;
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
      detected = { matrix: data.matrix, steps: data.steps };
      ui.fileName.textContent = `${file.name} · ${sizeText(file.size)}`;
      ui.fileName.hidden = false;
      ui.pickLabel.textContent = "Cambiar archivo";
      ui.pick.classList.add("is-secondary");
      fillSelect(ui.matrix, data.sheets, data.matrix);
      fillSelect(ui.steps, data.sheets, data.steps);
      updateHints();
      ui.sheets.hidden = false;
      setStage(2);
      setStatus("");
      schedulePreview(0);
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
  [ui.matrix, ui.steps].forEach((select) => select.addEventListener("change", () => schedulePreview(200)));

  ui.save.addEventListener("click", async () => {
    if (replacing && !confirm("Se reemplazarán TODOS los casos y pasos actuales de esta matriz, incluidos los cambios hechos a mano (estatus, ID Jira, fecha, canal y comentario). ¿Continuar?")) return;
    ui.save.disabled = true;
    setStatus("Guardando la importación…", true);
    showError("");
    const body = new FormData();
    body.append("matrix_sheet", ui.matrix.value);
    body.append("steps_sheet", ui.steps.value);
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
    if (replacing) panel.hidden = true;
  });
})();