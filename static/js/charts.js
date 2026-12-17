/* Local, dependency-free charts and page interactions for the SOC dashboard.
 * Data comes from <script type="application/json"> blocks rendered by Flask
 * from frozen report files. Nothing is fetched from the internet. */
(function () {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var tooltip = null;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function svg(tag, attrs) {
    var node = document.createElementNS(SVG_NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    return node;
  }

  /* ---------- tooltip ---------- */
  function showTip(evt, title, body) {
    if (!tooltip) return;
    tooltip.textContent = "";
    tooltip.appendChild(el("strong", "", title));
    if (body) tooltip.appendChild(el("span", "", body));
    tooltip.hidden = false;
    var x, y;
    if (evt && evt.clientX !== undefined && evt.type.indexOf("mouse") === 0) {
      x = evt.clientX; y = evt.clientY;
    } else {
      var r = evt.currentTarget.getBoundingClientRect();
      x = r.left + r.width / 2; y = r.top;
    }
    var w = tooltip.offsetWidth, h = tooltip.offsetHeight;
    var left = Math.min(Math.max(8, x - w / 2), window.innerWidth - w - 8);
    var top = y - h - 12;
    if (top < 8) top = y + 16;
    tooltip.style.left = left + "px";
    tooltip.style.top = top + "px";
  }

  function hideTip() { if (tooltip) tooltip.hidden = true; }

  function bindTip(node, title, body) {
    node.addEventListener("mousemove", function (e) { showTip(e, title, body); });
    node.addEventListener("mouseleave", hideTip);
    node.addEventListener("focus", function (e) { showTip(e, title, body); });
    node.addEventListener("blur", hideTip);
  }

  function linkFor(template, key) {
    return template ? template.replace("{key}", encodeURIComponent(key)) : null;
  }

  function tipBody(item) {
    return (item.tag ? item.tag + " · " : "") + (item.display !== undefined ? item.display : item.value);
  }

  /* ---------- horizontal bars (HTML, RTL-friendly) ---------- */
  function barChart(host, items, href) {
    var max = Math.max.apply(null, items.map(function (d) { return d.value; })) || 1;
    var list = el("div", "bars");
    items.forEach(function (d) {
      var url = linkFor(href, d.key);
      var row = el(url ? "a" : "div", "bar-row" + (d.tone ? " tone-" + d.tone : ""));
      if (url) { row.href = url; } else { row.tabIndex = 0; }
      row.dataset.tone = d.tone || "";
      var full = d.code ? d.label + " (" + d.code + ")" : d.label;
      row.setAttribute("aria-label", full + ": " + tipBody(d));
      var label = el("span", "bar-label", d.label);
      if (d.ltr) label.dir = "ltr";
      if (d.code) {
        // Arabic name first, the original code isolated beside it.
        label.appendChild(document.createTextNode(" "));
        var code = el("bdi", "code", "(" + d.code + ")");
        code.dir = "ltr";
        label.appendChild(code);
        label.title = full;
      }
      var track = el("span", "bar-track");
      var fill = el("span", "bar-fill");
      fill.style.width = Math.max(1.5, (d.value / max) * 100) + "%";
      track.appendChild(fill);
      row.appendChild(label);
      row.appendChild(track);
      row.appendChild(el("span", "bar-value", d.display !== undefined ? d.display : d.value));
      bindTip(row, full, tipBody(d) + (url ? " · اضغط للتصفية" : ""));
      list.appendChild(row);
    });
    host.appendChild(list);
  }

  /* ---------- donut (SVG) ---------- */
  function donutChart(host, items, href) {
    var total = items.reduce(function (s, d) { return s + d.value; }, 0);
    var wrap = el("div", "donut-wrap");
    var size = 180, r = 66, stroke = 26, c = 2 * Math.PI * r, gap = 2;
    var root = svg("svg", { viewBox: "0 0 " + size + " " + size, class: "donut", "aria-hidden": "true" });
    var offset = 0;
    items.forEach(function (d) {
      if (!d.value) return;
      var len = (d.value / total) * c;
      var seg = svg("circle", {
        cx: size / 2, cy: size / 2, r: r, fill: "none", "stroke-width": stroke,
        class: "donut-seg tone-" + d.tone,
        "stroke-dasharray": Math.max(0, len - gap) + " " + (c - Math.max(0, len - gap)),
        "stroke-dashoffset": String(-offset),
        transform: "rotate(-90 " + size / 2 + " " + size / 2 + ")"
      });
      var url = linkFor(href, d.key);
      bindTip(seg, d.label, tipBody(d));
      if (url) {
        seg.style.cursor = "pointer";
        seg.addEventListener("click", function () { window.location.href = url; });
      }
      root.appendChild(seg);
      offset += len;
    });
    var t1 = svg("text", { x: size / 2, y: size / 2 - 2, "text-anchor": "middle", class: "donut-total" });
    t1.textContent = String(total);
    var t2 = svg("text", { x: size / 2, y: size / 2 + 20, "text-anchor": "middle", class: "donut-sub" });
    t2.textContent = "سجل تطوير";
    root.appendChild(t1); root.appendChild(t2);
    wrap.appendChild(root);

    var legend = el("ul", "legend");
    items.forEach(function (d) {
      var li = el("li");
      var url = linkFor(href, d.key);
      var a = el(url ? "a" : "span", "legend-item");
      if (url) a.href = url;
      a.appendChild(el("span", "swatch tone-" + d.tone));
      a.appendChild(el("span", "legend-label", d.label));
      a.appendChild(el("span", "legend-value", d.display));
      li.appendChild(a);
      legend.appendChild(li);
    });
    wrap.appendChild(legend);
    host.appendChild(wrap);
  }

  /* ---------- vertical columns (SVG), e.g. silhouette by K ---------- */
  function columnChart(host, items) {
    var W = 420, H = 220, padB = 28, padT = 26, padX = 12;
    var max = Math.max.apply(null, items.map(function (d) { return d.value; })) * 1.1 || 1;
    var root = svg("svg", { viewBox: "0 0 " + W + " " + H, class: "columns", role: "presentation" });
    var slot = (W - padX * 2) / items.length;
    var bw = Math.min(40, slot * 0.6);
    var base = H - padB;
    root.appendChild(svg("line", { x1: padX, x2: W - padX, y1: base, y2: base, class: "axis" }));
    items.forEach(function (d, i) {
      var h = (d.value / max) * (base - padT);
      var x = padX + slot * i + (slot - bw) / 2;
      var g = svg("g", { class: "col" + (d.tone ? " tone-" + d.tone : ""), tabindex: "0" });
      g.appendChild(svg("rect", { x: x - 4, y: padT - 10, width: bw + 8, height: base - padT + 10, class: "hit" }));
      g.appendChild(svg("rect", { x: x, y: base - h, width: bw, height: h, rx: 4, class: "col-bar" }));
      var lbl = svg("text", { x: x + bw / 2, y: base + 18, "text-anchor": "middle", class: "col-label" });
      lbl.textContent = d.label;
      g.appendChild(lbl);
      if (d.tone === "selected") {
        var v = svg("text", { x: x + bw / 2, y: base - h - 8, "text-anchor": "middle", class: "col-value" });
        v.textContent = d.display;
        g.appendChild(v);
      }
      bindTip(g, d.label, "معامل التماسك والانفصال (Silhouette) = " + d.display + (d.tone === "selected" ? " · القيمة المختارة" : ""));
      root.appendChild(g);
    });
    host.appendChild(root);
  }

  var KINDS = { bar: barChart, donut: donutChart, columns: columnChart };

  function renderCharts() {
    document.querySelectorAll(".chart[data-chart]").forEach(function (host) {
      try {
        var src = document.getElementById(host.dataset.src);
        var items = JSON.parse(src.textContent);
        host.textContent = "";
        if (!items.length) {
          host.appendChild(el("p", "state state-empty", "لا توجد بيانات لعرضها."));
          return;
        }
        KINDS[host.dataset.chart](host, items, host.dataset.href);
        host.classList.add("ready");
      } catch (err) {
        host.textContent = "";
        host.appendChild(el("p", "state state-error", "تعذّر رسم المخطط. البيانات متاحة في الجدول أدناه."));
        var details = host.parentNode.querySelector("details");
        if (details) details.open = true;
      }
    });
  }

  /* ---------- segmented filter that dims bars by tone ---------- */
  function bindChartFilters() {
    document.querySelectorAll("[data-filter-chart]").forEach(function (group) {
      var target = document.querySelector('[data-src="' + group.dataset.filterChart + '"]');
      group.querySelectorAll("button").forEach(function (btn) {
        btn.addEventListener("click", function () {
          group.querySelectorAll("button").forEach(function (b) {
            b.classList.toggle("active", b === btn);
            b.setAttribute("aria-pressed", b === btn ? "true" : "false");
          });
          var tone = btn.dataset.tone;
          target.querySelectorAll(".bar-row").forEach(function (row) {
            row.classList.toggle("dimmed", !!tone && row.dataset.tone !== tone);
          });
        });
      });
    });
  }

  /* ---------- interactive confusion matrix ---------- */
  function bindConfusion() {
    var table = document.getElementById("confusion");
    if (!table) return;
    var readout = document.getElementById("cm-readout");
    var cells = table.querySelectorAll("td.cm-cell");

    function clear() {
      table.querySelectorAll(".hl").forEach(function (n) { n.classList.remove("hl"); });
    }
    function focusCell(td) {
      clear();
      var r = td.dataset.row, c = td.dataset.col;
      table.querySelectorAll('td[data-row="' + r + '"], th.cm-col[data-col="' + c + '"], td[data-col="' + c + '"]')
        .forEach(function (n) { n.classList.add("hl"); });
      td.parentNode.querySelector("th").classList.add("hl");
      var same = td.dataset.actual === td.dataset.predicted;
      readout.textContent = same
        ? td.dataset.n + " من " + td.dataset.total + " سجل " + td.dataset.actual + " صُنّفت صحيحًا (" + td.dataset.pct + ")"
        : td.dataset.n + " من " + td.dataset.total + " سجل " + td.dataset.actual + " صُنّفت " + td.dataset.predicted + " (" + td.dataset.pct + ")";
    }
    cells.forEach(function (td) {
      td.addEventListener("mouseenter", function () { focusCell(td); });
      td.addEventListener("focus", function () { focusCell(td); });
    });
    table.addEventListener("mouseleave", clear);

    document.querySelectorAll("[data-cm-mode]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var mode = btn.dataset.cmMode;
        document.querySelectorAll("[data-cm-mode]").forEach(function (b) {
          b.classList.toggle("active", b === btn);
          b.setAttribute("aria-pressed", b === btn ? "true" : "false");
        });
        cells.forEach(function (td) { td.textContent = mode === "pct" ? td.dataset.pct : td.dataset.n; });
      });
    });
  }

  /* ---------- mobile menu ---------- */
  function bindMenu() {
    var btn = document.querySelector(".menu-toggle");
    var sidebar = document.getElementById("sidebar");
    if (!btn || !sidebar) return;
    btn.addEventListener("click", function () {
      var open = sidebar.classList.toggle("open");
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    tooltip = document.getElementById("chart-tooltip");
    document.documentElement.classList.add("js");
    renderCharts();
    bindChartFilters();
    bindConfusion();
    bindMenu();
    window.addEventListener("scroll", hideTip, { passive: true });
  });
})();
