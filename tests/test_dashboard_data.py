from src.dashboard_data import (
    load_dashboard_rows,
    load_test_evaluation,
    priority_counts,
    top_alerts,
)


def test_priority_counts_match_file():
    df = load_dashboard_rows()
    assert priority_counts(df) == {"medium": 1396, "high": 600, "low": 404}


def test_test_metrics_are_frozen_values():
    t = load_test_evaluation()
    assert round(t["classifier"]["macro_f1"], 4) == 0.7485
    assert round(t["keyword_baseline"]["macro_f1"], 4) == 0.1142


def test_top_alerts_are_sorted_by_priority():
    rows = top_alerts(load_dashboard_rows(), limit=50)
    order = {"high": 0, "medium": 1, "low": 2}
    ranks = [order[r["priority"]] for r in rows]
    assert ranks == sorted(ranks)
    assert len(rows) == 50

# --- Cluster column (frozen K-Means, predict only) -------------------------

import json  # noqa: E402
from pathlib import Path  # noqa: E402

import pandas as pd  # noqa: E402

from src.dashboard_data import cluster_summary  # noqa: E402

_REPORTS = Path(__file__).resolve().parents[1] / "reports"
_DATA = Path(__file__).resolve().parents[1] / "data" / "generated"


def test_every_row_has_a_reviewed_cluster():
    df = load_dashboard_rows()
    assert df["cluster"].between(0, 3).all()
    assert set(df["cluster_verdict"]) <= {"useful", "not_useful"}


def test_cluster_sizes_match_frozen_cluster_metrics():
    df = load_dashboard_rows()
    frozen = json.loads((_REPORTS / "cluster_metrics.json").read_text(encoding="utf-8"))
    sizes = {str(k): int(v) for k, v in df["cluster"].value_counts().items()}
    assert sizes == frozen["cluster_sizes"]


def test_clusters_match_manually_reviewed_samples():
    df = load_dashboard_rows().set_index("record_id")
    samples = pd.read_csv(_REPORTS / "cluster_samples.csv")
    for rid, cluster in zip(samples["record_id"], samples["cluster"]):
        assert df.loc[rid, "cluster"] == cluster, rid


def test_cluster_verdicts_match_manual_review():
    by_cluster = {c["cluster"]: c["verdict"] for c in cluster_summary(load_dashboard_rows())}
    assert by_cluster == {0: "not_useful", 1: "not_useful", 2: "useful", 3: "useful"}


def test_dashboard_never_contains_test_records():
    df = load_dashboard_rows()
    test_ids = set(pd.read_csv(_DATA / "test_logs.csv")["record_id"])
    assert not set(df["record_id"]) & test_ids
    assert (df["source"] == "development_display_only").all()
