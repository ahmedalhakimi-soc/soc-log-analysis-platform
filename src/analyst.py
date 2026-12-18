"""Local analyst mode: show original identifiers (IP addresses, user names, raw log
text, BETH host and process ids) next to the masked view.

Rules:
* Off by default. Switching it on needs an explicit confirmation on /analyst, and it
  only works for requests from this machine (127.0.0.1 or ::1).
* The masked view stays the default everywhere: pages, /api/alerts and exports.
* Development rows: identifiers come from data/generated/dev_logs.csv (synthetic
  documentation ranges). Uploaded files: only when the user chose to keep them at
  upload; they live in memory with the run and are never written to disk.
"""
from functools import lru_cache

import pandas as pd
from flask import request, session

from src.dashboard_data import ROOT

DEV_LOGS = ROOT / "data" / "generated" / "dev_logs.csv"
RAW_FIELDS = ("source_ip", "dest_ip", "user")
SESSION_KEY = "analyst"
LOCAL_ADDRESSES = {"127.0.0.1", "::1", None}


def is_local():
    return request.remote_addr in LOCAL_ADDRESSES


def is_on():
    return bool(session.get(SESSION_KEY)) and is_local()


def switch(on):
    if on and not is_local():
        return False
    session[SESSION_KEY] = bool(on)
    return bool(on)


@lru_cache(maxsize=1)
def dev_identities():
    if not DEV_LOGS.exists():
        return {}
    df = pd.read_csv(DEV_LOGS, usecols=["record_id", *RAW_FIELDS, "event_text"], dtype=str,
                     keep_default_na=False)
    return {r["record_id"]: {k: r[k] for k in (*RAW_FIELDS, "event_text")}
            for r in df.to_dict("records")}


def identities_for(run):
    """Identifier lookup for the current source: {record_id: {...}}, or {} if none."""
    if run is None:
        return dev_identities()
    return run.get("raw") or {}


def has_identities(run):
    return bool(identities_for(run))


def attach(rows, run):
    """Add raw fields to a list of row dicts (in place). Missing values stay empty."""
    ids = identities_for(run)
    for r in rows:
        item = ids.get(r.get("record_id"), {})
        r["raw"] = {k: item.get(k, "") for k in (*RAW_FIELDS, "event_text")}
    return rows


def raw_frame(df, run):
    """The rows with raw identifier columns added, for the explicit raw export."""
    ids = identities_for(run)
    out = df.copy()
    for k in (*RAW_FIELDS, "event_text"):
        out[f"raw_{k}"] = out["record_id"].map(lambda rid: ids.get(rid, {}).get(k, ""))
    return out
