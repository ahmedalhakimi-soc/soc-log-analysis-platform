"""Explainable priority rules for synthetic security logs."""

HIGH_RISK_CLASSES = {
    "password_guessing",
    "port_scanning",
    "sql_injection_attempt",
    "path_traversal_attempt",
}

MEDIUM_RISK_CLASSES = {
    "failed_login",
    "file_modification",
}

SENSITIVE_SERVICES = {
    "ssh",
    "db",
    "vpn",
    "web-admin",
}


def assign_priority(
    event_class,
    repetition_count,
    failed_login_count,
    service,
):
    score = 0
    reasons = []

    if event_class in HIGH_RISK_CLASSES:
        score += 3
        reasons.append("High-risk predicted event class")

    elif event_class in MEDIUM_RISK_CLASSES:
        score += 1
        reasons.append("Security-relevant event class")

    if repetition_count >= 10:
        score += 1
        reasons.append("High event repetition")

    if failed_login_count >= 5:
        score += 2
        reasons.append("Repeated failed logins")

    if service.lower() in SENSITIVE_SERVICES:
        score += 1
        reasons.append("Sensitive service affected")

    if score >= 3:
        priority = "high"
    elif score >= 1:
        priority = "medium"
    else:
        priority = "low"

    if not reasons:
        reasons.append("Routine activity with no elevated indicators")

    return priority, "; ".join(reasons)