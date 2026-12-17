from flask import Flask, abort, render_template, request

from src.dashboard_data import (
    PRIORITY_LABELS,
    class_counts,
    cluster_summary,
    confusion_view,
    filter_by_priority,
    get_alert,
    load_dashboard_rows,
    load_feature_importance,
    load_test_evaluation,
    priority_counts,
    record_terms,
    top_alerts,
    top_features,
)

app = Flask(__name__)


@app.route("/")
def index():
    df = load_dashboard_rows()
    test = load_test_evaluation()
    selected = request.args.get("priority", "")
    if selected not in PRIORITY_LABELS:
        selected = ""
    return render_template(
        "index.html",
        test=test,
        confusion=confusion_view(test),
        counts=priority_counts(df),
        classes=class_counts(df),
        clusters=cluster_summary(df),
        features=top_features(load_feature_importance()),
        rows=top_alerts(filter_by_priority(df, selected)),
        selected=selected,
        priority_labels=PRIORITY_LABELS,
    )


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
    return render_template("errors/404.html"), 404


@app.errorhandler(500)
def server_error(_error):
    return render_template("errors/500.html"), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
