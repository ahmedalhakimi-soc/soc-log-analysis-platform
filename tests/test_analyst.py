"""Local analyst mode, kept-raw uploads, the unmasked export, and the BETH display files.

The masked view must stay the default; original fields appear only after an explicit,
confirmed switch from this machine, and the raw export needs a further tick each time."""
import hashlib
import importlib.util
import io
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from app import app as flask_app
from src import analyzer, beth
from src.analyzer import RUNS
from src.dashboard_data import RAW_IP_RE

ROOT = Path(__file__).resolve().parents[1]
DEV_LOGS = ROOT / "data" / "generated" / "dev_logs.csv"
FROZEN = ["models/classifier.joblib", "models/cluster.joblib", "models/beth_iforest.joblib",
          "reports/test_evaluation.json", "reports/beth_evaluation.json", "reports/dashboard_rows.csv",
          "data/generated/dev_logs.csv", "data/generated/test_logs.csv"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(analyzer, "UPLOAD_DIR", tmp_path / "uploads")
    flask_app.config["TESTING"] = False
    flask_app.config["PROPAGATE_EXCEPTIONS"] = False
    RUNS.clear()
    return flask_app.test_client()


def token(client, url="/analyst"):
    html = client.get(url).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def switch_on(client):
    return client.post("/analyst", data={"csrf_token": token(client), "action": "on",
                                         "confirm": "1", "next": "/alerts"})


def first_dev_ip():
    return pd.read_csv(DEV_LOGS, nrows=200)["source_ip"].tolist()


def test_masked_view_is_the_default(client):
    data = client.get("/api/alerts").get_json()
    assert data["analyst"] is False
    assert all("raw" not in r for r in data["rows"])
    html = client.get("/alerts").get_data(as_text=True)
    assert "raw-col" not in html
    assert not RAW_IP_RE.search(re.sub(r"<[^>]+>", " ", client.get("/").get_data(as_text=True)))


def test_switch_needs_the_confirmation_tick(client):
    r = client.post("/analyst", data={"csrf_token": token(client), "action": "on"})
    assert r.status_code == 400
    assert client.get("/api/alerts").get_json()["analyst"] is False


def test_switch_needs_a_valid_form_token(client):
    r = client.post("/analyst", data={"csrf_token": "forged", "action": "on", "confirm": "1"})
    assert r.status_code == 400
    assert client.get("/api/alerts").get_json()["analyst"] is False


def test_switch_works_only_from_this_machine(client):
    tok = token(client)
    r = client.post("/analyst", data={"csrf_token": tok, "action": "on", "confirm": "1"},
                    environ_base={"REMOTE_ADDR": "10.1.2.3"})
    assert r.status_code == 400
    page = client.get("/analyst", environ_base={"REMOTE_ADDR": "10.1.2.3"}).get_data(as_text=True)
    assert "127.0.0.1" in page


def test_analyst_mode_shows_then_hides_original_fields(client):
    assert switch_on(client).status_code == 302
    data = client.get("/api/alerts").get_json()
    assert data["analyst"] is True
    ips = set(first_dev_ip()) | set(pd.read_csv(DEV_LOGS)["source_ip"])
    assert any(r["raw"]["source_ip"] in ips for r in data["rows"])
    html = client.get("/alerts").get_data(as_text=True)
    assert "raw-col" in html and RAW_IP_RE.search(html)
    rid = data["rows"][0]["record_id"]
    detail = client.get(f"/alerts/{rid}").get_data(as_text=True)
    assert data["rows"][0]["raw"]["source_ip"] in detail
    # one press hides everything again
    client.post("/analyst", data={"csrf_token": token(client), "action": "off"})
    data = client.get("/api/alerts").get_json()
    assert data["analyst"] is False and all("raw" not in r for r in data["rows"])


def test_masked_exports_never_carry_raw_fields_even_in_analyst_mode(client):
    switch_on(client)
    body = client.get("/reports/export.csv").get_data(as_text=True)
    assert "raw_source_ip" not in body and not RAW_IP_RE.search(body)


def test_raw_export_is_refused_without_every_condition(client):
    # analyst mode off
    r = client.post("/reports/export-raw.csv", data={"csrf_token": token(client), "confirm_raw": "1"})
    assert r.status_code == 403
    switch_on(client)
    # no tick
    r = client.post("/reports/export-raw.csv", data={"csrf_token": token(client)})
    assert r.status_code == 403
    # bad token
    r = client.post("/reports/export-raw.csv", data={"csrf_token": "x", "confirm_raw": "1"})
    assert r.status_code == 403
    # GET is not allowed
    assert client.get("/reports/export-raw.csv").status_code == 405


def test_raw_export_works_with_every_condition_and_stays_formula_safe(client):
    switch_on(client)
    html = client.get("/reports").get_data(as_text=True)
    assert 'name="confirm_raw"' in html
    r = client.post("/reports/export-raw.csv", data={"csrf_token": token(client), "confirm_raw": "1"})
    assert r.status_code == 200
    df = pd.read_csv(io.BytesIO(r.data), encoding="utf-8-sig", dtype=str, keep_default_na=False)
    assert {"raw_source_ip", "raw_dest_ip", "raw_user", "raw_event_text"} <= set(df.columns)
    assert df["raw_source_ip"].str.match(r"^\d+\.\d+\.\d+\.\d+$").any()
    assert not df.apply(lambda col: col.str.match(r"^[=+\-@]")).any().any()


def test_reports_page_locks_the_raw_export_by_default(client):
    html = client.get("/reports").get_data(as_text=True)
    assert 'name="confirm_raw"' not in html
    assert "card locked" in html


def upload(client, keep=False, confirm=False):
    df = pd.read_csv(DEV_LOGS, nrows=120)
    df = df[["record_id", "timestamp", "protocol", "source_ip", "dest_ip", "service", "user",
             "event_text", "repetition_count", "failed_login_count"]]
    data = {"csrf_token": token(client, "/analyze"),
            "logfile": (io.BytesIO(df.to_csv(index=False).encode()), "mine.csv")}
    if keep:
        data["keep_raw"] = "1"
    if confirm:
        data["confirm_raw"] = "1"
    r = client.post("/analyze", data=data, content_type="multipart/form-data")
    assert r.status_code == 302
    return r.headers["Location"].split("run=")[1], df


@pytest.mark.parametrize("keep,confirm", [(False, False), (True, False), (False, True)])
def test_upload_drops_original_fields_without_both_ticks(client, keep, confirm):
    run_id, _ = upload(client, keep, confirm)
    assert not RUNS.get(run_id).get("raw")
    switch_on(client)
    data = client.get(f"/api/alerts?run={run_id}").get_json()
    assert all(not any(r["raw"].values()) for r in data["rows"])
    r = client.post(f"/reports/export-raw.csv?run={run_id}",
                    data={"csrf_token": token(client), "confirm_raw": "1"})
    assert r.status_code == 403


def test_upload_keeps_original_fields_in_memory_with_both_ticks(client, tmp_path):
    run_id, df = upload(client, True, True)
    run = RUNS.get(run_id)
    assert run["raw"] and set(df["source_ip"]) >= {v["source_ip"] for v in run["raw"].values()}
    assert not list((tmp_path / "uploads").glob("*"))  # nothing left on disk
    # hidden until analyst mode is on
    assert all("raw" not in r for r in client.get(f"/api/alerts?run={run_id}").get_json()["rows"])
    switch_on(client)
    rows = client.get(f"/api/alerts?run={run_id}").get_json()["rows"]
    assert any(r["raw"]["source_ip"] for r in rows)


def test_beth_samples_hide_host_names_unless_analyst_mode(client):
    samples = beth.load_samples()
    if not samples:
        pytest.skip("reports/beth_alert_samples.csv not built")
    host = samples[0]["hostName"]
    assert host not in client.get("/anomaly").get_data(as_text=True)
    switch_on(client)
    assert host in client.get("/anomaly").get_data(as_text=True)


def test_beth_display_files_match_the_saved_evaluation():
    result, views = beth.load_result(), beth.load_views()
    if not (result and views):
        pytest.skip("BETH files not built")
    t = result["splits"]["test"]
    assert sum(views["hist"]["test_evil"]) == t["evil"]
    assert sum(views["hist"]["test_benign"]) == t["events"] - t["evil"]
    assert sum(views["hist"]["validation"]) == result["splits"]["validation"]["events"]
    assert views["threshold"] == result["threshold"]["value"]
    roc = views["roc"]
    assert roc[0] == {"fpr": 0.0, "tpr": 0.0} and roc[-1]["tpr"] == 1.0
    assert all(a["tpr"] <= b["tpr"] for a, b in zip(roc, roc[1:]))
    samples = pd.read_csv(beth.SAMPLES_PATH)
    expected = {("tp", 1, 1), ("fp", 1, 0), ("fn", 0, 1), ("tn", 0, 0)}
    assert set(zip(samples["cell"], samples["alert"], samples["evil"])) == expected


def test_hist_and_roc_chart_data():
    views = {"bins": [0, 0.5, 1.0], "threshold": 0.5,
             "hist": {"validation": [3, 1], "test_benign": [2, 2], "test_evil": [0, 4]}}
    h = beth.hist_chart(views, "en")
    assert len(h) == 2 and h[1]["above"] and not h[0]["above"]
    roc = beth.roc_chart(None, {"roc": [{"fpr": 0, "tpr": 0}, {"fpr": 0.5, "tpr": 0.9}, {"fpr": 1, "tpr": 1}]})
    assert roc[1] == {"x": 0.5, "y": 0.9}
    knee = beth.roc_knee(roc)
    assert knee["fpr_to"] == 0.5 and round(knee["jump"], 2) == 0.9


def load_views_script():
    spec = importlib.util.spec_from_file_location("build_beth_views", ROOT / "scripts" / "build_beth_views.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_build_views_refuses_a_model_that_does_not_reproduce_the_result(tmp_path):
    from tests.test_beth import fixture_split
    d = tmp_path / "beth"
    d.mkdir()
    fixture_split(1500, 0.0, 1).to_csv(d / beth.FILES["train"], index=False)
    fixture_split(600, 0.0, 2).to_csv(d / beth.FILES["validation"], index=False)
    fixture_split(600, 0.3, 3).to_csv(d / beth.FILES["test"], index=False)
    beth.run(beth_dir=d, model_path=tmp_path / "m.joblib", result_path=tmp_path / "r.json")
    mod = load_views_script()
    views, samples = mod.build(beth_dir=d, model_path=tmp_path / "m.joblib", result_path=tmp_path / "r.json",
                               samples_path=tmp_path / "s.csv", views_path=tmp_path / "v.json")
    assert json.loads((tmp_path / "v.json").read_text())["seed"] == beth.SEED
    assert set(samples["cell"]) <= {"tp", "fp", "fn", "tn"}
    bad = json.loads((tmp_path / "r.json").read_text())
    bad["test"]["evil"]["tp"] += 1
    (tmp_path / "r.json").write_text(json.dumps(bad))
    with pytest.raises(beth.BethError):
        mod.build(beth_dir=d, model_path=tmp_path / "m.joblib", result_path=tmp_path / "r.json",
                  samples_path=tmp_path / "s2.csv", views_path=tmp_path / "v2.json")


def test_analyst_mode_leaves_frozen_files_unchanged(client):
    def digest():
        return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in FROZEN if (ROOT / p).exists()}
    before = digest()
    switch_on(client)
    client.get("/alerts")
    client.get("/anomaly")
    client.post("/reports/export-raw.csv", data={"csrf_token": token(client), "confirm_raw": "1"})
    assert digest() == before
