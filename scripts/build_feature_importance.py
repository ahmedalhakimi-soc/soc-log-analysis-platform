"""Global feature importance of the FROZEN Random Forest classifier.

Reads models/classifier.joblib only. Does not train, predict, or touch the test set.
Importance is scikit-learn's impurity-based feature_importances_ (mean decrease in
impurity over the 200 trees). It is global, not per record, and it is measured on
the training data the model saw, so it explains the model, not the problem.
"""
import sys
from pathlib import Path

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MODEL_PATH = ROOT / "models" / "classifier.joblib"
OUT_PATH = ROOT / "reports" / "feature_importance.csv"


def feature_importance(model):
    """Return a frame: feature, kind (text/operational), importance, sorted descending."""
    pre = model.named_steps["preprocessor"]
    rf = model.named_steps["classifier"]
    tfidf = pre.named_transformers_["text"]
    text_names = list(tfidf.get_feature_names_out())
    numeric_names = list(pre.transformers_[1][2])
    names = text_names + numeric_names
    kinds = ["text"] * len(text_names) + ["operational"] * len(numeric_names)
    if len(names) != len(rf.feature_importances_):
        raise ValueError("feature names do not match the model's inputs")
    out = pd.DataFrame({
        "feature": names,
        "kind": kinds,
        "importance": rf.feature_importances_,
    })
    return out.sort_values("importance", ascending=False, kind="stable").reset_index(drop=True)


def main():
    model = joblib.load(MODEL_PATH)
    out = feature_importance(model)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_PATH, index=False)
    print(out.head(15).to_string(index=False))
    print(f"Wrote {OUT_PATH} ({len(out)} features)")


if __name__ == "__main__":
    main()
