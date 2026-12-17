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