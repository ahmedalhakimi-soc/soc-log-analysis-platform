"""Phase 6: dashboard cards and charts, drill-down links, sidebar, language switch,
uploaded-run navigation, empty data and security headers."""
import io
import json
import re

import pandas as pd
import pytest

import app as app_module
from app import app as flask_app
from src import analyzer
from src.analyzer import RUNS, RunStore
from src.dashboard_data import (RAW_IP_RE, RAW_USER_RE, chart_timeline, chart_top_values,
                                load_dashboard_rows, summary_cards, with_timestamps)
from src.i18n import safe_next


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(analyzer, "UPLOAD_DIR", tmp_path / "uploads")
    flask_app.config["TESTING"] = False
    flask_app.config["PROPAGATE_EXCEPTIONS"] = False
    RUNS.clear()
    return flask_app.test_client()


def chart_json(html, chart_id):
    blob = re.search(rf'<script type="application/json" id="{chart_id}">(.*?)</script>', html, re.S)
    return json.loads(blob.group(1))


def make_run(client, n=150):
    html = client.get("/analyze").get_data(as_text=True)
    tok = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
    df = pd.read_csv(analyzer.ROOT / "data" / "generated" / "dev_logs.csv", nrows=n)
    response = client.post("/analyze", data={"csrf_token": tok, "logfile": (
        io.BytesIO(df.to_csv(index=False).encode()), "logs.csv")}, content_type="multipart/form-data")
    return response.headers["Location"].split("run=")[1]


def test_dashboard_has_seven_summary_cards_with_real_counts(client):
    html = client.get("/").get_data(as_text=True)
    assert html.count('class="stat ') == 7
    rows = load_dashboard_rows()
    cards = summary_cards(rows)
    assert cards["total"] == 2400 and cards["high"] == 600 and cards["clusters"] == 4
    assert cards["normal"] + cards["suspicious"] == 2400
    assert cards["normal"] == int(rows["predicted_class"].isin(["successful_login", "routine_connection"]).sum())
    for n in (cards["normal"], cards["suspicious"]):
        assert f'<span class="stat-value" dir="ltr">{n}</span>' in html


def test_no_invented_anomaly_count_or_duration(client):
    html = client.get("/").get_data(as_text=True)
    assert summary_cards(load_dashboard_rows())["anomalies"] is None
    assert "stat muted na" in html and "غير متوفر حاليًا" in html
    assert "لا يوجد نموذج كشف شذوذ مقيّم" in html
    assert "غير مسجّلة" in html  # frozen rows have no measured analysis time


def test_dashboard_has_six_charts_and_click_targets(client):
    html = client.get("/").get_data(as_text=True)
    assert html.count('class="chart" data-chart=') == 6
    assert 'data-href="/alerts?day={key}"' in html
    assert 'data-href="/alerts?service={key}"' in html
    timeline = chart_json(html, "chart-timeline")
    assert [i["key"] for i in timeline] == [f"2026-12-0{d}" for d in range(1, 8)]
    assert sum(i["value"] for i in timeline) == 2400
    services = chart_json(html, "chart-activity")
    assert services == chart_top_values(load_dashboard_rows(), "service")
    assert "لا يوجد عمود عمليات" in html


def test_chart_drill_down_filters_match_chart_counts(client):
    timeline, param = chart_timeline(with_timestamps(load_dashboard_rows()))
    assert param == "day"
    for item in timeline[:2]:
        data = client.get(f"/api/alerts?day={item['key']}").get_json()
        assert data["total"] == item["value"] and data["filters"]["day"] == item["key"]
    top = chart_top_values(load_dashboard_rows(), "service")[0]
    assert client.get(f"/api/alerts?service={top['key']}").get_json()["total"] == top["value"]
    assert client.get("/api/alerts?hour=3").get_json()["total"] == int((load_dashboard_rows()["hour"] == 3).sum())
    bad = client.get("/api/alerts?day=2030-01-01&service=nope&hour=99").get_json()
    assert bad["total"] == 2400 and bad["filters"]["day"] == "" and bad["filters"]["service"] == ""
    html = client.get("/alerts?service=ssh").get_data(as_text=True)
    assert 'name="service" value="ssh"' in html and "تصفية من الرسم" in html


def test_search_covers_class_names_and_ids(client):
    by_ar = client.get("/api/alerts?q=فحص المنافذ").get_json()
    by_code = client.get("/api/alerts?class=port_scanning").get_json()
    assert by_ar["total"] == by_code["total"] > 0
    assert client.get("/api/alerts?q=Port scanning").get_json()["total"] == by_code["total"]


def test_sidebar_lists_the_six_sections_in_order(client):
    html = client.get("/").get_data(as_text=True)
    nav = html.split('id="main-nav"')[1].split("</nav>")[0]
    order = ["لوحة المعلومات", "محلل السجلات", "الأحداث الأمنية", "مجموعات الحوادث", "تقييم النموذج", "التقارير"]
    positions = [nav.index(label) for label in order]
    assert positions == sorted(positions)
    for en in ("Dashboard", "Log Analyzer", "Security Events", "Incident Groups", "Model Evaluation", "Reports"):
        assert en in nav


@pytest.mark.parametrize("path", ["/", "/analyze", "/alerts", "/clusters", "/evaluation", "/features",
                                  "/reports", "/alerts/DEV-0001"])
def test_english_interface_is_ltr(client, path):
    response = client.get(f"/lang/en?next={path}")
    assert response.status_code == 302 and response.headers["Location"].endswith(path)
    html = client.get(path).get_data(as_text=True)
    assert '<html lang="en" dir="ltr">' in html
    assert "Security Events" in html and "Frozen results" in html
    assert json.loads(re.search(r'id="i18n">(.*?)</script>', html, re.S).group(1))["first"] == "First"
    assert not RAW_IP_RE.search(html) and not RAW_USER_RE.search(html)
    client.get("/lang/ar?next=/")
    assert '<html lang="ar" dir="rtl">' in client.get(path).get_data(as_text=True)


def test_language_default_is_arabic_and_redirects_stay_local(client):
    assert '<html lang="ar" dir="rtl">' in client.get("/").get_data(as_text=True)
    for bad in ("//evil.example", "https://evil.example", "\\\\evil", "/\\evil", "javascript:alert(1)"):
        assert safe_next(bad) == "/"
        assert client.get(f"/lang/en?next={bad}").headers["Location"] in ("/", "http://localhost/")
    client.get("/lang/xx")
    assert '<html lang="ar"' in client.get("/").get_data(as_text=True)


def test_uploaded_run_stays_selected_across_pages(client):
    rid = make_run(client)
    html = client.get(f"/?run={rid}").get_data(as_text=True)
    assert "تحليل ملف مرفوع" in html
    assert f'href="/alerts?run={rid}"' in html and f'href="/reports?run={rid}"' in html
    assert f'data-href="/alerts?run={rid}&amp;priority={{key}}"' in html
    data = client.get(f"/api/alerts?run={rid}&sort=record_id&dir=desc").get_json()
    assert data["frozen"] is False and data["source"] == "uploaded_file"
    assert data["total"] == 150 and data["rows"][0]["record_id"] == "UP-00150"
    page2 = client.get(f"/api/alerts?run={rid}&page=2").get_json()
    assert page2["page"] == 2 and page2["pages"] == 3 and len(page2["rows"]) == 50
    high = client.get(f"/api/alerts?run={rid}&priority=high").get_json()
    assert {r["priority"] for r in high["rows"]} == {"high"}
    detail = client.get(f"/alerts/UP-00001?run={rid}").get_data(as_text=True)
    assert "أصوات أشجار النموذج" in detail and "UP-00001" in detail


def test_unknown_or_malformed_run_is_a_clear_404(client):
    for rid in ("0" * 32, "../../etc", "<script>"):
        response = client.get(f"/?run={rid}")
        assert response.status_code == 404
        assert "هذا التحليل غير متوفر" in response.get_data(as_text=True)
    assert client.get("/api/alerts?run=" + "0" * 32).get_json() == {"error": "not_found"}


def test_detail_page_votes_agree_with_frozen_prediction(client):
    rows = load_dashboard_rows().sample(12, random_state=28)
    for r in rows.itertuples():
        html = client.get(f"/alerts/{r.record_id}").get_data(as_text=True)
        votes = html.split('class="votes"')[1].split("</ul>")[0]
        first = re.search(r'\((\w+)\)</bdi>', votes).group(1)
        assert first == r.predicted_class, r.record_id


def test_clusters_page_shows_patterns_and_disclaimer(client):
    html = client.get("/clusters").get_data(as_text=True)
    assert "التجميع غير موجّه، وليس حكمًا نهائيًا على الهجوم." in html
    assert html.count("أكثر الكلمات تميّزًا للمجموعة") == 4
    assert 'href="/alerts?cluster=2"' in html
    rid = make_run(client)
    html = client.get(f"/clusters?run={rid}").get_data(as_text=True)
    assert "عينات من الملف (بعد الإخفاء)" in html and f"/alerts?cluster=" in html


def test_evaluation_page_compares_validation_and_test(client):
    html = client.get("/evaluation").get_data(as_text=True)
    assert "التحقق مقابل الاختبار المستقل" in html and "القيود" in html and "الاستنتاجات" in html
    table = html.split('class="compare"')[1].split("</table>")[0]
    for value in ("1.0000", "0.7883", "0.7485", "0.3100", "0.1142"):
        assert value in table


def test_pages_work_with_no_rows(client, monkeypatch):
    empty = load_dashboard_rows().iloc[0:0]
    monkeypatch.setattr(app_module, "load_dashboard_rows", lambda: empty)
    for path in ("/", "/alerts", "/clusters", "/reports", "/api/alerts", "/reports/export.csv"):
        response = client.get(path)
        assert response.status_code == 200, path
    html = client.get("/").get_data(as_text=True)
    assert "لا توجد سجلات لعرضها" in html
    assert client.get("/api/alerts").get_json()["total"] == 0
    assert "لا توجد مجموعات لعرضها" in client.get("/clusters").get_data(as_text=True)


def test_security_headers_and_offline_assets(client):
    response = client.get("/analyze")
    csp = response.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "script-src 'self'" in csp
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    for name in ("js/analyze.js", "css/pages.css", "css/layout.css"):
        text = (analyzer.ROOT / "static" / name).read_text(encoding="utf-8")
        assert "https://" not in text and "http://" not in text


def test_run_store_keeps_only_the_latest_runs():
    store = RunStore(limit=2)
    ids = [store.add({"rows": None}) for _ in range(3)]
    assert store.get(ids[0]) is None and store.get(ids[2]) is not None
    assert store.get("../x") is None and store.get(None) is None
