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


def load_test_evaluation():
    return json.loads(TEST_PATH.read_text(encoding="utf-8"))


def load_dev_metrics():
    return json.loads(DEV_PATH.read_text(encoding="utf-8"))


def load_dashboard_rows():
    return pd.read_csv(ROWS_PATH)


def priority_counts(df):
    return df["priority"].value_counts().to_dict()


def top_alerts(df, limit=50):
    ordered = (
        df.assign(_o=df["priority"].map(PRIORITY_ORDER))
        .sort_values(["_o", "record_id"])
        .drop(columns="_o")
        .head(limit)
    )
    return ordered.to_dict("records")