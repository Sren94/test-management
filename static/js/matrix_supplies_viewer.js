(function () {
  "use strict";

  // [key, header, max length, editable]
  var FIELDS = [
    ["curp", "CURP", 100, true],
    ["dn", "DN", 100, true],
    ["iccid", "ICCID", 100, true],
    ["imei", "IMEI", 100, true],
    ["sku", "SKU", 100, true],
    ["rfc", "RFC", 100, true],
    ["op", "OP", 250, false],
    ["os", "OS", 250, false]
  ];
  var TITLES = { op: "Oferta primaria", os: "Oferta secundaria" };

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
        '<input type="search" class="sv-search" placeholder="Buscar por valor o # de caso">' +
        '<span class="sv-count"></span>' +
      '</div>' +
      '<div class="sv-wrap"><table class="sv-table"><thead><tr>' +
        '<th class="c-cases">Casos</th>' +
        FIELDS.map(function (f) {
          var title = TITLES[f[0]] ? ' title="' + TITLES[f[0]] + '"' : "";
          return '<th class="c-' + f[0] + '"' + title + '>' + f[1] + '</th>';
        }).join("") +
        (editable ? '<th class="sv-actions"></th>' : "") +
      '</tr></thead><tbody></tbody></table></div>';

    var tbody = root.querySelector("tbody");
    var count = root.querySelector(".sv-count");
    var columns = FIELDS.length + 1 + (editable ? 1 : 0);

    function matches(g) {
      if (!query) return true;
      var q = query.toLowerCase();
      var inVals = FIELDS.some(function (f) { return g.vals[f[0]].toLowerCase().indexOf(q) !== -1; });
      var num = q.replace(/^#/, "");
      var inCases = g.case_ids.some(function (id) {
        return byId[id] && norm(byId[id].number).toLowerCase() === num;
      });
      return inVals || inCases;
    }

    function chips(g) {
      return g.case_ids.map(function (id) {
        var c = byId[id] || { number: id };
        return '<span class="sv-chip" title="' + esc(c.name || "") + '">#' + esc(c.number) + '</span>';
      }).join("");
    }

    function cell(f, v) {
      if (editable && f[3]) {
        return '<td><input class="st-input" data-f="' + f[0] + '" maxlength="' + f[2] +
          '" value="' + esc(v) + '" autocomplete="off" title="' + esc(v) + '"></td>';
      }
      return '<td class="sv-ro">' + esc(v) + '</td>';
    }

    function render() {
      var shown = 0, linked = 0;
      var html = groups.map(function (g, i) {
        linked += g.case_ids.length;
        if (!matches(g)) return "";
        shown++;
        return '<tr data-i="' + i + '"><td class="c-cases"><div class="sv-chips">' + chips(g) + '</div></td>' +
          FIELDS.map(function (f) { return cell(f, g.vals[f[0]]); }).join("") +
          (editable ? '<td class="sv-actions"><span class="st-state"></span></td>' : "") +
          '</tr>';
      }).join("");
      tbody.innerHTML = html || '<tr><td colspan="' + columns + '" class="sv-empty">Sin insumos.</td></tr>';
      count.textContent = shown + " insumo" + (shown === 1 ? "" : "s") +
        " · " + linked + " vínculo" + (linked === 1 ? "" : "s") + " con casos";
    }

    function setState(el, text, isError) {
      if (!el) return;
      el.textContent = text;
      el.classList.toggle("is-error", !!isError);
    }

    function save(g, field, value, el) {
      if (!g.ids.length) return;
      setState(el, "Guardando…");
      chain = chain.then(function () {
        return post(cfg.updateUrl, { ids: g.ids.join(","), field: field, value: value });
      }).then(function (r) {
        setState(el, r.ok ? "Guardado ✓" : (r.error || "Error"), !r.ok);
      }).catch(function () { setState(el, "Error de red", true); });
    }

    function rowOf(el) {
      var tr = el.closest("tr[data-i]");
      return tr ? { tr: tr, g: groups[+tr.dataset.i] } : null;
    }

    if (editable) {
      tbody.addEventListener("input", function (e) {
        var input = e.target.closest("input[data-f]");
        if (!input) return;
        var r = rowOf(input);
        var field = input.dataset.f;
        r.g.vals[field] = input.value;
        input.title = input.value;
        var state = r.tr.querySelector(".st-state");
        clearTimeout(timers.get(input));
        timers.set(input, setTimeout(function () {
          timers.delete(input);
          save(r.g, field, input.value, state);
        }, 700));
      });

      tbody.addEventListener("focusout", function (e) {
        var input = e.target.closest && e.target.closest("input[data-f]");
        if (!input || !timers.has(input)) return;
        clearTimeout(timers.get(input));
        timers.delete(input);
        var r = rowOf(input);
        save(r.g, input.dataset.f, input.value, r.tr.querySelector(".st-state"));
      });
    }

    root.querySelector(".sv-search").addEventListener("input", function (e) {
      query = e.target.value.trim();
      render();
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