/* Alerts explorer: search, filters, sorting and pagination through /api/alerts.
 * The page is fully usable without JavaScript (plain form + links); this script
 * only makes it faster and adds loading, empty and error states. */
(function () {
  "use strict";

  var form, body, count, pager, loading, errorBox, results, api;
  var classLabels = {};
  var detailBase = "/alerts/";
  var lastQuery = null;
  var timer = null;
  var pending = null;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function params(page) {
    var p = new URLSearchParams();
    new FormData(form).forEach(function (v, k) {
      v = String(v).trim();
      if (!v) return;
      if (k === "sort" && v === "priority") return;
      if (k === "dir" && v === "asc") return;
      p.set(k, v);
    });
    if (page && page > 1) p.set("page", page);
    return p;
  }

  function setState(state) {
    loading.hidden = state !== "loading";
    errorBox.hidden = state !== "error";
    results.setAttribute("aria-busy", state === "loading" ? "true" : "false");
    results.classList.toggle("is-loading", state === "loading");
  }

  function renderRows(data) {
    body.textContent = "";
    if (!data.rows.length) {
      var tr = el("tr", "empty-row");
      var td = el("td");
      td.colSpan = 5;
      td.appendChild(el("div", "state state-empty", "لا توجد سجلات تطابق هذه التصفية. جرّب مسح البحث أو تغيير الفلاتر."));
      tr.appendChild(td);
      body.appendChild(tr);
      return;
    }
    data.rows.forEach(function (r) {
      var tr = el("tr");
      var id = el("td", "nowrap");
      var a = el("a", "", r.record_id);
      a.href = detailBase + encodeURIComponent(r.record_id);
      id.appendChild(a);
      // Display only: Arabic name first, the API's original class code beside it.
      var cls = el("td");
      var name = el("span", "cls", (classLabels[r.predicted_class] || r.predicted_class) + " ");
      var code = el("bdi", "code", "(" + r.predicted_class + ")");
      code.dir = "ltr";
      name.appendChild(code);
      cls.appendChild(name);
      var cl = el("td", "", r.cluster + " (" + r.verdict_label + ")");
      var pr = el("td");
      pr.appendChild(el("span", "pill p-" + r.priority, r.priority_label));
      var log = el("td", "log-cell", r.event_text_masked); log.dir = "ltr";
      [id, cls, cl, pr, log].forEach(function (c) { tr.appendChild(c); });
      body.appendChild(tr);
    });
  }

  function renderPager(data) {
    pager.textContent = "";
    function link(page, text) {
      var a = el("a", "", text);
      a.href = "?" + params(page).toString();
      a.dataset.page = page;
      return a;
    }
    if (data.page > 1) pager.appendChild(link(1, "الأولى"));
    if (data.page > 1) pager.appendChild(link(data.page - 1, "السابقة"));
    pager.appendChild(el("span", "", "صفحة " + data.page + " من " + data.pages));
    if (data.page < data.pages) pager.appendChild(link(data.page + 1, "التالية"));
    if (data.page < data.pages) pager.appendChild(link(data.pages, "الأخيرة"));
  }

  function renderSortHeaders(data) {
    document.querySelectorAll(".sort-link").forEach(function (a) {
      var th = a.parentNode;
      var on = a.dataset.sort === data.sort;
      th.setAttribute("aria-sort", on ? (data.dir === "asc" ? "ascending" : "descending") : "none");
    });
  }

  function load(page) {
    var p = params(page);
    var query = p.toString();
    if (pending) pending.abort();
    pending = new AbortController();
    setState("loading");
    lastQuery = page;
    fetch(api + "?" + query, { signal: pending.signal, headers: { Accept: "application/json" } })
      .then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(function (data) {
        renderRows(data);
        renderPager(data);
        renderSortHeaders(data);
        var f = data.filters;
        var filtered = !!(f.q || f.priority || f["class"] || f.cluster);
        count.textContent = filtered
          ? "السجلات المطابقة: " + data.total + " من " + data.all + " سجل تطوير محلل"
          : data.total + " سجل تطوير محلل";
        history.replaceState(null, "", "?" + query);
        setState("ready");
      })
      .catch(function (err) {
        if (err.name === "AbortError") return;
        setState("error");
      });
  }

  document.addEventListener("DOMContentLoaded", function () {
    form = document.getElementById("alerts-form");
    if (!form || !window.fetch || !window.URLSearchParams) return;
    api = form.dataset.api;
    try {
      classLabels = JSON.parse(document.getElementById("class-labels").textContent);
    } catch (e) {
      classLabels = {};
    }
    body = document.getElementById("alerts-body");
    count = document.getElementById("alerts-count");
    pager = document.getElementById("alerts-pager");
    loading = document.getElementById("alerts-loading");
    errorBox = document.getElementById("alerts-error");
    results = document.getElementById("alerts-results");

    form.addEventListener("submit", function (e) { e.preventDefault(); load(1); });
    form.querySelectorAll("select").forEach(function (s) {
      s.addEventListener("change", function () { load(1); });
    });
    form.querySelector('input[name="q"]').addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () { load(1); }, 300);
    });
    document.getElementById("alerts-reset").addEventListener("click", function (e) {
      e.preventDefault();
      form.reset();
      form.querySelectorAll("select").forEach(function (s) { s.selectedIndex = 0; });
      form.querySelector('input[name="q"]').value = "";
      load(1);
    });
    document.getElementById("alerts-retry").addEventListener("click", function () { load(lastQuery || 1); });
    pager.addEventListener("click", function (e) {
      var a = e.target.closest("a[data-page]");
      if (!a) return;
      e.preventDefault();
      load(Number(a.dataset.page));
      results.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    document.querySelectorAll(".sort-link").forEach(function (a) {
      a.addEventListener("click", function (e) {
        e.preventDefault();
        var sortSel = form.querySelector('select[name="sort"]');
        var dirSel = form.querySelector('select[name="dir"]');
        if (sortSel.value === a.dataset.sort) {
          dirSel.value = dirSel.value === "asc" ? "desc" : "asc";
        } else {
          sortSel.value = a.dataset.sort;
          dirSel.value = "asc";
        }
        load(1);
      });
    });
  });
})();
