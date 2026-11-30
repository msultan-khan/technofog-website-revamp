"""URL segments that dynamic pages and content types may never claim.

Phase 2 and 4 validators call is_reserved_slug() for content type url_slug and page slugs,
and additionally check slugs already used by content types (see ARCHITECTURE.md, R2).
"""
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

RESERVED_SLUGS = frozenset(
    {
        "accounts", "admin", "api", "dashboard", "django-admin", "health", "leads", "login",
        "logout", "media", "preview", "register", "resources-download", "robots.txt", "search",
        "sitemap.xml", "static", "favicon.ico",
    }
)


def is_reserved_slug(value: str) -> bool:
    first = (value or "").strip("/").split("/")[0].lower()
    return first in RESERVED_SLUGS


def validate_not_reserved(value: str):
    if is_reserved_slug(value):
        raise ValidationError(_("'%(value)s' is reserved for the system. Choose another URL."), params={"value": value})
