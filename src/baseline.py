"""Rule-based baseline classifier for synthetic security logs."""

import json
from pathlib import Path

import pandas as pd

from sklearn.metrics import accuracy_score, f1_score, confusion_matrix

from src.classify import split_dev
from src.features import mask_text


ROOT = Path(__file__).resolve().parents[1]

DEV_PATH = ROOT / "data/generated/dev_logs.csv"
REPORT_PATH = ROOT / "reports/baseline_metrics.json"


def predict_baseline(text):

    text = mask_text(str(text)).lower()

    rules = [
        (
            "sql_injection_attempt",
            ["sql keyword", "sql injection", "query parameter"],
        ),
        (
            "path_traversal_attempt",
            ["directory traversal", "request path"],
        ),
        (
            "port_scanning",
            ["ports probed", "syn scan", "port scan"],
        ),
        (
            "password_guessing",
            ["brute force", "repeated failed password"],
        ),
        (
            "successful_login",
            ["authentication success", "login accepted"],
        ),
        (
            "failed_login",
            ["failed password", "invalid credentials"],
        ),
        (
            "file_modification",
            ["modified", "attribute change"],
        ),
        (
            "routine_connection",
            ["connection established", "keepalive", "backup agent"],
        ),
    ]

    for label, keywords in rules:
        if any(keyword in text for keyword in keywords):
            return label

    return "routine_connection"


def main():

    df = pd.read_csv(DEV_PATH)

    _, val_df = split_dev(df)

    assert len(val_df) == 480

    y_true = val_df["event_class"]
    predictions = val_df["event_text"].map(predict_baseline)

    labels = sorted(df["event_class"].unique().tolist())

    metrics = {
        "model": "keyword_baseline",
        "evaluation_set": "development_validation",
        "validation_records": len(val_df),
        "accuracy": float(
            accuracy_score(y_true, predictions)
        ),
        "macro_f1": float(
            f1_score(
                y_true,
                predictions,
                labels=labels,
                average="macro",
                zero_division=0,
            )
        ),
        "labels": labels,
        "confusion_matrix": confusion_matrix(
            y_true,
            predictions,
            labels=labels,
        ).tolist(),
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    REPORT_PATH.write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(metrics, indent=2))
    print("DAY 5 BASELINE COMPLETED")


if __name__ == "__main__":
    main()