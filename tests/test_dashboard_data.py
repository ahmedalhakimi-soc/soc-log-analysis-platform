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