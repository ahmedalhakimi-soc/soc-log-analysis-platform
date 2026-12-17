"""Read-only data loading for the dashboard.

Every value shown in the UI comes from a file in reports/.
Nothing here trains, evaluates, or recomputes scientific results.
"""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"

ROWS_PATH = REPORTS / "dashboard_rows.csv"
TEST_PATH = REPORTS / "test_evaluation.json"
DEV_PATH = REPORTS / "dev_metrics.json"
IMPORTANCE_PATH = REPORTS / "feature_importance.csv"

# TF-IDF lowercases and drops "<>", so the masking tokens appear as plain words.
MASK_TOKENS = {"ip": "<IP>", "user": "<USER>", "dest": "<DEST>", "num": "<NUM>"}
OPERATIONAL_LABELS = {
    "failed_login_count": "عدد إخفاقات الدخول",
    "repetition_count": "عدد التكرار",
    "hour": "الساعة",
    "proto_TCP": "البروتوكول TCP",
    "proto_UDP": "البروتوكول UDP",
}
_TOKEN_RE = re.compile(r"(?u)\b\w\w+\b")  # scikit-learn's default token_pattern

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}

VERDICT_LABELS = {"useful": "مفيدة", "not_useful": "غير مفيدة"}

PRIORITY_LABELS = {"high": "مرتفعة", "medium": "متوسطة", "low": "منخفضة"}


def load_test_evaluation():
    return json.loads(TEST_PATH.read_text(encoding="utf-8"))


def load_dev_metrics():
    return json.loads(DEV_PATH.read_text(encoding="utf-8"))


def load_dashboard_rows():
    return pd.read_csv(ROWS_PATH)


def load_feature_importance():
    return pd.read_csv(IMPORTANCE_PATH)


def display_feature(name, kind):
    """Readable name: operational features in Arabic, mask tokens shown as <IP> etc."""
    if kind == "operational":
        return OPERATIONAL_LABELS.get(name, name)
    return " ".join(MASK_TOKENS.get(w, w) for w in name.split())


def top_features(imp, limit=15):
    total = imp["importance"].sum()
    rows = []
    for r in imp.head(limit).itertuples(index=False):
        rows.append({
            "feature": r.feature,
            "label": display_feature(r.feature, r.kind),
            "kind": r.kind,
            "is_mask": r.kind == "text" and all(w in MASK_TOKENS for w in r.feature.split()),
            "importance": float(r.importance),
            "share": float(r.importance / total) if total else 0.0,
        })
    return rows


def text_terms(text):
    """Unigrams and bigrams as the frozen TfidfVectorizer(ngram_range=(1, 2)) sees them."""
    words = _TOKEN_RE.findall(str(text).lower())
    return set(words) | {f"{a} {b}" for a, b in zip(words, words[1:])}


def record_terms(text, imp, limit=5):
    """The most globally important text features that occur in this record's text.
    This is a reading aid, not a per-record attribution."""
    present = text_terms(text)
    hits = imp[(imp["kind"] == "text") & imp["feature"].isin(present)].head(limit)
    return [display_feature(f, "text") for f in hits["feature"]]


PAGE_SIZE = 50
MAX_QUERY_LENGTH = 100


def clean_filters(args, df):
    """Validate query-string filters against values that exist in the data.
    Anything unknown is dropped, so a bad link shows everything instead of failing."""
    priority = args.get("priority", "")
    predicted = args.get("class", "")
    cluster = args.get("cluster", "")
    query = str(args.get("q", "")).strip()[:MAX_QUERY_LENGTH]
    return {
        "priority": priority if priority in PRIORITY_ORDER else "",
        "class": predicted if predicted in set(df["predicted_class"]) else "",
        "cluster": cluster if cluster.isdigit() and int(cluster) in set(df["cluster"]) else "",
        "q": query,
    }


def search_alerts(df, filters):
    """Apply cleaned filters; the text search is a plain, case-insensitive substring
    match on the masked text and the record id (no regular expressions)."""
    out = df
    if filters["priority"]:
        out = out[out["priority"] == filters["priority"]]
    if filters["class"]:
        out = out[out["predicted_class"] == filters["class"]]
    if filters["cluster"]:
        out = out[out["cluster"] == int(filters["cluster"])]
    if filters["q"]:
        q = filters["q"].lower()
        hit = (
            out["event_text_masked"].str.lower().str.contains(q, regex=False)
            | out["record_id"].str.lower().str.contains(q, regex=False)
        )
        out = out[hit]
    return out.assign(_o=out["priority"].map(PRIORITY_ORDER)).sort_values(
        ["_o", "record_id"]).drop(columns="_o")


def paginate(df, page, size=PAGE_SIZE):
    """Return (records, page, pages). Out-of-range pages are clamped."""
    total = len(df)
    pages = max(1, -(-total // size))
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
    page = min(max(page, 1), pages)
    chunk = df.iloc[(page - 1) * size: page * size].to_dict("records")
    for r in chunk:
        r["verdict_label"] = VERDICT_LABELS.get(r.get("cluster_verdict"), "")
    return chunk, page, pages


def get_alert(df, record_id):
    """One dashboard row as a dict, or None when the id is unknown."""
    match = df[df["record_id"] == record_id]
    if match.empty:
        return None
    row = match.iloc[0].to_dict()
    row["verdict_label"] = VERDICT_LABELS.get(row.get("cluster_verdict"), "")
    return row


def priority_counts(df):
    return df["priority"].value_counts().to_dict()


def filter_by_priority(df, priority):
    """Keep one priority level. Unknown or empty values return the frame unchanged."""
    if priority not in PRIORITY_ORDER:
        return df
    return df[df["priority"] == priority]


def class_counts(df):
    """Predicted-class counts, largest first (display only, in-sample)."""
    counts = df["predicted_class"].value_counts()
    return [{"label": k, "count": int(v)} for k, v in counts.items()]


def confusion_view(test, model="classifier"):
    """Shape the FROZEN test confusion matrix for display. No recomputation of
    predictions: every number comes from test_evaluation.json.

    Rows are actual classes, columns are predicted classes. Each row also carries
    its recall (diagonal / row total), read off the same matrix.
    """
    labels = test["labels"]
    matrix = test[model]["confusion_matrix"]
    rows = []
    confusions = []
    for i, (label, counts) in enumerate(zip(labels, matrix)):
        total = sum(counts)
        cells = []
        for j, n in enumerate(counts):
            share = n / total if total else 0.0
            cells.append({"n": int(n), "diag": i == j, "share": round(share, 3)})
            if i != j and n:
                confusions.append({"actual": label, "predicted": labels[j], "n": int(n)})
        rows.append({
            "label": label,
            "cells": cells,
            "total": int(total),
            "recall": round(counts[i] / total, 3) if total else 0.0,
        })
    confusions.sort(key=lambda c: -c["n"])
    return {"labels": labels, "rows": rows, "top_confusions": confusions[:3]}


def cluster_summary(df):
    """Rows per K-Means cluster with its manual-review verdict, sorted by cluster id."""
    grouped = (
        df.groupby(["cluster", "cluster_verdict"])
        .size()
        .reset_index(name="rows")
        .sort_values("cluster")
    )
    return [
        {
            "cluster": int(r.cluster),
            "verdict": r.cluster_verdict,
            "verdict_label": VERDICT_LABELS.get(r.cluster_verdict, r.cluster_verdict),
            "count": int(r.rows),
        }
        for r in grouped.itertuples(index=False)
    ]


def top_alerts(df, limit=50):
    ordered = (
        df.assign(_o=df["priority"].map(PRIORITY_ORDER))
        .sort_values(["_o", "record_id"])
        .drop(columns="_o")
        .head(limit)
    )
    records = ordered.to_dict("records")
    for r in records:
        r["verdict_label"] = VERDICT_LABELS.get(r.get("cluster_verdict"), "")
    return records

# ---------------------------------------------------------------------------
# Phase 5: multi-page dashboard and JSON API. Still read-only.
# ---------------------------------------------------------------------------
QUALITY_PATH = REPORTS / "data_quality.json"
BASELINE_PATH = REPORTS / "baseline_metrics.json"
CLUSTER_METRICS_PATH = REPORTS / "cluster_metrics.json"
CLUSTER_SAMPLES_PATH = REPORTS / "cluster_samples.csv"
CLUSTER_REVIEW_PATH = REPORTS / "cluster_review.md"

# Sorting is limited to these columns; anything else falls back to the default order.
SORT_FIELDS = ("priority", "record_id", "predicted_class", "cluster")

# The only columns that may leave the server. Raw text, IPs and user names are not here.
API_FIELDS = ("record_id", "predicted_class", "cluster", "cluster_verdict",
              "priority", "reason", "event_text_masked")

# Tokens that mark an unmasked value; used by tests and the notebook check.
RAW_IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
RAW_USER_RE = re.compile(r"\buser\d+\b|\banonymous\b", re.IGNORECASE)


def load_data_quality():
    return json.loads(QUALITY_PATH.read_text(encoding="utf-8"))


def load_baseline_metrics():
    return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))


def load_cluster_metrics():
    return json.loads(CLUSTER_METRICS_PATH.read_text(encoding="utf-8"))


def load_cluster_samples():
    return pd.read_csv(CLUSTER_SAMPLES_PATH)


def load_cluster_reasons():
    """Cluster id -> review reason text from the manual review file."""
    text = CLUSTER_REVIEW_PATH.read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"^## Cluster (\d+)\s*\n- Verdict: .*?\n- Reason: (.+?)(?=\n\n|\n##|\Z)",
                         text, re.MULTILINE | re.DOTALL):
        out[int(m.group(1))] = " ".join(m.group(2).split())
    return out


def overview_kpis(df, quality, test):
    return {
        "total": int(quality["rows"]["total"]),
        "dev": int(quality["rows"]["dev"]),
        "test": int(quality["rows"]["test"]),
        "accuracy": float(test["classifier"]["accuracy"]),
        "macro_f1": float(test["classifier"]["macro_f1"]),
        "high": int((df["priority"] == "high").sum()),
        "shown": int(len(df)),
    }


def priority_items(df):
    counts = df["priority"].value_counts()
    return [{"key": p, "label": PRIORITY_LABELS[p], "count": int(counts.get(p, 0))}
            for p in PRIORITY_ORDER]


def silhouette_items(metrics):
    chosen = int(metrics["selected_k"])
    return [{"k": int(k), "score": round(float(v), 4), "selected": int(k) == chosen}
            for k, v in sorted(metrics["silhouette_scores"].items(), key=lambda kv: int(kv[0]))]


def cluster_cards(df, samples, reasons):
    cards = []
    for c in cluster_summary(df):
        rows = samples[samples["cluster"] == c["cluster"]]
        c = dict(c)
        c["reason"] = reasons.get(c["cluster"], "")
        c["samples"] = rows["event_text_masked"].tolist()
        cards.append(c)
    return cards


def class_metrics(test, model="classifier"):
    """Per-class precision, recall and F1 read off the FROZEN confusion matrix."""
    labels = test["labels"]
    m = test[model]["confusion_matrix"]
    out = []
    for i, label in enumerate(labels):
        tp = m[i][i]
        actual = sum(m[i])
        predicted = sum(row[i] for row in m)
        precision = tp / predicted if predicted else 0.0
        recall = tp / actual if actual else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        out.append({"label": label, "support": int(actual),
                    "precision": round(precision, 4), "recall": round(recall, 4),
                    "f1": round(f1, 4)})
    return out


def clean_sort(args):
    sort = args.get("sort", "")
    direction = args.get("dir", "")
    return (sort if sort in SORT_FIELDS else "priority",
            direction if direction in ("asc", "desc") else "asc")


def sort_alerts(df, sort="priority", direction="asc"):
    """Whitelisted sort. record_id is always the tie-breaker, so the order is stable."""
    if sort not in SORT_FIELDS:
        sort = "priority"
    asc = direction != "desc"
    key = df["priority"].map(PRIORITY_ORDER) if sort == "priority" else df[sort]
    out = df.assign(_k=key)
    if sort == "record_id":
        return out.sort_values("record_id", ascending=asc).drop(columns="_k")
    return out.sort_values(["_k", "record_id"], ascending=[asc, True]).drop(columns="_k")


def api_rows(records):
    """Strip a page of rows down to the safe display columns."""
    out = []
    for r in records:
        row = {k: r[k] for k in API_FIELDS if k in r}
        row["cluster"] = int(row["cluster"])
        row["priority_label"] = PRIORITY_LABELS.get(row["priority"], row["priority"])
        row["verdict_label"] = VERDICT_LABELS.get(row.get("cluster_verdict"), "")
        out.append(row)
    return out


# Chart series. Each item: key (used for click-to-filter links), label, value,
# display (text shown in tooltips/tables), and optional ltr/tone/tag.
def chart_classes(df):
    return [{"key": c["label"], "label": CLASS_LABELS_AR.get(c["label"], c["label"]),
             "code": c["label"], "value": c["count"], "display": str(c["count"])}
            for c in class_counts(df)]


def chart_priorities(df):
    total = len(df) or 1
    return [{"key": p["key"], "label": p["label"], "value": p["count"], "tone": p["key"],
             "display": f"{p['count']} ({p['count'] * 100 / total:.1f}%)"}
            for p in priority_items(df)]


def chart_clusters(df):
    return [{"key": str(c["cluster"]), "label": f"المجموعة {c['cluster']} ({c['verdict_label']})",
             "value": c["count"], "display": str(c["count"]), "tone": c["verdict"]}
            for c in cluster_summary(df)]


def chart_features(features):
    kind_tags = {"mask": "رمز إخفاء", "text": "كلمة نصية", "operational": "ميزة تشغيلية"}
    out = []
    for f in features:
        kind = "mask" if f["is_mask"] else f["kind"]
        item = {"key": f["feature"], "label": f["label"], "value": round(f["share"] * 100, 2),
                "display": f"{f['share'] * 100:.1f}%", "ltr": f["kind"] == "text",
                "tone": kind, "tag": kind_tags[kind]}
        if f["kind"] == "operational":
            item["code"] = f["feature"]  # keep the original column name beside the Arabic
        out.append(item)
    return out


def chart_silhouette(metrics):
    return [{"key": str(s["k"]), "label": f"K={s['k']}", "value": s["score"],
             "display": f"{s['score']:.4f}", "tone": "selected" if s["selected"] else "",
             "ltr": True} for s in silhouette_items(metrics)]


# ---------------------------------------------------------------------------
# Arabic display labels. Display only: data files, models and the API keep the
# original English class codes.
# ---------------------------------------------------------------------------
CLASS_LABELS_AR = {
    "successful_login": "تسجيل دخول ناجح",
    "routine_connection": "اتصال اعتيادي",
    "failed_login": "فشل تسجيل الدخول",
    "file_modification": "تعديل ملف",
    "password_guessing": "تخمين كلمة المرور",
    "port_scanning": "فحص المنافذ",
    "sql_injection_attempt": "محاولة حقن أوامر قاعدة البيانات",
    "path_traversal_attempt": "محاولة اجتياز المسارات",
}

# Masking tokens and what they stand for (shown as a legend, never substituted
# into the masked log text itself).
MASK_LEGEND = [
    ("<IP>", "عنوان شبكة مخفي"),
    ("<USER>", "مستخدم مخفي"),
    ("<DEST>", "وجهة مخفية"),
    ("<NUM>", "رقم مخفي"),
]


def class_label_ar(code):
    """Arabic name for a class code; unknown codes are returned unchanged."""
    return CLASS_LABELS_AR.get(code, code)


REASON_LABELS_AR = {
    "High-risk predicted event class": "فئة متوقعة عالية الخطورة",
    "Security-relevant event class": "فئة ذات صلة أمنية",
    "High event repetition": "تكرار مرتفع للحدث",
    "Repeated failed logins": "إخفاقات دخول متكررة",
    "Sensitive service affected": "خدمة حساسة متأثرة",
    "Routine activity with no elevated indicators": "نشاط اعتيادي بلا مؤشرات مرتفعة",
}


def reason_parts_ar(reason):
    """Split a stored priority reason into (Arabic, original English) pairs, for display."""
    parts = [p.strip() for p in str(reason).split(";") if p.strip()]
    return [(REASON_LABELS_AR.get(p, p), p) for p in parts]
