
"""Data quality checks for the synthetic logs. Writes reports/data_quality.json."""
import ipaddress
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate_logs import check_template_overlap  # noqa: E402

DATA = ROOT / "data" / "generated"
REPORT = ROOT / "reports" / "data_quality.json"

ALLOWED_NETS = [
    ipaddress.ip_network(n)
    for n in (
        "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24",  # RFC 5737
        "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",       # RFC 1918
    )
]
EXPECTED_CLASSES = {
    "successful_login", "routine_connection", "failed_login", "file_modification",
    "password_guessing", "port_scanning", "sql_injection_attempt", "path_traversal_attempt",
}


def ip_allowed(ip):
    addr = ipaddress.ip_address(ip)
    return any(addr in net for net in ALLOWED_NETS)


def main():
    dev = pd.read_csv(DATA / "dev_logs.csv")
    test = pd.read_csv(DATA / "test_logs.csv")
    both = pd.concat([dev.assign(split="dev"), test.assign(split="test")])

    test_n, dev_n, shared = check_template_overlap()

    dup_cols = [c for c in dev.columns if c != "record_id"]
    report = {
        "rows": {"dev": len(dev), "test": len(test), "total": len(both)},
        "record_ids_unique_total": bool(both["record_id"].is_unique),
        "record_id_overlap_between_splits": int(
            len(set(dev["record_id"]) & set(test["record_id"]))
        ),
        "class_distribution": {
            "dev": dev["event_class"].value_counts().sort_index().to_dict(),
            "test": test["event_class"].value_counts().sort_index().to_dict(),
        },
        "severity_distribution": {
            "dev": dev["severity"].value_counts().sort_index().to_dict(),
            "test": test["severity"].value_counts().sort_index().to_dict(),
        },
        "scenario_distribution": {
            "dev": dev["scenario"].value_counts().sort_index().to_dict(),
            "test": test["scenario"].value_counts().sort_index().to_dict(),
        },
        "duplicate_rows_excluding_record_id": {
            "dev": int(dev.duplicated(subset=dup_cols).sum()),
            "test": int(test.duplicated(subset=dup_cols).sum()),
        },
        "missing_values": {
            "dev": int(dev.isna().sum().sum()),
            "test": int(test.isna().sum().sum()),
        },
        "ip_outside_allowed_ranges": int(
            sum(not ip_allowed(ip) for ip in both["source_ip"].tolist() + both["dest_ip"].tolist())
        ),
        "timestamp_range": {
            "dev": [dev["timestamp"].min(), dev["timestamp"].max()],
            "test": [test["timestamp"].min(), test["timestamp"].max()],
        },
        "template_overlap": {
            "test_templates": test_n,
            "dev_templates": dev_n,
            "shared": shared,
        },
    }

    checks = {
        "total_rows_3000": report["rows"]["total"] == 3000,
        "dev_rows_2400": report["rows"]["dev"] == 2400,
        "test_rows_600": report["rows"]["test"] == 600,
        "record_ids_unique": report["record_ids_unique_total"],
        "no_id_overlap": report["record_id_overlap_between_splits"] == 0,
        "all_classes_in_dev": set(dev["event_class"]) == EXPECTED_CLASSES,
        "all_classes_in_test": set(test["event_class"]) == EXPECTED_CLASSES,
        "no_missing_values": report["missing_values"] == {"dev": 0, "test": 0},
        "ips_in_allowed_ranges": report["ip_outside_allowed_ranges"] == 0,
        "no_template_overlap": shared == 0,
    }
    report["checks"] = checks
    report["all_checks_passed"] = all(checks.values())
    report["note_duplicates"] = (
        "reported, not asserted; duplicates would indicate a generator issue"
    )

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=str)

    print(json.dumps(checks, indent=2))
    print("ALL CHECKS PASSED" if report["all_checks_passed"] else "SOME CHECKS FAILED")
    print(f"Wrote {REPORT}")


if __name__ == "__main__":
    main()