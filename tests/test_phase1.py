import pytest

import app as app_module
from app import app as flask_app


@pytest.fixture
def client():
    flask_app.config["TESTING"] = False
    flask_app.config["PROPAGATE_EXCEPTIONS"] = False
    return flask_app.test_client()


def test_index_shows_frozen_values(client):
    response = client.get("/")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "0.7485" in html
    assert "0.1142" in html
    assert "مجمّدة، تُعرض كما هي" in html
    assert "تطوير، للعرض، داخل العينة" in html
    assert "css/theme.css" in html
    assert "css/components.css" in html
    assert "css/responsive.css" in html


def test_index_shows_clusters_with_review_verdict(client):
    html = client.get("/").get_data(as_text=True)
    assert "المجموعات (K-Means)" in html
    assert "<th>المجموعة</th>" in html
    assert "غير مفيدة" in html and "مفيدة" in html


def test_index_escapes_log_content(client, monkeypatch):
    import pandas as pd

    evil = pd.DataFrame([{
        "record_id": "<script>alert(1)</script>",
        "predicted_class": "failed_login",
        "cluster": 0,
        "cluster_verdict": "not_useful",
        "priority": "high",
        "reason": "<b>x</b>",
        "source": "development_display_only",
    }])
    monkeypatch.setattr(app_module, "load_dashboard_rows", lambda: evil)
    html = client.get("/").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_unknown_route_uses_404_template(client):
    response = client.get("/this-page-does-not-exist")
    assert response.status_code == 404
    assert 'data-page="404"' in response.get_data(as_text=True)


def test_500_page_hides_internal_details(client, monkeypatch):
    def boom():
        raise RuntimeError("secret-internal-detail")

    monkeypatch.setattr(app_module, "load_dashboard_rows", boom)
    response = client.get("/")
    body = response.get_data(as_text=True)
    assert response.status_code == 500
    assert 'data-page="500"' in body
    assert "secret-internal-detail" not in body
    assert "Traceback" not in body
