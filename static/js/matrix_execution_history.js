(function () {
  "use strict";

  // [key, label, kind]
  // kind: "date", "time" (HH:MM, 24 hours), "total" (worked out by the page, never saved)
  // or "passed" (the cases passed in that execution, chosen from a small panel)
  const FIELDS = [
    ["date", "Fecha", "date"],
    ["start_time", "Hora Inicio", "time"],
    ["end_time", "Hora Fin", "time"],
    ["total", "Total", "total"],
    ["passed", "Casos pasados", "passed"],
  ];
  const SAVE_DELAY = 300; // ms after the last key
  const COLUMNS = FIELDS.length;
  const TIME_OK = /^([01]\d|2[0-3]):[0-5]\d$/;
  const TIME_FORMAT_ERROR = "Usa el formato HH:MM (24 horas), de 00:00 a 23:59.";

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

  // --- 24-hour times -------------------------------------------------------------
  // While typing: only digits and ":" ; digits alone get the ":" after the second one.
  function maskTime(raw) {
    const text = String(raw).replace(/[^\d:]/g, "");
    if (text.includes(":")) return text.slice(0, 5);
    const digits = text.slice(0, 4);
    return digits.length > 2 ? digits.slice(0, 2) + ":" + digits.slice(2) : digits;
  }

  // "8:30" -> "08:30"; anything else stays as it is.
  function normalizeTime(value) {
    const found = /^(\d{1,2}):(\d{1,2})$/.exec(value);
    return found ? found[1].padStart(2, "0") + ":" + found[2].padStart(2, "0") : value;
  }

  const minutesOf = (value) => Number(value.slice(0, 2)) * 60 + Number(value.slice(3));

  // End - start as HH:MM. An end before the start means the execution went past midnight.
  function totalOf(start, end) {
    if (!TIME_OK.test(start || "") || !TIME_OK.test(end || "")) return "";
    let minutes = minutesOf(end) - minutesOf(start);
    if (minutes < 0) minutes += 24 * 60;
    const pad = (number) => String(number).padStart(2, "0");
    return pad(Math.floor(minutes / 60)) + ":" + pad(minutes % 60);
  }

  // A new row that has nothing written yet (the date does not count).
  const hasText = (item) => item.start_time || item.end_time;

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

  // The saved records: the latest day first; inside a day, in the order they were created.
  function byDate(a, b) {
    if (a.date !== b.date) return a.date < b.date ? 1 : -1;
    return a.id - b.id;
  }

  function mount(root, config) {
    const editable = Boolean(config.editable);
    const options = config.options || { cases: [] };
    const caseNames = new Map((options.cases || []).map((item) => [item.number, item.name]));
    let counter = 0;
    let records = (config.records || []).map((item) => ({
      ...item,
      passed: item.passed || [],
      uid: ++counter,
    }));
    let chain = Promise.resolve();
    const timers = new Map(); // "uid:field" -> timer

    root.innerHTML =
      '<div class="eh-bar"><span class="eh-count"></span></div>' +
      '<div class="eh-wrap"><table class="eh-table">' +
        "<colgroup>" + FIELDS.map(([key]) => '<col class="eh-col-' + key + '">').join("") + "</colgroup>" +
        "<thead>" +
          '<tr><th class="eh-band" colspan="' + COLUMNS + '">Historial de ejecución de pruebas</th></tr>' +
          "<tr>" + FIELDS.map(([, label]) => "<th>" + esc(label) + "</th>").join("") + "</tr>" +
        "</thead>" +
        "<tbody></tbody>" +
        (editable
          ? '<tfoot><tr><td colspan="' + COLUMNS + '">' +
            '<button type="button" class="eh-add" title="Agregar registro" aria-label="Agregar registro">+</button>' +
            "</td></tr></tfoot>"
          : "") +
      "</table></div>";
    const tbody = root.querySelector("tbody");
    const count = root.querySelector(".eh-count");

    function updateCount() {
      const total = records.length;
      count.textContent = total + " registro" + (total === 1 ? "" : "s");
    }

    // --- passed cases: the chips of a row ---------------------------------------
    function chipsHtml(item) {
      return item.passed
        .map((number) => {
          const name = caseNames.get(number);
          const title = name ? number + " · " + name : number;
          return (
            '<span class="eh-chip" title="' + esc(title) + '"><span class="eh-chip-no">' + esc(number) + "</span>" +
            (editable
              ? '<button type="button" class="eh-chip-x" data-no="' + esc(number) + '" aria-label="Quitar el caso ' + esc(number) + '">×</button>'
              : "") +
            "</span>"
          );
        })
        .join("");
    }

    function passedInner(item) {
      const chips = chipsHtml(item);
      if (!editable) return chips || '<span class="eh-none">—</span>';
      return chips;
    }

    // --- rows ----------------------------------------------------------------
    function cellHtml(item, [key, label, kind]) {
      const attrs = ' data-label="' + esc(label) + '" class="eh-c-' + key + '"';
      if (kind === "total") {
        return "<td" + attrs + '><div class="eh-total">' + (totalOf(item.start_time, item.end_time) || "—") + "</div></td>";
      }
      if (kind === "passed") {
        return (
          "<td" + attrs + '><div class="eh-passed"><span class="eh-chips">' + passedInner(item) + "</span>" +
          (editable
            ? '<button type="button" class="eh-pick" aria-haspopup="dialog" aria-expanded="false">+ Agregar</button>'
            : "") +
          "</div></td>"
        );
      }
      const value = item[key] || "";
      if (!editable) {
        const text = kind === "date" ? formatDate(value) : value;
        return "<td" + attrs + '><div class="eh-text">' + (text ? esc(text) : "—") + "</div></td>";
      }
      if (kind === "date") {
        return "<td" + attrs + '><input type="date" class="eh-date" data-f="' + key + '" value="' + esc(value) + '" aria-label="' + esc(label) + '"></td>';
      }
      return (
        "<td" + attrs + '><input type="text" class="eh-time" data-f="' + key + '" value="' + esc(value) +
        '" placeholder="HH:MM" maxlength="5" inputmode="numeric" autocomplete="off" spellcheck="false" aria-label="' + esc(label) + '"></td>'
      );
    }

    function rowHtml(item) {
      return '<tr class="eh-row" data-u="' + item.uid + '">' + FIELDS.map((field) => cellHtml(item, field)).join("") + "</tr>";
    }

    function emptyRow() {
      return (
        '<tr class="eh-empty-row"><td class="eh-empty" colspan="' + COLUMNS + '">Todavía no hay registros.' +
        (editable ? " Usa el + para agregar uno." : "") + "</td></tr>"
      );
    }

    function render() {
      const saved = records.filter((item) => item.id !== null).sort(byDate);
      const drafts = records.filter((item) => item.id === null); // the new rows stay at the end
      const shown = [...saved, ...drafts];
      tbody.innerHTML = shown.length ? shown.map(rowHtml).join("") : emptyRow();
      updateCount();
    }

    function rowOf(item) {
      return tbody.querySelector('.eh-row[data-u="' + item.uid + '"]');
    }

    function focusRow(item) {
      const control = rowOf(item) && rowOf(item).querySelector(".eh-time");
      if (control) {
        control.focus();
        control.scrollIntoView({ block: "nearest" });
      }
    }

    // The total is never saved: it is worked out here from the two times.
    function updateTotal(item) {
      const row = rowOf(item);
      const cell = row && row.querySelector(".eh-total");
      if (cell) cell.textContent = totalOf(item.start_time, item.end_time) || "—";
    }

    // Only the chips are redrawn (the "+ Agregar" button stays, the panel hangs from it).
    function refreshPassed(item) {
      const row = rowOf(item);
      const chips = row && row.querySelector(".eh-chips");
      if (chips) chips.innerHTML = passedInner(item);
    }

    // The + adds one row at the end. It is not saved until something is written in it.
    function addRecord() {
      let draft = records.find((item) => item.id === null && !hasText(item) && !item.passed.length);
      if (draft) {
        focusRow(draft);
        return;
      }
      draft = { id: null, uid: ++counter, date: localToday(), start_time: "", end_time: "", passed: [] };
      records.push(draft);
      const empty = tbody.querySelector(".eh-empty-row");
      if (empty) empty.remove();
      tbody.insertAdjacentHTML("beforeend", rowHtml(draft));
      updateCount();
      focusRow(draft);
    }

    // --- autosave --------------------------------------------------------------
    function control(item, field) {
      const row = rowOf(item);
      return row ? row.querySelector('[data-f="' + field + '"]') : null;
    }

    function mark(item, field, message) {
      const element = control(item, field);
      if (!element) return;
      element.classList.toggle("is-invalid", Boolean(message));
      element.title = message || "";
    }

    // Nothing is shown when a save works; a failed one marks the field in red.
    function save(item, field) {
      chain = chain.then(async () => {
        try {
          const value = item[field];
          if (item.id === null) {
            // the record is created with the first field that is written
            const data = await post(config.createUrl, { field, value });
            item.id = data.id;
            if (field !== "date" && data.date) {
              item.date = data.date; // the day the server took as today
              const input = control(item, "date");
              if (input && document.activeElement !== input) input.value = item.date;
            }
          } else {
            await post(config.updateUrl(item.id), { field, value });
          }
          mark(item, field, "");
        } catch (error) {
          mark(item, field, error instanceof TypeError ? "Error de red: no se guardó." : error.message);
        }
      });
    }

    function recordOf(element) {
      const row = element.closest(".eh-row");
      return row ? records.find((item) => item.uid === Number(row.dataset.u)) : null;
    }

    function cancel(item, field) {
      const key = item.uid + ":" + field;
      clearTimeout(timers.get(key));
      timers.delete(key);
    }

    function schedule(item, field, delay) {
      cancel(item, field);
      timers.set(item.uid + ":" + field, setTimeout(() => {
        timers.delete(item.uid + ":" + field);
        save(item, field);
      }, delay));
    }

    if (editable) {
      // --- the panel to choose the passed cases (one for the whole table) -----------
      const panel = document.createElement("div");
      panel.className = "eh-panel";
      panel.hidden = true;
      panel.setAttribute("role", "dialog");
      panel.setAttribute("aria-label", "Casos pasados");
      panel.innerHTML =
        '<input type="search" class="eh-panel-search" placeholder="Buscar caso…" aria-label="Buscar caso" autocomplete="off">' +
        '<div class="eh-panel-list"></div>' +
        '<p class="eh-panel-empty" hidden></p>' +
        '<p class="eh-panel-error" role="alert" hidden></p>';
      document.body.appendChild(panel);
      const panelSearch = panel.querySelector(".eh-panel-search");
      const panelList = panel.querySelector(".eh-panel-list");
      const panelEmpty = panel.querySelector(".eh-panel-empty");
      const panelErrorEl = panel.querySelector(".eh-panel-error");
      let panelItem = null;
      let panelTrigger = null;

      function panelError(message) {
        panelErrorEl.textContent = message || "";
        panelErrorEl.hidden = !message;
      }

      // The cases the record can choose: the passed ones that no other record has taken.
      function renderPanelList() {
        const item = panelItem;
        if (!item) return;
        const taken = new Set();
        records.forEach((other) => {
          if (other !== item) other.passed.forEach((number) => taken.add(number));
        });
        const list = (options.cases || []).filter(
          (option) => !taken.has(option.number) || item.passed.includes(option.number)
        );
        item.passed.forEach((number) => {
          if (!caseNames.has(number)) list.unshift({ number, name: "" }); // no longer passed, still chosen
        });
        const query = panelSearch.value.trim().toLowerCase();
        const shown = query
          ? list.filter((option) => (option.number + " " + option.name).toLowerCase().includes(query))
          : list;
        panelList.innerHTML = shown
          .map((option) => {
            const title = option.name ? option.number + " · " + option.name : option.number;
            return (
              '<label class="eh-opt" title="' + esc(title) + '">' +
              '<input type="checkbox" value="' + esc(option.number) + '"' + (item.passed.includes(option.number) ? " checked" : "") + ">" +
              '<span class="eh-opt-no">' + esc(option.number) + "</span>" +
              '<span class="eh-opt-name">' + esc(option.name) + "</span></label>"
            );
          })
          .join("");
        panelEmpty.hidden = shown.length > 0;
        panelEmpty.textContent = list.length ? "Sin resultados." : "No hay casos pasados disponibles.";
        place();
      }

      function place() {
        if (panel.hidden || !panelTrigger) return;
        const rect = panelTrigger.getBoundingClientRect();
        const width = Math.min(300, window.innerWidth - 16);
        panel.style.width = width + "px";
        panel.style.left = Math.min(Math.max(8, rect.left), window.innerWidth - width - 8) + "px";
        const height = panel.offsetHeight;
        let top = rect.bottom + 4;
        if (top + height > window.innerHeight - 8 && rect.top - height - 4 > 8) top = rect.top - height - 4;
        panel.style.top = Math.max(8, top) + "px";
      }

      function openPanel(item, trigger) {
        if (panelTrigger) panelTrigger.setAttribute("aria-expanded", "false");
        panelItem = item;
        panelTrigger = trigger;
        trigger.setAttribute("aria-expanded", "true");
        panelSearch.value = "";
        panelError("");
        panel.hidden = false;
        renderPanelList();
        panelSearch.focus();
      }

      function closePanel(returnFocus) {
        if (panel.hidden) return;
        panel.hidden = true;
        if (panelTrigger) {
          panelTrigger.setAttribute("aria-expanded", "false");
          if (returnFocus) panelTrigger.focus();
        }
        panelItem = null;
        panelTrigger = null;
      }

      // Choose (on) or take out (off) a case. The page answers at once; if the server
      // refuses, the change is undone and the panel says why.
      function togglePassed(item, number, on) {
        if (on === item.passed.includes(number)) return;
        item.passed = on ? [...item.passed, number] : item.passed.filter((value) => value !== number);
        refreshPassed(item);

        chain = chain.then(async () => {
          try {
            if (item.id === null) {
              const data = await post(config.createUrl, { field: "date", value: item.date });
              item.id = data.id; // the record is created with the first case chosen
            }
            await post(config.passedUrl(on ? "add" : "remove", item.id), { number });
          } catch (error) {
            item.passed = on ? item.passed.filter((value) => value !== number) : [...item.passed, number];
            refreshPassed(item);
            if (panelItem === item) {
              renderPanelList();
              panelError(error instanceof TypeError ? "Error de red: no se guardó." : error.message);
            }
          }
        });
      }

      panelSearch.addEventListener("input", renderPanelList);
      panelList.addEventListener("change", (event) => {
        const box = event.target.closest('input[type="checkbox"]');
        if (!box || !panelItem) return;
        panelError("");
        togglePassed(panelItem, box.value, box.checked);
      });
      document.addEventListener("mousedown", (event) => {
        if (panel.hidden) return;
        if (panel.contains(event.target) || (panelTrigger && panelTrigger.contains(event.target))) return;
        closePanel(false);
      });
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !panel.hidden) closePanel(true);
      });
      window.addEventListener("resize", place);
      window.addEventListener("scroll", place, true);

      tbody.addEventListener("click", (event) => {
        const remove = event.target.closest(".eh-chip-x");
        if (remove) {
          const item = recordOf(remove);
          if (item) {
            togglePassed(item, remove.dataset.no, false);
            if (panelItem === item) renderPanelList();
          }
          return;
        }
        const pick = event.target.closest(".eh-pick");
        if (pick) {
          const item = recordOf(pick);
          if (!item) return;
          if (panelItem === item && !panel.hidden) closePanel(false);
          else openPanel(item, pick);
        }
      });

      // --- dates and times ------------------------------------------------------
      tbody.addEventListener("input", (event) => {
        const element = event.target.closest("[data-f]");
        const item = element && recordOf(element);
        if (!item) return;
        const field = element.dataset.f;

        if (field === "date") {
          if (!element.value) return; // a date still being typed
          item.date = element.value;
          schedule(item, field, SAVE_DELAY);
          return;
        }

        // a time: only a complete, valid hour (or an empty one) is saved
        element.value = maskTime(element.value);
        item[field] = element.value;
        mark(item, field, ""); // no error while the person is still typing
        updateTotal(item);
        if (element.value === "" || TIME_OK.test(element.value)) schedule(item, field, SAVE_DELAY);
        else cancel(item, field);
      });

      tbody.addEventListener("focusout", (event) => {
        const element = event.target.closest && event.target.closest("[data-f]");
        const item = element && recordOf(element);
        if (!item) return;
        const field = element.dataset.f;

        if (field === "date") {
          if (!element.value) {
            element.value = item.date; // the date cannot stay empty
            return;
          }
        } else {
          const fixed = normalizeTime(element.value);
          if (fixed !== element.value) {
            element.value = fixed;
            item[field] = fixed;
            updateTotal(item);
            if (TIME_OK.test(fixed)) schedule(item, field, 0);
          }
          if (fixed !== "" && !TIME_OK.test(fixed)) {
            cancel(item, field);
            mark(item, field, TIME_FORMAT_ERROR); // not saved: it is not an hour
            return;
          }
        }

        const key = item.uid + ":" + field;
        if (!timers.has(key)) return;
        cancel(item, field);
        save(item, field);
      });

      root.querySelector(".eh-add").addEventListener("click", addRecord);
    }

    render();
  }

  function auto() {
    const root = document.getElementById("eh-root");
    const data = document.getElementById("execution-history-data");
    if (!root || !data) return;
    const parsed = JSON.parse(data.textContent);
    const template = root.dataset.updateUrl || "";
    const addTemplate = root.dataset.passedAddUrl || "";
    const removeTemplate = root.dataset.passedRemoveUrl || "";
    mount(root, {
      records: parsed.records,
      options: parsed.options,
      editable: root.hasAttribute("data-editable"),
      createUrl: root.dataset.createUrl,
      updateUrl: (id) => template.replace("/execution-history/0/update/", "/execution-history/" + id + "/update/"),
      passedUrl: (action, id) =>
        (action === "add" ? addTemplate : removeTemplate).replace("/execution-history/0/", "/execution-history/" + id + "/"),
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", auto);
  else auto();
})();