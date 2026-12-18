"""Write samples/sample_upload.csv: a small synthetic log file for demonstrating
the Log Analyzer page.

It reuses the project's generator (src/generate_logs.py) with a DIFFERENT seed and
date range, and only the development templates. It is a demo input, not an
evaluation set: it is never used to train, tune or score a model. Raw IPs and user
names are left in on purpose, so the page can show that they are masked.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate_logs import (  # noqa: E402
    DEV_COUNTS, DEV_NEAR, DEV_NEAR_TEMPLATES, DEV_TEMPLATES, build_split,
)

SAMPLE_SEED = 2026
OUT_PATH = ROOT / "samples" / "sample_upload.csv"
COLUMNS = ["record_id", "timestamp", "protocol", "source_ip", "dest_ip", "service",
           "user", "event_text", "repetition_count", "failed_login_count"]


def main():
    rng = np.random.default_rng(SAMPLE_SEED)
    counts = {k: max(1, v // 10) for k, v in DEV_COUNTS.items()}
    near = {k: max(1, v // 10) for k, v in DEV_NEAR.items()}
    df = build_split("sample", counts, near, DEV_TEMPLATES, DEV_NEAR_TEMPLATES,
                     rng, pd.Timestamp("2026-12-15"), 2, "SMP")
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df[COLUMNS].to_csv(OUT_PATH, index=False)
    print(f"Wrote {OUT_PATH} ({len(df)} rows)")


if __name__ == "__main__":
    main()
