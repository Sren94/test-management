(function () {
  "use strict";

  // [key, label, max length]
  const FIELDS = [
    ["important_notes", "Notas importantes", 3000],
    ["next_steps", "Siguientes pasos", 3000],
    ["responsible", "Responsable", 500],
  ];
  const SAVE_DELAY = 300; // ms after the last key
  const COLUMNS = FIELDS.length + 1; // the date and the three texts

  const esc = (text) =>
    String(text == null ? "" : text).replace(/[&<>"']/g, (char) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]
    ));

  // AAAA-MM-DD -> DD/MM/AAAA
  function formatDate(iso) {
    const found = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
    return found ? `${found[3]}/${found[2]}/${found[1]}` : "";
  }

  const hasText = (note) => FIELDS.some(([key]) => note[key]);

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

  // The saved notes: the latest day first; inside a day, in the order they were created.
  function byDate(a, b) {
    if (a.date !== b.date) return a.date < b.date ? 1 : -1;
    return a.id - b.id;
  }

  function mount(root, config) {
    const editable = Boolean(config.editable);
    const today = config.today;
    let counter = 0;
    let notes = (config.notes || []).map((note) => ({ ...note, uid: ++counter }));
    let mode = "today"; // "today" | "all" | "range"
    let from = "";
    let to = "";
    let chain = Promise.resolve();
    const timers = new Map(); // "uid:field" -> timer

    root.innerHTML =
      '<div class="nt-bar">' +
        '<button type="button" class="btn btn--secondary nt-today" aria-pressed="true">Hoy</button>' +
        '<button type="button" class="btn btn--secondary nt-all" aria-pressed="false">Ver todos</button>' +
        '<label class="nt-range"><span class="nt-label">Desde</span><input type="date" class="nt-from" aria-label="Desde"></label>' +
        '<label class="nt-range"><span class="nt-label">Hasta</span><input type="date" class="nt-to" aria-label="Hasta"></label>' +
        '<span class="nt-count"></span>' +
      "</div>" +
      '<div class="nt-wrap"><table class="nt-table">' +
        "<thead><tr>" +
          '<th class="nt-c-date">Fecha</th>' +
          FIELDS.map(([, label]) => "<th>" + label + "</th>").join("") +
        "</tr></thead>" +
        "<tbody></tbody>" +
        (editable
          ? '<tfoot><tr><td colspan="' + COLUMNS + '">' +
            '<button type="button" class="nt-add" title="Agregar registro" aria-label="Agregar registro">+</button>' +
            "</td></tr></tfoot>"
          : "") +
      "</table></div>";
    const tbody = root.querySelector("tbody");
    const count = root.querySelector(".nt-count");
    const todayButton = root.querySelector(".nt-today");
    const allButton = root.querySelector(".nt-all");
    const fromInput = root.querySelector(".nt-from");
    const toInput = root.querySelector(".nt-to");

    // --- filter --------------------------------------------------------------
    function inFilter(date) {
      if (mode === "all") return true;
      if (mode === "today") return date === today;
      return (!from || date >= from) && (!to || date <= to);
    }

    function filterText() {
      if (mode === "today") return "de hoy · " + formatDate(today);
      if (mode === "all") return "en total";
      if (from && to) return "del " + formatDate(from) + " al " + formatDate(to);
      return from ? "desde el " + formatDate(from) : "hasta el " + formatDate(to);
    }

    function updateCount() {
      const total = notes.filter((note) => inFilter(note.date)).length;
      count.textContent = total + " registro" + (total === 1 ? "" : "s") + " " + filterText();
    }

    // A filter change drops the blank rows that were never saved.
    function setFilter(newMode, newFrom, newTo) {
      mode = newMode;
      from = newMode === "range" ? newFrom || "" : "";
      to = newMode === "range" ? newTo || "" : "";
      notes = notes.filter((note) => note.id !== null || hasText(note));
      render();
    }

    // --- rows ----------------------------------------------------------------
    function cellHtml(note, [key, label, max]) {
      const value = note[key] || "";
      if (editable) {
        // the first line break after <textarea> is dropped by the browser, so one is added
        return (
          '<td data-label="' + label + '"><textarea class="nt-area" data-f="' + key + '" maxlength="' + max +
          '" rows="1" aria-label="' + label + '" autocomplete="off" spellcheck="false">\n' +
          esc(value) + "</textarea></td>"
        );
      }
      return '<td data-label="' + label + '"><div class="nt-text">' + (value ? esc(value) : "—") + "</div></td>";
    }

    function rowHtml(note) {
      const date = editable
        ? '<input type="date" class="nt-date" data-f="date" value="' + esc(note.date) + '" aria-label="Fecha">'
        : '<span class="nt-date-text">' + formatDate(note.date) + "</span>";
      return (
        '<tr class="nt-row" data-u="' + note.uid + '">' +
          '<td class="nt-c-date" data-label="Fecha">' + date + "</td>" +
          FIELDS.map((field) => cellHtml(note, field)).join("") +
        "</tr>"
      );
    }

    function emptyRow() {
      let message = "Todavía no hay registros.";
      if (mode === "today") message = "No hay registros de hoy (" + formatDate(today) + ").";
      if (mode === "range") message = "No hay registros en ese rango de fechas.";
      return (
        '<tr class="nt-empty-row"><td class="nt-empty" colspan="' + COLUMNS + '">' + message +
        (editable && mode !== "all" ? " Usa el + para agregar uno." : "") + "</td></tr>"
      );
    }

    function render() {
      const visible = notes.filter((note) => inFilter(note.date));
      const saved = visible.filter((note) => note.id !== null).sort(byDate);
      const drafts = visible.filter((note) => note.id === null); // the new rows stay at the end
      const shown = [...saved, ...drafts];
      tbody.innerHTML = shown.length ? shown.map(rowHtml).join("") : emptyRow();
      tbody.querySelectorAll("textarea").forEach(autosize);
      fromInput.value = from;
      toInput.value = to;
      todayButton.classList.toggle("is-active", mode === "today");
      todayButton.setAttribute("aria-pressed", String(mode === "today"));
      allButton.classList.toggle("is-active", mode === "all");
      allButton.setAttribute("aria-pressed", String(mode === "all"));
      updateCount();
    }

    function focusRow(note) {
      const area = tbody.querySelector('.nt-row[data-u="' + note.uid + '"] textarea');
      if (area) {
        area.focus();
        area.scrollIntoView({ block: "nearest" });
      }
    }

    // The + adds one row at the end. It is not saved until something is written in it.
    function addRecord() {
      if (!inFilter(today)) setFilter("today");
      let draft = notes.find((note) => note.id === null && !hasText(note));
      if (draft) {
        focusRow(draft);
        return;
      }
      draft = { id: null, uid: ++counter, date: today, important_notes: "", next_steps: "", responsible: "" };
      notes.push(draft);
      const empty = tbody.querySelector(".nt-empty-row");
      if (empty) empty.remove();
      tbody.insertAdjacentHTML("beforeend", rowHtml(draft));
      tbody.querySelectorAll("textarea").forEach(autosize);
      updateCount();
      focusRow(draft);
    }

    // --- autosave --------------------------------------------------------------
    // Nothing is shown when a save works; a failed one marks the field in red.
    function save(note, field) {
      chain = chain.then(async () => {
        const mark = (message) => {
          const control = tbody.querySelector('.nt-row[data-u="' + note.uid + '"] [data-f="' + field + '"]');
          if (!control) return;
          control.classList.toggle("is-invalid", Boolean(message));
          control.title = message || "";
        };
        try {
          const value = note[field];
          if (note.id === null) {
            // the note is created with the first field that is written
            const data = await post(config.createUrl, { field, value });
            note.id = data.id;
            if (field !== "date") note.date = data.date;
          } else {
            await post(config.updateUrl(note.id), { field, value });
          }
          mark("");
        } catch (error) {
          mark(error instanceof TypeError ? "Error de red: no se guardó." : error.message);
        }
      });
    }

    function noteOf(control) {
      const row = control.closest(".nt-row");
      return row ? notes.find((note) => note.uid === Number(row.dataset.u)) : null;
    }

    if (editable) {
      tbody.addEventListener("input", (event) => {
        const control = event.target.closest("[data-f]");
        const note = control && noteOf(control);
        if (!note) return;
        const field = control.dataset.f;
        if (field === "date") {
          if (!control.value) return; // a date still being typed
          note.date = control.value;
        } else {
          note[field] = control.value;
          autosize(control);
        }
        const key = note.uid + ":" + field;
        clearTimeout(timers.get(key));
        timers.set(key, setTimeout(() => {
          timers.delete(key);
          save(note, field);
        }, SAVE_DELAY));
      });

      tbody.addEventListener("focusout", (event) => {
        const control = event.target.closest && event.target.closest("[data-f]");
        const note = control && noteOf(control);
        if (!note) return;
        const field = control.dataset.f;
        if (field === "date" && !control.value) {
          control.value = note.date; // the date cannot stay empty
          return;
        }
        const key = note.uid + ":" + field;
        if (!timers.has(key)) return;
        clearTimeout(timers.get(key));
        timers.delete(key);
        save(note, field);
      });

      root.querySelector(".nt-add").addEventListener("click", addRecord);
    }

    // --- filter controls -------------------------------------------------------
    todayButton.addEventListener("click", () => setFilter("today"));
    allButton.addEventListener("click", () => setFilter("all"));
    function onRange() {
      if (!fromInput.value && !toInput.value) setFilter("all");
      else setFilter("range", fromInput.value, toInput.value);
    }
    fromInput.addEventListener("change", onRange);
    toInput.addEventListener("change", onRange);

    window.addEventListener("resize", () => {
      tbody.querySelectorAll("textarea").forEach(autosize);
    });

    render();
  }

  function auto() {
    const root = document.getElementById("nt-root");
    const data = document.getElementById("notes-data");
    if (!root || !data) return;
    const parsed = JSON.parse(data.textContent);
    const template = root.dataset.updateUrl || "";
    mount(root, {
      notes: parsed.notes,
      today: parsed.today,
      editable: root.hasAttribute("data-editable"),
      createUrl: root.dataset.createUrl,
      updateUrl: (id) => template.replace("/notes/0/update/", "/notes/" + id + "/update/"),
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", auto);
  else auto();
})();