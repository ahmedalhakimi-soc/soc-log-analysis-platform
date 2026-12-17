"""Read-only data loading for the dashboard.

Every value shown in the UI comes from a file in reports/.
Nothing here trains, evaluates, or recomputes scientific results.
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"

ROWS_PATH = REPORTS / "dashboard_rows.csv"
TEST_PATH = REPORTS / "test_evaluation.json"
DEV_PATH = REPORTS / "dev_metrics.json"

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}

VERDICT_LABELS = {"useful": "مفيدة", "not_useful": "غير مفيدة"}

PRIORITY_LABELS = {"high": "مرتفعة", "medium": "متوسطة", "low": "منخفضة"}


def load_test_evaluation():
    return json.loads(TEST_PATH.read_text(encoding="utf-8"))


def load_dev_metrics():
    return json.loads(DEV_PATH.read_text(encoding="utf-8"))


def load_dashboard_rows():
    return pd.read_csv(ROWS_PATH)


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