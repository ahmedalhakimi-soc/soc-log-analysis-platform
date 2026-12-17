"""Build dashboard rows from DEVELOPMENT records only.

Display only. Not an evaluation. The test set is not used here.
Predicted class comes from the frozen classifier; priority comes from src/priority.py.
Cluster comes from the frozen K-Means pipeline (models/cluster.joblib, predict only,
no refit); its verdict comes from the manual review in reports/cluster_review.md.
Only the MASKED event text is written (no raw IPs or user names), for the detail page.
"""
import re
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
CLUSTER_MODEL_PATH = ROOT / "models" / "cluster.joblib"
REVIEW_PATH = ROOT / "reports" / "cluster_review.md"
OUT_PATH = ROOT / "reports" / "dashboard_rows.csv"

_VERDICT_RE = re.compile(r"^## Cluster (\d+)\s*\n- Verdict: (.+?)\s*$", re.MULTILINE)


def load_cluster_verdicts(path=REVIEW_PATH):
    """Map cluster id -> 'useful' / 'not_useful', read from the manual review."""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    verdicts = {
        int(k): v.strip().lower().replace(" ", "_")
        for k, v in _VERDICT_RE.findall(text)
    }
    if not verdicts:
        raise ValueError(f"no cluster verdicts found in {path}")
    return verdicts


def main():
    dev = pd.read_csv(DEV_PATH)
    model = joblib.load(MODEL_PATH)
    cluster_model = joblib.load(CLUSTER_MODEL_PATH)
    verdicts = load_cluster_verdicts()

    features = build_feature_frame(dev)
    predicted = model.predict(features)
    clusters = cluster_model.predict(features)

    rows = []
    for i, (_, r) in enumerate(dev.iterrows()):
        priority, reason = assign_priority(
            predicted[i],
            int(r["repetition_count"]),
            int(r["failed_login_count"]),
            str(r["service"]),
        )
        cluster = int(clusters[i])
        rows.append({
            "record_id": r["record_id"],
            "predicted_class": predicted[i],
            "cluster": cluster,
            "cluster_verdict": verdicts[cluster],
            "priority": priority,
            "reason": reason,
            "event_text_masked": features.at[r.name, "event_text_masked"],
            "service": r["service"],
            "protocol": r["protocol"],
            "repetition_count": int(r["repetition_count"]),
            "failed_login_count": int(r["failed_login_count"]),
            "hour": int(features.at[r.name, "hour"]),
            "source": "development_display_only",
        })

    out = pd.DataFrame(rows)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_PATH, index=False)

    print(out["priority"].value_counts().to_string())
    print(out["cluster"].value_counts().sort_index().to_string())
    print(f"Wrote {OUT_PATH} ({len(out)} rows)")


if __name__ == "__main__":
    main()
