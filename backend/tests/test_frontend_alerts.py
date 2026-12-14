from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from api.utils import error_reporting


@pytest.mark.parametrize(
    "message,stack,severity",
    [
        (
            "Installations: Application offline. (installations/app-offline)",
            "",
            "warning",
        ),
        ("Network Error", "", "warning"),
        ("timeout of 30000ms exceeded", "", "warning"),
        ("Database deleted by request of the user", "", "warning"),
        (
            "Failed to connect to MetaMask",
            "at f (chrome-extension://abc/script.js:1:2)",
            "warning",
        ),
        ("Script error.", "", "error"),
        ("Request failed with status code 500", "", "error"),
        (
            "App failure",
            "at f (https://app.menteeglobal.org/main.js:1:2)\nat x (chrome-extension://abc/script.js:1:2)",
            "error",
        ),
    ],
)
def test_browser_noise_is_stored_as_warning_without_classifying_app_errors_as_noise(
    message, stack, severity
):
    assert error_reporting.frontend_error_severity(message, stack) == severity


def test_warning_does_not_send_email(monkeypatch):
    send = Mock()
    monkeypatch.setattr(error_reporting, "send_email_html", send)
    monkeypatch.setattr(
        error_reporting, "_resolve_alert_recipients", lambda: ["admin@example.org"]
    )
    log = SimpleNamespace(source="frontend", severity="warning")
    objects = Mock()
    objects.return_value.first.return_value = log
    monkeypatch.setattr(error_reporting, "ErrorLog", SimpleNamespace(objects=objects))
    error_reporting.maybe_notify_dev("test")
    send.assert_not_called()
    objects.assert_called_once_with(id="test")


def test_frontend_deduplication_includes_error_message(monkeypatch):
    log = SimpleNamespace(
        source="frontend",
        severity="error",
        exception_type="_FrontendError",
        endpoint="/profile",
        exception_message="Different crash",
        id="test",
        timestamp=datetime.utcnow(),
    )
    monkeypatch.setattr(
        error_reporting, "_resolve_alert_recipients", lambda: ["admin@example.org"]
    )
    objects = Mock()
    objects.return_value.first.return_value = log
    monkeypatch.setattr(error_reporting, "ErrorLog", SimpleNamespace(objects=objects))
    error_reporting.maybe_notify_dev("test")
    filters = objects.call_args.kwargs
    assert filters["endpoint"] == "/profile"
    assert filters["exception_message"] == "Different crash"
