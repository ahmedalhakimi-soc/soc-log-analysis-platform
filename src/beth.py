"""Real-data anomaly detection on BETH (separate from the syslog pipeline).

BETH: kernel-level process events recorded on real honeypot hosts, with two
human labels per event: ``sus`` (suspicious) and ``evil`` (part of an attack).
Highnam et al., "BETH Dataset: Real Cybersecurity Data for Anomaly Detection
Research", ICML 2021 workshop. Data: https://www.kaggle.com/datasets/katehighnam/beth-dataset

What this module does, and what it does not:
* It never touches the syslog models, data or frozen results.
* Isolation Forest is fitted on the training file only. The labels ``sus`` and
  ``evil`` are never features.
* The alert threshold is fixed on the validation file only (a 5% alert budget:
  the 95th percentile of validation scores). The test file is scored once, after
  that, and only then are its labels read.
* The per-event features follow the preprocessing the BETH authors describe
  (process/parent/user/mount flags, eventId, argsNum, sign of returnValue).
"""
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BETH_DIR = ROOT / "data" / "beth"
FILES = {
    "train": "labelled_training_data.csv",
    "validation": "labelled_validation_data.csv",
    "test": "labelled_testing_data.csv",
}
MODEL_PATH = ROOT / "models" / "beth_iforest.joblib"
RESULT_PATH = ROOT / "reports" / "beth_evaluation.json"

SEED = 28
N_ESTIMATORS = 100
ALERT_BUDGET = 0.05  # share of validation events allowed to raise an alert
DEFAULT_MOUNT_NAMESPACE = 4026531840

INPUT_COLUMNS = ["processId", "parentProcessId", "userId", "mountNamespace", "eventId",
                 "argsNum", "returnValue"]
LABEL_COLUMNS = ["sus", "evil"]
CONTEXT_COLUMNS = ["processName", "eventName"]
FEATURES = ["is_system_process", "is_system_parent", "is_system_user", "is_default_mount",
            "event_id", "args_num", "return_sign"]
FEATURE_LABELS = {
    "is_system_process": ("عملية نظام (المعرّف 0 أو 1 أو 2)", "System process (id 0, 1 or 2)"),
    "is_system_parent": ("أب العملية عملية نظام", "Parent is a system process"),
    "is_system_user": ("مستخدم نظام (المعرّف أقل من 1000)", "System user (id below 1000)"),
    "is_default_mount": ("مساحة التركيب الافتراضية", "Default mount namespace"),
    "event_id": ("رقم الحدث (استدعاء النظام)", "Event id (system call)"),
    "args_num": ("عدد المعاملات", "Number of arguments"),
    "return_sign": ("إشارة قيمة الرجوع (سالب/صفر/موجب)", "Sign of the return value (-/0/+)"),
}


class BethError(Exception):
    """A clear, user-facing problem with the BETH files."""


def file_paths(beth_dir=None):
    base = Path(beth_dir) if beth_dir else BETH_DIR
    return {k: base / v for k, v in FILES.items()}


def missing_files(beth_dir=None):
    return [p.name for p in file_paths(beth_dir).values() if not p.exists()]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_split(path):
    cols = INPUT_COLUMNS + LABEL_COLUMNS + CONTEXT_COLUMNS
    try:
        df = pd.read_csv(path, usecols=lambda c: c in cols)
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        raise BethError(f"cannot read {Path(path).name}: {exc}") from exc
    missing = [c for c in INPUT_COLUMNS + LABEL_COLUMNS if c not in df.columns]
    if missing:
        raise BethError(f"{Path(path).name} is missing columns: {', '.join(missing)}")
    for c in INPUT_COLUMNS + LABEL_COLUMNS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    bad = int(df[INPUT_COLUMNS + LABEL_COLUMNS].isna().any(axis=1).sum())
    if bad:
        raise BethError(f"{Path(path).name} has {bad} rows with non-numeric values")
    return df


def build_features(df):
    """Seven per-event features. Labels and names are never used."""
    return pd.DataFrame({
        "is_system_process": df["processId"].isin([0, 1, 2]).astype(int),
        "is_system_parent": df["parentProcessId"].isin([0, 1, 2]).astype(int),
        "is_system_user": (df["userId"] < 1000).astype(int),
        "is_default_mount": (df["mountNamespace"] == DEFAULT_MOUNT_NAMESPACE).astype(int),
        "event_id": df["eventId"].astype(int),
        "args_num": df["argsNum"].astype(int),
        "return_sign": np.sign(df["returnValue"]).astype(int),
    }, index=df.index)[FEATURES]


def fit_detector(train_features, seed=SEED):
    from sklearn.ensemble import IsolationForest
    model = IsolationForest(n_estimators=N_ESTIMATORS, random_state=seed, n_jobs=1)
    model.fit(train_features)
    return model


def anomaly_scores(model, features):
    """Higher means more anomalous."""
    return -model.score_samples(features)


def threshold_from_validation(validation_scores, budget=ALERT_BUDGET):
    return float(np.quantile(validation_scores, 1 - budget))


def _rates(y, alert):
    y = np.asarray(y).astype(int)
    alert = np.asarray(alert).astype(int)
    tp = int(((alert == 1) & (y == 1)).sum())
    fp = int(((alert == 1) & (y == 0)).sum())
    fn = int(((alert == 0) & (y == 1)).sum())
    tn = int(((alert == 0) & (y == 0)).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(precision, 4),
            "recall": round(recall, 4), "f1": round(f1, 4), "false_positive_rate": round(fpr, 4)}


def _ranking(y, scores):
    from sklearn.metrics import average_precision_score, roc_auc_score
    y = np.asarray(y).astype(int)
    if y.min() == y.max():
        return {"auroc": None, "average_precision": None}
    return {"auroc": round(float(roc_auc_score(y, scores)), 4),
            "average_precision": round(float(average_precision_score(y, scores)), 4)}


def _roc_points(y, scores, n=20):
    from sklearn.metrics import roc_curve
    y = np.asarray(y).astype(int)
    if y.min() == y.max():
        return []
    fpr, tpr, _ = roc_curve(y, scores)
    idx = np.unique(np.linspace(0, len(fpr) - 1, n).astype(int))
    return [{"fpr": round(float(fpr[i]), 4), "tpr": round(float(tpr[i]), 4)} for i in idx]


def split_summary(df):
    return {"events": int(len(df)), "sus": int(df["sus"].sum()), "evil": int(df["evil"].sum()),
            "evil_share": round(float(df["evil"].mean()), 4) if len(df) else 0.0}


def top_alert_processes(df, alert, top=8):
    """Process names (programs, not people) most often flagged on the test file."""
    if "processName" not in df.columns:
        return []
    flagged = df.loc[np.asarray(alert, dtype=bool)]
    out = []
    for name, group in flagged.groupby("processName"):
        out.append({"process": str(name)[:40], "alerts": int(len(group)),
                    "evil": int(group["evil"].sum())})
    return sorted(out, key=lambda r: (-r["alerts"], r["process"]))[:top]


def run(beth_dir=None, model_path=None, result_path=None, force=False):
    """Fit on train, fix the threshold on validation, score test once. Writes the
    model and a JSON report. Refuses to overwrite an existing report unless forced,
    so the test file is not evaluated repeatedly while tuning."""
    result_path = Path(result_path) if result_path else RESULT_PATH
    model_path = Path(model_path) if model_path else MODEL_PATH
    if result_path.exists() and not force:
        raise BethError(f"{result_path.name} already exists; the test file is evaluated once. "
                        "Use --force only for a deliberate, documented re-run.")
    missing = missing_files(beth_dir)
    if missing:
        raise BethError("missing BETH files: " + ", ".join(missing))
    paths = file_paths(beth_dir)
    started = time.perf_counter()

    train = load_split(paths["train"])
    validation = load_split(paths["validation"])
    model = fit_detector(build_features(train))
    val_scores = anomaly_scores(model, build_features(validation))
    threshold = threshold_from_validation(val_scores)

    # Test is read only now, after the model and threshold are fixed.
    test = load_split(paths["test"])
    test_scores = anomaly_scores(model, build_features(test))
    test_alert = test_scores >= threshold

    # Simple rule baseline from the same paper's feature list: flag non-system users.
    baseline_alert = (test["userId"] >= 1000).to_numpy()

    report = {
        "dataset": "BETH (Highnam et al., 2021)",
        "source": "https://www.kaggle.com/datasets/katehighnam/beth-dataset",
        "model": {"type": "IsolationForest", "n_estimators": N_ESTIMATORS, "random_state": SEED,
                  "features": FEATURES, "fitted_on": "train"},
        "threshold": {"rule": f"95th percentile of validation scores ({ALERT_BUDGET:.0%} alert budget)",
                      "value": round(threshold, 6), "chosen_on": "validation"},
        "splits": {"train": split_summary(train), "validation": split_summary(validation),
                   "test": split_summary(test)},
        "validation": {"alert_rate": round(float((val_scores >= threshold).mean()), 4),
                       "sus": _ranking(validation["sus"], val_scores)},
        "test": {
            "evil": {**_ranking(test["evil"], test_scores), **_rates(test["evil"], test_alert)},
            "sus": {**_ranking(test["sus"], test_scores), **_rates(test["sus"], test_alert)},
            "alert_rate": round(float(test_alert.mean()), 4),
            "roc_evil": _roc_points(test["evil"], test_scores),
        },
        "baseline_non_system_user": {"evil": _rates(test["evil"], baseline_alert),
                                     "sus": _rates(test["sus"], baseline_alert)},
        "top_alert_processes": top_alert_processes(test, test_alert),
        "files_sha256": {k: sha256(p) for k, p in paths.items()},
        "seconds": round(time.perf_counter() - started, 2),
    }

    import joblib
    Path(model_path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_path)
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def load_result(path=None):
    path = Path(path) if path else RESULT_PATH
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


SAMPLES_PATH = ROOT / "reports" / "beth_alert_samples.csv"
VIEWS_PATH = ROOT / "reports" / "beth_views.json"
CELL_LABELS = {
    "tp": ("خبيث، نُبّه عليه", "Evil, alerted"),
    "fp": ("سليم، نُبّه عليه (إنذار كاذب)", "Benign, alerted (false alarm)"),
    "fn": ("خبيث، فات", "Evil, missed"),
    "tn": ("سليم، بلا تنبيه", "Benign, no alert"),
}
ANALYST_SAMPLE_FIELDS = ("timestamp", "hostName", "processId", "parentProcessId", "userId")


def load_views(path=None):
    path = Path(path) if path else VIEWS_PATH
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def load_samples(path=None):
    path = Path(path) if path else SAMPLES_PATH
    if not path.exists():
        return []
    df = pd.read_csv(path, dtype={"hostName": str, "processName": str, "eventName": str})
    return df.to_dict("records")


def hist_chart(views, lang="ar"):
    """Histogram bins as shares of each series (validation, test benign, test evil),
    so series of very different sizes can be compared. Counts stay in the table."""
    if not views:
        return []
    names = {"validation": ("التحقق", "Validation"), "test_benign": ("اختبار: سليم", "Test: benign"),
             "test_evil": ("اختبار: خبيث", "Test: evil")}
    tones = {"validation": "validation", "test_benign": "benign", "test_evil": "evil"}
    totals = {k: sum(v) or 1 for k, v in views["hist"].items()}
    bins = views["bins"]
    items = []
    for i in range(len(bins) - 1):
        series = []
        for key in ("validation", "test_benign", "test_evil"):
            n = views["hist"][key][i]
            series.append({"name": names[key][1 if lang == "en" else 0], "tone": tones[key], "n": n,
                           "share": round(n / totals[key], 4)})
        items.append({"label": f"{bins[i]:.3f}–{bins[i + 1]:.3f}", "from": bins[i], "to": bins[i + 1],
                      "series": series, "above": bins[i] >= views["threshold"]})
    return items


def roc_chart(result, views=None):
    """ROC points for the test file: the 51-point curve from beth_views.json when it
    exists, else the 20 points saved with the evaluation."""
    points = (views or {}).get("roc") or ((result or {}).get("test", {}).get("roc_evil") or [])
    return [{"x": p["fpr"], "y": p["tpr"]} for p in points]


def roc_knee(points):
    """The largest single TPR jump between two neighbouring ROC points, read from the
    saved curve (so the page never states a hand-written position)."""
    best = None
    for a, b in zip(points, points[1:]):
        jump = b["y"] - a["y"]
        if best is None or jump > best["jump"]:
            best = {"fpr_from": a["x"], "fpr_to": b["x"], "tpr_from": a["y"], "tpr_to": b["y"], "jump": jump}
    return best


def top_evil_event(views, result):
    """The event type holding the most evil test events, and its share of all evil."""
    events = (views or {}).get("events") or []
    total = ((result or {}).get("splits", {}).get("test", {}) or {}).get("evil")
    if not events or not total:
        return None
    top = max(events, key=lambda e: e["evil"])
    return {"event": top["event"], "evil": top["evil"], "share": top["evil"] / total}
