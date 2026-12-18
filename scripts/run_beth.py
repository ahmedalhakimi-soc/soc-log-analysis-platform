r"""Train and evaluate the BETH anomaly detector (real data, separate track).

Put the three labelled BETH CSV files in data/beth/ first:
    labelled_training_data.csv, labelled_validation_data.csv, labelled_testing_data.csv

Usage (from the project folder):
    .\.venv\Scripts\python.exe scripts\run_beth.py
    .\.venv\Scripts\python.exe scripts\run_beth.py --force   # deliberate re-run only

Writes models/beth_iforest.joblib and reports/beth_evaluation.json. The syslog
models, data and frozen results are not read or changed.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.beth import BethError, run  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true",
                        help="overwrite an existing reports/beth_evaluation.json")
    args = parser.parse_args()
    try:
        report = run(force=args.force)
    except BethError as err:
        sys.exit(f"BETH: {err}")
    t = report["test"]
    print(json.dumps({"test_events": report["splits"]["test"]["events"],
                      "auroc_evil": t["evil"]["auroc"], "precision_evil": t["evil"]["precision"],
                      "recall_evil": t["evil"]["recall"], "f1_evil": t["evil"]["f1"],
                      "seconds": report["seconds"]}, indent=2))


if __name__ == "__main__":
    main()
