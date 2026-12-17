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
    assert "0.7485" in html and "0.7883" in html
    assert "0.1142" in html
    assert "تطوير، للعرض، داخل العينة" in html
    assert "css/theme.css" in html
    assert "css/components.css" in html
    assert "css/responsive.css" in html


def test_index_shows_overview_kpis(client):
    html = client.get("/").get_data(as_text=True)
    for label in ("إجمالي السجلات", "سجلات الاختبار", "Accuracy", "Macro F1", "التنبيهات المرتفعة"):
        assert label in html
    assert ">3000<" in html and ">600<" in html


def test_index_shows_clusters_with_review_verdict(client):
    html = client.get("/").get_data(as_text=True)
    assert "مجموعات التجميع بخوارزمية المتوسطات K" in html
    assert "(<bdi dir=\"ltr\">K-Means</bdi>)" in html
    assert "غير مفيدة" in html and "مفيدة" in html


def test_evaluation_shows_frozen_confusion_matrix(client):
    html = client.get("/evaluation").get_data(as_text=True)
    assert "مصفوفة الالتباس" in html
    assert 'id="confusion"' in html
    assert 'data-n="59"' in html
    assert "59 سجلًا من" in html
    assert "تسجيل دخول ناجح <bdi class=\"code\" dir=\"ltr\">(successful_login)</bdi>" in html
    assert "مجمّدة، تُعرض كما هي" in html


def test_index_charts_link_to_filtered_alerts(client):
    html = client.get("/").get_data(as_text=True)
    assert 'data-href="/alerts?priority={key}"' in html
    assert 'data-href="/alerts?class={key}"' in html
    assert 'data-href="/alerts?cluster={key}"' in html


def test_unknown_query_on_index_is_ignored(client):
    response = client.get("/?priority=<script>")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "<script>" not in html.replace('<script src=', "").replace('<script type="application/json"', "")


def test_features_page_shows_importance(client):
    html = client.get("/features").get_data(as_text=True)
    assert "أهم 15 ميزة عامة" in html
    assert "&lt;DEST&gt;" in html
    assert "وليست تفسيرًا لقرار سجل واحد" in html


def test_alert_detail_page(client):
    response = client.get("/alerts/DEV-0001")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "التنبيه <bdi dir=\"ltr\">DEV-0001</bdi>" in html
    assert "invalid credentials for &lt;USER&gt; on vpn" in html
    assert "198.51.100.251" not in html and "user14" not in html


def test_alert_detail_unknown_id_is_404(client):
    response = client.get("/alerts/DEV-9999")
    assert response.status_code == 404
    assert 'data-page="404"' in response.get_data(as_text=True)


def test_alerts_page_filters_and_paginates(client):
    html = client.get("/alerts").get_data(as_text=True)
    assert "2400 سجل تطوير محلل" in html and "صفحة 1 من 48" in html
    html = client.get("/alerts?priority=low&page=2").get_data(as_text=True)
    assert "السجلات المطابقة: 404 من 2400 سجل تطوير محلل" in html and "صفحة 2 من 9" in html
    assert "priority=low" in html.split('class="pager"')[1]


def test_alerts_page_survives_bad_input(client):
    response = client.get("/alerts?priority=<x>&cluster=abc&class=;drop&page=-5&q=<script>")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "<script>" not in html
    assert "لا توجد سجلات تطابق هذه التصفية" in html


def test_alerts_page_escapes_log_content(client, monkeypatch):
    import pandas as pd

    evil = pd.DataFrame([{
        "record_id": "<script>alert(1)</script>",
        "predicted_class": "failed_login",
        "cluster": 0,
        "cluster_verdict": "not_useful",
        "priority": "high",
        "reason": "<b>x</b>",
        "event_text_masked": "<img src=x onerror=alert(1)>",
        "source": "development_display_only",
    }])
    monkeypatch.setattr(app_module, "load_dashboard_rows", lambda: evil)
    html = client.get("/alerts").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x" not in html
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
