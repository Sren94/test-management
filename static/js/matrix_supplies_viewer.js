(function () {
  "use strict";

  // [key, header, max length, editable]
  var FIELDS = [
    ["op", "OP", 250, false],
    ["os", "OS", 250, false],
    ["curp", "CURP", 100, true],
    ["dn", "DN", 100, true],
    ["iccid", "ICCID", 100, true],
    ["imei", "IMEI", 100, true],
    ["sku", "SKU", 100, true],
    ["rfc", "RFC", 100, true]
  ];
  var SEARCH_FIELDS = ["dn", "iccid"]; // the search looks only here and in the case number
  var TITLES = { op: "Oferta primaria", os: "Oferta secundaria" };
  var MAX_AREA = 140; // px: a taller value scrolls inside its box
  var SAVE_DELAY = 300; // ms after the last key

  function norm(v) { return String(v == null ? "" : v).trim().replace(/\.0+$/, ""); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function csrf() {
    var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }
  function post(url, data) {
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrf(), "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(data).toString()
    }).then(function (r) {
      return r.json().catch(function () { return { error: "Respuesta inválida." }; });
    });
  }

  // The box grows with its text up to MAX_AREA; after that it scrolls.
  function autosize(area) {
    area.style.height = "auto";
    area.style.height = Math.min(area.scrollHeight + 2, MAX_AREA) + "px";
  }

  // True when the whole value, or one of the values inside it, is exactly the query.
  function sameValue(value, q) {
    var text = norm(value).toLowerCase();
    if (!text) return false;
    if (text === q) return true;
    return text.split(/[\s,;|]+/).some(function (part) { return part === q; });
  }

  function mount(root, cfg) {
    var editable = !!cfg.editable;
    var cases = cfg.cases || [];
    var byId = {}, byNumber = {};
    cases.forEach(function (c) { byId[c.id] = c; byNumber[norm(c.number)] = c.id; });

    function emptyVals() {
      var vals = {};
      FIELDS.forEach(function (f) { vals[f[0]] = ""; });
      return vals;
    }

    // Supplies saved in the database: one group = one supply, linked to several cases.
    var groups = (cfg.groups || []).map(function (g) {
      var vals = emptyVals();
      FIELDS.forEach(function (f) { vals[f[0]] = g[f[0]] || ""; });
      return { ids: g.ids.slice(), case_ids: g.case_ids.slice(), vals: vals };
    });

    // Preview of an import: rows of the Excel (ids = case numbers) or one row per case.
    var merged = {};
    (cfg.rows || []).forEach(function (r) {
      var vals = emptyVals();
      var src = r.values || r;
      FIELDS.forEach(function (f) { vals[f[0]] = src[f[0]] || ""; });
      var cids = [];
      if (r.ids) cids = r.ids.map(function (n) { return byNumber[norm(n)]; }).filter(Boolean);
      else if (r.case_id) cids = [r.case_id];
      var key = JSON.stringify(vals);
      var g = merged[key];
      if (!g) {
        g = { ids: [], case_ids: [], vals: vals };
        merged[key] = g;
        groups.push(g);
      }
      cids.forEach(function (id) { if (g.case_ids.indexOf(id) === -1) g.case_ids.push(id); });
    });

    var query = "";
    var chain = Promise.resolve();
    var timers = new Map();

    root.innerHTML =
      '<div class="sv-bar">' +
        '<input type="search" class="sv-search" placeholder="Buscar por DN, ICCID o número de caso">' +
        '<span class="sv-count"></span>' +
      '</div>' +
      '<div class="sv-wrap"><table class="sv-table"><thead><tr>' +
        '<th class="c-cases">Casos</th>' +
        FIELDS.map(function (f) {
          var title = TITLES[f[0]] ? ' title="' + TITLES[f[0]] + '"' : "";
          return '<th class="c-' + f[0] + '"' + title + '>' + f[1] + '</th>';
        }).join("") +
      '</tr></thead><tbody></tbody></table></div>';

    var tbody = root.querySelector("tbody");
    var count = root.querySelector(".sv-count");
    var columns = FIELDS.length + 1;

    // Exact search: the whole DN, the whole ICCID or the case number (with or without "#").
    function matches(g) {
      if (!query) return true;
      var q = query.toLowerCase().replace(/^#/, "").trim();
      if (!q) return true;
      var inValues = SEARCH_FIELDS.some(function (key) { return sameValue(g.vals[key], q); });
      if (inValues) return true;
      return g.case_ids.some(function (id) {
        return byId[id] && norm(byId[id].number).toLowerCase() === q;
      });
    }

    function chips(g) {
      return g.case_ids.map(function (id) {
        var c = byId[id] || { number: id };
        return '<span class="sv-chip" title="' + esc(c.name || "") + '">#' + esc(c.number) + '</span>';
      }).join("");
    }

    function cell(f, v) {
      if (editable && f[3]) {
        // the first line break after <textarea> is dropped by the browser, so one is added
        return '<td><textarea class="st-input st-area" data-f="' + f[0] + '" maxlength="' + f[2] +
          '" rows="1" autocomplete="off" spellcheck="false">\n' + esc(v) + '</textarea></td>';
      }
      return '<td class="sv-ro"><div class="sv-box">' + esc(v) + '</div></td>';
    }

    function render() {
      var shown = 0, linked = 0;
      var html = groups.map(function (g, i) {
        linked += g.case_ids.length;
        if (!matches(g)) return "";
        shown++;
        return '<tr data-i="' + i + '"><td class="c-cases"><div class="sv-chips">' + chips(g) + '</div></td>' +
          FIELDS.map(function (f) { return cell(f, g.vals[f[0]]); }).join("") +
          '</tr>';
      }).join("");
      tbody.innerHTML = html || '<tr><td colspan="' + columns + '" class="sv-empty">Sin insumos.</td></tr>';
      tbody.querySelectorAll("textarea").forEach(autosize);
      count.textContent = shown + " insumo" + (shown === 1 ? "" : "s") +
        " · " + linked + " vínculo" + (linked === 1 ? "" : "s") + " con casos";
    }

    // Nothing is shown when a save works; a failed one marks the cell in red.
    function save(g, field, value, area) {
      if (!g.ids.length) return;
      chain = chain.then(function () {
        return post(cfg.updateUrl, { ids: g.ids.join(","), field: field, value: value });
      }).then(function (r) {
        area.classList.toggle("is-invalid", !r.ok);
        area.title = r.ok ? "" : (r.error || "No se pudo guardar.");
      }).catch(function () {
        area.classList.add("is-invalid");
        area.title = "Error de red: no se guardó.";
      });
    }

    function groupOf(el) {
      var tr = el.closest("tr[data-i]");
      return tr ? groups[+tr.dataset.i] : null;
    }

    if (editable) {
      tbody.addEventListener("input", function (e) {
        var area = e.target.closest("textarea[data-f]");
        if (!area) return;
        autosize(area);
        var g = groupOf(area);
        var field = area.dataset.f;
        g.vals[field] = area.value;
        clearTimeout(timers.get(area));
        timers.set(area, setTimeout(function () {
          timers.delete(area);
          save(g, field, area.value, area);
        }, SAVE_DELAY));
      });

      tbody.addEventListener("focusout", function (e) {
        var area = e.target.closest && e.target.closest("textarea[data-f]");
        if (!area || !timers.has(area)) return;
        clearTimeout(timers.get(area));
        timers.delete(area);
        save(groupOf(area), area.dataset.f, area.value, area);
      });
    }

    root.querySelector(".sv-search").addEventListener("input", function (e) {
      query = e.target.value.trim();
      render();
    });

    window.addEventListener("resize", function () {
      tbody.querySelectorAll("textarea").forEach(autosize);
    });

    render();
  }

  function auto() {
    var root = document.getElementById("st-root");
    var data = document.getElementById("supplies-data");
    if (!root || !data) return;
    var d = JSON.parse(data.textContent);
    mount(root, {
      groups: d.groups,
      cases: d.cases,
      editable: root.hasAttribute("data-editable"),
      updateUrl: root.dataset.updateUrl
    });
  }

  window.SuppliesViewer = { mount: mount };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", auto);
  else auto();
})();