/* Fills the page from window.SOC_DATA (shared/data.js, generated from reports/).
   No number on these pages is typed by hand. */
(function () {
  "use strict";
  var D = window.SOC_DATA;
  var T = {
    syslog: "#2F6FD0", beth: "#D9951F", bethSoft: "rgba(217,149,31,0.13)", alert: "#E0573F",
    quiet: "#C9D4E2", axis: "#D5DDE8", track: "#EEF2F7", radius: 2,
    priority: { high: "#E0573F", medium: "#F2AE4B", low: "#86AEE0" }
  };
  var NS = "http://www.w3.org/2000/svg";

  function get(path) {
    return path.split(".").reduce(function (o, k) { return o == null ? o : o[k]; }, D);
  }
  var FMT = {
    int: function (v) { return Number(v).toLocaleString("en-US"); },
    f4: function (v) { return Number(v).toFixed(4); },
    f2: function (v) { return Number(v).toFixed(2); },
    pct: function (v) { return (Number(v) * 100).toFixed(1) + "%"; },
    pct0: function (v) { return Math.round(Number(v) * 100) + "%"; }
  };
  function h(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function s(tag, attrs) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }

  // data-k="beth.test.auroc|f4"
  document.querySelectorAll("[data-k]").forEach(function (el) {
    var parts = el.getAttribute("data-k").split("|");
    var v = get(parts[0]);
    el.textContent = v == null ? "—" : (parts[1] ? FMT[parts[1]](v) : v);
  });
  // data-ratio="beth.splits.test.evil/beth.splits.test.events|pct"
  document.querySelectorAll("[data-ratio]").forEach(function (el) {
    var parts = el.getAttribute("data-ratio").split("|");
    var ab = parts[0].split("/");
    el.textContent = FMT[parts[1] || "pct"](get(ab[0]) / get(ab[1]));
  });

  var CHARTS = {
    priority: function (box) {
      var p = D.syslog.priority, order = ["high", "medium", "low"];
      var names = { high: "مرتفعة", medium: "متوسطة", low: "منخفضة" };
      var total = order.reduce(function (a, k) { return a + (p[k] || 0); }, 0);
      var bar = h("div", "stack");
      var legend = h("ul", "stack-legend");
      order.forEach(function (k) {
        var seg = h("span", "seg seg-" + k);
        seg.style.width = (100 * p[k] / total) + "%";
        seg.style.background = T.priority[k];
        seg.title = names[k] + ": " + FMT.int(p[k]);
        bar.appendChild(seg);
        var li = h("li");
        var dot = h("i"); dot.style.background = T.priority[k];
        li.appendChild(dot);
        li.appendChild(h("span", "lg-name", names[k]));
        li.appendChild(h("b", "num", FMT.int(p[k])));
        li.appendChild(h("small", null, FMT.pct0(p[k] / total)));
        legend.appendChild(li);
      });
      box.appendChild(bar); box.appendChild(legend);
    },
    donut: function (box) {
      var p = D.syslog.priority, order = ["high", "medium", "low"];
      var names = { high: "مرتفعة", medium: "متوسطة", low: "منخفضة" };
      var total = order.reduce(function (a, k) { return a + (p[k] || 0); }, 0);
      var R = 70, C = 2 * Math.PI * R, off = 0;
      var svg = s("svg", { viewBox: "0 0 200 200", class: "donut", role: "img" });
      svg.appendChild(s("circle", { cx: 100, cy: 100, r: R, fill: "none", stroke: T.track || "#eef1f5", "stroke-width": 22 }));
      order.forEach(function (k) {
        var len = C * p[k] / total;
        svg.appendChild(s("circle", { cx: 100, cy: 100, r: R, fill: "none", stroke: T.priority[k], "stroke-width": 22,
          "stroke-dasharray": (len - 3) + " " + (C - len + 3), "stroke-dashoffset": -off, transform: "rotate(-90 100 100)" }));
        off += len;
      });
      var t = s("text", { x: 100, y: 100, "text-anchor": "middle", class: "donut-n" }); t.textContent = FMT.int(total); svg.appendChild(t);
      var t2 = s("text", { x: 100, y: 124, "text-anchor": "middle", class: "donut-l" }); t2.textContent = "سجل تطوير"; svg.appendChild(t2);
      var wrap = h("div", "donut-wrap"); wrap.appendChild(svg);
      var lg = h("ul", "donut-legend");
      order.forEach(function (k) {
        var li = h("li"); var i = h("i"); i.style.background = T.priority[k]; li.appendChild(i);
        li.appendChild(h("span", null, names[k])); li.appendChild(h("b", "num", FMT.int(p[k])));
        li.appendChild(h("small", null, FMT.pct0(p[k] / total))); lg.appendChild(li);
      });
      wrap.appendChild(lg); box.appendChild(wrap);
    },
    classes: function (box) { bars(box, D.syslog.classes.map(function (c) {
      return { label: c.label, value: c.n, color: c.suspicious ? T.alert : T.quiet, text: FMT.int(c.n) }; })); },
    recall: function (box) { bars(box, D.syslog.recall.slice().sort(function (a, b) { return a.value - b.value; })
      .map(function (r) { return { label: r.label, value: r.value, color: r.value < 0.75 ? T.alert : T.syslog, text: FMT.f2(r.value) }; }), 1); },
    clusters: function (box) { bars(box, D.syslog.clusters.map(function (c) {
      return { label: "المجموعة " + c.id + (c.useful ? " · مفيدة" : " · غير مفيدة"), value: c.n,
               color: c.useful ? T.syslog : T.quiet, text: FMT.int(c.n) }; })); },
    alerts: function (box) {
      D.syslog.top_alerts.forEach(function (a) {
        var row = h("li", "alert-row");
        row.appendChild(h("span", "alert-id num", a.record_id));
        row.appendChild(h("span", "alert-cls", a.label));
        var t = h("code", "alert-text", a.event_text_masked); t.dir = "ltr";
        row.appendChild(t);
        box.appendChild(row);
      });
    },
    processes: function (box) { bars(box, D.beth.processes.map(function (p) {
      return { label: p.process, value: p.alerts, color: p.evil ? T.beth : T.quiet, text: FMT.int(p.alerts), ltr: true }; })); },
    events: function (box) { bars(box, D.beth.events.map(function (e) {
      return { label: e.event, value: e.events, color: T.beth, text: FMT.int(e.events), ltr: true }; })); },
    hist: function (box) { hist(box); },
    roc: function (box) { roc(box); },
    cm: function (box) {
      var t = D.beth.test;
      var cells = [["", "تنبيه", "دون تنبيه"], ["خبيث", t.tp, t.fn], ["غير خبيث", t.fp, t.tn]];
      var good = { "1,1": true, "2,2": true };
      var table = h("table", "cm");
      cells.forEach(function (r, i) {
        var tr = h("tr");
        r.forEach(function (c, j) {
          var cell = h(i === 0 || j === 0 ? "th" : "td", i && j ? (good[i + "," + j] ? "ok" : "miss") : null,
                       typeof c === "number" ? FMT.int(c) : c);
          tr.appendChild(cell);
        });
        table.appendChild(tr);
      });
      box.appendChild(table);
    },
    compare: function (box) {
      var rows = [["الطريقة", "الدقة الموجبة", "الاسترجاع", "F1", "الإنذار الكاذب"],
                  ["غابة العزل", D.beth.test], ["قاعدة userId ≥ 1000", D.beth.baseline]];
      var table = h("table", "compare");
      rows.forEach(function (r, i) {
        var tr = h("tr");
        if (i === 0) r.forEach(function (c) { tr.appendChild(h("th", null, c)); });
        else {
          tr.appendChild(h("th", null, r[0]));
          ["precision", "recall", "f1", "false_positive_rate"].forEach(function (k) {
            tr.appendChild(h("td", "num", FMT.f4(r[1][k])));
          });
        }
        table.appendChild(tr);
      });
      box.appendChild(table);
    }
  };

  function bars(box, items, max) {
    var top = max || Math.max.apply(null, items.map(function (i) { return i.value; }));
    var list = h("ul", "bars");
    items.forEach(function (it) {
      var li = h("li");
      var name = h("span", "bar-name", it.label);
      if (it.ltr) name.dir = "ltr";
      var track = h("span", "bar-track");
      var fill = h("span", "bar-fill");
      fill.style.width = Math.max(1.5, 100 * it.value / top) + "%";
      fill.style.background = it.color;
      track.appendChild(fill);
      li.appendChild(name); li.appendChild(track); li.appendChild(h("b", "num", it.text));
      list.appendChild(li);
    });
    box.appendChild(list);
  }

  function hist(box) {
    var v = D.beth, W = 640, H = 240, px = 8, base = H - 26;
    if (!v.hist) { box.textContent = "—"; return; }
    var keys = [["validation", T.quiet, "التحقق (سليم كله)"], ["test_benign", T.syslog, "الاختبار: سليم"],
                ["test_evil", T.beth, "الاختبار: خبيث"]];
    var share = {}, top = 0;
    keys.forEach(function (k) {
      var arr = v.hist[k[0]], sum = arr.reduce(function (a, b) { return a + b; }, 0) || 1;
      share[k[0]] = arr.map(function (n) { return n / sum; });
      top = Math.max(top, Math.max.apply(null, share[k[0]]));
    });
    var nb = v.bins.length - 1, slot = (W - 2 * px) / nb, bw = slot / 3.6;
    var svg = s("svg", { viewBox: "0 0 " + W + " " + H, class: "chart", role: "img", direction: "ltr" });
    svg.appendChild(s("line", { x1: px, x2: W - px, y1: base, y2: base, stroke: T.axis }));
    for (var b = 0; b < nb; b++) keys.forEach(function (k, j) {
      var val = share[k[0]][b]; if (!val) return;
      var hh = (base - 12) * val / top;
      svg.appendChild(s("rect", { x: px + b * slot + 1 + j * bw, y: base - hh, width: bw - 0.5, height: hh,
                                  rx: T.radius, fill: k[1] }));
    });
    var lo = v.bins[0], hi = v.bins[nb];
    var tx = px + (v.threshold - lo) / (hi - lo) * (W - 2 * px);
    svg.appendChild(s("line", { x1: tx, x2: tx, y1: 6, y2: base, stroke: T.alert, "stroke-dasharray": "4 4", "stroke-width": 1.5 }));
    [[px, lo, "start"], [W - px, hi, "end"]].forEach(function (a) {
      var t = s("text", { x: a[0], y: H - 6, "text-anchor": a[2], class: "axis-t" }); t.textContent = a[1].toFixed(2); svg.appendChild(t);
    });
    var t2 = s("text", { x: tx - 6, y: 16, "text-anchor": "end", class: "axis-t", fill: T.alert }); t2.textContent = "العتبة";
    svg.appendChild(t2);
    box.appendChild(svg);
    var lg = h("ul", "legend");
    keys.forEach(function (k) { var li = h("li"); var i = h("i"); i.style.background = k[1]; li.appendChild(i); li.appendChild(h("span", null, k[2])); lg.appendChild(li); });
    box.appendChild(lg);
  }

  function roc(box) {
    var pts = D.beth.roc, S = 300, p = 34, w = S - 2 * p;
    if (!pts) { box.textContent = "—"; return; }
    var svg = s("svg", { viewBox: "0 0 " + S + " " + S, class: "chart roc", role: "img", direction: "ltr" });
    svg.appendChild(s("line", { x1: p, y1: p + w, x2: p + w, y2: p + w, stroke: T.axis }));
    svg.appendChild(s("line", { x1: p, y1: p, x2: p, y2: p + w, stroke: T.axis }));
    svg.appendChild(s("line", { x1: p, y1: p + w, x2: p + w, y2: p, stroke: T.axis, "stroke-dasharray": "3 5" }));
    var d = pts.map(function (q, i) { return (i ? "L" : "M") + (p + q.fpr * w).toFixed(1) + "," + (p + (1 - q.tpr) * w).toFixed(1); }).join(" ");
    svg.appendChild(s("path", { d: d + " L" + (p + w) + "," + (p + w) + " L" + p + "," + (p + w) + "Z", fill: T.bethSoft, stroke: "none" }));
    svg.appendChild(s("path", { d: d, fill: "none", stroke: T.beth, "stroke-width": 2.5, "stroke-linejoin": "round" }));
    [["معدل الإنذار الكاذب", p + w / 2, S - 6, 0], ["الاسترجاع", 12, p + w / 2, -90]].forEach(function (a) {
      var t = s("text", { x: a[1], y: a[2], "text-anchor": "middle", class: "axis-t" });
      if (a[3]) t.setAttribute("transform", "rotate(" + a[3] + " " + a[1] + " " + a[2] + ")");
      t.textContent = a[0]; svg.appendChild(t);
    });
    box.appendChild(svg);
  }

  document.querySelectorAll("[data-chart]").forEach(function (box) {
    var name = box.getAttribute("data-chart");
    if (CHARTS[name] && (name.indexOf("beth") === -1 || D.beth)) CHARTS[name](box);
  });

  // Mobile menu
  var btn = document.querySelector(".menu-btn"), nav = document.querySelector(".side");
  if (btn && nav) btn.addEventListener("click", function () {
    var open = document.body.classList.toggle("menu-open");
    btn.setAttribute("aria-expanded", open ? "true" : "false");
  });
})();
