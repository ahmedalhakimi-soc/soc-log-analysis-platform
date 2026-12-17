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


# --- Phase 3: confusion matrix view, class counts, priority filter ---------

from src.dashboard_data import (  # noqa: E402
    class_counts,
    confusion_view,
    filter_by_priority,
)


def test_confusion_view_uses_frozen_matrix_unchanged():
    test = load_test_evaluation()
    view = confusion_view(test)
    matrix = [[c["n"] for c in row["cells"]] for row in view["rows"]]
    assert matrix == test["classifier"]["confusion_matrix"]
    assert sum(r["total"] for r in view["rows"]) == test["test_records"] == 600


def test_confusion_view_recall_and_top_errors():
    view = confusion_view(load_test_evaluation())
    recall = {r["label"]: r["recall"] for r in view["rows"]}
    assert recall["failed_login"] == 1.0
    assert recall["successful_login"] == round(51 / 110, 3)
    top = view["top_confusions"][0]
    assert (top["actual"], top["predicted"], top["n"]) == ("successful_login", "failed_login", 59)


def test_class_counts_cover_all_rows():
    df = load_dashboard_rows()
    assert sum(c["count"] for c in class_counts(df)) == len(df) == 2400


def test_filter_by_priority():
    df = load_dashboard_rows()
    assert len(filter_by_priority(df, "low")) == 404
    assert (filter_by_priority(df, "low")["priority"] == "low").all()
    assert len(filter_by_priority(df, "nonsense")) == len(df)
    assert len(filter_by_priority(df, "")) == len(df)


# --- Feature importance and alert detail -----------------------------------

import joblib  # noqa: E402

from src.dashboard_data import (  # noqa: E402
    display_feature,
    get_alert,
    load_feature_importance,
    record_terms,
    text_terms,
    top_features,
)

_MODEL = Path(__file__).resolve().parents[1] / "models" / "classifier.joblib"


def test_feature_importance_matches_frozen_model():
    model = joblib.load(_MODEL)
    rf = model.named_steps["classifier"]
    imp = load_feature_importance()
    assert len(imp) == len(rf.feature_importances_)
    assert abs(imp["importance"].sum() - rf.feature_importances_.sum()) < 1e-9
    assert sorted(imp["importance"], reverse=True) == list(imp["importance"])


def test_text_terms_match_the_frozen_vectorizer():
    model = joblib.load(_MODEL)
    analyzer = model.named_steps["preprocessor"].named_transformers_["text"].build_analyzer()
    for text in load_dashboard_rows()["event_text_masked"].head(200):
        assert text_terms(text) == set(analyzer(text))


def test_display_feature_names():
    assert display_feature("from ip", "text") == "from <IP>"
    assert display_feature("failed_login_count", "operational") == "عدد إخفاقات الدخول"
    top = top_features(load_feature_importance(), limit=15)
    assert len(top) == 15 and abs(sum(f["share"] for f in top)) <= 1.0


def test_record_terms_come_from_the_record_text():
    imp = load_feature_importance()
    terms = record_terms("invalid credentials for <USER> on vpn", imp)
    assert terms and all(t in {"for", "<USER>", "for <USER>", "on", "invalid", "credentials",
                               "invalid credentials", "credentials for", "<USER> on", "on vpn", "vpn"}
                         for t in terms)


def test_alert_rows_hold_masked_text_only():
    df = load_dashboard_rows()
    text = df["event_text_masked"]
    assert not text.str.contains(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b").any()
    assert not text.str.contains(r"\buser\d{2}\b").any()
    assert get_alert(df, "DEV-0001")["event_text_masked"] == "invalid credentials for <USER> on vpn"
    assert get_alert(df, "NOPE") is None


# --- Alerts explorer: filters, search, pagination --------------------------

from src.dashboard_data import clean_filters, paginate, search_alerts  # noqa: E402


def test_clean_filters_drops_unknown_values():
    df = load_dashboard_rows()
    f = clean_filters({"priority": "urgent", "class": "x", "cluster": "9", "q": "a" * 500}, df)
    assert f == {"priority": "", "class": "", "cluster": "", "q": "a" * 100}
    f = clean_filters({"priority": "high", "class": "port_scanning", "cluster": "3"}, df)
    assert f == {"priority": "high", "class": "port_scanning", "cluster": "3", "q": ""}


def test_search_combines_filters():
    df = load_dashboard_rows()
    f = clean_filters({"class": "port_scanning", "cluster": "3"}, df)
    out = search_alerts(df, f)
    assert len(out) > 0
    assert (out["predicted_class"] == "port_scanning").all() and (out["cluster"] == 3).all()


def test_text_search_is_literal_and_case_insensitive():
    df = load_dashboard_rows()
    hits = search_alerts(df, clean_filters({"q": "SYN SCAN"}, df))
    assert len(hits) > 0 and hits["event_text_masked"].str.contains("syn scan").all()
    # regex metacharacters are treated as text, not patterns
    assert len(search_alerts(df, clean_filters({"q": ".*"}, df))) == 0


def test_paginate_covers_every_row_once():
    all_rows = load_dashboard_rows()
    df = search_alerts(all_rows, clean_filters({}, all_rows))
    seen, page, pages = [], 1, None
    while True:
        rows, page, pages = paginate(df, page)
        seen += [r["record_id"] for r in rows]
        if page == pages:
            break
        page += 1
    assert pages == 48 and len(seen) == len(set(seen)) == 2400
    assert paginate(df, "999")[1] == 48 and paginate(df, "abc")[1] == 1
