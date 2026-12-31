from api.utils.hub_links import profile_completed_url, verification_continue_url


def test_verification_continue_url_stays_generic_without_a_hub(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.org/")
    assert verification_continue_url(None) == "https://app.example.org/verify"
    assert verification_continue_url("") == "https://app.example.org/verify"
    assert verification_continue_url("   ") == "https://app.example.org/verify"


def test_verification_continue_url_keeps_a_hub_slug(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.org")
    assert (
        verification_continue_url("YidanPrize")
        == "https://app.example.org/YidanPrize/verify"
    )
    assert (
        verification_continue_url("/GSRFoundation/")
        == "https://app.example.org/GSRFoundation/verify"
    )


def test_verification_continue_url_rejects_unsafe_hub_values(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.org")
    for value in (
        "../admin",
        "YidanPrize/verify",
        "https://evil.example",
        "hub?next=https://evil.example",
        "hub name",
        ".",
        "..",
    ):
        assert verification_continue_url(value) == "https://app.example.org/verify"


def test_profile_completed_url_uses_the_hub_home(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.org/")
    assert profile_completed_url(None) == "https://app.example.org/"
    assert profile_completed_url("YidanPrize") == "https://app.example.org/YidanPrize"
    assert profile_completed_url("../admin") == "https://app.example.org/"


def test_link_builders_default_to_local_frontend(monkeypatch):
    monkeypatch.delenv("FRONTEND_URL", raising=False)
    assert verification_continue_url("YidanPrize") == (
        "http://localhost:3000/YidanPrize/verify"
    )
    assert profile_completed_url(None) == "http://localhost:3000/"
