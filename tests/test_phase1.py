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


def test_index_shows_frozen_confusion_matrix(client):
    html = client.get("/").get_data(as_text=True)
    assert "مصفوفة الالتباس" in html
    assert 'class="confusion"' in html
    assert "59 من successful_login صُنّفت failed_login" in html


def test_priority_filter_shows_only_selected_level(client):
    html = client.get("/?priority=low").get_data(as_text=True)
    assert "أعلى 50 تنبيهاً (منخفضة)" in html
    tbody = html.split("<tbody>")[-1]
    assert 'class="p-low">منخفضة<' in tbody
    assert 'class="p-high">' not in tbody
    assert 'class="p-medium">' not in tbody


def test_unknown_priority_filter_falls_back_to_all(client):
    response = client.get("/?priority=<script>")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "<script>" not in html
    assert 'class="p-high">مرتفعة<' in html.split("<tbody>")[-1]


def test_index_shows_feature_importance_and_links(client):
    html = client.get("/").get_data(as_text=True)
    assert "أهم 15 ميزة اعتمد عليها Random Forest" in html
    assert "&lt;DEST&gt;" in html
    assert 'href="/alerts/DEV-' in html


def test_alert_detail_page(client):
    response = client.get("/alerts/DEV-0001")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "التنبيه DEV-0001" in html
    assert "invalid credentials for &lt;USER&gt; on vpn" in html
    assert "198.51.100.251" not in html and "user14" not in html


def test_alert_detail_unknown_id_is_404(client):
    response = client.get("/alerts/DEV-9999")
    assert response.status_code == 404
    assert 'data-page="404"' in response.get_data(as_text=True)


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
