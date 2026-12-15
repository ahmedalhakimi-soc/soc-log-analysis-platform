from src.priority import assign_priority


def test_low_priority():
    priority, reason = assign_priority(
        "routine_connection", 1, 0, "http"
    )
    assert priority == "low"
    assert reason


def test_medium_priority():
    priority, reason = assign_priority(
        "failed_login", 2, 1, "http"
    )
    assert priority == "medium"
    assert reason


def test_high_priority():
    priority, reason = assign_priority(
        "password_guessing", 20, 10, "ssh"
    )
    assert priority == "high"
    assert reason


def test_sensitive_service():
    priority, reason = assign_priority(
        "routine_connection", 1, 0, "ssh"
    )
    assert priority == "medium"
    assert "Sensitive service" in reason


def test_repeated_failures():
    priority, reason = assign_priority(
        "failed_login", 10, 5, "ssh"
    )
    assert priority == "high"
    assert "Repeated failed logins" in reason
