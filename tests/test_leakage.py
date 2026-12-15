import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FORBIDDEN_COLUMNS, build_feature_frame, mask_text  # noqa: E402

DATA = ROOT / "data" / "generated" / "dev_logs.csv"


def _dev():
    return pd.read_csv(DATA)


def test_forbidden_columns_absent_from_features():
    feats = build_feature_frame(_dev())
    leaked = set(feats.columns) & set(FORBIDDEN_COLUMNS)
    assert not leaked, f"leaked columns: {leaked}"


def test_masking_removes_ips_and_users():
    sample = "login accepted for user05 on ssh from 198.51.100.23"
    masked = mask_text(sample)
    assert "198.51.100.23" not in masked
    assert "user05" not in masked
    assert "<IP>" in masked and "<USER>" in masked


def test_text_feature_has_no_raw_identifiers():
    feats = build_feature_frame(_dev())
    text = feats["event_text_masked"]
    assert not text.str.contains(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b").any()
    assert not text.str.contains(r"\buser\d{2}\b").any()


def test_no_label_strings_in_feature_values():
    feats = build_feature_frame(_dev())
    for cls in ["password_guessing", "port_scanning", "sql_injection_attempt"]:
        assert not feats["event_text_masked"].str.contains(cls).any()


def test_feature_matrix_shape_is_stable():
    feats = build_feature_frame(_dev())
    assert len(feats) == 2400
    assert list(feats.columns) == [
        "event_text_masked", "proto_TCP", "proto_UDP",
        "repetition_count", "failed_login_count", "hour",
    ]