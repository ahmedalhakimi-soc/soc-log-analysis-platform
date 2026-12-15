import pytest

from src.baseline import predict_baseline


@pytest.mark.parametrize(
    "text, expected",
    [
        ("authentication success", "successful_login"),
        ("connection established", "routine_connection"),
        ("invalid credentials", "failed_login"),
        ("file modified", "file_modification"),
        ("repeated failed password", "password_guessing"),
        ("port scan detected", "port_scanning"),
        ("sql injection detected", "sql_injection_attempt"),
        ("directory traversal detected", "path_traversal_attempt"),
    ],
)
def test_event_classes(text, expected):
    assert predict_baseline(text) == expected


def test_unknown_event():
    assert predict_baseline(
        "unknown system activity"
    ) == "routine_connection"


def test_case_insensitive():
    assert predict_baseline(
        "AUTHENTICATION SUCCESS"
    ) == "successful_login"
