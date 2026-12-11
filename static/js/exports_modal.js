(function () {
  "use strict";

  const openButton = document.getElementById("ex-open");
  const modal = document.getElementById("ex-modal");
  if (!openButton || !modal) return;

  const titlesUrl = modal.dataset.titlesUrl;
  const updateUrl = modal.dataset.updateUrl;
  const statusEl = document.getElementById("ex-status");
  const inputs = Array.from(modal.querySelectorAll("[data-ex-field]"));

  const DEBOUNCE_MS = 300;
  const timers = new Map();      // input -> debounce timer
  const lastSaved = new Map();   // input -> last value known by the server
  let chain = Promise.resolve(); // saves run one after another
  let pending = 0;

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