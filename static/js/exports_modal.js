(function () {
  "use strict";

  const openButton = document.getElementById("ex-open");
  const modal = document.getElementById("ex-modal");
  if (!openButton || !modal) return;

  const titlesUrl = modal.dataset.titlesUrl;
  const updateUrl = modal.dataset.updateUrl;
  const statusUrl = modal.dataset.statusUrl;
  const legacyUrlTemplate = modal.dataset.legacyUrl; // ".../legacy/TABLE/0/update/"
  const checkUrl = modal.dataset.checkUrl;
  const statusEl = document.getElementById("ex-status");
  const statusSelect = document.getElementById("ex-f-status");
  const downloadLink = document.getElementById("ex-download");
  const alertBox = document.getElementById("ex-alert");
  const alertText = document.getElementById("ex-alert-text");

  // the three titles (they are in the HTML) and the cells of the two "by legacy" tables
  // (they are built every time the modal opens)
  const titleInputs = Array.from(modal.querySelectorAll("[data-ex-field]"));
  let legacyInputs = [];
  let legacyOptions = [];
  let lastStatus = ""; // general status known by the server

  const OTHER = "__other__";

  // what each "by legacy" table shows: its body, the key of the server data and its columns
  const TABLES = {
    events: {
      body: "ex-events-body",
      key: "events_by_legacy",
      label: "Eventos por legado",
      fields: [
        { name: "legacy", label: "Legado" },
        { name: "events_count", label: "# Eventos", max: 9, placeholder: "0", numeric: true },
        { name: "hours", label: "# Hrs:M", max: 6, placeholder: "00:00" },
      ],
    },
    defects: {
      body: "ex-defects-body",
      key: "defects_by_legacy",
      label: "Defectos por legado",
      fields: [
        { name: "legacy", label: "Legado" },
        { name: "defects_count", label: "# Defectos", max: 9, placeholder: "0", numeric: true },
        { name: "days_attended", label: "# Días Atención", max: 5, placeholder: "0", numeric: true },
      ],
    },
  };

  const DEBOUNCE_MS = 300;
  const timers = new Map();      // input -> debounce timer
  const lastSaved = new Map();   // input -> last value known by the server
  let chain = Promise.resolve(); // saves run one after another
  let pending = 0;
  let checking = false;
  let lastError = "";

  function allInputs() {
    return titleInputs.concat(legacyInputs);
  }

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[1]) : "";
  }

  function setStatus(text, kind) {
    statusEl.textContent = text || "";
    statusEl.classList.toggle("is-error", kind === "error");
  }

  // the legacy cell has a list and a text box: the red mark goes on both
  function visuals(input) {
    return input._select ? [input, input._select] : [input];
  }

  function markInvalid(input, message) {
    visuals(input).forEach(function (el) {
      el.classList.add("is-invalid");
      el.title = message || "No se pudo guardar";
    });
  }

  function clearInvalid(input) {
    visuals(input).forEach(function (el) {
      el.classList.remove("is-invalid");
      el.removeAttribute("title");
    });
  }

  // after every save: when nothing is pending, tell if all went well
  function finishSave() {
    if (pending !== 0) return;
    const failed = allInputs().concat([statusSelect]).some(function (el) {
      return el.classList.contains("is-invalid");
    });
    setStatus(failed ? (lastError || "Error al guardar") : "Guardado", failed ? "error" : "");
    if (!failed) lastError = "";
  }

  // ---- "by legacy" tables -----------------------------------------------------
  // the list shows the value if it is one of the options; otherwise "Otro…" and the text box
  function syncSelect(input) {
    const select = input._select;
    if (!select) return;
    const value = input.value.trim();
    const known = legacyOptions.indexOf(value) !== -1;
    select.value = known ? value : OTHER;
    input.hidden = known;
  }

  function buildLegacyCell(input, row, canEdit) {
    const select = document.createElement("select");
    select.className = "ex-input ex-select";
    select.setAttribute("aria-label", "Legado, fila " + row.slot);
    select.disabled = !canEdit;

    legacyOptions.concat([OTHER]).forEach(function (option) {
      const el = document.createElement("option");
      el.value = option;
      el.textContent = option === OTHER ? "Otro…" : option;
      select.appendChild(el);
    });

    input._select = select;
    input.hidden = true;
    syncSelect(input);

    select.addEventListener("change", function () {
      clearInvalid(input);
      if (select.value === OTHER) {
        input.hidden = false;
        input.value = "";
        input.focus();
      } else {
        input.hidden = true;
        input.value = select.value;
        flush(input);
      }
    });
    return select;
  }

  function buildRow(tableName, config, row, canEdit) {
    const tr = document.createElement("tr");

    config.fields.forEach(function (field) {
      const td = document.createElement("td");
      const input = document.createElement("input");
      const value = String(row[field.name] == null ? "" : row[field.name]);

      input.type = "text";
      input.className = "ex-input ex-cell";
      input.autocomplete = "off";
      input.maxLength = field.name === "legacy" ? 50 : field.max;
      if (field.placeholder) input.placeholder = field.placeholder;
      if (field.numeric) input.inputMode = "numeric";
      input.setAttribute("aria-label", field.label + ", fila " + row.slot);
      input.dataset.exTable = tableName;
      input.dataset.exSlot = String(row.slot);
      input.dataset.exField = field.name;
      input.value = value;
      input.disabled = !canEdit;
      lastSaved.set(input, value.trim());

      input.addEventListener("input", function () { schedule(input); });
      input.addEventListener("focusout", function () { flush(input); });

      if (field.name === "legacy") {
        td.appendChild(buildLegacyCell(input, row, canEdit));
      }
      td.appendChild(input);
      tr.appendChild(td);
      legacyInputs.push(input);
    });

    return tr;
  }

  function renderTables(data) {
    legacyInputs = [];
    legacyOptions = data.legacy_options || [];

    Object.keys(TABLES).forEach(function (name) {
      const config = TABLES[name];
      const body = document.getElementById(config.body);
      body.textContent = "";
      (data[config.key] || []).forEach(function (row) {
        body.appendChild(buildRow(name, config, row, data.can_edit));
      });
    });
  }

  function clearTables() {
    legacyInputs = [];
    Object.keys(TABLES).forEach(function (name) {
      document.getElementById(TABLES[name].body).textContent = "";
    });
  }

  function legacyUrl(input) {
    return legacyUrlTemplate.replace(
      "/TABLE/0/",
      "/" + input.dataset.exTable + "/" + input.dataset.exSlot + "/"
    );
  }

  // ---- general status -----------------------------------------------------------
  function renderStatus(data) {
    statusSelect.textContent = "";
    (data.general_status_options || []).forEach(function (option) {
      const el = document.createElement("option");
      el.value = option.value;
      el.textContent = option.label;
      statusSelect.appendChild(el);
    });
    statusSelect.value = data.general_status;
    lastStatus = data.general_status;
    statusSelect.disabled = !data.can_edit;
    clearInvalid(statusSelect);
  }

  function saveStatus() {
    const value = statusSelect.value;
    if (value === lastStatus) return;

    pending += 1;
    setStatus("Guardando…");

    chain = chain.then(function () {
      return fetch(statusUrl, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "X-CSRFToken": getCookie("csrftoken"),
          Accept: "application/json",
        },
        body: new URLSearchParams({ value: value }),
      })
        .then(function (response) {
          return response.json().catch(function () { return {}; }).then(function (data) {
            if (!response.ok) throw new Error(data.error || "No se pudo guardar");
            lastStatus = typeof data.value === "string" ? data.value : value;
            clearInvalid(statusSelect);
          });
        })
        .catch(function (error) {
          lastError = error.message;
          markInvalid(statusSelect, error.message);
        })
        .then(function () {
          pending -= 1;
          finishSave();
        });
    });
  }

  statusSelect.addEventListener("change", saveStatus);

  // ---- load -------------------------------------------------------------
  function load() {
    setStatus("Cargando…");
    titleInputs.forEach(function (input) { input.disabled = true; });
    statusSelect.disabled = true;
    clearTables();

    fetch(titlesUrl, {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    })
      .then(function (response) {
        if (!response.ok) throw new Error("load");
        return response.json();
      })
      .then(function (data) {
        titleInputs.forEach(function (input) {
          const value = data.titles[input.dataset.exField] || "";
          input.value = value;
          lastSaved.set(input, value.trim());
          input.disabled = !data.can_edit;
          clearInvalid(input);
        });
        renderStatus(data);
        renderTables(data);
        setStatus(data.can_edit ? "" : "Solo lectura");
        const first = titleInputs.find(function (input) { return !input.disabled; });
        if (first) first.focus();
      })
      .catch(function () {
        setStatus("No se pudieron cargar los datos", "error");
      });
  }

  // ---- autosave -----------------------------------------------------------
  function save(input) {
    const isLegacyRow = Boolean(input.dataset.exTable);
    let value = input.value.trim();

    // a legacy cannot be left empty: it goes back to the one that was saved
    if (isLegacyRow && input.dataset.exField === "legacy" && value === "") {
      input.value = lastSaved.get(input) || "";
      syncSelect(input);
      clearInvalid(input);
      return;
    }
    if (value === lastSaved.get(input)) return;

    pending += 1;
    setStatus("Guardando…");

    chain = chain.then(function () {
      const body = new URLSearchParams({ field: input.dataset.exField, value: value });
      const url = isLegacyRow ? legacyUrl(input) : updateUrl;
      return fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "X-CSRFToken": getCookie("csrftoken"),
          Accept: "application/json",
        },
        body: body,
      })
        .then(function (response) {
          return response.json().catch(function () { return {}; }).then(function (data) {
            if (!response.ok) throw new Error(data.error || "No se pudo guardar");

            // the server may clean the value (02:30, 7, the default of an empty field)
            if (typeof data.value === "string") {
              if (input.value.trim() === value) input.value = data.value;
              value = data.value;
            }
            lastSaved.set(input, value);
            clearInvalid(input);
            if (isLegacyRow && document.activeElement !== input) syncSelect(input);
          });
        })
        .catch(function (error) {
          lastError = error.message;
          markInvalid(input, error.message);
        })
        .then(function () {
          pending -= 1;
          finishSave();
        });
    });
  }

  function schedule(input) {
    clearTimeout(timers.get(input));
    timers.set(input, setTimeout(function () { save(input); }, DEBOUNCE_MS));
  }

  function flush(input) {
    clearTimeout(timers.get(input));
    save(input);
  }

  function flushAll() {
    allInputs().forEach(flush);
  }

  titleInputs.forEach(function (input) {
    input.addEventListener("input", function () { schedule(input); });
    input.addEventListener("focusout", function () { flush(input); });
  });

  // ---- download: first ask the server if the report can be made ------------
  function showAlert(message) {
    alertText.textContent = message;
    if (typeof alertBox.showModal === "function") {
      alertBox.showModal();
    } else {
      alertBox.setAttribute("open", "");
    }
  }

  function closeAlert() {
    if (typeof alertBox.close === "function") {
      alertBox.close();
    } else {
      alertBox.removeAttribute("open");
      downloadLink.focus();
    }
  }

  function setBusy(busy) {
    checking = busy;
    downloadLink.classList.toggle("is-busy", busy);
    if (busy) downloadLink.setAttribute("aria-disabled", "true");
    else downloadLink.removeAttribute("aria-disabled");
  }

  function download(event) {
    event.preventDefault();
    if (checking) return;
    setBusy(true);
    setStatus("Verificando…");
    flushAll(); // what is being typed is saved before the Excel is made

    chain
      .then(function () {
        return fetch(checkUrl, {
          credentials: "same-origin",
          headers: { Accept: "application/json" },
        });
      })
      .then(function (response) {
        if (!response.ok) throw new Error("check");
        return response.json();
      })
      .then(function (data) {
        setStatus("");
        if (data.ok) {
          window.location.href = downloadLink.href; // the file is downloaded, the page stays
        } else {
          showAlert(data.message || "No se puede generar el Excel todavía.");
        }
      })
      .catch(function () {
        setStatus("No se pudo verificar. Inténtalo de nuevo.", "error");
      })
      .then(function () {
        setBusy(false);
      });
  }

  downloadLink.addEventListener("click", download);

  alertBox.addEventListener("click", function (event) {
    // click on the backdrop (the dialog itself) or on the button
    if (event.target === alertBox || event.target.closest("#ex-alert-ok")) {
      closeAlert();
    }
  });
  alertBox.addEventListener("close", function () {
    downloadLink.focus();
  });

  // ---- open / close -------------------------------------------------------
  function openModal() {
    if (typeof modal.showModal === "function") {
      modal.showModal();
    } else {
      modal.setAttribute("open", "");
    }
    load();
  }

  function closeModal() {
    flushAll();
    if (typeof modal.close === "function") {
      modal.close();
    } else {
      modal.removeAttribute("open");
    }
    openButton.focus();
  }

  openButton.addEventListener("click", openModal);

  // Esc closes natively; make sure pending edits are saved too
  modal.addEventListener("cancel", flushAll);

  modal.addEventListener("click", function (event) {
    // click on the backdrop (the dialog itself) or on any close control
    if (event.target === modal || event.target.closest("[data-ex-close]")) {
      closeModal();
    }
  });
})();