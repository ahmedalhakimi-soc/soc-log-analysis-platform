"""Flask SOC dashboard. Every page reads frozen files in reports/; nothing is
trained, evaluated or recomputed here."""
from flask import Flask, abort, jsonify, render_template, request

from src.dashboard_data import (
    PAGE_SIZE,
    PRIORITY_LABELS,
    SORT_FIELDS,
    CLASS_LABELS_AR,
    MASK_LEGEND,
    api_rows,
    class_label_ar,
    reason_parts_ar,
    chart_classes,
    chart_clusters,
    chart_features,
    chart_priorities,
    chart_silhouette,
    class_counts,
    class_metrics,
    clean_filters,
    clean_sort,
    cluster_cards,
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
    overview_kpis,
    paginate,
    record_terms,
    search_alerts,
    silhouette_items,
    sort_alerts,
    top_features,
)

app = Flask(__name__)
# Arabic display names for templates. Data, models and the API keep the English codes.
app.jinja_env.filters["ar_class"] = class_label_ar
app.jinja_env.filters["ar_reason"] = reason_parts_ar
app.jinja_env.globals.update(CLASS_LABELS_AR=CLASS_LABELS_AR, MASK_LEGEND=MASK_LEGEND)


def _alert_options(df):
    return {
        "classes": sorted(df["predicted_class"].unique()),
        "clusters": cluster_summary(df),
        "priority_labels": PRIORITY_LABELS,
    }


@app.route("/")
def index():
    df = load_dashboard_rows()
    test = load_test_evaluation()
    return render_template(
        "index.html",
        kpis=overview_kpis(df, load_data_quality(), test),
        test=test,
        chart_classes=chart_classes(df),
        chart_priorities=chart_priorities(df),
        chart_clusters=chart_clusters(df),
        chart_features=chart_features(top_features(load_feature_importance())),
        clusters=cluster_summary(df),
    )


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
    )


@app.route("/clusters")
def clusters():
    df = load_dashboard_rows()
    metrics = load_cluster_metrics()
    return render_template(
        "clusters.html",
        metrics=metrics,
        silhouette=silhouette_items(metrics),
        chart_silhouette=chart_silhouette(metrics),
        chart_clusters=chart_clusters(df),
        cards=cluster_cards(df, load_cluster_samples(), load_cluster_reasons()),
    )


@app.route("/features")
def features():
    imp = load_feature_importance()
    feats = top_features(imp)
    return render_template(
        "features.html",
        features=feats,
        chart_features=chart_features(feats),
        kinds=imp.groupby("kind")["importance"].sum().round(4).to_dict(),
        count=len(imp),
    )


@app.route("/alerts")
def alerts():
    """Server-rendered first view; static/js/alerts.js then drives it through /api/alerts."""
    df = load_dashboard_rows()
    filters = clean_filters(request.args, df)
    sort, direction = clean_sort(request.args)
    found = sort_alerts(search_alerts(df, filters), sort, direction)
    rows, page, pages = paginate(found, request.args.get("page", 1))
    active = {k: v for k, v in filters.items() if v}
    if sort != "priority" or direction != "asc":
        active.update(sort=sort, dir=direction)
    return render_template(
        "alerts.html",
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
        **_alert_options(df),
    )


@app.route("/api/alerts")
def api_alerts():
    df = load_dashboard_rows()
    filters = clean_filters(request.args, df)
    sort, direction = clean_sort(request.args)
    found = sort_alerts(search_alerts(df, filters), sort, direction)
    rows, page, pages = paginate(found, request.args.get("page", 1))
    return jsonify({
        "frozen": True,
        "source": "development_display_only",
        "filters": filters,
        "sort": sort,
        "dir": direction,
        "total": int(len(found)),
        "all": int(len(df)),
        "page": page,
        "pages": pages,
        "page_size": PAGE_SIZE,
        "rows": api_rows(rows),
    })


@app.route("/alerts/<record_id>")
def alert_detail(record_id):
    alert = get_alert(load_dashboard_rows(), record_id)
    if alert is None:
        abort(404)
    return render_template(
        "alert.html",
        alert=alert,
        terms=record_terms(alert["event_text_masked"], load_feature_importance()),
        priority_labels=PRIORITY_LABELS,
    )


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "not_found"}), 404
    return render_template("errors/404.html"), 404


@app.errorhandler(500)
def server_error(_error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "server_error"}), 500
    return render_template("errors/500.html"), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
