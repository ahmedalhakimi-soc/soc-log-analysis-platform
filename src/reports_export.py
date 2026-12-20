"""Report for the current data source (frozen development rows or one uploaded
analysis), and its CSV / PDF exports.

Only masked text and operational columns are exported: no raw IP, user name or
raw event text exists in the rows these functions receive. CSV cells that a
spreadsheet could read as a formula are neutralised (CSV formula injection).
The PDF is drawn with matplotlib, which the project already uses; its bundled
DejaVu Sans font has Arabic glyphs, and matplotlib shapes Arabic right to left.
"""
import io
from datetime import datetime

import pandas as pd

from src.dashboard_data import (PRIORITY_ORDER, REASON_LABELS_AR, SUSPICIOUS_CLASSES,
                                cluster_summary, load_test_evaluation, summary_cards)
from src.i18n import class_label, priority_label, verdict_label

EXPORT_COLUMNS = ["record_id", "source_id", "timestamp", "predicted_class", "class_label",
                  "confidence", "cluster", "cluster_verdict", "priority", "priority_label",
                  "reason", "reason_label", "event_text_masked", "service", "process",
                  "protocol", "repetition_count", "failed_login_count", "hour"]
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")
TOP_ALERTS = 15


def csv_safe(value):
    """Prefix text that starts like a spreadsheet formula with an apostrophe."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def _reason_label(reason, lang):
    parts = [p.strip() for p in str(reason).split(";") if p.strip()]
    if lang == "en":
        return "; ".join(parts)
    return "؛ ".join(REASON_LABELS_AR.get(p, p) for p in parts)


def ordered_rows(df):
    if df.empty:
        return df
    return (df.assign(_o=df["priority"].map(PRIORITY_ORDER))
              .sort_values(["_o", "record_id"]).drop(columns="_o"))


def report_summary(df, run, lang="ar"):
    cards = summary_cards(df, run["duration"] if run else None)
    test = load_test_evaluation()
    rows = ordered_rows(df)
    top = rows[rows["priority"] == "high"].head(TOP_ALERTS) if not rows.empty else rows
    return {
        "lang": lang,
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "source_kind": "upload" if run else "dev",
        "source_name": run["display_name"] if run else "reports/dashboard_rows.csv",
        "created": run["created"] if run else None,
        "cards": cards,
        "priorities": [{"key": p, "label": priority_label(p, lang),
                        "count": int((df["priority"] == p).sum()) if not df.empty else 0}
                       for p in PRIORITY_ORDER],
        "classes": [{"code": c, "label": class_label(c, lang), "count": int(n),
                     "suspicious": c in SUSPICIOUS_CLASSES}
                    for c, n in (df["predicted_class"].value_counts().items() if not df.empty else [])],
        "clusters": [dict(c, verdict_label=verdict_label(c["verdict"], lang))
                     for c in (cluster_summary(df) if not df.empty else [])],
        "top_alerts": [{"record_id": r.record_id, "class": class_label(r.predicted_class, lang),
                        "code": r.predicted_class, "cluster": int(r.cluster),
                        "reason": _reason_label(r.reason, lang), "text": r.event_text_masked}
                       for r in top.itertuples(index=False)],
        "model": {"accuracy": float(test["classifier"]["accuracy"]),
                  "macro_f1": float(test["classifier"]["macro_f1"]),
                  "baseline_f1": float(test["keyword_baseline"]["macro_f1"]),
                  "test_records": int(test["test_records"])},
    }


RAW_EXPORT_COLUMNS = ["raw_source_ip", "raw_dest_ip", "raw_user", "raw_event_text"]


def export_csv(df, lang="ar", raw=False):
    """UTF-8 with BOM so spreadsheet programs open the Arabic labels correctly.
    raw=True adds the original identifier columns (analyst mode, explicit choice)."""
    rows = ordered_rows(df).copy()
    rows["class_label"] = rows["predicted_class"].map(lambda c: class_label(c, lang)) if len(rows) else []
    rows["priority_label"] = rows["priority"].map(lambda p: priority_label(p, lang)) if len(rows) else []
    rows["reason_label"] = rows["reason"].map(lambda r: _reason_label(r, lang)) if len(rows) else []
    for col in EXPORT_COLUMNS:
        if col not in rows.columns:
            rows[col] = ""
    columns = EXPORT_COLUMNS + ([c for c in RAW_EXPORT_COLUMNS if c in rows.columns] if raw else [])
    out = rows[columns].map(csv_safe)
    buf = io.StringIO()
    out.to_csv(buf, index=False)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def _pdf_texts(lang):
    if lang == "en":
        return {
            "title": "SOC Log Analysis Platform",
            "subtitle": "Analysis report",
            "source_dev": "Source: frozen development rows (display only, in-sample)",
            "source_up": "Source: uploaded file {name} (analysed {created})",
            "generated": "Generated {when}",
            "cards": [("Total records", "total"), ("Normal", "normal"), ("Suspicious", "suspicious"),
                      ("High priority", "high"), ("Groups", "clusters")],
            "anomaly": "Anomalies: not available (no validated anomaly model)",
            "duration": "Analysis time: {d} s", "duration_na": "Analysis time: not recorded",
            "prio": "Alerts by priority", "classes": "Predicted event classes",
            "top": "High-priority alerts (first {n})", "none": "No high-priority alerts.",
            "model": "Frozen model on the independent test set: accuracy {a:.4f}, macro F1 {f:.4f} "
                     "(keyword baseline {b:.4f}, {n} records).",
            "caveat": "Log text is masked: <IP>, <USER>, <DEST>, <NUM>. The model was trained on "
                      "synthetic logs; predictions on other log formats need review.",
        }
    return {
        "title": "منصة تحليل سجلات مركز العمليات الأمنية (SOC Log Analysis Platform)",
        "subtitle": "تقرير التحليل",
        "source_dev": "المصدر: سجلات التطوير المجمّدة (للعرض فقط، داخل العينة)",
        "source_up": "المصدر: الملف المرفوع {name} (حُلّل في {created})",
        "generated": "أُنشئ في {when}",
        "cards": [("إجمالي السجلات", "total"), ("سجلات طبيعية", "normal"), ("سجلات مشبوهة", "suspicious"),
                  ("تنبيهات مرتفعة الأولوية", "high"), ("عدد المجموعات", "clusters")],
        "anomaly": "حالات الشذوذ: غير متوفر حاليًا (لا يوجد نموذج شذوذ مقيّم)",
        "duration": "مدة التحليل: {d} ثانية", "duration_na": "مدة التحليل: غير مسجّلة",
        "prio": "التنبيهات حسب الأولوية", "classes": "فئات الأحداث المتوقعة",
        "top": "التنبيهات مرتفعة الأولوية (أول {n})", "none": "لا توجد تنبيهات مرتفعة الأولوية.",
        "model": "النموذج المجمّد على الاختبار المستقل: الدقة {a:.4f}، ومقياس F1 الكلي {f:.4f} "
                 "(خط الأساس {b:.4f}، {n} سجل).",
        "caveat": "نص السجلات مخفي: <IP> و<USER> و<DEST> و<NUM>. دُرّب النموذج على سجلات اصطناعية، "
                  "فتوقعاته على صيغ سجلات أخرى تحتاج مراجعة.",
    }


def export_pdf(summary, df, lang="ar"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    t = _pdf_texts(lang)
    rtl = lang != "en"
    x = 0.93 if rtl else 0.07
    ha = "right" if rtl else "left"
    plain = {"parse_math": False, "ha": ha}
    colors = {"high": "#d64545", "medium": "#d99a1e", "low": "#2f9e5b"}
    buf = io.BytesIO()
    with plt.rc_context({"font.family": "DejaVu Sans", "pdf.fonttype": 42}), PdfPages(buf) as pdf:
        fig = plt.figure(figsize=(8.27, 11.69))
        y = 0.95
        fig.text(x, y, t["title"], fontsize=14, weight="bold", **plain)
        y -= 0.028
        fig.text(x, y, t["subtitle"], fontsize=12.5, **plain)
        y -= 0.03
        src = (t["source_up"].format(name=summary["source_name"], created=summary["created"])
               if summary["source_kind"] == "upload" else t["source_dev"])
        fig.text(x, y, src, fontsize=10, color="#444", **plain)
        y -= 0.022
        fig.text(x, y, t["generated"].format(when=summary["generated"]), fontsize=9, color="#666", **plain)
        y -= 0.04
        cards = summary["cards"]
        for label, key in t["cards"]:
            fig.text(x, y, f"{label}: {cards[key]}", fontsize=11, **plain)
            y -= 0.024
        fig.text(x, y, t["anomaly"], fontsize=11, **plain)
        y -= 0.024
        d = cards["duration"]
        fig.text(x, y, t["duration"].format(d=d) if d is not None else t["duration_na"], fontsize=11, **plain)
        y -= 0.04

        ax = fig.add_axes([0.12, y - 0.17, 0.76, 0.15])
        pr = summary["priorities"]
        ax.barh([p["label"] for p in pr][::-1], [p["count"] for p in pr][::-1],
                color=[colors[p["key"]] for p in pr][::-1])
        ax.set_title(t["prio"], fontsize=11, loc="right" if rtl else "left")
        for i, p in enumerate(pr[::-1]):
            ax.text(p["count"], i, f" {p['count']}", va="center", fontsize=9)
        ax.spines[["top", "right"]].set_visible(False)
        y -= 0.22

        ax = fig.add_axes([0.45, y - 0.24, 0.45, 0.22])
        cl = summary["classes"][:8]
        ax.barh([f"{c['label']} ({c['code']})" for c in cl][::-1], [c["count"] for c in cl][::-1],
                color=["#c0504d" if c["suspicious"] else "#4f81bd" for c in cl][::-1])
        ax.set_title(t["classes"], fontsize=11, loc="right" if rtl else "left")
        ax.tick_params(axis="y", labelsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        y -= 0.30

        m = summary["model"]
        fig.text(x, y, t["model"].format(a=m["accuracy"], f=m["macro_f1"], b=m["baseline_f1"],
                                         n=m["test_records"]), fontsize=9, wrap=True, **plain)
        y -= 0.03
        fig.text(x, y, t["caveat"], fontsize=9, color="#444", wrap=True, **plain)
        pdf.savefig(fig)
        plt.close(fig)

        fig = plt.figure(figsize=(8.27, 11.69))
        y = 0.95
        fig.text(x, y, t["top"].format(n=TOP_ALERTS), fontsize=13, weight="bold", **plain)
        y -= 0.035
        if not summary["top_alerts"]:
            fig.text(x, y, t["none"], fontsize=10, **plain)
        for a in summary["top_alerts"]:
            head = f"{a['record_id']} · {a['class']} ({a['code']}) · #{a['cluster']}"
            fig.text(x, y, head, fontsize=9.5, weight="bold", **plain)
            y -= 0.016
            fig.text(x, y, a["reason"], fontsize=8.5, color="#333", **plain)
            y -= 0.015
            fig.text(0.07, y, a["text"][:110], fontsize=8, family="DejaVu Sans Mono",
                     color="#555", parse_math=False, ha="left")
            y -= 0.024
        pdf.savefig(fig)
        plt.close(fig)
    return buf.getvalue()
