"""Synthetic system-log generator for project 28 (SOC Log Analysis Platform).

Order is fixed on purpose:
1. Test templates are declared and checked against development templates.
2. Test records are generated first.
3. Development records are generated second.
"""
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 28
ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "generated"

SERVICES = ["ssh", "http", "ftp", "smtp", "db", "vpn", "web-admin"]
FILES = [
    "/etc/passwd",
    "/var/www/config.php",
    "/srv/app/settings.ini",
    "/home/user/report.docx",
    "/var/log/app.log",
]
DOC_NETS = ["192.0.2", "198.51.100", "203.0.113"]  # RFC 5737
ATTACK_TCP = {"port_scanning", "sql_injection_attempt", "path_traversal_attempt"}

SEVERITY = {
    "successful_login": "low",
    "routine_connection": "low",
    "failed_login": "medium",
    "file_modification": "medium",
    "password_guessing": "high",
    "port_scanning": "high",
    "sql_injection_attempt": "high",
    "path_traversal_attempt": "high",
}

DEV_COUNTS = {
    "successful_login": 450,
    "routine_connection": 600,
    "failed_login": 350,
    "file_modification": 400,
    "password_guessing": 150,
    "port_scanning": 150,
    "sql_injection_attempt": 150,
    "path_traversal_attempt": 150,
}
TEST_COUNTS = {
    "successful_login": 110,
    "routine_connection": 150,
    "failed_login": 90,
    "file_modification": 90,
    "password_guessing": 40,
    "port_scanning": 40,
    "sql_injection_attempt": 40,
    "path_traversal_attempt": 40,
}
assert sum(DEV_COUNTS.values()) == 2400
assert sum(TEST_COUNTS.values()) == 600

# Near-miss records: normal activity that looks suspicious (counts per split).
DEV_NEAR = {"successful_login": 50, "routine_connection": 70}
TEST_NEAR = {"successful_login": 15, "routine_connection": 20}

# ---------------------------------------------------------------------------
# TEMPLATES. Test pools are declared first and checked for overlap.
# ---------------------------------------------------------------------------
TEST_TEMPLATES = {
    "successful_login": [
        "login accepted: account {user} via {service} from {ip}",
        "session established for {user} service={service} remote={ip}",
    ],
    "routine_connection": [
        "flow closed {ip} -> {dest} proto={protocol} bytes={bytes}",
        "heartbeat exchanged between {ip} and {dest} on {service}",
    ],
    "failed_login": [
        "rejected password for {user} origin={ip} service={service}",
        "logon denied for {user}: credential mismatch from {ip}",
    ],
    "file_modification": [
        "content of {file} rewritten by {user}",
        "metadata update applied to {file} by {user}",
    ],
    "password_guessing": [
        "{failed} consecutive wrong passwords for {user} from {ip} on {service}",
        "dictionary-style login burst against {user} origin {ip}",
    ],
    "port_scanning": [
        "{ip} touched ports {ports} on {dest} in one sweep",
        "half-open probes from {ip} across {dest} port range",
    ],
    "sql_injection_attempt": [
        "request parameter holds OR 1 = 1 marker from {ip} to {service}",
        "input carries UNION ALL SELECT fragment, origin {ip}",
    ],
    "path_traversal_attempt": [
        "resource path climbs with dot-dot segments from {ip}",
        "file request escapes docroot via ..%2f sequence from {ip}",
    ],
}
TEST_NEAR_TEMPLATES = {
    "successful_login": [
        "user {user} succeeded after {failed} mistyped passwords on {service}",
    ],
    "routine_connection": [
        "nightly export opened {n} sessions to {dest} within a minute",
    ],
}

DEV_TEMPLATES = {
    "successful_login": [
        "authentication success user={user} service={service} src={ip}",
        "login accepted for {user} on {service}",
    ],
    "routine_connection": [
        "connection established {ip}:{port} -> {dest} proto={protocol} bytes={bytes}",
        "keepalive ping from {ip} to {dest} service={service}",
    ],
    "failed_login": [
        "failed password for {user} from {ip} service={service}",
        "invalid credentials for {user} on {service}",
    ],
    "file_modification": [
        "file {file} modified by {user} size changed",
        "attribute change detected for {file}",
    ],
    "password_guessing": [
        "repeated failed password attempts for {user} from {ip} in short window",
        "brute force pattern: {failed} failures for {user} from {ip}",
    ],
    "port_scanning": [
        "multiple ports probed on {dest} from {ip} ports={ports}",
        "syn scan pattern detected src={ip} dst={dest}",
    ],
    "sql_injection_attempt": [
        "query parameter contains ' OR 1=1 -- on {service} from {ip}",
        "suspicious SQL keyword UNION SELECT in request to {service}",
    ],
    "path_traversal_attempt": [
        "request path contains ../../ sequence from {ip} to {service}",
        "directory traversal pattern in URL /files?name=../../etc from {ip}",
    ],
}
DEV_NEAR_TEMPLATES = {
    "successful_login": [
        "login accepted for {user} after {failed} failed attempts on {service}",
    ],
    "routine_connection": [
        "backup agent opened {n} connections to {dest} within one minute",
    ],
}


def check_template_overlap():
    """Return (test_count, dev_count, shared_count). Raise if any shared."""
    test_all = {
        t for pool in (TEST_TEMPLATES, TEST_NEAR_TEMPLATES)
        for ts in pool.values() for t in ts
    }
    dev_all = {
        t for pool in (DEV_TEMPLATES, DEV_NEAR_TEMPLATES)
        for ts in pool.values() for t in ts
    }
    shared = test_all & dev_all
    if shared:
        raise RuntimeError(f"Template overlap between dev and test: {shared}")
    return len(test_all), len(dev_all), len(shared)


# ---------------------------------------------------------------------------
# FIELD GENERATION
# ---------------------------------------------------------------------------
def _random_source_ip(rng):
    if rng.random() < 0.5:
        net = DOC_NETS[int(rng.integers(len(DOC_NETS)))]
        return f"{net}.{int(rng.integers(1, 255))}"
    return f"172.16.{int(rng.integers(0, 32))}.{int(rng.integers(1, 255))}"  # RFC 1918


def _counts(rng, cls, near):
    """Return (repetition_count, failed_login_count) for one record."""
    if cls == "password_guessing":
        return int(rng.integers(10, 60)), int(rng.integers(5, 30))
    if cls == "port_scanning":
        return int(rng.integers(15, 80)), 0
    if cls in ("sql_injection_attempt", "path_traversal_attempt"):
        return int(rng.integers(1, 6)), 0
    if cls == "failed_login":
        return int(rng.integers(1, 4)), int(rng.integers(1, 4))
    if near and cls == "routine_connection":
        return int(rng.integers(15, 40)), 0
    if near and cls == "successful_login":
        return int(rng.integers(1, 3)), int(rng.integers(2, 4))
    return int(rng.integers(1, 4)), 0


def _fields(rng, cls, near):
    rep, failed = _counts(rng, cls, near)
    protocol = "TCP" if cls in ATTACK_TCP else str(rng.choice(["TCP", "UDP"]))
    user = "anonymous" if cls == "path_traversal_attempt" else f"user{int(rng.integers(1, 41)):02d}"
    return {
        "user": user,
        "ip": _random_source_ip(rng),
        "dest": f"10.0.{int(rng.integers(0, 4))}.{int(rng.integers(2, 250))}",
        "service": str(rng.choice(SERVICES)),
        "protocol": protocol,
        "port": int(rng.integers(1, 65536)),
        "ports": ",".join(str(int(p)) for p in rng.integers(1, 1024, size=4)),
        "bytes": int(rng.integers(40, 50000)),
        "file": str(rng.choice(FILES)),
        "failed": failed,
        "n": rep,
        "rep": rep,
        "failed_login_count": failed,
    }


# ---------------------------------------------------------------------------
# BUILD
# ---------------------------------------------------------------------------
def build_split(split_name, counts, near_counts, pools, near_pools,
                rng, start, span_days, id_prefix):
    rows = []
    for cls, n in counts.items():
        n_near = near_counts.get(cls, 0)
        for i in range(n):
            near = i < n_near
            pool = near_pools[cls] if near else pools[cls]
            template = pool[int(rng.integers(len(pool)))]
            F = _fields(rng, cls, near)
            offset = int(rng.integers(0, span_days * 86400))
            rows.append({
                "timestamp": start + pd.Timedelta(seconds=offset),
                "protocol": F["protocol"],
                "source_ip": F["ip"],
                "dest_ip": F["dest"],
                "service": F["service"],
                "user": F["user"],
                "event_text": template.format(**F),
                "repetition_count": F["rep"],
                "failed_login_count": F["failed_login_count"],
                "event_class": cls,
                "severity": SEVERITY[cls],
                "scenario": "near_miss" if near else "standard",
            })

    df = pd.DataFrame(rows).sort_values("timestamp").reset_index(drop=True)
    df.insert(0, "record_id", [f"{id_prefix}-{i + 1:04d}" for i in range(len(df))])
    return df


def main():
    test_n, dev_n, shared = check_template_overlap()
    print(f"Template check OK: test={test_n} dev={dev_n} shared={shared}")

    rng = np.random.default_rng(SEED)

    # Test first: its templates were reserved above, before any dev record.
    test_df = build_split(
        "test", TEST_COUNTS, TEST_NEAR, TEST_TEMPLATES, TEST_NEAR_TEMPLATES,
        rng, pd.Timestamp("2026-12-08"), 3, "TST",
    )
    dev_df = build_split(
        "dev", DEV_COUNTS, DEV_NEAR, DEV_TEMPLATES, DEV_NEAR_TEMPLATES,
        rng, pd.Timestamp("2026-12-01"), 7, "DEV",
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dev_df.to_csv(OUT_DIR / "dev_logs.csv", index=False)
    test_df.to_csv(OUT_DIR / "test_logs.csv", index=False)

    print(f"dev_logs.csv:  {len(dev_df)} rows")
    print(f"test_logs.csv: {len(test_df)} rows")
    print("dev classes:")
    print(dev_df["event_class"].value_counts().to_string())


if __name__ == "__main__":
    main()