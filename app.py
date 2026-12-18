"""Flask SOC dashboard.

Two data sources, one row format:
  * default: the frozen development rows in reports/ (nothing trained or recomputed);
  * ?run=<id>: a CSV the user uploaded on /analyze, analysed in memory with the
    frozen models (predict only, see src/analyzer.py).
The frozen test results on /evaluation never change.
"""
import io
import os
import secrets

import pandas as pd
from flask import (Flask, abort, g, jsonify, redirect, render_template, request, send_file,
                   session, url_for)

from src import analyst, analyzer, beth
from src.analyzer import RUNS, UploadError, error_message, process_upload
from src.dashboard_data import (
    PAGE_SIZE,
    PRIORITY_LABELS,
    SORT_FIELDS,
    CLASS_LABELS_AR,
    MASK_LEGEND,
    activity_column,
    api_rows,
    class_label_ar,
    reason_parts_ar,
    chart_classes,
    chart_clusters,
    chart_features,
    chart_priorities,
    chart_silhouette,
    chart_timeline,
    chart_top_values,
    class_metrics,
    clean_filters,
    clean_sort,
    cluster_cards,
    cluster_insights,
    cluster_summary,
    confusion_view,
    get_alert,
    load_baseline_metrics,
    load_cluster_metrics,
    load_cluster_reasons,
    load_cluster_samples,
    load_dashboard_rows,
    load_data_quality,
    load_dev_metrics,
    load_feature_importance,
    load_test_evaluation,
    missed_attacks,
    model_facts,
    overview_kpis,
    paginate,
    record_terms,
    run_samples,
    search_alerts,
    silhouette_items,
    sort_alerts,
    summary_cards,
    top_features,
    with_timestamps,
)
from src.i18n import (JS_STRINGS, LANG_COOKIE, CLASS_LABELS_EN, class_label, clean_lang,
                      priority_label, safe_next, tr as _tr, verdict_label)
from src.reports_export import export_csv, export_pdf, report_summary

app = Flask(__name__)
# Uploads above this size are refused by Flask before they reach the analyzer.
app.config["MAX_CONTENT_LENGTH"] = analyzer.MAX_UPLOAD_BYTES + 64 * 1024
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True
# A fresh random key per start is enough: the session only holds the upload form token.
app.secret_key = os.environ.get("SOC_SECRET_KEY") or secrets.token_hex(32)

# Display helpers. Data, models and the API keep the original English codes.
app.jinja_env.filters["ar_class"] = class_label_ar
app.jinja_env.filters["ar_reason"] = reason_parts_ar
app.jinja_env.globals.update(CLASS_LABELS_AR=CLASS_LABELS_AR, MASK_LEGEND=MASK_LEGEND)


def lang():
    return getattr(g, "lang", "ar")


def tr(ar, en):
    return _tr(lang(), ar, en)


app.jinja_env.globals.update(lang=lang, tr=tr)
app.jinja_env.filters["cls_label"] = lambda code: class_label(code, lang())
app.jinja_env.filters["prio_label"] = lambda key: priority_label(key, lang())
app.jinja_env.filters["verdict"] = lambda key: verdict_label(key, lang())


@app.before_request
def _set_lang():
    g.lang = clean_lang(request.cookies.get(LANG_COOKIE, ""))


@app.after_request
def _security_headers(response):
    # Everything is served from this machine: no external script, style, font or image.
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


# ---------------------------------------------------------------------------
# Data source: frozen development rows, or one uploaded analysis (?run=<id>)
# ---------------------------------------------------------------------------
def current_source():
    """Return (rows, run). run is None for the frozen development rows."""
    run_id = request.args.get("run", "")
    if run_id:
        run = RUNS.get(run_id)
        if run is None:
            g.missing_run = True
            abort(404)
        return run["rows"], run
    return with_timestamps(load_dashboard_rows()), None


def run_args(run):
    return {"run": run["id"]} if run else {}


def alerts_href(run, param):
    base = url_for("alerts", **run_args(run))
    return f"{base}{'&' if '?' in base else '?'}{param}={{key}}"


@app.context_processor
def _globals():
    return {
        "page_dir": "ltr" if lang() == "en" else "rtl",
        "js_strings": JS_STRINGS[lang()],
        "class_labels": CLASS_LABELS_EN if lang() == "en" else CLASS_LABELS_AR,
        "max_upload_mb": analyzer.MAX_UPLOAD_MB,
        # Keeps an uploaded analysis selected while moving between pages.
        "nav_args": {"run": request.args["run"]} if RUNS.get(request.args.get("run", "")) else {},
        "analyst_on": analyst.is_on(),
        "here": request.full_path.rstrip("?"),
    }


def _source_view(run, rows):
    """What the templates show about the current data source."""
    if run:
        return {"kind": "upload", "name": run["display_name"], "records": run["records"],
                "duration": run["duration"], "created": run["created"], "args": run_args(run)}
    return {"kind": "dev", "records": int(len(rows)), "args": {}}


@app.route("/lang/<code>")
def set_lang(code):
    response = redirect(safe_next(request.args.get("next", "/")))
    response.set_cookie(LANG_COOKIE, clean_lang(code), max_age=365 * 24 * 3600, samesite="Lax",
                        httponly=True)
    return response


def _alert_options(df):
    return {
        "classes": sorted(df["predicted_class"].unique()),
        "clusters": cluster_summary(df),
        "priority_labels": PRIORITY_LABELS if lang() == "ar" else
        {k: priority_label(k, "en") for k in PRIORITY_LABELS},
    }


@app.route("/")
def index():
    df, run = current_source()
    test = load_test_evaluation()
    timeline, timeline_param = chart_timeline(df, lang())
    column = activity_column(df)
    return render_template(
        "index.html",
        source=_source_view(run, df),
        cards=summary_cards(df, run["duration"] if run else None),
        kpis=overview_kpis(load_dashboard_rows(), load_data_quality(), test),
        test=test,
        chart_classes=chart_classes(df, lang()),
        chart_priorities=chart_priorities(df, lang()),
        chart_clusters=chart_clusters(df, lang()),
        chart_features=chart_features(top_features(load_feature_importance(), lang=lang()), lang()),
        chart_timeline=timeline,
        timeline_href=alerts_href(run, timeline_param) if timeline_param else None,
        chart_activity=chart_top_values(df, column),
        activity_column=column,
        hrefs={p: alerts_href(run, p) for p in ("priority", "class", "cluster", column)},
        clusters=cluster_summary(df),
        beth_result=beth.load_result(),
    )


def _analyze_page(status=200, **ctx):
    ctx.setdefault("run", None)
    ctx.setdefault("source", None)
    ctx.setdefault("cards", None)
    html = render_template("analyze.html", required=analyzer.REQUIRED_COLUMNS,
                           optional=analyzer.OPTIONAL_COLUMNS, identifiers=analyzer.IDENTIFIER_COLUMNS,
                           max_rows=analyzer.MAX_ROWS, **ctx)
    return html, status


@app.route("/analyze", methods=["GET", "POST"])
def analyze():
    if request.method == "GET":
        run_id = request.args.get("run", "")
        run = RUNS.get(run_id) if run_id else None
        if run_id and run is None:
            g.missing_run = True
            abort(404)
        if run is None:
            return _analyze_page()
        rows = run["rows"]
        return _analyze_page(run=run, source=_source_view(run, rows),
                             cards=summary_cards(rows, run["duration"]))
    token = request.form.get("csrf_token", "")
    if not token or not secrets.compare_digest(token, session.get("csrf", "")):
        return _analyze_page(400, error=tr("انتهت صلاحية النموذج. حدّث الصفحة ثم أعد رفع الملف.",
                                           "The form expired. Reload the page and upload the file again."))
    upload = request.files.get("logfile")
    try:
        if upload is None or not upload.filename:
            raise UploadError("no_file")
        keep_raw = request.form.get("keep_raw") == "1" and request.form.get("confirm_raw") == "1"
        run = process_upload(upload.filename, upload.stream, keep_raw=keep_raw)
    except UploadError as err:
        return _analyze_page(413 if err.code == "too_large" else 400, error=error_message(err, lang()))
    return redirect(url_for("analyze", run=RUNS.add(run)))


@app.errorhandler(413)
def too_large(_error):
    if request.path.startswith("/analyze"):
        return _analyze_page(413, error=error_message(UploadError("too_large"), lang()))
    return jsonify({"error": "too_large"}), 413


@app.route("/evaluation")
def evaluation():
    test = load_test_evaluation()
    return render_template(
        "evaluation.html",
        test=test,
        dev=load_dev_metrics(),
        baseline_dev=load_baseline_metrics(),
        confusion=confusion_view(test),
        per_class=class_metrics(test),
        quality=load_data_quality(),
        missed=missed_attacks(test),
        facts=model_facts(),
    )


@app.route("/anomaly")
def anomaly():
    """Real-data anomaly detection on BETH. Shows saved files only; nothing is
    trained or scored when the page is opened."""
    result = beth.load_result()
    views = beth.load_views()
    processes, events = [], []
    if result:
        processes = [{"key": p["process"], "label": p["process"], "value": p["alerts"], "ltr": True,
                      "tone": "real",
                      "display": tr(f"{p['alerts']} (منها خبيث: {p['evil']})", f"{p['alerts']} ({p['evil']} evil)")}
                     for p in result.get("top_alert_processes", [])]
    if views:
        events = [{"key": e["event"], "label": e["event"], "value": e["events"], "ltr": True, "tone": "real",
                   "display": tr(f"{e['events']} حدث · {e['alerts']} تنبيه · {e['evil']} خبيث",
                                 f"{e['events']} events · {e['alerts']} alerts · {e['evil']} evil")}
                  for e in views.get("events", [])]
    return render_template("anomaly.html", result=result, views=views, processes=processes,
                           events=events, hist=beth.hist_chart(views, lang()),
                           roc=beth.roc_chart(result, views), samples=beth.load_samples(),
                           knee=beth.roc_knee(beth.roc_chart(result, views)),
                           top_evil=beth.top_evil_event(views, result),
                           cell_labels=beth.CELL_LABELS, analyst_fields=beth.ANALYST_SAMPLE_FIELDS,
                           missing=beth.missing_files(), files=beth.FILES,
                           feature_labels=beth.FEATURE_LABELS)


@app.route("/clusters")
def clusters():
    df, run = current_source()
    metrics = load_cluster_metrics()
    samples = run_samples(df) if run else load_cluster_samples()
    return render_template(
        "clusters.html",
        source=_source_view(run, df),
        metrics=metrics,
        silhouette=silhouette_items(metrics),
        chart_silhouette=chart_silhouette(metrics),
        chart_clusters=chart_clusters(df, lang()),
        cluster_href=alerts_href(run, "cluster"),
        cards=cluster_cards(df, samples, load_cluster_reasons()),
        insights=cluster_insights(df),
    )


@app.route("/features")
def features():
    imp = load_feature_importance()
    feats = top_features(imp, lang=lang())
    return render_template(
        "features.html",
        features=feats,
        chart_features=chart_features(feats, lang()),
        kinds=imp.groupby("kind")["importance"].sum().round(4).to_dict(),
        count=len(imp),
        facts=model_facts(),
    )


def _query_alerts():
    df, run = current_source()
    filters = clean_filters(request.args, df)
    sort, direction = clean_sort(request.args)
    found = sort_alerts(search_alerts(df, filters), sort, direction)
    rows, page, pages = paginate(found, request.args.get("page", 1))
    for r in rows:
        r["verdict_label"] = verdict_label(r.get("cluster_verdict"), lang())
    if analyst.is_on():
        analyst.attach(rows, run)
    return df, run, filters, sort, direction, found, rows, page, pages


@app.route("/alerts")
def alerts():
    """Server-rendered first view; static/js/alerts.js then drives it through /api/alerts."""
    df, run, filters, sort, direction, found, rows, page, pages = _query_alerts()
    active = {k: v for k, v in filters.items() if v}
    if sort != "priority" or direction != "asc":
        active.update(sort=sort, dir=direction)
    active.update(run_args(run))
    return render_template(
        "alerts.html",
        source=_source_view(run, df),
        rows=rows,
        total=len(found),
        page=page,
        pages=pages,
        filters=filters,
        sort=sort,
        direction=direction,
        sort_fields=SORT_FIELDS,
        active=active,
        filtered=any(filters.values()),
        all_rows=len(df),
        show_raw=analyst.is_on() and analyst.has_identities(run),
        **_alert_options(df),
    )


@app.route("/api/alerts")
def api_alerts():
    df, run, filters, sort, direction, found, rows, page, pages = _query_alerts()
    data = api_rows(rows)
    if analyst.is_on():
        for row, full in zip(data, rows):
            row["raw"] = full.get("raw", {})
    for row in data:
        row["priority_label"] = priority_label(row["priority"], lang())
        row["verdict_label"] = verdict_label(row.get("cluster_verdict"), lang())
    return jsonify({
        "frozen": run is None,
        "source": "uploaded_file" if run else "development_display_only",
        "filters": filters,
        "sort": sort,
        "dir": direction,
        "total": int(len(found)),
        "all": int(len(df)),
        "page": page,
        "pages": pages,
        "page_size": PAGE_SIZE,
        "analyst": analyst.is_on(),
        "rows": data,
    })


def _model_votes(alert):
    """Top Random Forest vote shares for one row, from the frozen model (predict only).
    None when the model files are not available."""
    frame = pd.DataFrame([{
        "event_text_masked": alert["event_text_masked"],
        "proto_TCP": int(alert["protocol"] == "TCP"),
        "proto_UDP": int(alert["protocol"] == "UDP"),
        "repetition_count": int(alert["repetition_count"]),
        "failed_login_count": int(alert["failed_login_count"]),
        "hour": int(alert["hour"]),
    }])
    try:
        return analyzer.class_probabilities(frame)[0]
    except Exception:  # noqa: BLE001 - the page still works without the model files
        return None


@app.route("/alerts/<record_id>")
def alert_detail(record_id):
    df, run = current_source()
    alert = get_alert(df, record_id)
    if alert is None:
        abort(404)
    alert["verdict_label"] = verdict_label(alert.get("cluster_verdict"), lang())
    if analyst.is_on():
        analyst.attach([alert], run)
    return render_template(
        "alert.html",
        source=_source_view(run, df),
        alert=alert,
        votes=_model_votes(alert),
        terms=record_terms(alert["event_text_masked"], load_feature_importance()),
        facts=model_facts(),
        priority_labels=PRIORITY_LABELS,
    )


@app.route("/reports")
def reports():
    df, run = current_source()
    return render_template("reports.html", source=_source_view(run, df),
                           summary=report_summary(df, run, lang()),
                           raw_available=analyst.has_identities(run))


@app.route("/reports/export.csv")
def export_csv_route():
    df, run = current_source()
    name = "soc_report_upload.csv" if run else "soc_report_development.csv"
    return send_file(io.BytesIO(export_csv(df, lang())), mimetype="text/csv",
                     as_attachment=True, download_name=name)


@app.route("/reports/export-raw.csv", methods=["POST"])
def export_raw_csv_route():
    """Unmasked export: analyst mode, a valid form token and an explicit tick only."""
    df, run = current_source()
    token = request.form.get("csrf_token", "")
    if not (analyst.is_on() and token and secrets.compare_digest(token, session.get("csrf", ""))
            and request.form.get("confirm_raw") == "1" and analyst.has_identities(run)):
        abort(403)
    name = "soc_report_upload_RAW.csv" if run else "soc_report_development_RAW.csv"
    return send_file(io.BytesIO(export_csv(analyst.raw_frame(df, run), lang(), raw=True)),
                     mimetype="text/csv", as_attachment=True, download_name=name)


@app.route("/analyst", methods=["GET", "POST"])
def analyst_mode():
    """GET: the confirmation page. POST: switch on (with the tick) or off."""
    target = safe_next(request.values.get("next", "/"))
    if request.method == "GET":
        return render_template("analyst.html", next_url=target, local=analyst.is_local())
    token = request.form.get("csrf_token", "")
    if not token or not secrets.compare_digest(token, session.get("csrf", "")):
        abort(400)
    if request.form.get("action") == "on":
        if request.form.get("confirm") != "1" or not analyst.switch(True):
            return render_template("analyst.html", next_url=target, local=analyst.is_local(),
                                   error=True), 400
    else:
        analyst.switch(False)
    return redirect(target)


@app.route("/reports/export.pdf")
def export_pdf_route():
    df, run = current_source()
    data = export_pdf(report_summary(df, run, lang()), df, lang())
    name = "soc_report_upload.pdf" if run else "soc_report_development.pdf"
    return send_file(io.BytesIO(data), mimetype="application/pdf", as_attachment=True,
                     download_name=name)


@app.errorhandler(403)
def forbidden(_error):
    return render_template("errors/403.html"), 403


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "not_found"}), 404
    return render_template("errors/404.html", missing_run=getattr(g, "missing_run", False)), 404


@app.errorhandler(500)
def server_error(_error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "server_error"}), 500
    return render_template("errors/500.html"), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
