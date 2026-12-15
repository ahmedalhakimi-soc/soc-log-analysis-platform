"""Feature building for classification and clustering. No labels, no IDs, no raw IPs."""
import re

import pandas as pd

# Columns that must never enter a feature matrix.
FORBIDDEN_COLUMNS = [
    "record_id", "source_ip", "dest_ip", "user",
    "event_class", "severity", "scenario",
]

PROTOCOLS = ["TCP", "UDP"]

_IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_USER_RE = re.compile(r"\buser\d{2}\b|\banonymous\b")
_DEST_RE = re.compile(r"\b10\.0\.\d{1,3}\.\d{1,3}\b")
_NUM_RE = re.compile(r"\b\d+\b")


def mask_text(text: str) -> str:
    """Replace identifiers and numbers with fixed tokens before vectorizing."""
    text = _DEST_RE.sub("<DEST>", text)
    text = _IP_RE.sub("<IP>", text)
    text = _USER_RE.sub("<USER>", text)
    text = _NUM_RE.sub("<NUM>", text)
    return text


def build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Return a frame with only allowed features: masked text, protocol one-hot,
    repetition count, failed-login count, hour of day."""
    out = pd.DataFrame(index=df.index)
    out["event_text_masked"] = df["event_text"].astype(str).map(mask_text)
    for p in PROTOCOLS:
        out[f"proto_{p}"] = (df["protocol"] == p).astype(int)
    out["repetition_count"] = df["repetition_count"].astype(int)
    out["failed_login_count"] = df["failed_login_count"].astype(int)
    out["hour"] = pd.to_datetime(df["timestamp"]).dt.hour
    return out