(function () {
  "use strict";

  // [key, label, max length]
  const FIELDS = [
    ["important_notes", "Notas importantes", 3000],
    ["next_steps", "Siguientes pasos", 3000],
    ["responsible", "Responsable", 500],
  ];
  const SAVE_DELAY = 300; // ms after the last key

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

  function mount(root, config) {
    const editable = Boolean(config.editable);
    const today = config.today;
    let counter = 0;
    let notes = (config.notes || []).map((note) => ({ ...note, uid: ++counter }));
    let mode = "day"; // "day": only the notes of `day`; "all": every note
    let day = today;
    let chain = Promise.resolve();
    const timers = new Map(); // "uid:field" -> timer

    root.innerHTML =
      '<div class="nt-bar">' +
        '<label class="nt-filter"><span class="nt-label">Fecha</span>' +
        '<input type="date" class="nt-day" aria-label="Filtrar por fecha"></label>' +
        '<button type="button" class="btn btn--secondary nt-today">Hoy</button>' +
        '<button type="button" class="btn btn--secondary nt-all" aria-pressed="false">Ver todas</button>' +
        '<span class="nt-count"></span>' +
      "</div>" +
      '<div class="nt-list"></div>';
    const list = root.querySelector(".nt-list");
    const count = root.querySelector(".nt-count");
    const dayInput = root.querySelector(".nt-day");
    const todayButton = root.querySelector(".nt-today");
    const allButton = root.querySelector(".nt-all");

    function sortNotes() {
      notes.sort((a, b) => {
        if (a.date !== b.date) return a.date < b.date ? 1 : -1;
        const idA = a.id === null ? Infinity : a.id; // a note not saved yet goes first
        const idB = b.id === null ? Infinity : b.id;
        if (idA === idB) return 0;
        return idB > idA ? 1 : -1;
      });
    }

    function columnHtml(note, [key, label, max]) {
      const value = note[key] || "";
      if (editable) {
        // the first line break after <textarea> is dropped by the browser, so one is added
        return (
          '<label class="nt-col"><span class="nt-label">' + label + "</span>" +
          '<textarea class="nt-area" data-f="' + key + '" maxlength="' + max +
          '" rows="1" autocomplete="off" spellcheck="false">\n' + esc(value) + "</textarea></label>"
        );
      }
      return (
        '<div class="nt-col"><span class="nt-label">' + label + "</span>" +
        '<div class="nt-text">' + (value ? esc(value) : "—") + "</div></div>"
      );
    }

    function noteHtml(note) {
      const date = editable
        ? '<input type="date" class="nt-date" data-f="date" value="' + esc(note.date) + '" aria-label="Fecha de creación">'
        : '<span class="nt-date-text">' + formatDate(note.date) + "</span>";
      return (
        '<article class="nt-note" data-u="' + note.uid + '">' +
          '<header class="nt-head"><span class="nt-label">Fecha de creación</span>' + date + "</header>" +
          '<div class="nt-cols">' + FIELDS.map((field) => columnHtml(note, field)).join("") + "</div>" +
        "</article>"
      );
    }

    function emptyHtml() {
      if (mode === "day") {
        return (
          '<p class="nt-empty">No hay notas del ' + formatDate(day) + "." +
          (editable ? " Usa «Nueva nota» para crear una." : "") + "</p>"
        );
      }
      return '<p class="nt-empty">Todavía no hay notas.</p>';
    }

    function render() {
      sortNotes();
      const shown = notes.filter((note) => mode === "all" || note.date === day);
      list.innerHTML = shown.length ? shown.map(noteHtml).join("") : emptyHtml();
      list.querySelectorAll("textarea").forEach(autosize);
      dayInput.value = mode === "day" ? day : "";
      allButton.classList.toggle("is-active", mode === "all");
      allButton.setAttribute("aria-pressed", String(mode === "all"));
      count.textContent =
        shown.length + " nota" + (shown.length === 1 ? "" : "s") +
        (mode === "day" ? " del " + formatDate(day) : " en total");
    }

    // A filter change drops the blank notes that were never saved.
    function applyFilter(newMode, newDay) {
      mode = newMode;
      if (newDay) day = newDay;
      notes = notes.filter((note) => note.id !== null || hasText(note));
      render();
    }

    function newNote() {
      mode = "day";
      day = today;
      let draft = notes.find((note) => note.id === null && !hasText(note));
      if (!draft) {
        draft = { id: null, uid: ++counter, date: today, important_notes: "", next_steps: "", responsible: "" };
        notes.push(draft);
      }
      render();
      const area = list.querySelector('.nt-note[data-u="' + draft.uid + '"] textarea');
      if (area) {
        area.focus();
        area.scrollIntoView({ block: "nearest" });
      }
    }

    // Nothing is shown when a save works; a failed one marks the field in red.
    function save(note, field) {
      chain = chain.then(async () => {
        const mark = (message) => {
          const control = list.querySelector('.nt-note[data-u="' + note.uid + '"] [data-f="' + field + '"]');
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
      const article = control.closest(".nt-note");
      return article ? notes.find((note) => note.uid === Number(article.dataset.u)) : null;
    }

    if (editable) {
      list.addEventListener("input", (event) => {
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

      list.addEventListener("focusout", (event) => {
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

      const button = document.getElementById("nt-new");
      if (button) button.addEventListener("click", newNote);
    }

    dayInput.addEventListener("change", () => {
      if (dayInput.value) applyFilter("day", dayInput.value);
      else applyFilter("all");
    });
    todayButton.addEventListener("click", () => applyFilter("day", today));
    allButton.addEventListener("click", () => applyFilter("all"));

    window.addEventListener("resize", () => {
      list.querySelectorAll("textarea").forEach(autosize);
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