"""Arabic display layer: Arabic first, original English term beside it, and
nothing underneath (data, API, numbers) changed."""
import json
import re

import pytest

from app import app as flask_app
from src.dashboard_data import (
    CLASS_LABELS_AR,
    MASK_LEGEND,
    REASON_LABELS_AR,
    RAW_IP_RE,
    RAW_USER_RE,
    load_dashboard_rows,
    load_test_evaluation,
    reason_parts_ar,
)

TERMS = {
    "/": ["الدقة (<bdi dir=\"ltr\">Accuracy</bdi>)",
          "مقياس F1 الكلي المتوازن (<bdi dir=\"ltr\">Macro F1</bdi>)",
          "الغابة العشوائية (<bdi dir=\"ltr\">Random Forest</bdi>)",
          "بيانات التطوير (<bdi dir=\"ltr\">Development Data</bdi>)",
          "الاختبار المستقل (<bdi dir=\"ltr\">Independent Test</bdi>)",
          "مركز العمليات الأمنية <bdi dir=\"ltr\">(AI SOC)</bdi>"],
    "/evaluation": ["مجموعة التحقق (<bdi dir=\"ltr\">Validation Set</bdi>)",
                    "الاسترجاع <bdi dir=\"ltr\">(Recall)</bdi>"],
    "/clusters": ["التجميع بخوارزمية المتوسطات K (<bdi dir=\"ltr\">K-Means</bdi>)",
                  "معامل التماسك والانفصال (<bdi dir=\"ltr\">Silhouette</bdi>)",
                  "ترميز أهمية الكلمات (<bdi dir=\"ltr\">TF-IDF</bdi>)",
                  "اختزال الأبعاد (<bdi dir=\"ltr\">TruncatedSVD</bdi>)"],
    "/features": ["قيم أهمية الميزات (<bdi dir=\"ltr\">feature_importances_</bdi>)",
                  "خط معالجة موحّد (<bdi dir=\"ltr\">Pipeline</bdi>)",
                  "وليست تفسيرًا لقرار سجل واحد"],
}


@pytest.fixture
def client():
    flask_app.config["TESTING"] = False
    flask_app.config["PROPAGATE_EXCEPTIONS"] = False
    return flask_app.test_client()


def test_every_class_has_an_arabic_name():
    labels = load_test_evaluation()["labels"]
    assert set(CLASS_LABELS_AR) == set(labels)
    assert set(CLASS_LABELS_AR) == set(load_dashboard_rows()["predicted_class"])
    assert CLASS_LABELS_AR["sql_injection_attempt"] == "محاولة حقن أوامر قاعدة البيانات"


@pytest.mark.parametrize("path,terms", TERMS.items())
def test_terms_are_arabic_first_with_english_beside(client, path, terms):
    html = client.get(path).get_data(as_text=True)
    for t in terms:
        assert t in html, t


def test_confusion_matrix_uses_arabic_class_names(client):
    html = client.get("/evaluation").get_data(as_text=True)
    head = html.split('id="confusion"')[1].split("</thead>")[0]
    for code, ar in CLASS_LABELS_AR.items():
        assert f'{ar}<bdi class="code" dir="ltr">({code})</bdi>' in head
    # The frozen numbers are untouched.
    for n in (90, 20, 40, 16, 24, 150, 59, 51):
        assert f'data-n="{n}"' in html


def test_alert_filters_and_table_show_arabic_names(client):
    html = client.get("/alerts").get_data(as_text=True)
    for code, ar in CLASS_LABELS_AR.items():
        assert f'<option value="{code}" >{ar} ({code})</option>' in html
    body = html.split('id="alerts-body"')[1]
    assert 'class="cls">' in body and '<bdi class="code" dir="ltr">(' in body
    labels = json.loads(re.search(r'id="class-labels">(.*?)</script>', html, re.S).group(1))
    assert labels == CLASS_LABELS_AR


def test_api_keeps_original_codes(client):
    data = client.get("/api/alerts?class=port_scanning").get_json()
    assert data["rows"] and all(r["predicted_class"] == "port_scanning" for r in data["rows"])
    body = client.get("/api/alerts").get_data(as_text=True)
    for ar in CLASS_LABELS_AR.values():
        assert ar not in body


def test_overview_chart_keeps_code_and_counts(client):
    html = client.get("/").get_data(as_text=True)
    items = json.loads(re.search(r'id="chart-classes">(.*?)</script>', html, re.S).group(1))
    counts = load_dashboard_rows()["predicted_class"].value_counts().to_dict()
    assert {i["code"]: i["value"] for i in items} == counts
    assert all(i["label"] == CLASS_LABELS_AR[i["code"]] for i in items)


def test_mask_legend_on_list_and_detail(client):
    for path in ("/alerts", "/alerts/DEV-0001", "/clusters"):
        html = client.get(path).get_data(as_text=True)
        assert "دليل رموز الإخفاء" in html
        for token, meaning in MASK_LEGEND:
            assert meaning in html
            assert token.replace("<", "&lt;").replace(">", "&gt;") in html


def test_masked_log_text_is_not_translated(client):
    html = client.get("/alerts/DEV-0001").get_data(as_text=True)
    assert '<pre class="log-line" dir="ltr">invalid credentials for &lt;USER&gt; on vpn</pre>' in html


def test_detail_page_reasons_and_class_in_arabic(client):
    html = client.get("/alerts/DEV-0001").get_data(as_text=True)
    assert "فشل تسجيل الدخول <bdi class=\"code\" dir=\"ltr\">(failed_login)</bdi>" in html
    assert "فئة ذات صلة أمنية <bdi class=\"code\" dir=\"ltr\">(Security-relevant event class)</bdi>" in html
    assert "خدمة حساسة متأثرة" in html


def test_every_stored_reason_has_an_arabic_label():
    for reason in load_dashboard_rows()["reason"].unique():
        for ar, en in reason_parts_ar(reason):
            assert en in REASON_LABELS_AR and ar == REASON_LABELS_AR[en]


def test_record_and_alert_wording(client):
    html = client.get("/").get_data(as_text=True)
    assert "25% من 2400 سجل تطوير محلل" in html
    assert "مجموعة مستقلة" in html and "ربع سجلات التطوير المحللة" in html
    html = client.get("/alerts").get_data(as_text=True)
    assert "2400 سجل تطوير محلل" in html
    assert "2400 تنبيهًا" not in html


@pytest.mark.parametrize("path", ["/", "/evaluation", "/alerts", "/clusters", "/features", "/alerts/DEV-0001"])
def test_localized_pages_still_private(client, path):
    body = client.get(path).get_data(as_text=True)
    assert not RAW_IP_RE.search(body)
    assert not RAW_USER_RE.search(body)
