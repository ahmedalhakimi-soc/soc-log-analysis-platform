r"""Build the display files for the BETH page from the saved detector.

Reads models/beth_iforest.joblib, the threshold in reports/beth_evaluation.json and
the BETH validation and test files. It does NOT fit anything and does NOT change
beth_evaluation.json: the metrics there stay the one-time evaluation. It writes:

  reports/beth_alert_samples.csv  ten random test events (seed 28) from each cell of
                                  the confusion matrix, with their raw fields; the
                                  dashboard hides host names and ids unless the local
                                  analyst mode is switched on
  reports/beth_views.json         score histograms (validation, test benign, test
                                  evil), the ROC curve on 51 evenly spaced false
                                  positive rates, and alerts per event name on test

Usage (after scripts\run_beth.py):
    .\.venv\Scripts\python.exe scripts\build_beth_views.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import beth  # noqa: E402

SAMPLES_PATH = ROOT / "reports" / "beth_alert_samples.csv"
VIEWS_PATH = ROOT / "reports" / "beth_views.json"
SAMPLE_COLUMNS = ["timestamp", "hostName", "processId", "parentProcessId", "userId", "processName",
                  "eventName", "eventId", "argsNum", "returnValue"]
PER_CELL = 10
BINS = 24


def cell_name(alert, evil):
    return {(True, True): "tp", (True, False): "fp", (False, True): "fn", (False, False): "tn"}[(alert, evil)]


def build(beth_dir=None, model_path=None, result_path=None, samples_path=SAMPLES_PATH,
          views_path=VIEWS_PATH):
    import joblib
    result = beth.load_result(result_path)
    if result is None:
        raise beth.BethError("run scripts/run_beth.py first (reports/beth_evaluation.json is missing)")
    model = joblib.load(model_path or beth.MODEL_PATH)
    paths = beth.file_paths(beth_dir)
    threshold = result["threshold"]["value"]

    validation = beth.load_split(paths["validation"])
    test = pd.read_csv(paths["test"], usecols=lambda c: c in SAMPLE_COLUMNS + beth.INPUT_COLUMNS
                       + beth.LABEL_COLUMNS)
    val_scores = beth.anomaly_scores(model, beth.build_features(validation))
    scores = beth.anomaly_scores(model, beth.build_features(test))
    alert = scores >= threshold
    evil = test["evil"].to_numpy().astype(bool)

    # Guard: the saved metrics must be reproduced exactly by this model and threshold.
    tp = int((alert & evil).sum())
    if tp != result["test"]["evil"]["tp"]:
        raise beth.BethError("the saved model does not reproduce beth_evaluation.json")

    test = test.assign(score=np.round(scores, 6), alert=alert.astype(int))
    test["cell"] = [cell_name(a, e) for a, e in zip(alert, evil)]
    picks = []
    for cell in ("tp", "fp", "fn", "tn"):
        group = test[test["cell"] == cell]
        if len(group):
            picks.append(group.sample(n=min(PER_CELL, len(group)), random_state=beth.SEED))
    samples = pd.concat(picks)[["cell"] + SAMPLE_COLUMNS + ["score", "alert", "sus", "evil"]]
    samples["processName"] = samples["processName"].astype(str).str.slice(0, 40)
    samples_path = Path(samples_path)
    samples_path.parent.mkdir(parents=True, exist_ok=True)
    samples.to_csv(samples_path, index=False)

    lo = float(min(val_scores.min(), scores.min()))
    hi = float(max(val_scores.max(), scores.max()))
    edges = np.linspace(lo, hi, BINS + 1)

    def hist(values):
        return [int(n) for n in np.histogram(values, bins=edges)[0]]

    events = (test.groupby("eventName")
              .agg(events=("evil", "size"), alerts=("alert", "sum"), evil=("evil", "sum"))
              .sort_values("events", ascending=False).head(10).reset_index())
    from sklearn.metrics import roc_curve
    fpr, tpr, _ = roc_curve(evil.astype(int), scores)
    grid = np.linspace(0, 1, 51)
    roc = [{"fpr": round(float(x), 4), "tpr": round(float(np.interp(x, fpr, tpr)), 4)} for x in grid]

    views = {
        "threshold": threshold,
        "bins": [round(float(e), 4) for e in edges],
        "hist": {"validation": hist(val_scores), "test_benign": hist(scores[~evil]),
                 "test_evil": hist(scores[evil])},
        "roc": roc,
        "events": [{"event": str(r.eventName)[:40], "events": int(r.events), "alerts": int(r.alerts),
                    "evil": int(r.evil)} for r in events.itertuples()],
        "samples_per_cell": PER_CELL,
        "seed": beth.SEED,
    }
    views_path = Path(views_path)
    views_path.write_text(json.dumps(views, indent=2, ensure_ascii=False), encoding="utf-8")
    return views, samples


def main():
    try:
        views, samples = build()
    except beth.BethError as err:
        sys.exit(f"BETH: {err}")
    print(f"wrote {len(samples)} sample events and {len(views['events'])} event-name rows")


if __name__ == "__main__":
    main()
