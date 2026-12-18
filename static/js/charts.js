/* Local, dependency-free charts and page interactions for the SOC dashboard.
 * Data comes from <script type="application/json"> blocks rendered by Flask
 * from frozen report files. Nothing is fetched from the internet. */
(function () {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var tooltip = null;
  var T = {};

  function t(key, vars) {
    var text = T[key] || key;
    Object.keys(vars || {}).forEach(function (k) { text = text.split("{" + k + "}").join(vars[k]); });
    return text;
  }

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
      bindTip(row, full, tipBody(d) + (url ? " · " + t("click_filter") : ""));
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
    t2.textContent = t("records");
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

  /* ---------- vertical columns (SVG): silhouette by K, event timeline ---------- */
  function columnChart(host, items, href) {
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
      var url = linkFor(href, d.key);
      var g = svg("g", { class: "col" + (d.tone ? " tone-" + d.tone : "") + (url ? " link" : ""), tabindex: "0" });
      if (url) {
        g.setAttribute("role", "link");
        g.setAttribute("aria-label", (d.tip || d.label) + ": " + d.display);
        g.addEventListener("click", function () { window.location.href = url; });
        g.addEventListener("keydown", function (e) { if (e.key === "Enter") window.location.href = url; });
      }
      g.appendChild(svg("rect", { x: x - 4, y: padT - 10, width: bw + 8, height: base - padT + 10, class: "hit" }));
      g.appendChild(svg("rect", { x: x, y: base - h, width: bw, height: h, rx: 4, class: "col-bar" }));
      var lbl = svg("text", { x: x + bw / 2, y: base + 18, "text-anchor": "middle", class: "col-label" });
      lbl.textContent = d.label;
      g.appendChild(lbl);
      if (d.tone === "selected" || (d.tip && items.length <= 14)) {
        var v = svg("text", { x: x + bw / 2, y: base - h - 8, "text-anchor": "middle", class: "col-value" });
        v.textContent = d.tip ? String(d.value) : d.display;
        g.appendChild(v);
      }
      if (d.tip) {
        bindTip(g, d.tip, d.display + (url ? " · " + t("click_filter") : ""));
      } else {
        bindTip(g, d.label, t("silhouette") + " = " + d.display + (d.tone === "selected" ? " · " + t("selected") : ""));
      }
      root.appendChild(g);
    });
    host.appendChild(root);
  }

  /* ---------- histogram (SVG): share of each series per score bin ---------- */
  function histChart(host, items) {
    var W = 520, H = 240, padB = 30, padT = 16, padX = 14;
    var nSeries = items[0].series.length;
    var max = 0;
    items.forEach(function (d) { d.series.forEach(function (s) { max = Math.max(max, s.share); }); });
    max = max * 1.08 || 1;
    var root = svg("svg", { viewBox: "0 0 " + W + " " + H, class: "hist", role: "presentation" });
    var base = H - padB;
    var slot = (W - padX * 2) / items.length;
    var bw = Math.max(1.5, (slot - 3) / nSeries);
    root.appendChild(svg("line", { x1: padX, x2: W - padX, y1: base, y2: base, class: "axis" }));
    var thresholdX = null;
    items.forEach(function (d, i) {
      var x0 = padX + slot * i + 1.5;
      if (d.above && thresholdX === null) thresholdX = padX + slot * i;
      var g = svg("g", { class: "bin", tabindex: "0" });
      d.series.forEach(function (s, k) {
        var h = (s.share / max) * (base - padT);
        g.appendChild(svg("rect", { x: x0 + k * bw, y: base - h, width: Math.max(1, bw - 0.6), height: Math.max(0, h), class: "s-" + s.tone }));
      });
      g.appendChild(svg("rect", { x: padX + slot * i, y: padT, width: slot, height: base - padT, fill: "transparent" }));
      bindTip(g, d.label, d.series.map(function (s) {
        return s.name + ": " + s.n + " (" + (s.share * 100).toFixed(1) + "%)";
      }).join(" · "));
      root.appendChild(g);
    });
    if (thresholdX !== null) {
      root.appendChild(svg("line", { x1: thresholdX, x2: thresholdX, y1: padT - 6, y2: base, class: "threshold" }));
      var tl = svg("text", { x: thresholdX + 4, y: padT + 4, class: "threshold-label" });
      tl.textContent = t("threshold");
      root.appendChild(tl);
    }
    var first = svg("text", { x: padX, y: H - 10, class: "tick" });
    first.textContent = items[0].from.toFixed(2);
    var last = svg("text", { x: W - padX, y: H - 10, "text-anchor": "end", class: "tick" });
    last.textContent = items[items.length - 1].to.toFixed(2);
    root.appendChild(first);
    root.appendChild(last);
    root.setAttribute("direction", "ltr");
    host.dir = "ltr";
    host.appendChild(root);
  }

  /* ---------- ROC curve (SVG) ---------- */
  function rocChart(host, items) {
    var S = 260, pad = 34, inner = S - pad - 12;
    var root = svg("svg", { viewBox: "0 0 " + S + " " + S, class: "roc", role: "presentation" });
    function px(x) { return pad + x * inner; }
    function py(y) { return 12 + (1 - y) * inner; }
    root.appendChild(svg("rect", { x: pad, y: 12, width: inner, height: inner, fill: "none", class: "axis" }));
    root.appendChild(svg("line", { x1: px(0), y1: py(0), x2: px(1), y2: py(1), class: "diag" }));
    var pts = items.map(function (d) { return px(d.x) + "," + py(d.y); }).join(" ");
    root.appendChild(svg("polygon", { points: px(0) + "," + py(0) + " " + pts + " " + px(1) + "," + py(0), class: "area" }));
    root.appendChild(svg("polyline", { points: pts, class: "curve" }));
    items.forEach(function (d) {
      var c = svg("circle", { cx: px(d.x), cy: py(d.y), r: 5, fill: "transparent", tabindex: "-1" });
      bindTip(c, "FPR " + d.x.toFixed(2), "TPR " + d.y.toFixed(4));
      root.appendChild(c);
    });
    [["0", px(0), S - 14], ["1", px(1), S - 14]].forEach(function (a) {
      var tx = svg("text", { x: a[1], y: a[2], "text-anchor": "middle", class: "tick" }); tx.textContent = a[0]; root.appendChild(tx);
    });
    var xl = svg("text", { x: px(0.5), y: S - 2, "text-anchor": "middle", class: "tick" }); xl.textContent = t("roc_x"); root.appendChild(xl);
    var yl = svg("text", { x: 12, y: py(0.5), "text-anchor": "middle", class: "tick", transform: "rotate(-90 12 " + py(0.5) + ")" });
    yl.textContent = t("roc_y"); root.appendChild(yl);
    host.dir = "ltr";
    host.appendChild(root);
  }

  var KINDS = { bar: barChart, donut: donutChart, columns: columnChart, hist: histChart, roc: rocChart };

  function renderCharts() {
    document.querySelectorAll(".chart[data-chart]").forEach(function (host) {
      try {
        var src = document.getElementById(host.dataset.src);
        var items = JSON.parse(src.textContent);
        host.textContent = "";
        if (!items.length) {
          host.appendChild(el("p", "state state-empty", t("no_data")));
          return;
        }
        KINDS[host.dataset.chart](host, items, host.dataset.href);
        host.classList.add("ready");
      } catch (err) {
        host.textContent = "";
        host.appendChild(el("p", "state state-error", t("chart_error")));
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
      var vars = { n: td.dataset.n, total: td.dataset.total, actual: td.dataset.actual,
                   predicted: td.dataset.predicted, pct: td.dataset.pct };
      readout.textContent = t(same ? "cm_correct" : "cm_wrong", vars);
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
    try { T = JSON.parse(document.getElementById("i18n").textContent); } catch (e) { T = {}; }
    document.documentElement.classList.add("js");
    renderCharts();
    bindChartFilters();
    bindConfusion();
    bindMenu();
    window.addEventListener("scroll", hideTip, { passive: true });
  });
})();
