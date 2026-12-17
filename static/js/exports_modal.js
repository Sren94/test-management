(function () {
  "use strict";

  const openButton = document.getElementById("ex-open");
  const modal = document.getElementById("ex-modal");
  if (!openButton || !modal) return;

  const titlesUrl = modal.dataset.titlesUrl;
  const updateUrl = modal.dataset.updateUrl;
  const checkUrl = modal.dataset.checkUrl;
  const statusEl = document.getElementById("ex-status");
  const downloadLink = document.getElementById("ex-download");
  const alertBox = document.getElementById("ex-alert");
  const alertText = document.getElementById("ex-alert-text");
  const inputs = Array.from(modal.querySelectorAll("[data-ex-field]"));

  const DEBOUNCE_MS = 300;
  const timers = new Map();      // input -> debounce timer
  const lastSaved = new Map();   // input -> last value known by the server
  let chain = Promise.resolve(); // saves run one after another
  let pending = 0;
  let checking = false;

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[1]) : "";
  }

  function setStatus(text, kind) {
    statusEl.textContent = text || "";
    statusEl.classList.toggle("is-error", kind === "error");
  }

  function markInvalid(input, message) {
    input.classList.add("is-invalid");
    input.title = message || "No se pudo guardar";
  }

  function clearInvalid(input) {
    input.classList.remove("is-invalid");
    input.removeAttribute("title");
  }

  // ---- load -------------------------------------------------------------
  function load() {
    setStatus("Cargando…");
    inputs.forEach(function (input) { input.disabled = true; });

    fetch(titlesUrl, {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    })
      .then(function (response) {
        if (!response.ok) throw new Error("load");
        return response.json();
      })
      .then(function (data) {
        inputs.forEach(function (input) {
          const value = data.titles[input.dataset.exField] || "";
          input.value = value;
          lastSaved.set(input, value.trim());
          input.disabled = !data.can_edit;
          clearInvalid(input);
        });
        setStatus(data.can_edit ? "" : "Solo lectura");
        const first = inputs.find(function (input) { return !input.disabled; });
        if (first) first.focus();
      })
      .catch(function () {
        setStatus("No se pudieron cargar los títulos", "error");
      });
  }

  // ---- autosave -----------------------------------------------------------
  function save(input) {
    const value = input.value.trim();
    if (value === lastSaved.get(input)) return;

    pending += 1;
    setStatus("Guardando…");

    chain = chain.then(function () {
      const body = new URLSearchParams({ field: input.dataset.exField, value: value });
      return fetch(updateUrl, {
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
            lastSaved.set(input, value);
            clearInvalid(input);
          });
        })
        .catch(function (error) {
          markInvalid(input, error.message);
        })
        .then(function () {
          pending -= 1;
          if (pending === 0) {
            const failed = inputs.some(function (i) { return i.classList.contains("is-invalid"); });
            setStatus(failed ? "Error al guardar" : "Guardado", failed ? "error" : "");
          }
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
    inputs.forEach(flush);
  }

  inputs.forEach(function (input) {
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
    flushAll(); // the titles being typed are saved before the Excel is made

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