from flask import Flask, render_template

from src.dashboard_data import (
    cluster_summary,
    load_dashboard_rows,
    load_test_evaluation,
    priority_counts,
    top_alerts,
)

app = Flask(__name__)


@app.route("/")
def index():
    df = load_dashboard_rows()
    return render_template(
        "index.html",
        test=load_test_evaluation(),
        counts=priority_counts(df),
        clusters=cluster_summary(df),
        rows=top_alerts(df),
    )


@app.errorhandler(404)
def not_found(_error):
    return render_template("errors/404.html"), 404


@app.errorhandler(500)
def server_error(_error):
    return render_template("errors/500.html"), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
