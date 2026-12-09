(function () {
  "use strict";

  // [key, label, kind, max length]
  // kind: "area" (text that grows), "select" (Fase, Categoría, Estatus) or "date"
  const FIELDS = [
    ["phase", "Fase", "select", 3],
    ["category", "Categoría", "select", 10],
    ["description", "Descripción", "area", 3000],
    ["event_id", "ID", "area", 100],
    ["affected_cp", "CP Afectado", "area", 150],
    ["legacy", "Legado", "area", 200],
    ["solution_owner", "Responsable de solución", "area", 200],
    ["status", "Estatus", "select", 20],
    ["start_date", "Fecha Inicio", "date", 10],
    ["end_date", "Fecha Cierre", "date", 10],
    ["solution_time", "Tiempo de Solución", "area", 50],
    ["start_time", "Hora Inicio", "area", 50],
    ["end_time", "Hora Fin", "area", 50],
    ["total_time", "Tiempo Total", "area", 50],
  ];
  const TEXT_KEYS = FIELDS.filter(([, , kind]) => kind === "area").map(([key]) => key);
  const SAVE_DELAY = 300; // ms after the last key
  const COLUMNS = FIELDS.length;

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

  // A new row that has nothing written yet (the defaults do not count).
  const hasText = (item) => item.phase || TEXT_KEYS.some((key) => item[key]);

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

  // The saved events: the latest start day first; inside a day, in the order they were created.
  function byDate(a, b) {
    if (a.start_date !== b.start_date) return a.start_date < b.start_date ? 1 : -1;
    return a.id - b.id;
  }

  function mount(root, config) {
    const editable = Boolean(config.editable);
    const options = config.options || {};
    const defaults = config.defaults || {};
    const choices = {
      phase: options.phases || [],
      category: options.categories || [],
      status: options.statuses || [],
    };
    let counter = 0;
    let events = (config.events || []).map((item) => ({ ...item, uid: ++counter }));
    let chain = Promise.resolve();
    const timers = new Map(); // "uid:field" -> timer

    root.innerHTML =
      '<div class="ev-bar"><span class="ev-count"></span></div>' +
      '<div class="ev-wrap"><table class="ev-table">' +
        "<colgroup>" + FIELDS.map(([key]) => '<col class="ev-col-' + key + '">').join("") + "</colgroup>" +
        "<thead>" +
          '<tr><th class="ev-band" colspan="' + COLUMNS + '">Eventos</th></tr>' +
          "<tr>" + FIELDS.map(([, label]) => "<th>" + esc(label) + "</th>").join("") + "</tr>" +
        "</thead>" +
        "<tbody></tbody>" +
        (editable
          ? '<tfoot><tr><td colspan="' + COLUMNS + '">' +
            '<button type="button" class="ev-add" title="Agregar evento" aria-label="Agregar evento">+</button>' +
            "</td></tr></tfoot>"
          : "") +
      "</table></div>";
    const tbody = root.querySelector("tbody");
    const count = root.querySelector(".ev-count");

    function updateCount() {
      const total = events.length;
      count.textContent = total + " evento" + (total === 1 ? "" : "s");
    }

    // --- rows ----------------------------------------------------------------
    function labelOf(key, value) {
      const found = choices[key].find(([code]) => code === value);
      return found ? found[1] : value || "";
    }

    function selectHtml(item, key, label) {
      const blank = key === "phase" ? '<option value=""></option>' : "";
      const list = choices[key]
        .map(([code, text]) => '<option value="' + esc(code) + '"' + (item[key] === code ? " selected" : "") + ">" + esc(text) + "</option>")
        .join("");
      return (
        '<select class="ev-select" data-f="' + key + '" data-v="' + esc(item[key]) + '" aria-label="' + esc(label) + '">' +
        blank + list + "</select>"
      );
    }

    function cellHtml(item, [key, label, kind, max]) {
      const value = item[key] || "";
      const attrs = ' data-label="' + esc(label) + '" class="ev-c-' + key + '"';
      if (!editable) {
        if (kind === "date") return "<td" + attrs + '><div class="ev-text">' + (value ? formatDate(value) : "—") + "</div></td>";
        if (kind === "select") {
          return "<td" + attrs + '><div class="ev-text ev-pill" data-v="' + esc(value) + '">' + (value ? esc(labelOf(key, value)) : "—") + "</div></td>";
        }
        return "<td" + attrs + '><div class="ev-text">' + (value ? esc(value) : "—") + "</div></td>";
      }
      if (kind === "select") return "<td" + attrs + ">" + selectHtml(item, key, label) + "</td>";
      if (kind === "date") {
        return "<td" + attrs + '><input type="date" class="ev-date" data-f="' + key + '" value="' + esc(value) + '" aria-label="' + esc(label) + '"></td>';
      }
      // the first line break after <textarea> is dropped by the browser, so one is added
      return (
        "<td" + attrs + '><textarea class="ev-area" data-f="' + key + '" maxlength="' + max +
        '" rows="1" aria-label="' + esc(label) + '" autocomplete="off" spellcheck="false">\n' +
        esc(value) + "</textarea></td>"
      );
    }

    function rowHtml(item) {
      return '<tr class="ev-row" data-u="' + item.uid + '">' + FIELDS.map((field) => cellHtml(item, field)).join("") + "</tr>";
    }

    function emptyRow() {
      return (
        '<tr class="ev-empty-row"><td class="ev-empty" colspan="' + COLUMNS + '">Todavía no hay eventos.' +
        (editable ? " Usa el + para agregar uno." : "") + "</td></tr>"
      );
    }

    function render() {
      const saved = events.filter((item) => item.id !== null).sort(byDate);
      const drafts = events.filter((item) => item.id === null); // the new rows stay at the end
      const shown = [...saved, ...drafts];
      tbody.innerHTML = shown.length ? shown.map(rowHtml).join("") : emptyRow();
      tbody.querySelectorAll("textarea").forEach(autosize);
      updateCount();
    }

    function focusRow(item) {
      const area = tbody.querySelector('.ev-row[data-u="' + item.uid + '"] textarea');
      if (area) {
        area.focus();
        area.scrollIntoView({ block: "nearest" });
      }
    }

    // The + adds one row at the end. It is not saved until something is written in it.
    function addRecord() {
      let draft = events.find((item) => item.id === null && !hasText(item));
      if (draft) {
        focusRow(draft);
        return;
      }
      draft = {
        id: null,
        uid: ++counter,
        phase: "",
        category: defaults.category || "",
        description: "",
        event_id: "",
        affected_cp: "",
        legacy: "",
        solution_owner: "",
        status: defaults.status || "",
        start_date: localToday(),
        end_date: "",
        solution_time: "",
        start_time: "",
        end_time: "",
        total_time: "",
      };
      events.push(draft);
      const empty = tbody.querySelector(".ev-empty-row");
      if (empty) empty.remove();
      tbody.insertAdjacentHTML("beforeend", rowHtml(draft));
      tbody.querySelectorAll("textarea").forEach(autosize);
      updateCount();
      focusRow(draft);
    }

    // --- autosave --------------------------------------------------------------
    // Nothing is shown when a save works; a failed one marks the field in red.
    function save(item, field) {
      chain = chain.then(async () => {
        const find = () => tbody.querySelector('.ev-row[data-u="' + item.uid + '"] [data-f="' + field + '"]');
        const mark = (message) => {
          const control = find();
          if (!control) return;
          control.classList.toggle("is-invalid", Boolean(message));
          control.title = message || "";
        };
        try {
          const value = item[field];
          if (item.id === null) {
            // the event is created with the first field that is written
            const data = await post(config.createUrl, { field, value });
            item.id = data.id;
            if (field !== "start_date" && data.start_date) {
              item.start_date = data.start_date; // the day the server took as today
              const input = tbody.querySelector('.ev-row[data-u="' + item.uid + '"] [data-f="start_date"]');
              if (input && document.activeElement !== input) input.value = item.start_date;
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

    function eventOf(control) {
      const row = control.closest(".ev-row");
      return row ? events.find((item) => item.uid === Number(row.dataset.u)) : null;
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
        const item = control && eventOf(control);
        if (!item) return;
        const field = control.dataset.f;
        if (field === "start_date" && !control.value) return; // a date still being typed
        item[field] = control.value;
        if (control.tagName === "TEXTAREA") autosize(control);
        if (control.tagName === "SELECT") control.dataset.v = control.value;
        schedule(item, field, SAVE_DELAY);
      });

      tbody.addEventListener("focusout", (event) => {
        const control = event.target.closest && event.target.closest("[data-f]");
        const item = control && eventOf(control);
        if (!item) return;
        const field = control.dataset.f;
        if (field === "start_date" && !control.value) {
          control.value = item.start_date; // the start date cannot stay empty
          return;
        }
        const key = item.uid + ":" + field;
        if (!timers.has(key)) return;
        clearTimeout(timers.get(key));
        timers.delete(key);
        save(item, field);
      });

      root.querySelector(".ev-add").addEventListener("click", addRecord);
    }

    window.addEventListener("resize", () => {
      tbody.querySelectorAll("textarea").forEach(autosize);
    });

    render();
  }

  function auto() {
    const root = document.getElementById("ev-root");
    const data = document.getElementById("events-data");
    if (!root || !data) return;
    const parsed = JSON.parse(data.textContent);
    const template = root.dataset.updateUrl || "";
    mount(root, {
      events: parsed.events,
      options: parsed.options,
      defaults: parsed.defaults,
      editable: root.hasAttribute("data-editable"),
      createUrl: root.dataset.createUrl,
      updateUrl: (id) => template.replace("/events/0/update/", "/events/" + id + "/update/"),
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", auto);
  else auto();
})();