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
        (
            "undefined is not an object (evaluating 'n.standardSelectors')",
            "@https://app.menteeglobal.org/messages/example:17:6324",
            "warning",
        ),
        (
            "undefined is not an object (evaluating 'n.standardSelectors')",
            "@https://app.menteeglobal.org/static/js/main.js:17:6324",
            "error",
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


def test_sitemap_does_not_start_the_spa(monkeypatch, tmp_path):
    from api import create_app
    from api.models import db
    from google.auth.credentials import AnonymousCredentials
    import firebase_admin

    # Register the real routes without connecting to production dependencies.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MONGO_URI", "mongodb://localhost/test")
    monkeypatch.setenv("MONGO_DB", "test")
    monkeypatch.setenv("OAUTH_ENABLED", "false")
    monkeypatch.setattr(db, "init_app", lambda app: None)
    monkeypatch.setattr(
        "google.auth.default", lambda *args, **kwargs: (AnonymousCredentials(), "test")
    )
    had_firebase_app = bool(firebase_admin._apps)
    try:
        app = create_app()
        app.static_folder = str(tmp_path)
        (tmp_path / "index.html").write_text("<main>MENTEE</main>")
        client = app.test_client()
        sitemap = client.get("/sitemap.xml")
        assert sitemap.status_code == 404
        assert not sitemap.data
        login = client.get("/mentor/login")
        assert login.status_code == 200
        assert login.data == b"<main>MENTEE</main>"
    finally:
        if not had_firebase_app and firebase_admin._apps:
            firebase_admin.delete_app(firebase_admin.get_app())


def test_application_status_ignores_the_historical_null_nan_request(monkeypatch):
    from flask import Flask

    from api.views import apply

    lookup = Mock(side_effect=AssertionError("invalid lookups must stop at the route"))
    monkeypatch.setattr(apply.firebase_admin_auth, "get_user_by_email", lookup)
    app = Flask(__name__)
    app.register_blueprint(apply.apply, url_prefix="/api/application")
    response = app.test_client().get("/api/application/email/status/null/NaN")

    assert response.status_code == 200
    assert response.json["result"] == {
        "inFirebase": False,
        "isVerified": False,
        "profileExists": False,
    }
    lookup.assert_not_called()
