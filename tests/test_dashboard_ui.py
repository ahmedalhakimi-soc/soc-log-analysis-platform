"""Phase 5: multi-page dashboard, JSON API, privacy and offline checks."""
import json
import re
from pathlib import Path

import pytest

import app as app_module
from app import app as flask_app
from src.dashboard_data import (
    API_FIELDS,
    RAW_IP_RE,
    RAW_USER_RE,
    class_metrics,
    load_dashboard_rows,
    load_test_evaluation,
    sort_alerts,
)

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "/": "overview",
    "/evaluation": "evaluation",
    "/alerts": "alerts",
    "/clusters": "clusters",
    "/features": "features",
}


@pytest.fixture
def client():
    flask_app.config["TESTING"] = False
    flask_app.config["PROPAGATE_EXCEPTIONS"] = False
    return flask_app.test_client()


@pytest.mark.parametrize("path,key", PAGES.items())
def test_every_page_renders_with_sidebar_and_frozen_notice(client, path, key):
    response = client.get(path)
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "نتائج مجمّدة، ليست بيانات لحظية." in html
    assert f'class="nav-{key} active" aria-current="page"' in html
    # Phase 6 renamed the sidebar (Dashboard, Log Analyzer, Security Events,
    # Incident Groups, Model Evaluation, Reports); the page keys are unchanged.
    for label in ("لوحة المعلومات", "محلل السجلات", "الأحداث الأمنية", "مجموعات الحوادث",
                  "تقييم النموذج", "أهمية الميزات", "التقارير"):
        assert label in html


@pytest.mark.parametrize("path", list(PAGES) + ["/alerts/DEV-0001", "/api/alerts"])
def test_no_external_resources(client, path):
    """The dashboard must work offline: no CDN scripts, styles or fonts."""
    body = client.get(path).get_data(as_text=True)
    assert not re.search(r'(src|href)="(https?:)?//', body)
    assert "@import" not in body


def test_static_assets_are_local_and_offline():
    # Every stylesheet, script and image shipped with the dashboard. The bundled font
    # files are binary and their licence text only cites the licence's web page, so they
    # are checked by being present locally instead.
    fonts = ROOT / "static" / "fonts"
    assert sorted(f.name for f in fonts.glob("*.ttf"))
    for path in sorted((ROOT / "static").rglob("*.*")):
        if path.parent == fonts:
            continue
        text = path.read_text(encoding="utf-8")
        # XML namespace identifiers are names, not links that get loaded.
        for namespace in ("http://www.w3.org/2000/svg", "http://c2pa.org/manifest"):
            text = text.replace(namespace, "")
        assert "http://" not in text
        assert "https://" not in text


@pytest.mark.parametrize("path", list(PAGES) + ["/alerts/DEV-0001", "/api/alerts",
                                                "/api/alerts?page=48", "/alerts?q=password"])
def test_no_raw_ips_or_usernames_anywhere(client, path):
    body = client.get(path).get_data(as_text=True)
    assert not RAW_IP_RE.search(body), path
    assert not RAW_USER_RE.search(body), path


def test_charts_embed_json_from_frozen_files(client):
    html = client.get("/").get_data(as_text=True)
    blob = re.search(r'<script type="application/json" id="chart-priorities">(.*?)</script>', html, re.S)
    items = json.loads(blob.group(1))
    df = load_dashboard_rows()
    assert {i["key"]: i["value"] for i in items} == df["priority"].value_counts().to_dict()
    blob = re.search(r'<script type="application/json" id="chart-features">(.*?)</script>', html, re.S)
    assert len(json.loads(blob.group(1))) == 15


def test_clusters_page_shows_silhouette_and_review(client):
    html = client.get("/clusters").get_data(as_text=True)
    blob = re.search(r'<script type="application/json" id="chart-silhouette">(.*?)</script>', html, re.S)
    items = json.loads(blob.group(1))
    assert [i["label"] for i in items] == [f"K={k}" for k in range(2, 9)]
    assert [i["label"] for i in items if i["tone"] == "selected"] == ["K=4"]
    assert "0.4889" in html
    assert "Consistent grouping of repeated failed authentication attempts." in html
    assert html.count('class="card cluster-card') == 4


def test_evaluation_page_per_class_metrics(client):
    html = client.get("/evaluation").get_data(as_text=True)
    assert "0.7883" in html and "0.7485" in html and "0.1142" in html
    metrics = {m["label"]: m for m in class_metrics(load_test_evaluation())}
    assert metrics["successful_login"]["recall"] == round(51 / 110, 4)
    assert metrics["failed_login"]["precision"] == round(90 / 149, 4)
    f1s = [m["f1"] for m in metrics.values()]
    assert round(sum(f1s) / len(f1s), 3) == round(0.7485333452446334, 3)


def test_api_alerts_default(client):
    response = client.get("/api/alerts")
    data = response.get_json()
    assert response.status_code == 200
    assert data["frozen"] is True
    assert data["total"] == 2400 and data["pages"] == 48 and data["page"] == 1
    assert len(data["rows"]) == 50
    assert data["rows"][0]["priority"] == "high"
    allowed = set(API_FIELDS) | {"priority_label", "verdict_label"}
    for row in data["rows"]:
        assert set(row) <= allowed
        assert row["record_id"].startswith("DEV-")


def test_api_alerts_filters_and_search(client):
    data = client.get("/api/alerts?priority=low&page=2").get_json()
    assert data["total"] == 404 and data["page"] == 2 and data["pages"] == 9
    assert {r["priority"] for r in data["rows"]} == {"low"}
    data = client.get("/api/alerts?cluster=2&class=failed_login").get_json()
    assert all(r["cluster"] == 2 and r["predicted_class"] == "failed_login" for r in data["rows"])
    data = client.get("/api/alerts?q=DEV-0001").get_json()
    assert [r["record_id"] for r in data["rows"]][:1] == ["DEV-0001"]


def test_api_alerts_sorting_is_whitelisted(client):
    data = client.get("/api/alerts?sort=record_id&dir=desc").get_json()
    assert data["sort"] == "record_id" and data["dir"] == "desc"
    assert data["rows"][0]["record_id"] == "DEV-2400"
    data = client.get("/api/alerts?sort=cluster").get_json()
    assert data["rows"][0]["cluster"] == 0
    data = client.get("/api/alerts?sort=event_text&dir=sideways").get_json()
    assert data["sort"] == "priority" and data["dir"] == "asc"
    data = client.get("/api/alerts?sort=__class__").get_json()
    assert data["sort"] == "priority"


def test_sort_alerts_keeps_every_row():
    df = load_dashboard_rows()
    for field in ("priority", "record_id", "predicted_class", "cluster"):
        for direction in ("asc", "desc"):
            out = sort_alerts(df, field, direction)
            assert len(out) == len(df)
            assert set(out["record_id"]) == set(df["record_id"])


def test_api_alerts_survives_bad_input(client):
    response = client.get("/api/alerts?priority=<x>&cluster=abc&class=;drop&page=-5&q=" + "a" * 500)
    data = response.get_json()
    assert response.status_code == 200
    assert data["filters"]["priority"] == "" and data["filters"]["cluster"] == ""
    assert len(data["filters"]["q"]) == 100
    assert data["page"] == 1


def test_api_empty_result(client):
    data = client.get("/api/alerts?q=no-such-text-anywhere").get_json()
    assert data["total"] == 0 and data["rows"] == [] and data["pages"] == 1


def test_api_errors_are_json_without_details(client, monkeypatch):
    def boom():
        raise RuntimeError("secret-internal-detail")

    monkeypatch.setattr(app_module, "load_dashboard_rows", boom)
    response = client.get("/api/alerts")
    assert response.status_code == 500
    assert response.get_json() == {"error": "server_error"}
    assert client.get("/api/nothing").get_json() == {"error": "not_found"}


def test_alerts_page_has_states_and_sortable_headers(client):
    html = client.get("/alerts?sort=record_id&dir=desc").get_data(as_text=True)
    assert 'id="alerts-loading"' in html and 'id="alerts-error"' in html
    assert 'aria-sort="descending"' in html
    assert "js/alerts.js" in html
    assert html.split('id="alerts-body"')[1].index("DEV-2400") < 400


def test_dashboard_pages_do_not_change_frozen_files(client):
    frozen = ["reports/test_evaluation.json", "reports/cluster_metrics.json",
              "reports/cluster_samples.csv", "reports/dashboard_rows.csv",
              "reports/feature_importance.csv", "models/classifier.joblib",
              "models/cluster.joblib"]
    before = {p: (ROOT / p).stat().st_mtime_ns for p in frozen if (ROOT / p).exists()}
    for path in list(PAGES) + ["/api/alerts", "/alerts/DEV-0001"]:
        client.get(path)
    after = {p: (ROOT / p).stat().st_mtime_ns for p in before}
    assert before == after
