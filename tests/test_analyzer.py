"""Phase 6: Log Analyzer upload. Validation, masking, frozen-model predictions,
temporary-file cleanup, privacy of every page / API / export, and frozen files."""
import hashlib
import io
import re
from pathlib import Path

import pandas as pd
import pytest

from app import app as flask_app
from src import analyzer
from src.analyzer import (RUNS, UploadError, check_filename, display_name, mask_upload_text,
                          process_upload)
from src.dashboard_data import RAW_IP_RE, RAW_USER_RE, load_dashboard_rows
from src.reports_export import csv_safe

ROOT = Path(__file__).resolve().parents[1]
DEV_LOGS = ROOT / "data" / "generated" / "dev_logs.csv"
FROZEN = ["models/classifier.joblib", "models/cluster.joblib", "reports/test_evaluation.json",
          "reports/dev_metrics.json", "reports/baseline_metrics.json", "reports/cluster_metrics.json",
          "reports/cluster_samples.csv", "reports/dashboard_rows.csv", "reports/feature_importance.csv",
          "data/generated/dev_logs.csv", "data/generated/test_logs.csv"]
UPLOAD_COLUMNS = ["record_id", "timestamp", "protocol", "source_ip", "dest_ip", "service", "user",
                  "event_text", "repetition_count", "failed_login_count"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(analyzer, "UPLOAD_DIR", tmp_path / "uploads")
    flask_app.config["TESTING"] = False
    flask_app.config["PROPAGATE_EXCEPTIONS"] = False
    RUNS.clear()
    return flask_app.test_client()


def token(client):
    html = client.get("/analyze").get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def upload(client, data, name="logs.csv"):
    return client.post("/analyze", data={"csrf_token": token(client),
                                         "logfile": (io.BytesIO(data), name)},
                       content_type="multipart/form-data")


def dev_sample(n=300):
    return pd.read_csv(DEV_LOGS, nrows=n)


def to_csv(df):
    return df.to_csv(index=False).encode("utf-8")


def run_id(response):
    assert response.status_code == 302, response.get_data(as_text=True)[:500]
    return response.headers["Location"].split("run=")[1]


def assert_private(text, extra=()):
    assert not RAW_IP_RE.search(text), RAW_IP_RE.search(text).group(0)
    assert not RAW_USER_RE.search(text), RAW_USER_RE.search(text).group(0)
    for value in extra:
        assert value not in text, value


# ---------------------------------------------------------------------------
# Valid upload
# ---------------------------------------------------------------------------
def test_valid_upload_shows_summary_and_deletes_temp_file(client, tmp_path):
    rid = run_id(upload(client, to_csv(dev_sample(120)[UPLOAD_COLUMNS]), "my_logs.csv"))
    html = client.get(f"/analyze?run={rid}").get_data(as_text=True)
    assert "اكتمل التحليل" in html and "<dd>120</dd>" in html
    assert "my_***.csv" in html and "my_logs.csv" not in html
    assert "حُذف بعد انتهاء التحليل" in html
    assert list((tmp_path / "uploads").iterdir()) == []
    run = RUNS.get(rid)
    assert run["duration"] > 0 and run["records"] == 120


def test_upload_predictions_match_the_frozen_pipeline():
    """Same records through the upload path give exactly the frozen dashboard results:
    same masking, same features, same models, same priority rules, nothing refit."""
    raw = dev_sample(400)
    run = process_upload("dev.csv", io.BytesIO(to_csv(raw[UPLOAD_COLUMNS])))
    rows = run["rows"]
    frozen = load_dashboard_rows().set_index("record_id").loc[raw["record_id"]]
    assert rows["predicted_class"].tolist() == frozen["predicted_class"].tolist()
    assert rows["cluster"].tolist() == frozen["cluster"].tolist()
    assert rows["priority"].tolist() == frozen["priority"].tolist()
    assert rows["reason"].tolist() == frozen["reason"].tolist()
    assert rows["event_text_masked"].tolist() == frozen["event_text_masked"].tolist()
    assert rows["source_id"].tolist() == raw["record_id"].tolist()
    assert ((rows["confidence"] > 0) & (rows["confidence"] <= 1)).all()


def test_upload_never_changes_models_or_frozen_results(client):
    def digest():
        return {p: hashlib.md5((ROOT / p).read_bytes()).hexdigest() for p in FROZEN if (ROOT / p).exists()}

    before = digest()
    rid = run_id(upload(client, to_csv(dev_sample(200)[UPLOAD_COLUMNS])))
    for path in ("/", "/alerts", "/clusters", "/reports", "/reports/export.csv", "/reports/export.pdf"):
        assert client.get(f"{path}?run={rid}").status_code == 200
    assert digest() == before


def test_optional_columns_and_extra_columns():
    raw = dev_sample(30)[["timestamp", "protocol", "service", "event_text", "repetition_count",
                          "failed_login_count"]].copy()
    raw["process"] = ["sshd[1234]", "nginx[77]", "postgres"] * 10
    raw["unrelated"] = "x"
    rows = process_upload("p.csv", io.BytesIO(to_csv(raw)))["rows"]
    assert rows["record_id"].tolist()[:2] == ["UP-00001", "UP-00002"]
    assert set(rows["process"]) == {"sshd", "nginx", "postgres"}
    assert "unrelated" not in rows.columns and (rows["source_id"] == "").all()


# ---------------------------------------------------------------------------
# Rejected uploads
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["../evil.csv", "..\\evil.csv", "a/b.csv", "C:\\x\\y.csv",
                                  "bad\x00.csv", "line\nbreak.csv", "x" * 300 + ".csv"])
def test_check_filename_rejects_paths_and_control_characters(name):
    with pytest.raises(UploadError) as err:
        check_filename(name)
    assert err.value.code == "bad_name"


@pytest.mark.parametrize("name", ["../evil.csv", "..\\evil.csv", "a/b.csv", "bad\x00.csv"])
def test_dangerous_file_names_are_rejected(client, tmp_path, name):
    response = upload(client, b"a,b\n1,2\n", name)
    assert response.status_code == 400
    assert "اسم الملف غير مقبول" in response.get_data(as_text=True)
    assert not (tmp_path / "evil.csv").exists() and not (ROOT / "evil.csv").exists()


@pytest.mark.parametrize("name", ["logs.txt", "logs.csv.exe", "logs", ".csv"])
def test_non_csv_names_are_rejected(client, name):
    response = upload(client, b"a,b\n1,2\n", name)
    assert response.status_code == 400
    body = response.get_data(as_text=True)
    assert "نوع الملف غير مدعوم" in body or "اسم الملف غير مقبول" in body


def test_binary_and_bad_encoding_are_rejected(client, tmp_path):
    response = upload(client, b"\x89PNG\r\n\x1a\n\x00\x00\x00rest")
    assert response.status_code == 400 and "الملف ليس نصًا" in response.get_data(as_text=True)
    latin = "timestamp,protocol,service,event_text,repetition_count,failed_login_count\n" \
            "2026-12-01 10:00:00,TCP,ssh,caf\xe9,1,0\n"
    response = upload(client, latin.encode("latin-1"))
    assert response.status_code == 400 and "UTF-8" in response.get_data(as_text=True)
    assert list((tmp_path / "uploads").iterdir()) == []


def test_missing_columns_are_named_not_guessed(client):
    df = dev_sample(5)[["timestamp", "event_text", "service"]]
    response = upload(client, to_csv(df))
    body = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "أعمدة مطلوبة غير موجودة" in body
    for col in ("protocol", "repetition_count", "failed_login_count"):
        assert col in body


def test_invalid_values_report_line_numbers(client):
    df = dev_sample(6)[UPLOAD_COLUMNS].copy()
    df["repetition_count"] = df["repetition_count"].astype(object)
    df.loc[2, "repetition_count"] = "many"
    df.loc[4, "timestamp"] = "not a date"
    body = upload(client, to_csv(df)).get_data(as_text=True)
    assert "قيم غير صالحة" in body
    assert "السطر 4 (repetition_count)" in body and "السطر 6 (timestamp)" in body


def test_parse_timestamps_accepts_generated_and_mixed_formats():
    values = pd.Series(["2026-12-08 00:06:57", " 2026-12-08 00:08:06 ", "2026-12-08T00:15:04",
                        "2026-12-08 00:26:09+00:00", "not a date", ""])
    stamps = analyzer.parse_timestamps(values)
    assert stamps.iloc[0] == pd.Timestamp("2026-12-08 00:06:57")
    assert stamps.iloc[1] == pd.Timestamp("2026-12-08 00:08:06")
    assert stamps.iloc[2] == pd.Timestamp("2026-12-08 00:15:04")
    assert stamps.iloc[3] == pd.Timestamp("2026-12-08 00:26:09")
    assert pd.isna(stamps.iloc[4]) and pd.isna(stamps.iloc[5])


def test_generated_test_logs_upload_passes_validation():
    """Regression: every row of data/generated/test_logs.csv was rejected (timestamp)."""
    text = analyzer.decode_csv((ROOT / "data" / "generated" / "test_logs.csv").read_bytes())
    df = analyzer.parse_csv(text)
    stamps = analyzer.validate_values(df)
    assert stamps.notna().all()


def test_empty_and_header_only_files(client):
    assert "الملف فارغ" in upload(client, b"").get_data(as_text=True)
    header = b"timestamp,protocol,service,event_text,repetition_count,failed_login_count\n"
    assert "الملف فارغ" in upload(client, header).get_data(as_text=True)


def test_too_large_file_is_rejected(client, tmp_path, monkeypatch):
    big = b"x" * (flask_app.config["MAX_CONTENT_LENGTH"] + 10)
    response = upload(client, big)
    assert response.status_code == 413
    assert "حجم الملف أكبر من الحد المسموح" in response.get_data(as_text=True)
    # The analyzer enforces its own limit while streaming, too.
    monkeypatch.setattr(analyzer, "MAX_UPLOAD_BYTES", 1000)
    response = upload(client, to_csv(dev_sample(50)[UPLOAD_COLUMNS]))
    assert response.status_code == 413
    assert list((tmp_path / "uploads").iterdir()) == []


def test_upload_without_form_token_is_refused(client):
    response = client.post("/analyze", data={"logfile": (io.BytesIO(b"a"), "a.csv")},
                           content_type="multipart/form-data")
    assert response.status_code == 400 and "انتهت صلاحية النموذج" in response.get_data(as_text=True)


def test_no_file_chosen(client):
    response = client.post("/analyze", data={"csrf_token": token(client)},
                           content_type="multipart/form-data")
    assert response.status_code == 400 and "لم يتم اختيار ملف" in response.get_data(as_text=True)


# ---------------------------------------------------------------------------
# Privacy: no raw IP or user name in any page, API response or export
# ---------------------------------------------------------------------------
def test_uploaded_identifiers_never_reach_pages_api_or_exports(client):
    df = dev_sample(60)[UPLOAD_COLUMNS].copy()
    df.loc[0, "user"] = "alice.smith"
    df.loc[0, "event_text"] = "failed password for alice.smith from 192.0.2.10 service=ssh"
    df.loc[1, "event_text"] = "login accepted for user7 from fe80::1ff:fe23:4567:890a"
    df.loc[2, "service"] = "ssh-203.0.113.9"
    rid = run_id(upload(client, to_csv(df), "dump_user14_10.0.0.5.csv"))
    pages = ["/", "/alerts", "/alerts?q=password", "/clusters", "/reports", "/alerts/UP-00001",
             "/alerts/UP-00002", "/api/alerts", "/api/alerts?page=2", "/reports/export.csv", "/analyze"]
    for path in pages:
        body = client.get(f"{path}?run={rid}" if "?" not in path else f"{path}&run={rid}")
        text = body.data.decode("utf-8-sig")
        assert body.status_code == 200, path
        assert_private(text, extra=("alice.smith", "fe80::1ff", "user14"))
    detail = client.get(f"/alerts/UP-00001?run={rid}").get_data(as_text=True)
    assert "failed password for &lt;USER&gt; from &lt;IP&gt; service=ssh" in detail


def test_mask_upload_text_covers_listed_and_unlisted_identifiers():
    text = mask_upload_text("bob from 10.0.0.9 to 192.0.2.1 by user123 and anonymous via 2001:db8::7",
                            users=["bob"])
    assert text == "<USER> from <DEST> to <IP> by <USER> and <USER> via <IP>"


def test_display_name_masks_and_shortens():
    # Only the first three safe characters survive; the rest of the name is hidden.
    assert display_name("user14_192.168.1.20_export.csv") == "use***.csv"
    assert display_name("192.168.1.20.csv") == "***.csv"
    assert display_name("ab.csv") == "***.csv"
    assert check_filename("Normal-Name_1.CSV") == "Normal-Name_1.CSV"
    with pytest.raises(UploadError):
        check_filename("../x.csv")


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------
def test_csv_export_blocks_formula_injection(client):
    df = dev_sample(10)[UPLOAD_COLUMNS].copy()
    df.loc[0, "event_text"] = "=HYPERLINK(\"http://x\",\"click\")"
    df.loc[1, "event_text"] = "@SUM(1+1)"
    df.loc[2, "service"] = "+cmd"
    rid = run_id(upload(client, to_csv(df)))
    response = client.get(f"/reports/export.csv?run={rid}")
    assert response.headers["Content-Disposition"].startswith("attachment")
    out = pd.read_csv(io.BytesIO(response.data), dtype=str, keep_default_na=False)
    for col in out.columns:
        assert not out[col].str.match(r"^[=+\-@\t\r]").any(), col
    assert "'=HYPERLINK" in response.data.decode("utf-8-sig")
    assert csv_safe("-2+3") == "'-2+3" and csv_safe("ok") == "ok" and csv_safe(5) == 5


def test_csv_export_has_arabic_labels_and_masked_text_only(client):
    data = client.get("/reports/export.csv").data
    assert data.startswith(b"\xef\xbb\xbf")
    out = pd.read_csv(io.BytesIO(data))
    assert len(out) == 2400
    assert {"event_text_masked", "class_label", "priority_label"} <= set(out.columns)
    assert not {"event_text", "source_ip", "dest_ip", "user"} & set(out.columns)
    assert "تسجيل دخول ناجح" in set(out["class_label"])


def test_pdf_export(client):
    rid = run_id(upload(client, to_csv(dev_sample(40)[UPLOAD_COLUMNS])))
    for path in ("/reports/export.pdf", f"/reports/export.pdf?run={rid}"):
        response = client.get(path)
        assert response.status_code == 200 and response.mimetype == "application/pdf"
        assert response.data.startswith(b"%PDF")
