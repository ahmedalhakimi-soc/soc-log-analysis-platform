"""Day 4: Unsupervised clustering of development logs."""

import json
from pathlib import Path

import joblib
import pandas as pd

from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.features import build_feature_frame


ROOT = Path(__file__).resolve().parents[1]
SEED = 28

DATA_PATH = ROOT / "data/generated/dev_logs.csv"
MODEL_PATH = ROOT / "models/cluster.joblib"
REPORTS = ROOT / "reports"

NUMERIC_FEATURES = [
    "proto_TCP",
    "proto_UDP",
    "repetition_count",
    "failed_login_count",
    "hour",
]


def main():

    df = pd.read_csv(DATA_PATH)

    assert len(df) == 2400

    features = build_feature_frame(df)

    preprocessor = ColumnTransformer([
        (
            "text",
            Pipeline([
                ("tfidf", TfidfVectorizer(
                    ngram_range=(1, 2)
                )),
                ("svd", TruncatedSVD(
                    n_components=8,
                    random_state=SEED
                )),
            ]),
            "event_text_masked",
        ),
        (
            "numeric",
            StandardScaler(),
            NUMERIC_FEATURES,
        ),
    ], remainder="drop")

    X = preprocessor.fit_transform(features)

    scores = {}
    models = {}

    for k in range(2, 9):

        model = KMeans(
            n_clusters=k,
            random_state=SEED,
            n_init=10,
        )

        clusters = model.fit_predict(X)

        score = silhouette_score(X, clusters)

        scores[k] = float(score)
        models[k] = model

        print(f"K={k}, Silhouette={score:.4f}")

    best_k = max(scores, key=scores.get)
    best_model = models[best_k]

    pipeline = Pipeline([
        ("preprocessor", preprocessor),
        ("clusterer", best_model),
    ])

    result = features.copy()
    result.insert(0, "record_id", df["record_id"])
    result["cluster"] = best_model.labels_

    samples = pd.concat([
        group.sample(
            n=min(5, len(group)),
            random_state=SEED
        )
        for _, group in result.groupby("cluster")
    ])

    MODEL_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    REPORTS.mkdir(
        parents=True, exist_ok=True
    )

    joblib.dump(pipeline, MODEL_PATH)

    samples.to_csv(
        REPORTS / "cluster_samples.csv",
        index=False
    )

    metrics = {
        "dataset": "development",
        "records": len(df),
        "random_state": SEED,
        "selected_k": best_k,
        "silhouette_scores": scores,
        "cluster_sizes": {
            str(k): int(v)
            for k, v in
            result["cluster"].value_counts().items()
        },
    }

    (REPORTS / "cluster_metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8"
    )

    review_path = REPORTS / "cluster_review.md"

    if not review_path.exists():

        review = ["# Manual Cluster Review\n"]

        for k in range(best_k):

            review.append(
                f"## Cluster {k}\n"
                "- Verdict: PENDING\n"
                "- Reason: PENDING\n"
            )

        review_path.write_text(
            "\n".join(review),
            encoding="utf-8"
        )

    print(json.dumps(metrics, indent=2))
    print("DAY 4 CLUSTERING COMPLETED")


if __name__ == "__main__":
    main()