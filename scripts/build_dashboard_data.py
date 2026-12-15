"""Build dashboard rows from DEVELOPMENT records only.

Display only. Not an evaluation. The test set is not used here.
Predicted class comes from the frozen classifier; priority comes from src/priority.py.
"""
import sys
from pathlib import Path

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import build_feature_frame  # noqa: E402
from src.priority import assign_priority  # noqa: E402

DEV_PATH = ROOT / "data" / "generated" / "dev_logs.csv"
MODEL_PATH = ROOT / "models" / "classifier.joblib"
OUT_PATH = ROOT / "reports" / "dashboard_rows.csv"


def main():
    dev = pd.read_csv(DEV_PATH)
    model = joblib.load(MODEL_PATH)

    predicted = model.predict(build_feature_frame(dev))

    rows = []
    for i, (_, r) in enumerate(dev.iterrows()):
        priority, reason = assign_priority(
            predicted[i],
            int(r["repetition_count"]),
            int(r["failed_login_count"]),
            str(r["service"]),
        )
        rows.append({
            "record_id": r["record_id"],
            "predicted_class": predicted[i],
            "priority": priority,
            "reason": reason,
            "source": "development_display_only",
        })

    out = pd.DataFrame(rows)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_PATH, index=False)

    print(out["priority"].value_counts().to_string())
    print(f"Wrote {OUT_PATH} ({len(out)} rows)")


if __name__ == "__main__":
    main()