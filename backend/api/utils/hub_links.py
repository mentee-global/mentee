import os
import re

_HUB_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


def frontend_base():
    return os.environ.get("FRONTEND_URL", "http://localhost:3000").rstrip("/")


def hub_slug(value):
    if not isinstance(value, str):
        return None
    slug = value.strip().strip("/")
    if not slug or not _HUB_SLUG.fullmatch(slug):
        return None
    return slug


def verification_continue_url(hub_url=None):
    slug = hub_slug(hub_url)
    if not slug:
        return f"{frontend_base()}/verify"
    return f"{frontend_base()}/{slug}/verify"


def profile_completed_url(hub_url=None):
    slug = hub_slug(hub_url)
    if not slug:
        return f"{frontend_base()}/"
    return f"{frontend_base()}/{slug}"


def partner_hub_url(email):
    if not email or not isinstance(email, str):
        return None
    from api.models import PartnerProfile

    profile = PartnerProfile.objects(email__iexact=email.strip()).first()
    return hub_url_from_profile(profile)


def hub_url_from_profile(profile):
    hub_id = getattr(profile, "hub_id", None)
    if not hub_id:
        return None
    from api.models import Hub

    # A deleted hub must not block the email. Callers then use the root app URL.
    try:
        hub = Hub.objects.get(id=hub_id)
    except Exception:
        return None
    return hub.url
