"""Day 6: one-time evaluation on the independent test set.

Refuses to run if reports/test_evaluation.json already exists.
Loads the frozen classifier. Does not retrain, tune, or read thresholds from the test set.
"""
import json
import sys
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import build_feature_frame  # noqa: E402
from src.baseline import predict_baseline  # noqa: E402

MODEL_PATH = ROOT / "models" / "classifier.joblib"
TEST_PATH = ROOT / "data" / "generated" / "test_logs.csv"
OUT_PATH = ROOT / "reports" / "test_evaluation.json"


def main():
    if OUT_PATH.exists():
        sys.exit(
            f"REFUSED: {OUT_PATH.name} already exists. "
            "The test set is evaluated once. Do not re-run."
        )

    model = joblib.load(MODEL_PATH)
    test = pd.read_csv(TEST_PATH)
    assert len(test) == 600
    assert test["event_class"].nunique() == 8

    X_test = build_feature_frame(test)
    y_test = test["event_class"]

    labels = sorted(y_test.unique().tolist())

    pred_model = model.predict(X_test)
    pred_base = [predict_baseline(t) for t in test["event_text"]]

    def scores(y_true, y_pred):
        return {
            "accuracy": float(accuracy_score(y_true, y_pred)),
            "macro_f1": float(
                f1_score(y_true, y_pred, labels=labels,
                         average="macro", zero_division=0)
            ),
            "confusion_matrix": confusion_matrix(
                y_true, y_pred, labels=labels
            ).tolist(),
        }

    result = {
        "evaluation_set": "independent_test",
        "test_records": len(test),
        "labels": labels,
        "classifier": scores(y_test, pred_model),
        "keyword_baseline": scores(y_test, pred_base),
        "note": "Evaluated once. Any change after this point must be reported as a limitation.",
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    print(json.dumps({
        "classifier_macro_f1": result["classifier"]["macro_f1"],
        "baseline_macro_f1": result["keyword_baseline"]["macro_f1"],
    }, indent=2))
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    main()