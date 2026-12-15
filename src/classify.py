"""Day 3: Train and validate the Random Forest classifier."""

import json
from pathlib import Path

import joblib
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from src.features import build_feature_frame


ROOT = Path(__file__).resolve().parents[1]

SEED = 28

DEV_PATH = ROOT / "data" / "generated" / "dev_logs.csv"
MODEL_PATH = ROOT / "models" / "classifier.joblib"
METRICS_PATH = ROOT / "reports" / "dev_metrics.json"

NUMERIC_FEATURES = [
    "proto_TCP",
    "proto_UDP",
    "repetition_count",
    "failed_login_count",
    "hour",
]


def split_dev(df):
    return train_test_split(
        df,
        test_size=0.20,
        random_state=SEED,
        stratify=df["event_class"],
    )


def build_classifier():

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "text",
                TfidfVectorizer(
                    lowercase=True,
                    ngram_range=(1, 2),
                ),
                "event_text_masked",
            ),
            (
                "operational",
                "passthrough",
                NUMERIC_FEATURES,
            ),
        ],
        remainder="drop",
    )

    classifier = RandomForestClassifier(
        n_estimators=200,
        random_state=SEED,
        class_weight="balanced",
        n_jobs=1,
    )

    return Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", classifier),
    ])


def main():

    df = pd.read_csv(DEV_PATH)

    assert len(df) == 2400
    assert df["event_class"].nunique() == 8

    train_df, val_df = split_dev(df)

    assert len(train_df) == 1920
    assert len(val_df) == 480

    assert set(train_df["record_id"]).isdisjoint(
        val_df["record_id"]
    )

    X_train = build_feature_frame(train_df)
    X_val = build_feature_frame(val_df)

    y_train = train_df["event_class"]
    y_val = val_df["event_class"]

    model = build_classifier()

    print("Training Random Forest...")

    model.fit(X_train, y_train)

    predictions = model.predict(X_val)

    labels = sorted(y_train.unique().tolist())

    metrics = {
        "evaluation_set": "development_validation",
        "random_state": SEED,
        "training_records": len(train_df),
        "validation_records": len(val_df),
        "accuracy": float(
            accuracy_score(y_val, predictions)
        ),
        "macro_f1": float(
            f1_score(
                y_val,
                predictions,
                labels=labels,
                average="macro",
                zero_division=0,
            )
        ),
        "labels": labels,
        "confusion_matrix": confusion_matrix(
            y_val,
            predictions,
            labels=labels,
        ).tolist(),
    }

    MODEL_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    METRICS_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    joblib.dump(model, MODEL_PATH)

    METRICS_PATH.write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(metrics, indent=2))

    print("Model saved:", MODEL_PATH)
    print("Metrics saved:", METRICS_PATH)
    print("DAY 3 TRAINING COMPLETED")


if __name__ == "__main__":
    main()