r"""Build the final presentation from the project's real result files.

Every number on the slides is read from reports/*.json, reports/*.csv or the frozen
models at build time; nothing is typed by hand. Nothing is trained or re-evaluated.

Writes:
  presentation/final_presentation.html   one self-contained file (CSS, logo, charts
                                          and screenshots inlined), 16:9 slides
  presentation/final_presentation.pdf    the same slides printed by Chrome/Edge
                                          headless, when a browser is found

Usage:
    .\.venv\Scripts\python.exe scripts\build_presentation.py
    .\.venv\Scripts\python.exe scripts\build_presentation.py --no-pdf
"""
import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import beth  # noqa: E402
from src.dashboard_data import (SUSPICIOUS_CLASSES, VERDICT_LABELS, class_label_ar, confusion_view,  # noqa: E402
                                load_cluster_metrics, load_cluster_reasons, load_dashboard_rows,
                                load_data_quality, load_test_evaluation, missed_attacks, model_facts,
                                top_features, load_feature_importance)

OUT_DIR = ROOT / "presentation"
SCREENS = OUT_DIR / "screens"
HTML_PATH = OUT_DIR / "final_presentation.html"
PDF_PATH = OUT_DIR / "final_presentation.pdf"

# Same palette as the dashboard (static/css/theme.css): blue = synthetic syslog track,
# amber = real BETH track, red / orange / light blue = priority, grey-blue = neutral.
TEAL, AMBER, SKY, RED, ORANGE, BLUE, GREY = ("#2F6FD0", "#C9851A", "#86AEE0", "#E0573F",
                                              "#E99A2C", "#86AEE0", "#C9D4E2")
FONTS = ROOT / "static" / "fonts"


def esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def hbars(items, color, width=600, row=34, label_w=240, fmt="{:,}"):
    """Horizontal bars, label on the right (RTL). items: [(label, value)]."""
    top = max(v for _, v in items) or 1
    h = row * len(items) + 6
    bar_w = width - label_w - 70
    parts = [f'<svg viewBox="0 0 {width} {h}" class="chart" role="img" direction="ltr" style="direction:ltr">']
    for i, (label, value) in enumerate(items):
        y = i * row + 4
        w = max(2, bar_w * value / top)
        x = width - label_w - 10 - w
        parts.append(f'<rect x="{x:.1f}" y="{y + 6}" width="{w:.1f}" height="{row - 14}" rx="3" fill="{color}"/>')
        parts.append(f'<text x="{width - 4}" y="{y + row / 2 + 4}" class="lbl" text-anchor="end">{esc(label)}</text>')
        parts.append(f'<text x="{x - 8:.1f}" y="{y + row / 2 + 4}" class="val" text-anchor="end">{fmt.format(value)}</text>')
    parts.append("</svg>")
    return Markup("".join(parts))


def roc_svg(points, auroc, size=300):
    pad = 34
    s = size - 2 * pad
    path = " ".join(f"{'M' if i == 0 else 'L'}{pad + p['fpr'] * s:.1f},{pad + (1 - p['tpr']) * s:.1f}"
                    for i, p in enumerate(points))
    return Markup(
        f'<svg viewBox="0 0 {size} {size}" class="chart roc" role="img" direction="ltr" style="direction:ltr">'
        f'<rect x="{pad}" y="{pad}" width="{s}" height="{s}" class="frame"/>'
        f'<line x1="{pad}" y1="{pad + s}" x2="{pad + s}" y2="{pad}" class="diag"/>'
        f'<path d="{path}" fill="none" stroke="{AMBER}" stroke-width="2.5"/>'
        f'<text x="{pad + s / 2}" y="{size - 8}" class="axis" text-anchor="middle">FPR</text>'
        f'<text x="12" y="{pad + s / 2}" class="axis" text-anchor="middle" transform="rotate(-90 12 {pad + s / 2})">TPR</text>'
        f'<text x="{pad + s - 6}" y="{pad + s - 10}" class="val" text-anchor="end">AUROC = {auroc:.4f}</text>'
        "</svg>")


def hist_svg(views, width=560, height=230):
    pad_x, pad_y = 20, 24
    series = [("validation", GREY), ("test_benign", SKY), ("test_evil", AMBER)]
    shares = {k: [n / (sum(views["hist"][k]) or 1) for n in views["hist"][k]] for k, _ in series}
    top = max(max(v) for v in shares.values()) or 1
    bins = views["bins"]
    nb = len(bins) - 1
    slot = (width - 2 * pad_x) / nb
    bw = slot / 3.4
    base = height - pad_y
    parts = [f'<svg viewBox="0 0 {width} {height}" class="chart" role="img" direction="ltr" style="direction:ltr">']
    for b in range(nb):
        for k, (key, color) in enumerate(series):
            v = shares[key][b]
            if v <= 0:
                continue
            hgt = (base - 14) * v / top
            x = pad_x + b * slot + 2 + k * bw
            parts.append(f'<rect x="{x:.1f}" y="{base - hgt:.1f}" width="{bw:.1f}" height="{hgt:.1f}" fill="{color}"/>')
    lo, hi = bins[0], bins[-1]
    tx = pad_x + (views["threshold"] - lo) / (hi - lo) * (width - 2 * pad_x)
    parts.append(f'<line x1="{tx:.1f}" y1="8" x2="{tx:.1f}" y2="{base}" stroke="{RED}" stroke-dasharray="4 3"/>')
    parts.append(f'<line x1="{pad_x}" y1="{base}" x2="{width - pad_x}" y2="{base}" class="frame"/>')
    parts.append(f'<text x="{pad_x}" y="{height - 6}" class="axis">{lo:.2f}</text>')
    parts.append(f'<text x="{width - pad_x}" y="{height - 6}" class="axis" text-anchor="end">{hi:.2f}</text>')
    parts.append("</svg>")
    return Markup("".join(parts))


def data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(Path(path).read_bytes()).decode("ascii")


def collect():
    test = load_test_evaluation()
    quality = load_data_quality()
    clusters = load_cluster_metrics()
    reasons = load_cluster_reasons()
    rows = load_dashboard_rows()
    clf, base = test["classifier"], test["keyword_baseline"]
    labels = test["labels"]
    matrix = clf["confusion_matrix"]
    recall = [(f"{class_label_ar(l)}", matrix[i][i] / sum(matrix[i])) for i, l in enumerate(labels)]
    conf = confusion_view(test)
    feats = top_features(load_feature_importance(), limit=6, lang="ar")
    result = beth.load_result()
    views = beth.load_views()
    prio = rows["priority"].value_counts()
    verdicts = rows.groupby("cluster")["cluster_verdict"].first().to_dict()
    ctx = {
        "facts": model_facts(),
        "quality": quality,
        "test": {"accuracy": clf["accuracy"], "macro_f1": clf["macro_f1"],
                 "base_f1": base["macro_f1"], "base_acc": base["accuracy"], "records": test["test_records"]},
        "recall_chart": hbars(sorted(recall, key=lambda r: r[1]), TEAL, fmt="{:.2f}"),
        "top_confusions": [{"actual": class_label_ar(c["actual"]), "predicted": class_label_ar(c["predicted"]),
                            "n": c["n"]} for c in conf["top_confusions"]],
        "missed": [{"actual": class_label_ar(c["actual"]), "predicted": class_label_ar(c["predicted"]),
                    "n": c["n"]} for c in missed_attacks(test)[:3]],
        "missed_total": sum(c["n"] for c in missed_attacks(test)),
        "clusters": {"k": clusters["selected_k"],
                     "k_min": min(map(int, clusters["silhouette_scores"])),
                     "k_max": max(map(int, clusters["silhouette_scores"])),
                     "silhouette": clusters["silhouette_scores"][str(clusters["selected_k"])],
                     "groups": [{"id": int(k), "size": v, "useful": verdicts.get(int(k)) == "useful",
                                 "verdict": VERDICT_LABELS.get(verdicts.get(int(k)), ""),
                                 "reason": reasons.get(int(k), "")}
                                for k, v in sorted(clusters["cluster_sizes"].items(), key=lambda kv: int(kv[0]))]},
        "features": hbars([(f["label"], round(f["importance"] * 100, 1)) for f in feats], TEAL, width=1100,
                          row=22, label_w=420, fmt="{}%"),
        "priority": {k: int(prio.get(k, 0)) for k in ("high", "medium", "low")},
        "dev_rows": int(len(rows)),
        "suspicious_classes": len(SUSPICIOUS_CLASSES),
        "classes": len(labels),
        "beth": None,
    }
    if result:
        t = result["test"]["evil"]
        b = result["baseline_non_system_user"]["evil"]
        top_evil = beth.top_evil_event(views, result) if views else None
        ctx["beth"] = {
            "splits": result["splits"], "t": t, "b": b, "threshold": result["threshold"]["value"],
            "val_rate": result["validation"]["alert_rate"], "test_rate": result["test"]["alert_rate"],
            "model": result["model"],
            "evil_share": result["splits"]["test"]["evil"] / result["splits"]["test"]["events"],
            "processes": hbars([(p["process"], p["alerts"]) for p in result["top_alert_processes"][:6]], AMBER),
            "top_process": result["top_alert_processes"][0],
            "roc": roc_svg(views["roc"], t["auroc"]) if views else None,
            "hist": hist_svg(views) if views else None,
            "knee": beth.roc_knee(beth.roc_chart(result, views)) if views else None,
            "top_evil": top_evil,
        }
    shots = {}
    for name in ("dashboard", "beth", "events", "analyst"):
        p = SCREENS / f"{name}.jpg"
        if p.exists():
            shots[name] = data_uri(p, "image/jpeg")
    ctx["shots"] = shots
    ctx["logo"] = Markup((ROOT / "static" / "img" / "logo.svg").read_text(encoding="utf-8"))
    # The dashboard font, inlined so the single HTML file and its PDF look the same offline.
    font_css = "".join(
        f'@font-face {{ font-family: "Plex Arabic"; font-weight: {w}; '
        f'src: url({data_uri(FONTS / f"IBMPlexSansArabic-{name}.ttf", "font/ttf")}); }}\n'
        for name, w in (("Regular", 400), ("Medium", 600), ("Bold", 700))
        if (FONTS / f"IBMPlexSansArabic-{name}.ttf").exists())
    ctx["css"] = Markup(font_css + (ROOT / "static" / "css" / "presentation.css").read_text(encoding="utf-8"))
    return ctx


def render(ctx):
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html"]))
    env.filters["n"] = lambda v: f"{int(v):,}"
    env.filters["f4"] = lambda v: f"{v:.4f}"
    env.filters["pct"] = lambda v, d=1: f"{v * 100:.{d}f}%"
    return env.get_template("presentation/final.html").render(**ctx)


def find_browser():
    names = ["msedge", "chrome", "google-chrome", "chromium", "chromium-browser"]
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if os.path.exists(p):
            return p
    return None


def print_pdf(html_path, pdf_path):
    browser = find_browser()
    if not browser:
        print("no Chrome or Edge found: the PDF was not written (the HTML is complete)")
        return False
    subprocess.run([browser, "--headless", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()],
                   check=True, capture_output=True, timeout=180)
    return pdf_path.exists()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-pdf", action="store_true")
    args = parser.parse_args()
    OUT_DIR.mkdir(exist_ok=True)
    HTML_PATH.write_text(render(collect()), encoding="utf-8")
    print(f"wrote {HTML_PATH.relative_to(ROOT)}")
    if not args.no_pdf and print_pdf(HTML_PATH, PDF_PATH):
        print(f"wrote {PDF_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
