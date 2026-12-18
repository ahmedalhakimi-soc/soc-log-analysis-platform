"""BETH anomaly detection: features, no label leakage, one-time test evaluation,
threshold from validation only, the page, and the frozen syslog files untouched.

The BETH files themselves are not in the repository. These tests build a tiny
file with the same columns in a temporary folder; it is a test fixture only,
never used for a reported number.
"""
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from app import app as flask_app
from src import beth

FROZEN = ["models/classifier.joblib", "models/cluster.joblib", "reports/test_evaluation.json",
          "reports/dashboard_rows.csv", "data/generated/dev_logs.csv", "data/generated/test_logs.csv"]


def fixture_split(n, evil_share, seed):
    r = np.random.default_rng(seed)
    evil = (r.random(n) < evil_share).astype(int)
    normal_user = r.choice([0, 100, 1000], n, p=[0.6, 0.3, 0.1])
    return pd.DataFrame({
        "timestamp": np.arange(n) * 0.01,
        "processId": np.where(evil, r.integers(3000, 9000, n), r.choice([1, 2, 500, 700], n)),
        "threadId": 1,
        "parentProcessId": np.where(evil, r.integers(3000, 9000, n), r.choice([0, 1, 2, 400], n)),
        "userId": np.where(evil, 1001, normal_user),
        "mountNamespace": np.where(evil | (r.random(n) < 0.1), 4026532231, 4026531840),
        "processName": np.where(evil, "sh", "systemd"),
        "hostName": "honeypot-host-01",
        "eventId": np.where(evil, r.choice([41, 42, 59], n), r.choice([1005, 257, 3, 41], n)),
        "eventName": "event",
        "stackAddresses": "[]",
        "argsNum": r.integers(0, 5, n),
        "returnValue": np.where(evil, r.integers(-2, 3, n), r.integers(-1, 2, n)),
        "args": "[]",
        "sus": np.maximum(evil, (r.random(n) < 0.03).astype(int)),
        "evil": evil,
    })


@pytest.fixture
def beth_dir(tmp_path):
    d = tmp_path / "beth"
    d.mkdir()
    fixture_split(1500, 0.0, 1).to_csv(d / beth.FILES["train"], index=False)
    fixture_split(600, 0.0, 2).to_csv(d / beth.FILES["validation"], index=False)
    fixture_split(600, 0.3, 3).to_csv(d / beth.FILES["test"], index=False)
    return d


def run_fixture(beth_dir, tmp_path, **kw):
    return beth.run(beth_dir=beth_dir, model_path=tmp_path / "m.joblib",
                    result_path=tmp_path / "r.json", **kw)


def test_features_follow_the_documented_rules():
    df = pd.DataFrame({"processId": [1, 5000], "parentProcessId": [0, 4000], "userId": [0, 1001],
                       "mountNamespace": [4026531840, 4026532231], "eventId": [3, 59],
                       "argsNum": [2, 4], "returnValue": [0, -13], "sus": [0, 1], "evil": [0, 1]})
    f = beth.build_features(df)
    assert list(f.columns) == beth.FEATURES
    assert f.iloc[0].tolist() == [1, 1, 1, 1, 3, 2, 0]
    assert f.iloc[1].tolist() == [0, 0, 0, 0, 59, 4, -1]


def test_labels_never_reach_the_features():
    df = fixture_split(200, 0.3, 7)
    flipped = df.assign(sus=1 - df["sus"], evil=1 - df["evil"])
    pd.testing.assert_frame_equal(beth.build_features(df), beth.build_features(flipped))
    assert not {"sus", "evil", "processName", "hostName"} & set(beth.FEATURES)


def test_run_writes_report_with_metrics(beth_dir, tmp_path):
    report = run_fixture(beth_dir, tmp_path)
    saved = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert saved == report
    assert (tmp_path / "m.joblib").exists()
    assert report["threshold"]["chosen_on"] == "validation"
    assert report["model"]["fitted_on"] == "train"
    assert report["splits"]["test"]["events"] == 600
    for key in ("auroc", "precision", "recall", "f1", "tp", "fp", "fn", "tn"):
        assert key in report["test"]["evil"]
    ev = report["test"]["evil"]
    assert ev["tp"] + ev["fp"] + ev["fn"] + ev["tn"] == 600
    assert 0.03 <= report["validation"]["alert_rate"] <= 0.07
    assert "hostName" not in json.dumps(report) and "honeypot-host-01" not in json.dumps(report)


def test_threshold_does_not_depend_on_test_labels(beth_dir, tmp_path):
    first = run_fixture(beth_dir, tmp_path)
    test_file = beth_dir / beth.FILES["test"]
    df = pd.read_csv(test_file)
    df["evil"] = np.random.default_rng(0).permutation(df["evil"].to_numpy())
    df.to_csv(test_file, index=False)
    second = run_fixture(beth_dir, tmp_path, force=True)
    assert first["threshold"]["value"] == second["threshold"]["value"]
    assert first["test"]["alert_rate"] == second["test"]["alert_rate"]


def test_test_file_is_evaluated_once_unless_forced(beth_dir, tmp_path):
    run_fixture(beth_dir, tmp_path)
    with pytest.raises(beth.BethError, match="evaluated once"):
        run_fixture(beth_dir, tmp_path)


def test_missing_files_and_columns_give_clear_errors(tmp_path, beth_dir):
    with pytest.raises(beth.BethError, match="labelled_training_data.csv"):
        beth.run(beth_dir=tmp_path / "empty", result_path=tmp_path / "x.json")
    bad = tmp_path / "bad.csv"
    pd.DataFrame({"processId": [1]}).to_csv(bad, index=False)
    with pytest.raises(beth.BethError, match="missing columns"):
        beth.load_split(bad)


def test_page_without_result_shows_no_numbers(monkeypatch, tmp_path):
    monkeypatch.setattr(beth, "RESULT_PATH", tmp_path / "none.json")
    monkeypatch.setattr(beth, "BETH_DIR", tmp_path / "none")
    html = flask_app.test_client().get("/anomaly").get_data(as_text=True)
    assert "لم يُشغَّل تقييم BETH بعد" in html
    assert "labelled_testing_data.csv" in html
    assert "kpi-value" not in html


def test_page_with_result_shows_saved_numbers(monkeypatch, beth_dir, tmp_path):
    report = run_fixture(beth_dir, tmp_path)
    monkeypatch.setattr(beth, "RESULT_PATH", tmp_path / "r.json")
    client = flask_app.test_client()
    html = client.get("/anomaly").get_data(as_text=True)
    assert "%.4f" % report["test"]["evil"]["precision"] in html
    assert "{:,}".format(report["splits"]["train"]["events"]) in html
    assert "honeypot-host-01" not in html
    assert 'class="nav-anomaly active"' in html
    client.set_cookie("lang", "en")
    assert "Anomaly detection on real data" in client.get("/anomaly").get_data(as_text=True)


def test_sidebar_links_to_anomaly_page():
    html = flask_app.test_client().get("/").get_data(as_text=True)
    assert 'class="nav-anomaly"' in html and "كشف الشذوذ" in html


def test_beth_run_leaves_frozen_syslog_files_unchanged(beth_dir, tmp_path):
    def digest():
        return {p: hashlib.sha256((beth.ROOT / p).read_bytes()).hexdigest() for p in FROZEN}
    before = digest()
    run_fixture(beth_dir, tmp_path)
    assert digest() == before
